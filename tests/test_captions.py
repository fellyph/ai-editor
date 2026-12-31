"""Legibilidade, cortes e preservação do texto nas duas legendas laterais."""
import tempfile
import unittest
from pathlib import Path

from editing.plan import exportar_legendas, legendas, ler_srt_revisado


def fala(texto, passo=350):
    return [dict(inicio_ms=i*passo, fim_ms=(i+1)*passo, texto=p)
            for i, p in enumerate(texto.split())]


class Legendas(unittest.TestCase):
    def test_silencio_e_toda_a_fala_cortada(self):
        self.assertEqual(legendas([], [(0, 1000)]), [])
        self.assertEqual(legendas(fala("Teste"), [(500, 1000)]), [])

    def test_trecho_breve_e_pontuacao_avulsa(self):
        self.assertEqual(legendas(fala("Olá pessoal.", 400), [(0, 800)]),
                         [[0, 800, "Olá pessoal."]])
        self.assertEqual(legendas(fala("Olá , mundo !", 300), [(0, 1200)]),
                         [[0, 1200, "Olá, mundo!"]])

    def test_emendas_curta_com_fala_continua_e_corte_de_palavras(self):
        # A junção permite uma legenda contínua sem reintroduzir fala cortada.
        palavras = fala("Olá trecho excluído , pessoal !", 300)
        self.assertEqual(legendas(palavras, [(0, 300), (900, 1800)]),
                         [[0, 1200, "Olá, pessoal!"]])

    def test_preserva_frases_e_pausa_longa(self):
        palavras = fala("O primeiro teste começa agora. Em seguida vem outro teste.")
        self.assertEqual(legendas(palavras, [(0, 3500)]), [
            [0, 1750, "O primeiro teste começa agora."],
            [1750, 3500, "Em seguida vem outro teste."]])
        palavras = [dict(inicio_ms=0, fim_ms=900, texto="Primeiro"),
                    dict(inicio_ms=4000, fim_ms=5200, texto="depois")]
        primeira, segunda = legendas(palavras, [(0, 5200)])
        self.assertLess(primeira[1], 2000)
        self.assertEqual(segunda[0], 4000)

    def test_vertical_quebra_em_duas_linhas_sem_dividir_nome(self):
        palavras = fala("Hoje vamos comparar o teste azul com outra ferramenta.")
        cues = legendas(palavras, [(0, 3150)], termos=["TESTE Azul"])
        self.assertEqual(len(cues), 1)
        texto = cues[0][2]
        self.assertIn("teste azul", texto)
        self.assertEqual(len(texto.splitlines()), 2)
        self.assertLessEqual(max(map(len, texto.splitlines())), 38)
        with tempfile.TemporaryDirectory() as nome:
            pasta = Path(nome)
            exportar_legendas(pasta, cues)
            self.assertEqual(ler_srt_revisado(pasta/"legendas.srt", cues, 3150), cues)
            self.assertIn(texto, (pasta/"legendas.vtt").read_text())

    def test_termo_literal_sem_substituir_fala(self):
        palavras = fala("Hoje eu vou usar C++ Básico para comparar os dados.")
        cues = legendas(palavras, [(0, 3500)], termos=["c++ básico", ".*"])
        self.assertIn("C++ Básico", " ".join(c[2] for c in cues))
        for termos in ("nome", [None], ["  "], ["um\noutro"]):
            with self.subTest(termos=termos), self.assertRaises(ValueError):
                legendas(palavras, [(0, 3500)], termos=termos)

    def test_sequencia_rapida_sem_sobreposicao_e_sem_perdas(self):
        frase = "Agora eu volto. Sim. E depois? Então seguimos com a demonstração."
        palavras = fala(" ".join([frase]*10), 280)
        fim = palavras[-1]["fim_ms"]
        cues = legendas(palavras, [(0, fim)])
        self.assertEqual(" ".join(c[2] for c in cues).split(), frase.split()*10)
        anterior = 0
        for a, b, texto in cues:
            self.assertTrue(anterior <= a < b <= fim)
            self.assertGreaterEqual(b-a, 1000)
            self.assertLessEqual(len(texto.splitlines()), 2)
            self.assertLessEqual(max(map(len, texto.splitlines())), 38)
            anterior = b

    def test_termo_indivisivel_longo_fica_inteiro_para_revisao(self):
        termo = "x"*45
        self.assertEqual(legendas(fala(termo, 2400), [(0, 2400)]), [[0, 2400, termo]])
