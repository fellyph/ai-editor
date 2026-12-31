"""Zoom da interface no relógio da fonte, antes de inserir a câmera."""
from copy import deepcopy
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from editing.beats import carregar_beats
from editing.framing import grafo_composicao, validar_composicao, zooms_montagem
from editing.media import assinatura, ff, salvar
from editing.uhd import chave_imagem, preparar_uhd, renderizar_uhd


def curva(t):
    return [[t, 1, 0, 0], [t+300, 2, 0, 0], [t+600, 2, 0, 0], [t+900, 1, 0, 0]]


class Zooms(unittest.TestCase):
    def setUp(self):
        self.comp = validar_composicao(dict(output=dict(fps=10), screen_zooms=[curva(2000)]), 5000)
        self.mantidos = [[0, 1000], [1735, 5000]]
        self.spec = dict(width=1920, height=1080, overlays=[], screen_zooms=[curva(0), curva(3400)])
        self.reg = dict(composicao=self.comp, mantidos=self.mantidos, sha256_montagem="base")

    def test_combinacao_e_mapeamento_sem_alterar_a_revisao(self):
        antes = deepcopy((self.reg, self.spec))
        comp, fx = preparar_uhd(self.reg, self.spec)
        self.assertEqual(comp["screen_zooms"], [curva(0), curva(2000), curva(3400)])
        self.assertNotIn("screen_zooms", fx)
        projetadas = zooms_montagem(self.comp, self.mantidos, self.spec)
        self.assertEqual(projetadas, [curva(0), curva(1265), curva(2665)])
        self.assertEqual(projetadas, zooms_montagem(comp, self.mantidos))
        self.assertEqual((self.reg, self.spec), antes)

    def test_formato_ordem_e_limites(self):
        for invalido in (None, {}, [curva(0)[:2]], [curva(800), curva(0)], [curva(4500)],
                         [[[0, 1, 0, 0], [10, 2], [20, 1, 0, 0]]]):
            with self.subTest(curvas=invalido), self.assertRaises(ValueError):
                validar_composicao(dict(screen_zooms=invalido), 5000)
        for i, j, valor in [(0, 0, -1), (0, 1, 1.1), (1, 0, 0), (1, 1, 3.1), (1, 1, True),
                            (1, 2, -0.5), (1, 3, 1.01), (2, 1, float("nan")), (3, 1, 2)]:
            zoom = curva(0)
            zoom[i][j] = valor
            with self.subTest(zoom=zoom), self.assertRaises(ValueError):
                validar_composicao(dict(screen_zooms=[zoom]), 5000)

    def test_rejeita_conflitos_antes_do_render(self):
        mesmo_quadro = curva(0)
        mesmo_quadro[1][0] = 550
        for extra in (curva(600), curva(2150), mesmo_quadro):
            with self.subTest(curva=extra), self.assertRaises(ValueError):
                preparar_uhd(self.reg, dict(self.spec, screen_zooms=[extra]))
        with self.assertRaisesRegex(ValueError, "composição"):
            zooms_montagem(None, self.mantidos, self.spec)
        comp = validar_composicao(dict(cameras=[dict(id="a", path="cam.mp4")],
            segments=[dict(layout="fullscreen_cam", camera="a", start_ms=100, end_ms=1500)]), 5000)
        with self.assertRaisesRegex(ValueError, "trecho de tela"):
            zooms_montagem(comp, self.mantidos, self.spec)
        with self.assertRaisesRegex(ValueError, "imagem inteira"):
            zooms_montagem(self.comp, self.mantidos, dict(self.spec, overlays=[
                dict(start=.1, duration=.3, zoom=[1.5, 100, 100])]))
        with tempfile.TemporaryDirectory() as tmp:
            salvar(Path(tmp)/"overlays.json", dict(self.spec, screen_zooms=[curva(600)]))
            with self.assertRaisesRegex(ValueError, "sem cortes"):
                carregar_beats(Path(tmp), self.reg)

    def test_chave_depende_da_curva_e_da_tela_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            tela = raiz/"fonte.mp4"
            tela.write_bytes(b"primeira")
            self.reg["fonte"] = dict(fonte=str(tela), sha256=assinatura(tela), video=0)
            def chave():
                return chave_imagem(self.reg, self.spec, raiz, "alfa", "auto")
            anterior = chave()
            self.spec["screen_zooms"][0][1][2] = .25
            self.assertNotEqual(chave(), anterior)
            tela.write_bytes(b"segunda")
            with self.assertRaisesRegex(ValueError, "origem"):
                chave()


