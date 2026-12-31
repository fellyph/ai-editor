"""Compara a tela esparsa com a composição contínua quadro a quadro."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from editing.framing import UHD, grafo_composicao, redimensionar_composicao, validar_composicao
from editing.media import argumentos_composicao, codificar, ff
from editing.quality import comparar_video


class ComposicaoEsparsa(unittest.TestCase):
    def test_tela_mascarada_entre_trechos_de_camera_ate_o_fim(self):
        with tempfile.TemporaryDirectory() as nome:
            raiz = Path(nome)
            # O limite abrange criação, codificação e conferência para evitar travar a suíte.
            run = subprocess.run
            self.enterContext(patch("editing.media.subprocess.run",
                                    side_effect=lambda *a, **kw: run(*a, **kw, timeout=60)))
            tela, camera = raiz/"screen.mp4", raiz/"cam.mp4"
            ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=10:d=12", tela)
            ff("-f", "lavfi", "-i", "color=red:s=320x180:r=10:d=12", camera)
            meta = dict(fonte=str(tela), video=0, duracao_ms=12000)
            comp = validar_composicao(dict(
                output=dict(width=1920, height=1080, fps=10), preview_height=480,
                cameras=[dict(id="cam", path=str(camera))],
                segments=[dict(start_ms=a, end_ms=b, layout="fullscreen_cam", camera="cam")
                          for a, b in [(930, 9100), (10500, 12000)]],
                blurs=[dict(start_ms=500, end_ms=10400, x=42, y=100, w=180, h=70)],
                screen_zooms=[[[9200, 1, .2, .5], [9600, 2, .2, .5], [10300, 1, .2, .5]]],
            ), meta["duracao_ms"])
            mantidos = [(0, 503), (727, 12000)]
            for tamanho, config in (("preview", comp), ("uhd", redimensionar_composicao(comp, UHD))):
                with self.subTest(tamanho=tamanho):
                    def renderizar(modo, n):
                        args, filtros, fps = grafo_composicao(meta, config, mantidos, raiz)
                        prefixo = raiz/f"{tamanho}-{modo}"
                        grafos = argumentos_composicao(prefixo.with_suffix(".ffscript"), filtros)
                        self.assertEqual(grafos.count("-/filter_complex"), n)
                        arquivo = prefixo.with_suffix(".mp4")
                        codificar(arquivo, "libx264", *args, *grafos, "-map", "[v]", "-r", fps,
                                  preset="ultrafast")
                        return arquivo

                    with patch("editing.framing._seletor_tela", return_value=""):
                        referencia = renderizar("continuo", 1)
                    resultado = renderizar("esparso", 3)
                    quadros, _ = comparar_video(resultado, referencia)
                    self.assertEqual(quadros, 118)
