"""Observa apenas links de páginas públicas das organizadoras."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html.parser import HTMLParser
import hashlib
import json
from pathlib import Path
import re
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, unquote, urljoin, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser

AGENTE = 'MonitorProvasResidencia'
RAIZ = Path(__file__).resolve().parent
LIMITE_HTML = 4_000_000


def normalizar(s):
    return ''.join(c for c in unicodedata.normalize('NFKD', s.casefold()) if not unicodedata.combining(c))


def fora_do_escopo(texto):
    return bool(re.search(r'vestibular.de.graduacao|multiprofissional|uniprofissional|enfermagem|fisioterapia|fonoaudiologia|servico.social|terapia.ocupacional|odontologia|bucomaxilo|ctbmf|residencia.veterinaria|residencia.em.farmacia|residencia.em.nutricao|autoavalia[cç][aã]o', normalizar(unquote(texto))))


def classificar(texto):
    t = normalizar(texto).replace('-', ' ').replace('_', ' ')
    if re.search(r'vestibular|multiprofissional|uniprofissional|enfermagem|odontologia|graduacao|concurso publico para provimento', t):
        return None
    if 'gabarit' in t:
        if re.search(r'preliminar|pre recurso|provisorio', t):
            return 'gabarito-preliminar'
        if re.search(r'definitiv|pos recurso|gabarito final', t):
            return 'possivel-definitivo'
        return 'gabarito'
    if re.search(r'lista nominal|pontuacao|candidat|inscrit|homolog|isencao|curricular|local de prova|horario|resultado final|resultado definitivo', t):
        return None
    if re.search(r'retifica|alterac|anulac|recursos? contra', t) and re.search(r'quest|prova|respost', t):
        return 'retificacao'
    if re.search(r'caderno|provas? (?:objetiv|escrit|aplicad|acesso|teori|disponibiliz)|provas? e gabarito', t) or re.fullmatch(r'\s*provas?\s*', t):
        return 'caderno'
    if re.search(r'residencia[s ]*(?:medic|em medicina)|residencia.medica|\bpsu\b|\bcoreme\b', t):
        return 'selecao'
    return None


class Ancoras(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.href = ''
        self.texto = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'a':
            self.href = a.get('href') or ''
            self.texto = [a.get('title') or '', a.get('aria-label') or '']
        elif tag == 'img' and self.href:
            self.texto.append(a.get('alt') or '')

    def handle_data(self, data):
        if self.href:
            self.texto.append(data)

    def handle_endtag(self, tag):
        if tag == 'a' and self.href:
            self.links.append((self.href, ' '.join(self.texto).strip()))
            self.href = ''


def host(url):
    return (urlsplit(url).hostname or '').lower().removeprefix('www.')


def permitido(url, dominios):
    u = urlsplit(url)
    if u.scheme != 'https' or host(url) not in dominios or u.username or u.password or u.port not in (None, 443):
        return False
    if re.search(r'login|autentic|area.do.candidato|/admin/|inscricaoindividual|/logout', normalizar(u.path)):
        return False
    for chave, valor in parse_qsl(u.query):
        if re.search(r'token|password|senha|sess|assinatura|signature|email|cpf|chave|secret|api.?key|x-amz', chave, re.I) or '@' in valor:
            return False
    return True


def links_publicos(html, base, dominios):
    parser = Ancoras()
    parser.feed(html)
    resultado = []
    for href, nome in parser.links:
        if not href.strip() or href.strip().startswith('#'):
            continue
        try:
            u = urlsplit(urljoin(base, href.strip()))
            url = urlunsplit(u._replace(fragment=''))
            if not permitido(url, dominios):
                continue
        except ValueError:
            continue
        if fora_do_escopo(nome + ' ' + u.path + ' ' + urlsplit(base).path):
            continue
        sinal = classificar(nome + ' ' + unquote(u.path.rsplit('/', 1)[-1]))
        if not sinal:
            sinal = classificar(nome)
        if sinal and (sinal, url) not in resultado:
            resultado.append((sinal, url))
    return resultado


class Redirecionar(HTTPRedirectHandler):
    def __init__(self, dominios):
        self.dominios = dominios

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not permitido(newurl, self.dominios):
            raise ValueError('redirecionamento fora do cadastro')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def observar(fonte):
    dominios = {host(s) for s in fonte['paginas']} | {h.removeprefix('www.') for h in fonte['dominiosDocumentos']}
    abrir = build_opener(Redirecionar(dominios))
    regras = {}
    def requisitar(url, metodo='GET'):
        return abrir.open(Request(url, method=metodo, headers={'User-Agent': AGENTE + '/1.0 (+https://github.com/felipejesus-prog/monitor-provas-residencia)'}), timeout=8)
    def autorizado(url):
        u = urlsplit(url)
        base = urlunsplit((u.scheme, u.netloc, '/robots.txt', '', ''))
        if base not in regras:
            rp = RobotFileParser()
            try:
                with requisitar(base) as resp:
                    rp.parse(resp.read(512000).decode('utf-8', 'replace').splitlines())
            except HTTPError as err:
                if err.code not in (404, 410):
                    raise
                rp.parse([])
            regras[base] = rp
        return regras[base].can_fetch(AGENTE, url)

    visitas = []
    encontrados = []
    fila = list(dict.fromkeys(fonte['paginas']))
    limite = len(fila) + 5
    for pagina in fila:
        if len(visitas) >= limite:
            break
        try:
            if not autorizado(pagina):
                visitas.append({'pagina': pagina, 'estado': 'restrita por robots.txt'})
                continue
            with requisitar(pagina) as resp:
                if 'html' not in resp.headers.get_content_type():
                    visitas.append({'pagina': pagina, 'estado': 'documento direto; conferir localmente'})
                    continue
                dados = resp.read(LIMITE_HTML + 1)
                if len(dados) > LIMITE_HTML:
                    raise ValueError('página excede o limite')
                charset = resp.headers.get_content_charset() or 'utf-8'
                links = links_publicos(dados.decode(charset, 'replace'), resp.geturl(), dominios)
            visitas.append({'pagina': pagina, 'estado': 'links encontrados' if links else 'sem links identificados no HTML', 'links': len(links)})
            for sinal, url in links:
                versao = ''
                if sinal in ('possivel-definitivo', 'retificacao', 'gabarito') and urlsplit(url).path.lower().endswith('.pdf'):
                    try:
                        if autorizado(url):
                            with requisitar(url, 'HEAD') as resp:
                                indicador = resp.headers.get('ETag') or resp.headers.get('Last-Modified')
                                if indicador:
                                    versao = hashlib.sha256(indicador.encode()).hexdigest()[:20]
                    except (OSError, ValueError):
                        pass
                encontrados.append(dict(fonte=fonte['id'], pagina=pagina, url=url, sinal=sinal, versao=versao))
                if sinal in ('selecao','caderno','gabarito','possivel-definitivo') and not re.search(r'\.(pdf|zip|docx?|png|jpe?g)$|/download|/stream/', urlsplit(url).path, re.I) and url not in fila:
                    fila.append(url)
        except (OSError, ValueError, LookupError) as err:
            estado = 'HTTP ' + str(err.code) if isinstance(err, HTTPError) else type(err).__name__
            visitas.append({'pagina': pagina, 'estado': estado})
    return encontrados, {'fonte': fonte['id'], 'paginas': visitas}


def atualizar(fila, atuais, agora):
    historico = [dict(x, foraDoEscopo=True) if fora_do_escopo(x["url"] + " " + x["pagina"]) else x for x in fila]
    ultima = {(x['fonte'], x['url'], x['sinal']): x for x in fila}
    for item in atuais:
        chave = (item['fonte'], item['url'], item['sinal'])
        antigo = ultima.get(chave)
        if antigo and (not item['versao'] or item['versao'] == antigo['versao']):
            continue
        novo = dict(item, seq=len(historico)+1, vistoEm=agora)
        historico.append(novo)
        ultima[chave] = novo
    return historico


def salvar(nome, dados):
    (RAIZ/nome).write_text(json.dumps(dados, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


def main():
    agora = datetime.now(timezone.utc).isoformat(timespec='seconds')
    fontes = json.loads((RAIZ/'fontes.json').read_text(encoding='utf-8'))
    anterior = json.loads((RAIZ/'fila.json').read_text(encoding='utf-8')) if (RAIZ/'fila.json').exists() else []
    links, cobertura = [], []
    with ThreadPoolExecutor(max_workers=12) as pool:
        for encontrados, situacao in pool.map(observar, fontes):
            links.extend(encontrados)
            cobertura.append(situacao)
    fila = atualizar(anterior, links, agora)
    salvar('fila.json', fila)
    salvar('ultima-busca.json', dict(consulta=agora, novos=len(fila)-len(anterior), total=len(fila), cobertura=cobertura))
    print(f'{len(cobertura)} fontes consultadas, {len(fila)-len(anterior)} sinais novos, {len(fila)} no histórico.')
    if not any(p['estado'] in ('links encontrados','sem links identificados no HTML') for f in cobertura for p in f['paginas']):
        raise SystemExit('Todas as consultas falharam.')


if __name__ == '__main__':
    main()
