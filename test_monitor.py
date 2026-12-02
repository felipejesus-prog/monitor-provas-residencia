import unittest
from monitor import classificar, links_publicos, atualizar


class MonitorTest(unittest.TestCase):
    def test_preliminar_e_recurso_nao_sao_definitivos(self):
        self.assertEqual(classificar('Gabarito preliminar'), 'gabarito-preliminar')
        self.assertEqual(classificar('Convocação para recurso ao gabarito preliminar'), 'gabarito-preliminar')
        self.assertEqual(classificar('Gabarito definitivo pós-recursos'), 'possivel-definitivo')
        self.assertIsNone(classificar('Resultado definitivo dos candidatos'))
        self.assertIsNone(classificar('Gabarito do vestibular de graduação'))

    def test_so_links_publicos_sem_credenciais_ou_dados_pessoais(self):
        html = '''<a href="/g.pdf"><b>Gabarito</b> definitivo</a>
        <a href="/g.pdf?token=abc">Caderno de prova</a>
        <a href="https://terceiro.invalid/c.pdf">Caderno</a>
        <a href="/inscritos.pdf">Lista nominal de inscritos</a>'''
        self.assertEqual(links_publicos(html, 'https://banca.edu.br/', {'banca.edu.br'}),
                         [('possivel-definitivo', 'https://banca.edu.br/g.pdf')])

    def test_fila_preserva_historico_e_captura_mudancas(self):
        item = dict(fonte='b', pagina='https://b.br/', url='https://b.br/g.pdf', sinal='gabarito-preliminar', versao='abc')
        fila = atualizar([], [item, item], 'dia-1')
        self.assertEqual(len(atualizar(fila, [], 'dia-2')), 1)
        fila = atualizar(fila, [dict(item, sinal='possivel-definitivo', versao='def')], 'dia-3')
        self.assertEqual([x['seq'] for x in fila], [1, 2])
        self.assertEqual(len(atualizar(fila, [dict(item, sinal='possivel-definitivo', versao='def')], 'dia-4')), 2)
