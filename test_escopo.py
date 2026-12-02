import unittest
from monitor import links_publicos, atualizar


class Escopo(unittest.TestCase):
    def test_nome_generico_nao_readmite_documento_de_outra_profissao(self):
        html = '<a href="/FISIOTERAPIA-DEFINITIVO.pdf">Gabarito definitivo</a>'
        self.assertEqual(links_publicos(html, 'https://uel.br/', {'uel.br'}), [])

    def test_marca_registro_anterior_fora_do_escopo_sem_perder_sequencia(self):
        item = dict(seq=1, vistoEm='anterior', fonte='uel', pagina='https://uel.br/', url='https://uel.br/ENFERMAGEM.pdf', sinal='gabarito', versao='')
        fila = atualizar([item], [], 'hoje')
        self.assertTrue(fila[0]['foraDoEscopo'])
        self.assertEqual(fila[0]['seq'], 1)
