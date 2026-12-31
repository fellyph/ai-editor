import subprocess
import tempfile
import unittest
from pathlib import Path

from editing.media import ff, sondar
from editing.uhd import preparar_uhd, renderizar_uhd, pacotes_video, chave_imagem, imagem_verificada


class TestUHD(unittest.TestCase):
    def setUp(self):
        self.spec = dict(width=1920, height=1080, overlays=[
            dict(type="ui-zoom", start=.1, duration=.2, zoom=[1.2, 300, 400],
                 ring=dict(x=100, y=100, w=30, h=20))])
        self.reg = dict(fonte=dict(duracao_ms=1000, video=0), mantidos=[(0,200),(600,1000)],
                        legendas=[], composicao=dict(
                            output=dict(width=1920,height=1080,fps=10),
                            cameras=[dict(id="cam",path="cam.mp4",face_center=[1334,780])],
                            segments=[dict(start_ms=0,end_ms=200,layout="fullscreen_cam",
                                           camera="cam",pip_size=[360,480]),
                                      dict(start_ms=600,end_ms=800,layout="screen_pip",
                                           camera="cam",pip_size=[570,760])],
                            blurs=[dict(start_ms=0,end_ms=1000,x=50,y=50,w=200,h=40,sigma=20)]))

    def test_scale_in_output_space_only(self):
        comp, fx = preparar_uhd(self.reg, self.spec)
        self.assertEqual(comp["cameras"], self.reg["composicao"]["cameras"])
        self.assertEqual(comp["segments"][1]["pip_size"], [1140,1520])
        self.assertEqual(self.reg["composicao"]["segments"][1]["pip_size"], [570,760])
        self.assertEqual(fx["overlays"][0]["zoom"], [1.2,600,800])
        self.assertEqual(comp["blurs"][0]["w"], 400)
        self.assertEqual(self.reg["composicao"]["blurs"][0]["w"], 200)

    def test_vertical_mantem_recorte_da_assinatura_e_exige_grade_compativel(self):
        comp = self.reg["composicao"]
        comp["output"].update(width=1080, height=1920)
        comp["signature"] = dict(enabled=True, full_width_crop=dict(x=60, y=792, w=902, h=196))
        with self.assertRaisesRegex(ValueError, "1080 × 1920"):
            preparar_uhd(self.reg, self.spec)
        master, fx = preparar_uhd(self.reg, dict(self.spec, width=1080, height=1920))
        self.assertEqual(master["signature"], comp["signature"])
        self.assertEqual(master["output"], dict(width=2160, height=3840, fps=10))
        self.assertEqual((fx["width"], fx["height"]), (2160, 3840))

    def test_vertical_usa_original_com_audio_da_montagem(self):
        from editing.media import assinatura, assinatura_pcm
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp)
            base, layer, out, fonte = (p/n for n in ("base.mp4", "alpha.mov", "out.mp4", "fonte.mp4"))
            ff("-f", "lavfi", "-i", "color=blue:s=1080x1920:r=10:d=0.6",
               "-f", "lavfi", "-i", "sine=d=0.6:r=48000", "-c:a", "aac", base)
            ff("-f", "lavfi", "-i", "color=red:s=360x640:r=10:d=1", fonte)
            ff("-f", "lavfi", "-i", "color=black@0:s=2160x3840:r=10:d=0.2,format=argb",
               "-c:v", "qtrle", layer)
            self.reg["fonte"].update(fonte=str(fonte), sha256=assinatura(fonte))
            self.reg.update(sha256_montagem=assinatura(base))
            comp = self.reg["composicao"]
            comp["output"].update(width=1080, height=1920)
            comp.update(segments=[], cameras=[], blurs=[])
            spec = dict(self.spec, width=1080, height=1920)
            renderizar_uhd(self.reg, spec, p, base, layer, out, "por", p/"graph", "libx264")
            video = sondar(out)["streams"][0]
            self.assertEqual((video["width"], video["height"], video["nb_frames"]), (2160, 3840, "6"))
            self.assertEqual(assinatura_pcm(base), assinatura_pcm(out))
            rgb = subprocess.check_output(["ffmpeg", "-v", "error", "-i", out, "-vf", "scale=1:1",
                                           "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
            self.assertTrue(all(r > 220 and b < 25 for r, b in zip(rgb[::3], rgb[2::3])))
            self.reg["fonte"]["sha256"] = "alterado"
            with self.assertRaisesRegex(ValueError, "origem mudou"):
                chave_imagem(self.reg, spec, p, "alfa", "libx264")

    def test_previa_nao_arredonda_a_mascara_do_master(self):
        from editing.framing import PREVIA, redimensionar_composicao, validar_composicao
        origem = self.reg["composicao"]
        origem.update(preview_height=480, screen_crop=dict(x=0, y=42, w=1920, h=1080),
                      signature=dict(enabled=True))
        origem["cameras"][0]["face_track_x"] = [[50, 1330], [750, 1430]]
        origem["blurs"][0].update(x=1599, y=1037, w=321, h=43)
        origem["segments"] = origem["segments"][1:]
        self.reg["composicao"] = validar_composicao(origem, 1000)
        previa = redimensionar_composicao(self.reg["composicao"], PREVIA)
        master, _ = preparar_uhd(self.reg, self.spec)
        for destino in (previa, master):
            self.assertNotIn("preview_height", destino)
            self.assertEqual(destino["screen_crop"], origem["screen_crop"])
            self.assertEqual(destino["cameras"], self.reg["composicao"]["cameras"])
            self.assertTrue(destino["signature"]["enabled"])
        m = previa["blurs"][0]
        self.assertEqual((m["x"]+m["w"], m["y"]+m["h"]), PREVIA)
        self.assertLessEqual(m["x"], 1599*854/1920)
        self.assertLessEqual(m["y"], 1037*480/1080)
        self.assertTrue(all(m[c] % 2 == 0 for c in ("x", "y", "w", "h")))
        self.assertEqual(master["blurs"][0], dict(origem["blurs"][0], x=3198, y=2074,
                                                  w=642, h=86, sigma=40, reason=""))
        with self.assertRaisesRegex(ValueError, "preview_height"):
            validar_composicao(dict(origem, preview_height=720), 1000)

    def test_imagem_da_tela_vem_do_original_e_audio_da_previa(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp)
            base, layer, out, tela = (p/n for n in ("base.mp4", "alpha.mov", "out.mp4", "tela.mp4"))
            ff("-f", "lavfi", "-i", "color=blue:s=854x480:r=10:d=0.6",
               "-f", "lavfi", "-i", "anullsrc=d=0.6", "-c:a", "aac", base)
            ff("-f", "lavfi", "-i", "color=red:s=640x360:r=10:d=1", tela)
            ff("-f", "lavfi", "-i", "color=black@0:s=3840x2160:r=10:d=0.2,format=argb",
               "-c:v", "qtrle", layer)
            self.reg["fonte"]["fonte"] = str(tela)
            self.reg["composicao"].update(preview_height=480, segments=[], cameras=[])
            renderizar_uhd(self.reg, self.spec, p, base, layer, out, "por", p/"graph", "libx264")
            self.assertIn("gblur=sigma=40", (p/"graph").read_text())
            pixels = subprocess.check_output(["ffmpeg", "-v", "error", "-i", out, "-vf", "scale=1:1",
                                              "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
            self.assertEqual(len(pixels), 6 * 3)
            self.assertTrue(all(r > 220 and b < 25 for r, b in zip(pixels[::3], pixels[2::3])))

    def test_comparacao_detecta_um_pixel_e_confere_todos_os_quadros(self):
        from editing.quality import comparar_video
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            for nome, filtro in (("original", "null"), ("copia", "null"),
                                 ("alterado", "drawbox=x=2:y=2:w=1:h=1:color=white:t=fill:enable='eq(n,7)'")):
                ff("-f", "lavfi", "-i", "color=black:s=128x72:r=30:d=1", "-vf", filtro,
                   "-c:v", "libx264", "-qp", 0, p/f"{nome}.mp4")
            quantidade, pretos = comparar_video(p/"copia.mp4", p/"original.mp4")
            self.assertEqual(quantidade, 30)
            self.assertTrue(pretos)
            with self.assertRaisesRegex(ValueError, "quadro 7"):
                comparar_video(p/"alterado.mp4", p/"original.mp4")

    def test_uhd_mux(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            base,layer,out=root/"base.mp4",root/"alpha.mov",root/"out.mp4"
            ff("-f","lavfi","-i","color=blue:s=1920x1080:r=10:d=0.6","-f","lavfi",
               "-i","anullsrc=d=0.6","-c:a","aac",base)
            ff("-f","lavfi","-i","color=green:s=3840x2160:r=10:d=1",root/"cam.mp4")
            ff("-f","lavfi","-i","color=black@0:s=3840x2160:r=10:d=0.2,format=argb",
               "-c:v","qtrle",layer)
            self.reg["legendas"]=[[0,500,"Legenda"]]
            (root/"legendas.srt").write_text("1\n00:00:00,000 --> 00:00:00,500\nLegenda\n")
            controle = {}
            renderizar_uhd(self.reg,self.spec,root,base,layer,out,"por",root/"graph", controle=controle)
            self.assertEqual(controle["pretos"], [])
            video,audio,subs=sondar(out)["streams"]
            self.assertEqual((video["width"],video["height"],video["nb_frames"]),(3840,2160,"6"))
            self.assertEqual((audio["codec_name"],subs["codec_name"]),("aac","mov_text"))

    def test_hash_depende_das_cameras_e_da_camada(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            self.reg["sha256_montagem"] = "video"
            cam = raiz/"cam.mp4"
            cam.write_bytes(b"primeira")

            def chave(layer="alfa", enc="auto"):
                return chave_imagem(self.reg, self.spec, raiz, layer, enc)

            inicial = chave()
            self.assertNotEqual(chave("nova"), inicial)
            self.assertNotEqual(chave(enc="libx264"), inicial)
            cam.write_bytes(b"segunda")
            self.assertNotEqual(chave(), inicial)
            cam.write_bytes(b"primeira")
            self.reg["composicao"]["blurs"][0]["x"] += 1
            self.assertNotEqual(chave(), inicial)

    def test_qc_retorno_e_nova_legenda_sem_recodificar(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from editor import finalizar
        from editing.media import assinatura, ler, salvar
        from editing.quality import DETECTOR, intervalos_pretos

        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp)
            base, layer = p/"montagem.mp4", p/"alpha.mov"
            ff("-f", "lavfi", "-i", "color=black:s=1920x1080:r=10:d=0.6",
               "-f", "lavfi", "-i", "sine=d=0.6:r=48000", "-c:a", "aac", base)
            ff("-f", "lavfi", "-i", "color=black@0:s=3840x2160:r=10:d=0.2,format=argb",
               "-c:v", "qtrle", layer)
            self.reg["composicao"].update(segments=[], blurs=[], cameras=[])
            self.reg["fonte"].update(perfil="Educational", limiar_db=-35)
            self.reg.update(revisao="abc", decisoes=[], legendas=[[100,500,"Texto"]],
                            sha256_montagem=assinatura(base))
            salvar(p/"registro.json", self.reg)
            salvar(p/"overlays.json", self.spec)
            args = SimpleNamespace(pasta=p, video=layer, camada_4k=True, encoder="libx264",
                                   overlays=None, idioma_legenda="por")
            finalizar(args)
            primeiro = next((p/"deliveries").iterdir())
            dados = ler(primeiro/"exportacao-4k.json")
            log = ff("-i", primeiro/"final.mp4", "-vf", DETECTOR, "-an", "-f", "null", "-")
            self.assertTrue(dados["pretos"])
            self.assertEqual(dados["pretos"], [list(x) for x in intervalos_pretos(log.stderr)])
            with patch("editor.assinatura_pcm", return_value="outro áudio"):
                args.idioma_legenda = "eng"
                with self.assertRaisesRegex(ValueError, "áudio UHD"):
                    finalizar(args)
                self.assertEqual(list((p/"deliveries").iterdir()), [primeiro])
            with patch("editing.uhd.codificar", side_effect=AssertionError("recodificação")):
                args.idioma_legenda = "eng"
                finalizar(args)
                segundo = next(d for d in (p/"deliveries").iterdir() if d != primeiro)
                self.assertEqual(pacotes_video(primeiro/"final.mp4"), pacotes_video(segundo/"final.mp4"))
                self.assertEqual(sondar(segundo/"final.mp4")["streams"][2]["tags"]["language"], "eng")
                finalizar(args)
                args.idioma_legenda = "por"
                finalizar(args)
            self.assertEqual(len(list((p/"deliveries").iterdir())), 2)
            for path in (primeiro, segundo):
                (path/"final.mp4").write_bytes(b"alterado")
            self.assertIsNone(imagem_verificada(p, dados["imagem"], primeiro.name))

    def test_salto_de_camera_e_tela_em_pts_absolutos(self):
        from editing.framing import grafo_composicao

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            camera = root/"cam.mp4"
            base = root/"screen.mp4"
            ff("-f", "lavfi", "-i", "testsrc2=s=160x90:r=24000/1001:d=18",
               "-c:v", "libx264", "-g", 48, camera)
            ff("-f", "lavfi", "-i", "testsrc2=s=160x90:r=30:d=18", base)
            comp = dict(output=dict(width=160, height=90, fps=30),
                        cameras=[dict(id="cam", path="cam.mp4", offset_ms=53)],
                        segments=[dict(start_ms=a, end_ms=b, camera="cam", layout="fullscreen_cam")
                                  for a,b in [(171,670), (16789,17632)]])
            meta = dict(fonte=base, video=0, duracao_ms=18000)
            raw = []
            for i, fundo in enumerate((None,base)):
                entradas, filtros, _ = grafo_composicao(meta,comp,[(0,18000)],root,fundo_aprovado=fundo)
                self.assertEqual(entradas.count("-i"),2+i)
                path = root/f"{i}.yuv"
                ff(*entradas, "-filter_complex",";".join(filtros),"-map","[v]","-pix_fmt","yuv420p",
                   "-f","rawvideo",path)
                raw.append(path.read_bytes())
            self.assertEqual(len(raw[0]), 540*160*90*3//2)
            self.assertTrue(raw[0] == raw[1], "O salto ou a tela alterou pixels")
