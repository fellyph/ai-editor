"""Checagens da prévia, dos intervalos de zoom e da intenção de áudio."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from editing.framing import validar_composicao
from editing.media import ff, ler
from editing.plan import relatorio
from editing.quality import amostras, extrair_quadros, relatorio_qc, revisao_legendas


class Fluxo(unittest.TestCase):
    def setUp(self):
        self.meta = dict(perfil="Reels", duracao_ms=3000, duracao_alvo_ms=2200, limiar_db=-35,
                         dimensoes=[1080, 1920], sar="1:1")
        self.comp = validar_composicao(dict(
            output=dict(fps=10), transitions_ms=[2700],
            blurs=[dict(start_ms=1500, end_ms=1600, x=10, y=12, w=120, h=60)],
            screen_zooms=[[[1500, 1, .2, .5], [1800, 2, .2, .5],
                           [2200, 2, .2, .5], [2500, 1, .2, .5]]]), 3000)
        self.mantidos = [(0, 800), (1300, 3000)]

    def test_plano_com_meta_e_enquadramentos_apos_corte(self):
        md = relatorio(self.meta, [], [(800, 1300)], "abc", self.comp, self.mantidos)
        self.assertIn("00:00:02.200 · diferença de +300 ms", md)
        self.assertIn("00:00:01.000 – 00:00:02.000 · zoom de tela 1", md)
        self.assertIn("00:00:01.000 – 00:00:01.100 · proteção 1", md)
        self.assertIn("00:00:02.200 · transição", md)

    def test_qc_combina_zoom_da_montagem_e_pan_da_entrega(self):
        pan = [[0, 1, 0, 0], [200, 2, 0, 0], [500, 2, 1, 1], [700, 1, 1, 1]]
        reg = dict(composicao=self.comp, mantidos=self.mantidos,
                   transicoes=[dict(effect="barras", cut_ms=2200, duration_ms=400)])
        spec = dict(overlays=[], screen_zooms=[pan])
        frames = amostras(reg, list(range(0, 2500, 100)), spec)
        nomes = {f["frame"]: " ".join(f["motivos"]) for f in frames}
        self.assertEqual(len(nomes), len(frames))
        for n in (0, 1, 2, 3, 5, 6, 7):
            self.assertIn("Zoom de tela 1", nomes[n])
        for n in (9, 10, 11, 13, 15, 17, 18, 19, 20):
            self.assertIn("Zoom de tela 2", nomes[n])
        self.assertIn("Desfoque", nomes[10])
        self.assertIn("Barras", nomes[22])

    def test_pico_do_zoom_no_pts_exato_em_segundos_fracionarios(self):
        # O ffprobe imprime 32.300000. Em ponto flutuante, 32.3 * 1000 fica
        # abaixo do limite de 32300 ms e a busca pode avançar um quadro.
        with tempfile.TemporaryDirectory() as nome:
            pasta = Path(nome)
            video = pasta/"montagem.mp4"
            ff("-f", "lavfi", "-i", "testsrc2=s=64x36:r=30:d=33", video)
            curva = [[32000, 1, .5, .5], [32300, 2, .5, .5], [32900, 1, .5, .5]]
            comp = validar_composicao(dict(screen_zooms=[curva]), 33000)
            reg = dict(composicao=comp, revisao="abc", mantidos=[[0, 33000]])
            destino, _ = extrair_quadros(pasta, video, reg)
            pontos = [q["frame"] for q in ler(destino/"frames.json")["frames"]
                      if "Zoom de tela 1 · ponto 2" in q["motivos"]]
            self.assertEqual(pontos, [969])

    def test_qc_nunca_imprime_o_conteudo_das_legendas(self):
        linhas = list(revisao_legendas([[0, 500, "conteúdo privado " * 4], [500, 1800, "Ok"]]))
        self.assertEqual(len(linhas), 3)
        self.assertTrue(all("blocos 1" in linha and "privado" not in linha for linha in linhas))

    @patch("editing.quality.detectar_pausas", return_value=[])
    @patch("editing.quality.sondar", return_value=dict(streams=[
        dict(codec_type="video", duration="3", avg_frame_rate="30/1", width=1080, height=1920),
        dict(codec_type="audio", duration="3", index=1, sample_rate=48000, channels=1)]))
    def test_guia_silenciosa_exige_opcao_explicita_e_silencio(self, *_):
        def qc(guia, pico="-inf"):
            return relatorio_qc(Path("montagem.mp4"), self.meta, [], [(0, 3000)], [],
                                medida=dict(input_i="-inf", input_tp=pico), escuros=[],
                                guia_silencioso=guia)
        self.assertIn("Loudness", qc(False))
        self.assertNotIn("Loudness", qc(True))
        self.assertIn("Guia silenciosa", qc(True))
        self.assertIn("Há áudio", qc(True, "-32.00"))
