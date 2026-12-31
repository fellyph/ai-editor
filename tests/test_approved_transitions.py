"""Recomposição com os MOVs já registrados, sem planejar efeitos novos."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from editing.approved_transitions import conferir_transicoes, intervalo_ms, janela
from editing.framing import grafo_composicao, transicoes_em_quadros, validar_composicao
from editing.media import assinatura, ff
from editing.storyboard import _recompor_quadros
from editing.uhd import chave_imagem


class TransicoesAprovadas(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name)
        self.tela = self.raiz/"fonte.mp4"
        self.mov = self.raiz/"assets/transitions/16x9/exemplo.mov"
        self.mov.parent.mkdir(parents=True)
        ff("-f", "lavfi", "-i", "color=black:s=320x180:r=10:d=2", self.tela)
        ff("-f", "lavfi", "-i", "color=white:s=160x90:r=60:d=0.4,format=argb",
           "-c:v", "qtrle", self.mov)
        clipe = dict(path=str(self.mov.relative_to(self.raiz)), duration_ms=400,
                     cut_ms=500, sha256=assinatura(self.mov), effect="pixels")
        self.clipes = [clipe, dict(clipe, cut_ms=1500)]
        self.comp = validar_composicao(dict(output=dict(fps=10), preview_height=480,
                                           transitions_ms=[500, 1000]), 2000)
        self.meta = dict(fonte=str(self.tela), video=0, sha256=assinatura(self.tela), duracao_ms=2000)
        self.reg = dict(composicao=self.comp, mantidos=[[0, 2000]], fonte=self.meta, sha256_visuais={},
                        sha256_montagem="base", transicoes=self.clipes)
        self.spec = dict(width=1920, height=1080, overlays=[],
                         screen_zooms=[[[100, 1, 0, 0], [500, 2, 0, 0], [800, 1, 0, 0]]])

    def test_janela_e_fusao_sem_sobreposicao(self):
        self.assertEqual(janela(self.clipes[0], 10), (3, 7))
        self.assertEqual(intervalo_ms(self.clipes[1], self.comp), (1300, 1700))
        self.assertEqual(transicoes_em_quadros(self.comp, self.reg["mantidos"], self.clipes), [(10, 10)])

    def test_timing_invalida_cache_e_mov_modificado_bloqueia_reuso(self):
        def chave():
            return chave_imagem(self.reg, self.spec, self.raiz, "alfa", "auto")
        original = chave()
        self.clipes[1]["cut_ms"] = 1400
        self.assertNotEqual(chave(), original)
        self.mov.write_bytes(b"mov alterado")
        with self.assertRaisesRegex(ValueError, "mudou"):
            chave()
        with self.assertRaisesRegex(ValueError, "mudou"):
            grafo_composicao(self.meta, self.comp, self.reg["mantidos"], self.raiz, transicoes=self.clipes)

    def test_rejeita_caminhos_externos_ausentes_e_sobreposicao(self):
        link = self.mov.with_name("atalho.mov")
        link.symlink_to(self.mov)
        for path in (str(self.mov), str(link.relative_to(self.raiz)), "assets/transitions/16x9/sem.mov",
                     "assets/transitions/16x9/../16x9/exemplo.mov"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                conferir_transicoes([dict(self.clipes[0], path=path)], self.raiz, 10, self.reg["mantidos"])
        with self.assertRaises(ValueError):
            conferir_transicoes([self.clipes[0]]*2, self.raiz, 10, self.reg["mantidos"])

    def test_storyboard_preserva_as_duas_aparicoes_sobre_o_zoom(self):
        with patch("editing.storyboard.RAIZ", self.raiz):
            fotos = _recompor_quadros(self.reg, self.spec, [2, 5, 7, 15, 17], self.raiz)
        for n, foto in fotos.items():
            raw = self.raiz/f"q-{n}"
            ff("-i", foto, "-pix_fmt", "gray", "-f", "rawvideo", raw)
            self.assertEqual(raw.stat().st_size, 854*480)
            self.assertEqual(raw.read_bytes()[0] > 128, n in (5, 15))
