"""Testes de comportamento para editing.framing."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from editing.framing import (
    calcular_recorte_rosto,
    filtro_blurs,
    mapear_intervalo,
    montar_video_composto,
    redimensionar_composicao,
    transicoes_em_quadros,
    validar_composicao,
)
from editing.media import ff, sondar


def _gerar_video(path: Path, cor: str, duracao_s: float, w: int = 640, h: int = 360, fps: int = 30) -> None:
    ff(
        "-f", "lavfi", "-i", f"color=c={cor}:s={w}x{h}:r={fps}:d={duracao_s}",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        path,
    )


class TestValidarComposicao(unittest.TestCase):
    def test_transicoes_na_fonte_sobrevivem_aos_cortes_e_ao_uhd(self):
        comp = validar_composicao({"preview_height": 480, "transitions_ms": [750, 1000]}, 2000)
        mantidos = [(0, 500), (1000, 2000)]
        for tamanho in [(854, 480), (3840, 2160)]:
            redimensionada = redimensionar_composicao(comp, tamanho)
            self.assertEqual(transicoes_em_quadros(redimensionada, mantidos), [(15, 19)])
        self.assertNotIn("transitions_ms", validar_composicao({}, 2000))
        for trocas in ([True], [-1], [2000], [500, 300], [400, 400], "400"):
            with self.subTest(trocas=trocas), self.assertRaises(ValueError):
                validar_composicao({"transitions_ms": trocas}, 2000)
        comp["transitions_ms"] = [450, 1000]
        with self.assertRaises(ValueError):
            transicoes_em_quadros(comp, mantidos)

    def test_defaults_com_composicao_vazia(self):
        norm = validar_composicao({}, duracao_ms=10000)
        self.assertEqual(norm["output"], {"width": 1920, "height": 1080, "fps": 30})
        self.assertIsNone(norm["screen_crop"])
        self.assertIsNone(norm["signature"])
        self.assertEqual(norm["cameras"], [])
        self.assertEqual(norm["segments"], [])
        self.assertEqual(norm["blurs"], [])

    def test_rejeita_layout_invalido(self):
        comp = {
            "cameras": [{"id": "c1", "path": "c1.mp4", "offset_ms": 0}],
            "segments": [{"start_ms": 0, "end_ms": 2000, "layout": "split_screen", "camera": "c1"}],
        }
        with self.assertRaises(ValueError):
            validar_composicao(comp, duracao_ms=5000)

    def test_rejeita_camera_inexistente(self):
        comp = {
            "cameras": [],
            "segments": [{"start_ms": 0, "end_ms": 2000, "layout": "screen_pip", "camera": "cam_fantasma"}],
        }
        with self.assertRaises(ValueError):
            validar_composicao(comp, duracao_ms=5000)

    def test_rejeita_segmentos_sobrepostos(self):
        comp = {
            "cameras": [{"id": "c1", "path": "c1.mp4"}],
            "segments": [
                {"start_ms": 0, "end_ms": 3000, "layout": "fullscreen_cam", "camera": "c1"},
                {"start_ms": 2500, "end_ms": 5000, "layout": "screen_pip", "camera": "c1"},
            ],
        }
        with self.assertRaises(ValueError):
            validar_composicao(comp, duracao_ms=5000)

    def test_rejeita_blur_fora_da_duracao_ou_dimensao_invalida(self):
        with self.assertRaises(ValueError):
            validar_composicao(
                {"blurs": [{"start_ms": 0, "end_ms": 6000, "x": 10, "y": 10, "w": 50, "h": 20}]},
                duracao_ms=5000,
            )
        with self.assertRaises(ValueError):
            validar_composicao(
                {"blurs": [{"start_ms": 0, "end_ms": 2000, "x": 10, "y": 10, "w": 0, "h": 20}]},
                duracao_ms=5000,
            )

    def test_assinatura_em_largura_total_valida_recorte_nativo(self):
        rect = dict(x=60, y=792, w=902, h=196)
        comp = {"output": {"width": 1080, "height": 1920}, "signature": {"full_width_crop": rect}}
        norm = validar_composicao(comp, 8000)
        self.assertEqual(norm["signature"]["full_width_crop"], rect)
        self.assertEqual(validar_composicao(norm, 8000), norm)
        for invalido in (None, {}, dict(rect, x=-1), dict(rect, h=True), dict(rect, w=0), dict(rect, h=1700)):
            with self.subTest(invalido=invalido), self.assertRaisesRegex(ValueError, "signature|assinatura"):
                validar_composicao({"signature": {"full_width_crop": invalido}}, 8000)

    def test_rejeita_booleano_como_inteiro(self):
        with self.assertRaises(ValueError):
            validar_composicao({"output": {"width": True, "height": 1080, "fps": 30}}, duracao_ms=5000)


class TestRecorteRosto(unittest.TestCase):
    def test_centraliza_sem_rosto(self):
        cw, ch, x, y = calcular_recorte_rosto(3840, 2160, None, 1620, 2160)
        self.assertEqual((cw, ch, x, y), (1620, 2160, 1110, 0))

    def test_limita_nas_bordas_e_arredonda_par(self):
        cw, ch, x, y = calcular_recorte_rosto(3840, 2160, (101, 55), 1001, 1001)
        self.assertEqual(cw % 2, 0)
        self.assertEqual(ch % 2, 0)
        self.assertEqual((x, y), (0, 0))

        cw2, ch2, x2, y2 = calcular_recorte_rosto(3840, 2160, (3800, 2100), 1000, 1000)
        self.assertEqual((cw2, ch2, x2, y2), (1000, 1000, 2840, 1160))


class TestMapearEBlurs(unittest.TestCase):
    def test_mapear_intervalo_atravessa_corte(self):
        mantidos = [(0, 2000), (4000, 8000)]
        self.assertEqual(mapear_intervalo(1000, 5000, mantidos), [(1000, 3000)])
        self.assertEqual(mapear_intervalo(2200, 3800, mantidos), [])
        self.assertEqual(mapear_intervalo(5000, 7000, mantidos), [(3000, 5000)])

    def test_filtro_blurs_mapeia_tempos_e_ignora_cortado(self):
        mantidos = [(0, 2000), (4000, 8000)]
        blurs = [
            {"start_ms": 2200, "end_ms": 3800, "x": 10, "y": 10, "w": 50, "h": 20, "sigma": 20},
            {"start_ms": 5000, "end_ms": 7000, "x": 100, "y": 50, "w": 200, "h": 40, "sigma": 25},
        ]
        linhas = filtro_blurs(blurs, "v_in", "v_out", mantidos=mantidos)
        texto = "\n".join(linhas)
        self.assertIn("crop=200:40:100:50,gblur=sigma=25:steps=3", texto)
        self.assertIn("overlay=100:50:enable='between(t,3.000,5.000)'", texto)
        self.assertNotIn("crop=50:20:10:10", texto)

    def test_blurs_compartilham_entrada_apenas_em_tempos_disjuntos(self):
        # O terceiro intervalo toca o primeiro no limite inclusivo após o corte.
        blurs = [dict(x=0, y=0, w=80, h=40, start_ms=a, end_ms=b)
                 for a, b in [(0, 1000), (3000, 4000), (2000, 2500)]]
        linhas = filtro_blurs(blurs, "in", "out", [(0, 1000), (2000, 4000)])
        self.assertEqual([l for l in linhas if "split=" in l], [
            "[in]split=3[_blur_base_0][_blur_roi_0][_blur_roi_1]",
            "[_blur_out_1]split=2[_blur_base_2][_blur_roi_2]",
        ])
        self.assertIn("[_blur_out_0][_blur_g_1]overlay", "\n".join(linhas))
        self.assertTrue(linhas[-1].endswith("[out]"))


class TestMontarVideoComposto(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_tela_cheia_preserva_bordas_mesmo_com_rosto_fora_do_centro(self):
        # A mesma câmera alimenta os dois layouts. Só a lateral deve recortar.
        tela = self.tmp / "screen.mp4"
        _gerar_video(tela, "black", 1, w=320, h=180)
        for largura, altura, margem in ((3840, 2160, 0), (960, 720, 40)):
            with self.subTest(largura=largura):
                cam = self.tmp / f"camera-{largura}.mp4"
                ff("-f", "lavfi", "-i", f"color=black:s={largura}x{altura}:r=10:d=1",
                   "-vf", "drawbox=x=0:y=0:w=iw:h=ih:c=white:t=ih/16",
                   "-c:v", "libx264", "-preset", "ultrafast", cam)
                comp = {
                    "output": {"width": 320, "height": 180, "fps": 10},
                    "cameras": [{"id": "cam", "path": str(cam), "face_center": [100, 100]}],
                    "segments": [
                        {"start_ms": 0, "end_ms": 500, "layout": "fullscreen_cam", "camera": "cam"},
                        {"start_ms": 500, "end_ms": 1000, "layout": "screen_pip", "camera": "cam",
                         "pip_size": [80, 120]},
                    ],
                }
                meta = {"fonte": str(tela), "video": 0, "duracao_ms": 1000}
                saida = self.tmp / f"output-{largura}.mp4"
                montar_video_composto(meta, comp, [], [(0, 1000)], saida, self.tmp / "graph.ff", self.tmp)
                pixels = subprocess.check_output([
                    "ffmpeg", "-v", "error", "-i", str(saida), "-pix_fmt", "gray", "-f", "rawvideo", "-"
                ])
                for x, y in [(margem + 4, 90), (315 - margem, 90), (160, 4), (160, 175)]:
                    self.assertGreater(pixels[y * 320 + x], 200)
                if margem:
                    self.assertLess(pixels[90 * 320 + 4], 20)
                # O lado esquerdo da câmera aparece à direita no retrato espelhado.
                self.assertGreater(pixels[(7 * 180 + 96) * 320 + 293], 200)
                self.assertLess(pixels[(7 * 180 + 96) * 320 + 219], 20)

    def test_fusao_com_coluna_lateral_preserva_duracao_e_tela(self):
        tela, cam, saida = (self.tmp / nome for nome in ("tela.mp4", "cam.mp4", "out.mp4"))
        _gerar_video(tela, "white", 2)
        _gerar_video(cam, "black", 2)
        comp = {
            "output": {"width": 640, "height": 360, "fps": 30},
            "cameras": [{"id": "cam", "path": str(cam)}],
            "segments": [
                {"start_ms": 0, "end_ms": 500, "layout": "fullscreen_cam", "camera": "cam"},
                {"start_ms": 1000, "end_ms": 2000, "layout": "screen_pip", "camera": "cam",
                 "pip_corner": "side_right", "pip_size": [120, 80]},
            ],
            "transitions_ms": [1000],
        }
        meta = {"fonte": str(tela), "video": 0, "duracao_ms": 2000}
        montar_video_composto(meta, comp, [(500, 1000)], [(0, 500), (1000, 2000)],
                              saida, self.tmp / "graph.ff", self.tmp, "libx264")
        raw = subprocess.check_output([
            "ffmpeg", "-v", "error", "-i", str(saida), "-pix_fmt", "gray", "-f", "rawvideo", "-"
        ])
        centro = raw[180*640+300::640*360]
        self.assertEqual(len(centro), 45)
        self.assertLess(centro[14], 10)
        self.assertTrue(all(centro[i+1] > centro[i] for i in range(14, 20)))
        self.assertGreater(centro[20], 245)
        self.assertGreater(raw[(25*360+180)*640+469], 240)
        self.assertLess(raw[(25*360+180)*640+550], 10)

    def test_corte_fracionario_nao_antecipa_a_tela_antes_da_fusao(self):
        tela, saida = self.tmp / "troca.mp4", self.tmp / "out.mp4"
        ff("-f", "lavfi", "-i", "color=black:s=160x90:r=30:d=2",
           "-vf", "drawbox=c=white:t=fill:enable='gte(t,0.8)'", "-c:v", "libx264", tela)
        meta = {"fonte": str(tela), "video": 0, "duracao_ms": 2000}
        comp = {"output": {"width": 160, "height": 90, "fps": 30},
                "transitions_ms": [800]}
        # A primeira imagem branca cai em 682 ms, no quadro 21 da montagem.
        montar_video_composto(meta, comp, [(0, 118)], [(118, 2000)], saida,
                              self.tmp / "graph.ff", self.tmp, "libx264")
        raw = subprocess.check_output([
            "ffmpeg", "-v", "error", "-i", str(saida), "-pix_fmt", "gray", "-f", "rawvideo", "-"
        ])
        centro = raw[45*160+80::160*90]
        self.assertEqual(len(centro), 57)
        self.assertLess(max(centro[:21]), 10)
        self.assertTrue(all(centro[i+1] > centro[i] for i in range(20, 26)))
        self.assertGreater(min(centro[26:]), 245)

    def test_movimento_fora_das_fusoes_nao_atrasa(self):
        tela, saida = self.tmp / "rampa.mp4", self.tmp / "out.mp4"
        # A luminosidade identifica cada quadro, inclusive logo após uma troca.
        ff("-f", "lavfi", "-i", "nullsrc=s=160x90:r=30:d=2",
           "-vf", "geq=lum='24+3*N':cb=128:cr=128", "-c:v", "libx264", "-qp", 0, tela)
        comp = {"output": {"width": 160, "height": 90, "fps": 30},
                "transitions_ms": [500, 1400]}
        meta = {"fonte": str(tela), "video": 0, "duracao_ms": 2000}
        montar_video_composto(meta, comp, [], [(0, 2000)], saida,
                              self.tmp / "graph.ff", self.tmp, "libx264")
        raw = subprocess.check_output([
            "ffmpeg", "-v", "error", "-i", str(saida), "-vf", "extractplanes=y",
            "-f", "rawvideo", "-"
        ])
        valores = raw[45*160+80::160*90]
        self.assertEqual(len(valores), 60)
        for i, valor in enumerate(valores):
            em_fusao = 15 <= i <= 19 or 42 <= i <= 46
            alvo = 24 + 3*i - (7.5 if em_fusao else 0)
            self.assertAlmostEqual(valor, alvo, delta=2, msg=f"quadro {i}")

    def test_desfoque_de_camera_com_referencia_apenas_de_audio(self):
        audio, cam, saida = self.tmp / "audio.wav", self.tmp / "cam.mp4", self.tmp / "saida.mp4"
        ff("-f", "lavfi", "-i", "anullsrc=d=2", audio)
        ff("-f", "lavfi", "-i", "color=black:s=160x90:r=10:d=2",
           "-vf", "drawbox=x=76:y=0:w=8:h=90:c=white:t=fill", "-c:v", "libx264", cam)
        meta = {"fonte": str(audio), "video": None, "duracao_ms": 2000}
        comp = {
            "output": {"width": 160, "height": 90, "fps": 10},
            "cameras": [{"id": "cam", "path": str(cam)}],
            "segments": [{"start_ms": 0, "end_ms": 2000, "layout": "fullscreen_cam", "camera": "cam"}],
            "blurs": [{"start_ms": 1000, "end_ms": 1500, "x": 40, "y": 10, "w": 80, "h": 70}],
        }
        montar_video_composto(meta, comp, [(500, 1000)], [(0, 500), (1000, 2000)],
                              saida, self.tmp / "graph.ff", self.tmp)
        pixels = subprocess.check_output([
            "ffmpeg", "-v", "error", "-i", str(saida), "-pix_fmt", "gray", "-f", "rawvideo", "-"
        ])
        centro = pixels[45*160+80::160*90]
        self.assertEqual(len(centro), 15)
        self.assertGreater(centro[4], 200)
        self.assertLess(max(centro[5:10]), 100)
        self.assertGreater(centro[11], 200)

    def test_cortes_fracionarios_nao_acumulam_quadros_antes_do_desfoque(self):
        tela = self.tmp / "screen.mp4"
        _gerar_video(tela, "blue", 3.0, w=160, h=90)
        # Cada trecho inclui quatro quadros na fonte, mas os dez juntos
        # devem ocupar 37 quadros e não deslocar a próxima máscara.
        mantidos = [(i, i + 123) for i in range(0, 3000, 300)]
        cortes = [(b, a + 300) for a, b in mantidos]
        meta = {"fonte": str(tela), "video": 0, "duracao_ms": 3000}
        comp = {
            "output": {"width": 160, "height": 90, "fps": 30},
            "blurs": [{"start_ms": 2700, "end_ms": 2823, "x": 0, "y": 0, "w": 80, "h": 40}],
        }
        saida = self.tmp / "assembly.mp4"
        montar_video_composto(meta, comp, cortes, mantidos, saida, self.tmp / "graph.ff", self.tmp)
        self.assertEqual(int(sondar(saida)["streams"][0]["nb_frames"]), 37)

    def test_assinatura_ocupa_largura_sem_recortar_camera_nem_cobrir_legendas(self):
        cam, sig, saida = self.tmp/"cam.mp4", self.tmp/"assinatura.mov", self.tmp/"saida.mp4"
        _gerar_video(cam, "black", 1, w=180, h=320, fps=10)
        ff("-f", "lavfi", "-i", "color=black@0:s=320x180:r=10:d=1,format=rgba,"
           "drawbox=x=28:y=130:w=164:h=30:c=white:t=fill:replace=1", "-c:v", "qtrle", sig)
        rect = dict(x=20, y=124, w=180, h=42)
        comp = {"output": {"width": 180, "height": 320, "fps": 10},
                "signature": {"path": str(sig), "duration_s": 0.5, "full_width_crop": rect},
                "cameras": [{"id": "cam", "path": str(cam)}],
                "segments": [{"layout": "fullscreen_cam", "camera": "cam", "start_ms": 0, "end_ms": 1000}]}
        meta = {"fonte": str(cam), "video": 0, "duracao_ms": 1000}
        montar_video_composto(meta, comp, [], [(0, 1000)], saida, self.tmp/"graph.ff", self.tmp, "libx264")
        pixels = subprocess.check_output([
            "ffmpeg", "-v", "error", "-i", str(saida), "-pix_fmt", "gray", "-f", "rawvideo", "-"
        ])
        self.assertEqual(len(pixels), 180*320*10)
        linha = pixels[235*180:236*180]
        self.assertGreater(min(linha[10:170]), 235)
        self.assertLess(max(linha[:6] + linha[-6:]), 20)
        self.assertLess(max(pixels[260*180:320*180]), 20)
        self.assertLess(max(pixels[5*320*180:]), 20)
        rect["x"] = 150
        with self.assertRaisesRegex(ValueError, "limites da assinatura"):
            montar_video_composto(meta, comp, [], [(0, 1000)], saida, self.tmp/"graph.ff", self.tmp)

    def test_fonte_unica_com_crop_blur_e_assinatura(self):
        tela = self.tmp / "tela.mp4"
        sig = self.tmp / "sig.mp4"
        _gerar_video(tela, "blue", 3.0, w=640, h=400, fps=30)
        _gerar_video(sig, "yellow", 1.0, w=320, h=180, fps=30)

        meta = {"fonte": str(tela), "video": 0, "duracao_ms": 3000}
        comp = {
            "output": {"width": 640, "height": 360, "fps": 30},
            "screen_crop": {"w": 640, "h": 360, "x": 0, "y": 40},
            "signature": {"path": str(sig), "duration_s": 1.0, "enabled": True},
            "blurs": [
                {"start_ms": 0, "end_ms": 2500, "x": 40, "y": 40, "w": 120, "h": 40, "sigma": 15, "reason": "email"},
            ],
        }
        cortes = [(1000, 1500)]
        mantidos = [(0, 1000), (1500, 3000)]
        saida = self.tmp / "montagem_unica.mp4"
        graph = self.tmp / "graph_unica.ff"

        montar_video_composto(meta, comp, cortes, mantidos, saida, graph, self.tmp)

        self.assertTrue(saida.is_file())
        info = sondar(saida)
        v = next(s for s in info["streams"] if s["codec_type"] == "video")
        self.assertEqual((int(v["width"]), int(v["height"])), (640, 360))
        dur_s = float(info["format"]["duration"])
        self.assertAlmostEqual(dur_s, 2.5, delta=0.2)

    def test_multicamera_com_fullscreen_cam_pip_e_tela(self):
        tela = self.tmp / "tela.mp4"
        cam = self.tmp / "cam.mp4"
        _gerar_video(tela, "navy", 3.0, w=640, h=360, fps=30)
        _gerar_video(cam, "green", 3.0, w=640, h=360, fps=30)

        meta = {"fonte": str(tela), "video": 0, "duracao_ms": 3000}
        comp = {
            "output": {"width": 640, "height": 360, "fps": 30},
            "cameras": [
                {"id": "cam1", "path": str(cam), "offset_ms": 0, "face_center": [300, 180]},
            ],
            "segments": [
                {"start_ms": 0, "end_ms": 800, "layout": "fullscreen_cam", "camera": "cam1"},
                {
                    "start_ms": 800,
                    "end_ms": 2200,
                    "layout": "screen_pip",
                    "camera": "cam1",
                    "pip_corner": "bottom_right",
                    "pip_size": [140, 180],
                },
                {"start_ms": 2200, "end_ms": 3000, "layout": "fullscreen_screen", "camera": None},
            ],
        }
        cortes = [(1000, 1500)]
        mantidos = [(0, 1000), (1500, 3000)]
        saida = self.tmp / "montagem_multi.mp4"
        graph = self.tmp / "graph_multi.ff"

        montar_video_composto(meta, comp, cortes, mantidos, saida, graph, self.tmp)

        self.assertTrue(saida.is_file())
        info = sondar(saida)
        v = next(s for s in info["streams"] if s["codec_type"] == "video")
        self.assertEqual((int(v["width"]), int(v["height"])), (640, 360))
        dur_s = float(info["format"]["duration"])
        self.assertAlmostEqual(dur_s, 2.5, delta=0.2)

        graph_txt = graph.read_text(encoding="utf-8")
        self.assertIn("hflip", graph_txt)


if __name__ == "__main__":
    unittest.main()