class Imagem(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.p = Path(pasta.name)
        tela = self.p/"montagem.mp4"
        ff("-f", "lavfi", "-i", "color=black:s=320x180:r=10:d=2,drawbox=x=60:y=0:w=16:h=180:c=white:t=fill",
           "-c:v", "libx264", "-qp", 0, tela)
        self.meta = dict(fonte=str(tela), duracao_ms=2000, video=0, sha256=assinatura(tela))
        self.comp = dict(output=dict(width=320, height=180, fps=10), screen_zooms=[curva(700)])
        self.mantidos = [[0, 2000]]

    def render(self, nome, comp):
        entradas, filtros, _ = grafo_composicao(self.meta, comp, self.mantidos, self.p)
        path = self.p/nome
        ff(*entradas, "-filter_complex", ";".join(filtros), "-map", "[v]", "-pix_fmt", "gray",
           "-f", "rawvideo", path)
        data = path.read_bytes()
        self.assertEqual(len(data), 320*180*20)
        return lambda n, x, y: data[(n*180+y)*320+x]

    def test_zoom_em_tela_sem_camera_e_pan(self):
        curva_zoom = self.comp["screen_zooms"][0]
        curva_zoom[2][2] = 1
        pixel = self.render("pan", self.comp)
        self.assertGreater(pixel(7, 65, 50), 230)
        self.assertGreater(pixel(10, 130, 50), 230)
        self.assertLess(pixel(13, 130, 50), 10)
        self.assertGreater(pixel(16, 65, 50), 230)

    def test_zoom_preserva_mascara_retrato_e_camera_cheia(self):
        ff("-f", "lavfi", "-i", "color=red:s=320x180:r=10:d=2", self.p/"cam.mp4")
        self.comp.update(cameras=[dict(id="a", path="cam.mp4")], segments=[
            dict(camera="a", start_ms=0, end_ms=500, layout="fullscreen_cam"),
            dict(camera="a", start_ms=500, end_ms=2000, layout="screen_pip", pip_size=[64, 80])])
        pixel = self.render("livre", self.comp)
        self.comp["blurs"] = [dict(x=30, y=0, w=80, h=120, sigma=18, start_ms=700, end_ms=1600)]
        protegido = self.render("mascara", self.comp)
        self.assertGreater(pixel(10, 130, 50), 230)
        self.assertLess(protegido(10, 130, 50), 155)
        self.assertGreater(protegido(10, 130, 50), 10)
        self.assertEqual(protegido(1, 130, 50), protegido(10, 270, 120))
        self.assertEqual(protegido(6, 270, 120), protegido(10, 270, 120))

    def test_entrega_4k_recria_a_tela_em_vez_de_ampliar_a_montagem(self):
        base, camada, saida = (self.p/nome for nome in ("base.mp4", "alpha.mov", "final.mp4"))
        ff("-f", "lavfi", "-i", "color=blue:s=1920x1080:r=10:d=0.6",
           "-f", "lavfi", "-i", "anullsrc=d=0.6", "-c:a", "aac", base)
        ff("-f", "lavfi", "-i", "color=black@0:s=3840x2160:r=10:d=0.2,format=argb",
           "-c:v", "qtrle", camada)
        comp = validar_composicao(dict(output=dict(fps=10)), 2000)
        reg = dict(fonte=self.meta, composicao=comp, mantidos=[[0, 600]], legendas=[])
        spec = dict(width=1920, height=1080, screen_zooms=[[[100, 1, 0, 0], [300, 2, 0, 0], [500, 1, 0, 0]]],
                    overlays=[dict(type="chapter-pill", title="Teste", number=1, total=2, start=.2, duration=.2)])
        with self.assertRaisesRegex(ValueError, "sem camada"):
            renderizar_uhd(reg, spec, self.p, base, None, saida, "por", self.p/"grafo")
        for i, alfa in enumerate((camada, None)):
            if alfa is None:
                spec["overlays"] = []
            final = self.p/f"saida-{i}.mp4"
            renderizar_uhd(reg, spec, self.p, base, alfa, final, "por", self.p/f"grafo-{i}", "libx264")
            pixels = self.p/f"faixa-{i}"
            ff("-i", final, "-vf", "crop=2:2:1560:600", "-pix_fmt", "gray", "-f", "rawvideo", pixels)
            amostras = pixels.read_bytes()[::4]
            self.assertEqual(len(amostras), 6)
            self.assertLess(amostras[1], 10)
            self.assertGreater(amostras[3], 230)
            self.assertLess(amostras[5], 10)

    def test_storyboard_so_de_zoom_dispensa_hyperframes(self):
        from editing.storyboard import storyboard
        comp = validar_composicao(dict(self.comp, screen_zooms=[]), 2000)
        salvar(self.p/"registro.json", dict(fonte=self.meta, composicao=comp, mantidos=self.mantidos,
                                           sha256_montagem=self.meta["sha256"]))
        salvar(self.p/"overlays.json", dict(overlays=[], screen_zooms=[curva(700)]))
        with patch("editing.storyboard.hyperframes", side_effect=AssertionError("HyperFrames")):
            storyboard(SimpleNamespace(pasta=self.p, overlays=None))
        fotos = next((self.p/"storyboards").iterdir())
        self.assertEqual({p.name for p in fotos.iterdir()}, {"zoom-10.png", "zoom-13.png"})
        (fotos/"zoom-10.png").unlink()
        with self.assertRaisesRegex(ValueError, "zoom-10.png"):
            storyboard(SimpleNamespace(pasta=self.p, overlays=None))

    def test_storyboard_com_novo_zoom_usa_originais_verificados(self):
        from editing.storyboard import storyboard
        cam = self.p/"cam.mp4"
        ff("-f", "lavfi", "-i", "color=red:s=320x180:r=10:d=2", cam)
        comp = validar_composicao(dict(self.comp, screen_zooms=[],
            blurs=[dict(x=30, y=0, w=80, h=120, sigma=18, start_ms=700, end_ms=1600)],
            cameras=[dict(id="a", path=str(cam))],
            segments=[dict(camera="a", start_ms=0, end_ms=2000, layout="screen_pip", pip_size=[64, 80])]), 2000)
        reg = dict(fonte=self.meta, composicao=comp, mantidos=self.mantidos,
                   sha256_montagem=self.meta["sha256"], sha256_visuais={str(cam): assinatura(cam)})
        salvar(self.p/"overlays.json", dict(width=320, height=180, screen_zooms=[curva(700)],
            overlays=[dict(type="chapter-pill", title="Teste", number=1, total=2, start=.8, duration=.4)]))

        def capturar(*args):
            args[-1].mkdir()
            (args[1]/"0.png").rename(args[-1]/"at-1s.png")

        args = SimpleNamespace(pasta=self.p, overlays=None)
        with patch("editing.storyboard.hyperframes", side_effect=capturar):
            self.meta["fonte"] = str(self.p/"ausente.mp4")
            salvar(self.p/"registro.json", reg)
            with self.assertRaisesRegex(ValueError, "Originais indisponíveis"):
                storyboard(args)
            self.meta["fonte"] = str(self.p/"montagem.mp4")
            salvar(self.p/"registro.json", reg)
            storyboard(args)
        fotos = next((self.p/"storyboards").iterdir())
        self.assertEqual(assinatura(fotos/"0.png"), assinatura(fotos/"zoom-10.png"))
        self.assertTrue((fotos/"zoom-13.png").is_file())
        raw = self.p/"proof.rgb"
        ff("-i", fotos/"zoom-10.png", "-pix_fmt", "rgb24", "-f", "rawvideo", raw)
        pixels = raw.read_bytes()
        # A faixa branca ampliada continua desfocada e o retrato fica vermelho.
        self.assertTrue(10 < pixels[(50*320+130)*3] < 155)
        i = (120*320+270)*3
        self.assertGreater(pixels[i], 220)
        self.assertLess(max(pixels[i+1:i+3]), 25)
        self.assertIn("Zoom de tela", (self.p/"storyboard.html").read_text())
