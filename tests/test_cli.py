"""Testes end-to-end do CLI editor.py com mídia sintética via FFmpeg."""
from array import array
from functools import partial
import json
import math
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave

from editing.media import assinatura, assinatura_pcm, ff, ler, salvar, sondar
from editing.plan import exportar_legendas, item, ler_srt_revisado
from editing.review import Revisao

RAIZ = Path(__file__).resolve().parent.parent
EDITOR = RAIZ / "editor.py"
WRAPPER_VERSIONS = RAIZ / ".agents" / "skills" / "edit-channel-video" / "scripts" / "versions.py"


class TestLegendaRevisada(unittest.TestCase):
    def test_novas_quebras_com_as_mesmas_palavras(self):
        base = [[0, 1700, "Mostre seu trabalho."]]
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            srt = pasta/"montagem.srt"
            texto = ("1\n00:00:00,000 --> 00:00:00,705\nMostre\nseu\n\n"
                     "2\n00:00:00,720 --> 00:00:01,750\ntrabalho.\n")
            srt.write_text(texto)
            novos = ler_srt_revisado(srt, base, 1800)
            exportar_legendas(pasta, novos, preservar_linhas=True)
            self.assertEqual((pasta/"legendas.srt").read_text(), texto)
            self.assertIn("00:00:00.705\nMostre\nseu", (pasta/"legendas.vtt").read_text())
            for invalido in ("", texto.replace("trabalho", "livro"), texto.replace("720", "700"),
                             texto.replace("750", "801"), texto.replace("705", "000")):
                srt.write_text(invalido)
                with self.assertRaises(ValueError):
                    ler_srt_revisado(srt, base, 1800)


def _rodar_cli(*args: str | Path, check: bool = True, editor: Path = EDITOR) -> subprocess.CompletedProcess:
    res = subprocess.run(
        [sys.executable, str(editor), *map(str, args)],
        capture_output=True,
        text=True,
    )
    if check and res.returncode != 0:
        raise AssertionError(
            f"editor.py {' '.join(map(str, args))} falhou (rc={res.returncode}):\n"
            f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
        )
    return res


def _criar_video_sintetico(path: Path, largura: int, altura: int, duracao_s: float, fps: int = 25) -> None:
    ff(
        "-f", "lavfi", "-i", f"testsrc2=s={largura}x{altura}:r={fps}:d={duracao_s}",
        "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:duration={duracao_s}",
        "-af", "volume=-14dB",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k",
        "-shortest",
        path,
    )


def _gerar_rajadas(duracao_s: float, taxa: int = 8000, seed: int = 77) -> list[int]:
    rng = random.Random(seed)
    n = int(duracao_s * taxa)
    amostras = [0] * n
    t = 0.2
    while t < duracao_s - 0.3:
        largura = rng.uniform(0.12, 0.25)
        freq = rng.uniform(220.0, 520.0)
        amp = rng.uniform(10000.0, 18000.0)
        i0 = int(t * taxa)
        i1 = min(n, int((t + largura) * taxa))
        for i in range(i0, i1):
            env = math.sin(math.pi * (i - i0) / max(1, i1 - i0))
            val = amp * env * (0.7 * math.sin(2 * math.pi * freq * i / taxa) + 0.3 * rng.uniform(-1, 1))
            amostras[i] = max(-32767, min(32767, int(val)))
        t += largura + rng.uniform(0.18, 0.40)
    return amostras


def _criar_mp4_com_audio(video_path: Path, amostras: list[int], taxa: int, tmp: Path) -> None:
    wav_path = tmp / f"{video_path.stem}.wav"
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(taxa)
        wf.writeframes(array("h", amostras).tobytes())
    dur = len(amostras) / taxa
    ff(
        "-f", "lavfi", "-i", f"color=c=0x225588:s=160x120:r=25:d={dur:.3f}",
        "-i", wav_path,
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-ar", "48000", "-b:a", "128k",
        "-shortest",
        video_path,
    )


def _extrair_revisao(plano_stdout: str) -> str:
    m = re.search(r"revisão `([0-9a-f]{16})`", plano_stdout)
    if not m:
        raise AssertionError(f"Revisão não encontrada no plano:\n{plano_stdout}")
    return m.group(1)


class TestCLIEndToEnd(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _preparar_projeto_sintetico(self, fonte: Path) -> Path:
        probe = sondar(fonte)
        v = next(s for s in probe["streams"] if s["codec_type"] == "video")
        a = next(s for s in probe["streams"] if s["codec_type"] == "audio")
        dur_ms = round(float(probe["format"]["duration"]) * 1000)

        projeto = self.tmp / "work"
        tecnico = projeto / "_technical"
        tecnico.mkdir(parents=True)

        meta = {
            "fonte": str(fonte.resolve()),
            "sha256": assinatura(fonte),
            "duracao_ms": dur_ms,
            "video": v["index"],
            "audio": a["index"],
            "dimensoes": [v["width"], v["height"]],
            "sar": v.get("sample_aspect_ratio", "1:1"),
            "perfil": "Educational",
            "limiar_db": -35,
        }
        palavras = [
            {"inicio_ms": 200, "fim_ms": 900, "texto": "Olá"},
            {"inicio_ms": 950, "fim_ms": 1700, "texto": "pessoal."},
            {"inicio_ms": 2100, "fim_ms": 2900, "texto": "Vamos"},
            {"inicio_ms": 2950, "fim_ms": 3700, "texto": "testar."},
        ]
        salvar(tecnico / "fonte.json", meta)
        salvar(tecnico / "transcricao.json", palavras)
        salvar(projeto / "decisoes.json", [])
        return projeto

    def test_reducao_de_eco_preserva_duracao_e_atenua_cauda(self):
        from editing.media import audio_editado

        fonte = self.tmp / "voz.wav"
        ff("-f", "lavfi", "-i", "sine=frequency=900:sample_rate=48000:duration=2",
           "-af", "volume=0.02:enable='gte(t,1)'", fonte)
        meta = {"fonte": str(fonte), "audio": 0, "duracao_ms": 2000}
        niveis = []
        for modo in ("padrao", "reduzido"):
            if modo == "reduzido":
                meta["reduzir_eco"] = True
            saida = self.tmp / f"{modo}.flac"
            audio_editado(meta, [(0, 900), (1100, 2000)], [], saida, saida.with_suffix(".ffscript"))
            self.assertAlmostEqual(float(sondar(saida)["format"]["duration"]), 1.8, places=3)
            pcm = array("h", subprocess.check_output(
                ["ffmpeg", "-v", "error", "-i", str(saida), "-f", "s16le", "-"]))
            niveis.append((max(pcm[:24000]), max(pcm[-12000:])))
        self.assertAlmostEqual(niveis[1][0] / niveis[0][0], 1, delta=.08)
        self.assertLess(niveis[1][1], niveis[0][1] * .6)

    def test_refaz_mixagem_apenas_com_imagem_verificada_da_mesma_revisao(self):
        fonte = self.tmp / "screen.mp4"
        _criar_video_sintetico(fonte, 320, 180, 4.2)
        projeto = self._preparar_projeto_sintetico(fonte)
        rev = _extrair_revisao(_rodar_cli("plano", projeto).stdout)
        args = ("montar", projeto, "--aprovar", rev)
        _rodar_cli(*args)
        pasta = projeto / "assemblies" / rev
        anterior = pasta.rename(self.tmp / "previous")
        original = (anterior / "registro.json").read_text()
        for campo in ("revisao", "sha256_montagem"):
            reg = json.loads(original)
            reg[campo] = "invalido"
            salvar(anterior / "registro.json", reg)
            erro = _rodar_cli(*args, "--reusar-video", anterior, check=False)
            self.assertNotEqual(erro.returncode, 0)
            self.assertIn("não corresponde", erro.stderr)
            self.assertFalse(pasta.exists())
        (anterior / "registro.json").write_text(original)
        _rodar_cli(*args, "--reusar-video", anterior)
        self.assertEqual((anterior / "legendas.srt").read_bytes(), (pasta / "legendas.srt").read_bytes())
        streams = sondar(pasta / "montagem.mp4")["streams"]
        self.assertAlmostEqual(float(streams[0]["duration"]), float(streams[1]["duration"]), delta=.04)

    def test_fluxo_completo_composicao_efeitos_finalizar_e_versoes(self):
        fonte = self.tmp / "tela.mp4"
        _criar_video_sintetico(fonte, 640, 420, 4.0)
        projeto = self._preparar_projeto_sintetico(fonte)

        comp = {
            "output": {"width": 640, "height": 360, "fps": 25},
            "screen_crop": {"w": 640, "h": 360, "x": 0, "y": 60},
            "blurs": [
                {
                    "start_ms": 500,
                    "end_ms": 2500,
                    "x": 20,
                    "y": 20,
                    "w": 160,
                    "h": 40,
                    "sigma": 15,
                    "reason": "E-mail pessoal na barra superior",
                }
            ],
        }
        salvar(projeto / "composition.json", comp)

        # 1. plano + montar
        res_plano = _rodar_cli("plano", projeto)
        rev = _extrair_revisao(res_plano.stdout)
        _rodar_cli("montar", projeto, "--aprovar", rev)

        montagem_dir = projeto / "assemblies" / rev
        mp4 = montagem_dir / "montagem.mp4"
        self.assertTrue(mp4.is_file())

        probe_mp4 = sondar(mp4)
        v_mp4 = next(s for s in probe_mp4["streams"] if s["codec_type"] == "video")
        self.assertEqual((v_mp4["width"], v_mp4["height"]), (640, 360))

        reg = json.loads((montagem_dir / "registro.json").read_text(encoding="utf-8"))
        self.assertEqual(reg["dimensoes_montagem"], [640, 360])
        self.assertIn("composicao", reg)

        qc = (montagem_dir / "qualidade.md").read_text(encoding="utf-8")
        self.assertNotIn("A geometria da imagem difere da fonte.", qc)
        self.assertIn("## Intervalos desfocados (privacidade)", qc)
        self.assertIn("E-mail pessoal na barra superior", qc)

        # 2. efeitos sem --burn-subtitles e com overlays.json automático
        overlays = {
            "width": 640,
            "height": 360,
            "overlays": [
                {
                    "type": "chapter-card",
                    "start": 0.5,
                    "duration": 2.0,
                    "number": 1,
                    "total": 3,
                    "title": "Introdução",
                    "subtitle": "Setup inicial",
                }
            ],
        }
        salvar(montagem_dir / "overlays.json", overlays)

        _rodar_cli("efeitos", montagem_dir, "--aprovar-montagem")
        hf_dir = montagem_dir / "hyperframes"
        html_sem_legenda = (hf_dir / "index.html").read_text(encoding="utf-8")
        self.assertIn('data-width="640" data-height="360"', html_sem_legenda)
        self.assertNotIn('data-height="420"', html_sem_legenda)
        self.assertIn("chapter-card", html_sem_legenda)
        self.assertIn("Introdução", html_sem_legenda)
        self.assertNotIn('class="clip legenda"', html_sem_legenda)
        self.assertEqual(os.stat(mp4).st_ino, os.stat(hf_dir / "montagem.mp4").st_ino)

        # 3. efeitos --burn-subtitles inclui .legenda
        shutil.rmtree(hf_dir)
        _rodar_cli("efeitos", montagem_dir, "--aprovar-montagem", "--burn-subtitles")
        html_com_legenda = (hf_dir / "index.html").read_text(encoding="utf-8")
        self.assertIn('class="clip legenda"', html_com_legenda)
        self.assertIn("Olá pessoal.", html_com_legenda)

        # 4. finalizar embute legendas mov_text com language=por e default=1
        entrega = _rodar_cli("finalizar", montagem_dir, mp4)
        self.assertIn("manual QC pending", entrega.stdout)
        self.assertIn("No cleanup candidates.", entrega.stdout)
        deliveries = list((montagem_dir / "deliveries").iterdir())
        self.assertEqual(len(deliveries), 1)
        final_mp4 = deliveries[0] / "final.mp4"
        self.assertTrue(final_mp4.is_file())
        recibo = ler(deliveries[0] / "delivery.json")
        self.assertEqual(recibo["sha256_video"], assinatura(final_mp4))
        self.assertEqual(recibo["sha256_montagem"], assinatura(mp4))

        probe_final = sondar(final_mp4)
        sub_streams = [s for s in probe_final["streams"] if s["codec_type"] == "subtitle"]
        self.assertEqual(len(sub_streams), 1)
        self.assertEqual(sub_streams[0]["codec_name"], "mov_text")
        self.assertEqual(sub_streams[0].get("tags", {}).get("language"), "por")
        self.assertEqual(sub_streams[0].get("disposition", {}).get("default"), 1)

        qc_final = (deliveries[0] / "qualidade.md").read_text(encoding="utf-8")
        self.assertNotIn("A geometria da imagem difere da fonte.", qc_final)
        self.assertIn("## Intervalos desfocados (privacidade)", qc_final)

        # 5. qualidade CLI também respeita composicao
        res_qc = _rodar_cli("qualidade", montagem_dir, final_mp4)
        self.assertNotIn("A geometria da imagem difere da fonte.", res_qc.stdout)
        self.assertIn("## Intervalos desfocados (privacidade)", res_qc.stdout)

        # 6. versoes CLI e wrapper fino
        res_versoes = _rodar_cli("versoes", projeto / "assemblies")
        self.assertIn("1 video revision(s)", res_versoes.stdout)
        self.assertIn(rev, res_versoes.stdout)

        res_wrapper = subprocess.run(
            [sys.executable, str(WRAPPER_VERSIONS), str(projeto / "assemblies")],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(res_wrapper.stdout, res_versoes.stdout)

        (deliveries[0] / "qualidade.md").write_text(qc_final.replace("[ ]", "[x]"))
        self.assertIn("1 verified delivery", _rodar_cli("versoes", projeto / "assemblies").stdout)

        # A mesma revisão em pastas legadas não deve gerar outra cópia.
        (projeto / "_technical").rename(projeto / "_tecnico")
        (montagem_dir / "deliveries").rename(montagem_dir / "entregas")
        (projeto / "assemblies").rename(projeto / "montagens")
        legacy = projeto / "montagens" / rev
        self.assertEqual(_extrair_revisao(_rodar_cli("plano", projeto).stdout), rev)
        self.assertNotEqual(_rodar_cli("montar", projeto, "--aprovar", rev, check=False).returncode, 0)
        self.assertNotEqual(_rodar_cli("finalizar", legacy, legacy / "montagem.mp4", check=False).returncode, 0)
        self.assertFalse((projeto / "assemblies").exists())
        self.assertFalse((legacy / "deliveries").exists())

        # Um novo agrupamento muda a entrega, preservando montagem, áudio e palavras.
        revisado = self.tmp/"legenda.srt"
        revisado.write_text("1\n00:00:00,150 --> 00:00:03,800\nOlá pessoal.\nVamos testar.\n")
        _rodar_cli("finalizar", legacy, legacy/"montagem.mp4", "--legendas-revisadas", revisado)
        nova = next(d for d in (legacy/"deliveries").iterdir() if d.is_dir())
        self.assertEqual((nova/"legendas.srt").read_bytes(), revisado.read_bytes())
        self.assertIn("Olá pessoal.\nVamos testar.", (nova/"legendas.vtt").read_text())
        self.assertTrue(ler(nova/"delivery.json")["srt_revisado"])
        self.assertEqual(assinatura_pcm(legacy/"montagem.mp4"), assinatura_pcm(nova/"final.mp4"))
        self.assertIn("Legendas · 1 entrada.", _rodar_cli("qualidade", legacy, nova/"final.mp4").stdout)

    def test_zoom_sem_arte_e_revisao_de_legenda_reutilizam_imagem_uhd(self):
        from editing.uhd import pacotes_video

        tela = self.tmp/"tela.mp4"
        _criar_video_sintetico(tela, 320, 180, 4, fps=10)
        work = self._preparar_projeto_sintetico(tela)
        salvar(work/"composition.json", dict(output=dict(fps=10), preview_height=480))
        rev = _extrair_revisao(_rodar_cli("plano", work).stdout)
        _rodar_cli("montar", work, "--aprovar", rev, "--encoder", "libx264")
        pasta = work/"assemblies"/rev
        zoom = [[300, 1, .2, .5], [800, 2, .2, .5], [1600, 1, .2, .5]]
        salvar(pasta/"overlays.json", dict(overlays=[], screen_zooms=[zoom]))
        _rodar_cli("storyboard", pasta)
        self.assertIn("Zoom de tela", (pasta/"storyboard.html").read_text())
        erro = _rodar_cli("finalizar", pasta, pasta/"montagem.mp4", check=False)
        self.assertIn("--camada-4k", erro.stderr)
        args = ("finalizar", pasta, "--camada-4k", "--encoder", "libx264")
        _rodar_cli(*args)
        primeira = next((pasta/"deliveries").iterdir())
        srt = self.tmp/"revisada.srt"
        srt.write_text("1\n00:00:00,100 --> 00:00:03,700\nOlá pessoal.\nVamos testar.\n")
        nova = _rodar_cli(*args, "--legendas-revisadas", srt)
        self.assertIn("Reutilizando vídeo UHD", nova.stdout)
        segunda = next(p for p in (pasta/"deliveries").iterdir() if p != primeira)
        self.assertEqual(pacotes_video(primeira/"final.mp4"), pacotes_video(segunda/"final.mp4"))
        self.assertEqual((segunda/"legendas.srt").read_bytes(), srt.read_bytes())
        self.assertIn("Legendas · 1 entrada.", _rodar_cli("qualidade", pasta, segunda/"final.mp4").stdout)

    def test_montagem_480p_e_final_dos_originais_sem_base_hd(self):
        # Teste isolado da biblioteca de transições do usuário.
        raiz = self.tmp/"cli"
        shutil.copytree(RAIZ/"editing", raiz/"editing", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copyfile(EDITOR, raiz/"editor.py")
        cli = partial(_rodar_cli, editor=raiz/"editor.py")
        barras = "assets/transitions/16x9/01-barras-16x9.mov"
        (raiz/barras).parent.mkdir(parents=True)
        ff("-f", "lavfi", "-i", "color=0x004000:s=160x90:r=60:d=0.6,format=argb",
           "-c:v", "qtrle", raiz/barras)
        fonte = self.tmp / "tela.mp4"
        _criar_video_sintetico(fonte, 640, 420, 4, fps=10)
        projeto = self._preparar_projeto_sintetico(fonte)
        cam = self.tmp / "cam.mp4"
        ff("-f", "lavfi", "-i", "color=green:s=640x360:r=10:d=4", cam)
        corte = item("pausa", 1700, 2100, "Pausa", "Ação concluída")
        corte.update(decisao="cortar", justificativa="Sem fala")
        salvar(projeto/"decisoes.json", [corte])
        comp = dict(output=dict(width=1920, height=1080, fps=10),
                    screen_crop=dict(x=0, y=60, w=640, h=360),
                    cameras=[dict(id="cam", path=str(cam))],
                    segments=[dict(start_ms=0, end_ms=500, layout="fullscreen_cam", camera="cam"),
                              dict(start_ms=500, end_ms=1600, layout="screen_pip", camera="cam"),
                              dict(start_ms=1600, end_ms=2300, layout="fullscreen_cam", camera="cam")],
                    blurs=[dict(start_ms=300, end_ms=3100, x=31, y=77, w=302, h=33)])
        salvar(projeto/"composition.json", comp)
        antiga = _extrair_revisao(cli("plano", projeto).stdout)
        salvar(projeto/"composition.json", dict(comp, preview_height=480))
        plano = cli("plano", projeto).stdout
        rev = _extrair_revisao(plano)
        self.assertIn(barras, plano)
        self.assertNotEqual(antiga, rev)
        self.assertNotEqual(cli("montar", projeto, "--aprovar", antiga, check=False).returncode, 0)
        salvar(projeto/"composition.json", dict(comp, preview_height=480, channel_transitions={"enabled": False}))
        self.assertNotIn(barras, cli("plano", projeto).stdout)
        self.assertNotEqual(cli("montar", projeto, "--aprovar", rev, check=False).returncode, 0)
        salvar(projeto/"composition.json", dict(comp, preview_height=480))
        cli("plano", projeto)
        cli("montar", projeto, "--aprovar", rev, "--encoder", "libx264")
        pasta = projeto/"assemblies"/rev
        previa = pasta/"montagem.mp4"
        reg = ler(pasta/"registro.json")
        self.assertEqual(reg["dimensoes_montagem"], [854, 480])
        self.assertEqual(reg["composicao"]["output"], comp["output"])
        self.assertEqual(reg["mantidos"], [[0, 1700], [2100, 4000]])
        self.assertEqual(reg["sha256_visuais"], {str(cam): assinatura(cam)})
        self.assertEqual(reg["transicoes"], [dict(path=barras, effect="barras", sha256=assinatura(raiz/barras),
                                                   source_ms=1600, cut_ms=1600, duration_ms=600)])
        self.assertEqual(Revisao(pasta).estado()["efeitos"], [[1300, "Transição · Barras"]])
        self.assertEqual((pasta/"plano-aprovado.md").read_text(), (projeto/"plano.md").read_text())
        self.assertIn(barras, (pasta/"qualidade.md").read_text())
        salvar(pasta/"overlays.json", dict(overlays=[dict(type="ui-zoom", source_ms=2600,
               duration=.2, zoom=[1.15, 1100, 450], ring=dict(x=1050, y=410, w=90, h=80))]))
        camada = self.tmp/"layer.mov"
        ff("-f", "lavfi", "-i", "color=red@0.7:s=3840x2160:r=10:d=0.2,format=argb",
           "-c:v", "qtrle", camada)
        args = ("finalizar", pasta, camada, "--camada-4k", "--encoder", "libx264")
        self.assertIn("manual QC pending", cli(*args).stdout)
        self.assertIn("manual QC pending", cli(*args).stdout)
        final, = pasta.glob("deliveries/*/final.mp4")
        self.assertEqual(set(projeto.rglob("*.mp4")), {previa, final})
        v, _, subs = sondar(final)["streams"]
        self.assertEqual((v["width"], v["height"], v["nb_frames"]), (3840, 2160, "36"))
        self.assertEqual(sondar(previa)["streams"][0]["nb_frames"], v["nb_frames"])
        self.assertEqual(subs["codec_name"], "mov_text")
        self.assertEqual(assinatura_pcm(previa), assinatura_pcm(final))
        for nome in ("legendas.srt", "legendas.vtt"):
            self.assertEqual((pasta/nome).read_bytes(), (final.parent/nome).read_bytes())
        for arquivo in (previa, final):
            self.assertNotIn("A geometria", cli("qualidade", pasta, arquivo).stdout)
            # A arte escura e verde cobre a câmera verde lisa no quadro da troca.
            rgb = subprocess.check_output(["ffmpeg", "-v", "error", "-ss", "1.6", "-i", arquivo,
                                           "-frames:v", "1", "-vf", "scale=1:1",
                                           "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
            self.assertLess(rgb[1], 100)
            self.assertGreater(rgb[1], rgb[0])
        alterado = dict(reg, transicoes=[dict(reg["transicoes"][0], sha256="outro")])
        salvar(pasta/"registro.json", alterado)
        erro = cli(*args, check=False)
        self.assertNotEqual(erro.returncode, 0)
        self.assertIn("transição mudou", erro.stderr)
        salvar(pasta/"registro.json", reg)
        # A validação acontece até quando o vídeo poderia vir do cache.
        for arquivo, trecho in ((cam, "câmera"), (fonte, "origem")):
            original = arquivo.read_bytes()
            arquivo.write_bytes(b"outra origem")
            erro = cli(*args, check=False)
            self.assertNotEqual(erro.returncode, 0)
            self.assertIn(trecho, erro.stderr)
            arquivo.write_bytes(original)

    def test_sync_cli_escreve_composition_json_e_preserva_campos(self):
        taxa = 8000
        tela_sinal = _gerar_rajadas(7.0, taxa=taxa, seed=123)
        # Câmera começa 800 ms depois da tela => offset_ms ~= +800
        cam_sinal = tela_sinal[int(0.8 * taxa):]

        tela_mp4 = self.tmp / "tela_sync.mp4"
        cam_mp4 = self.tmp / "sony_a6700.mp4"
        _criar_mp4_com_audio(tela_mp4, tela_sinal, taxa, self.tmp)
        _criar_mp4_com_audio(cam_mp4, cam_sinal, taxa, self.tmp)

        projeto = self._preparar_projeto_sintetico(tela_mp4)
        novo = _rodar_cli("sync", projeto, cam_mp4)
        self.assertEqual(ler(projeto/"composition.json")["preview_height"], 480)
        self.assertIn("Extração de áudio", novo.stderr)
        self.assertIn("Tempo de sync", novo.stderr)
        # Pré-popula composition.json para garantir que campos existentes são preservados
        salvar(projeto / "composition.json", {
            "output": {"width": 1920, "height": 1080, "fps": 30},
            "screen_crop": {"w": 1920, "h": 1080, "x": 0, "y": 40},
        })

        res = _rodar_cli("sync", projeto, cam_mp4)
        self.assertIn("sony_a6700", res.stdout)

        comp = json.loads((projeto / "composition.json").read_text(encoding="utf-8"))
        self.assertNotIn("preview_height", comp)
        self.assertEqual(comp["output"], {"width": 1920, "height": 1080, "fps": 30})
        self.assertEqual(comp["screen_crop"], {"w": 1920, "h": 1080, "x": 0, "y": 40})
        self.assertEqual(len(comp["cameras"]), 1)
        cam_info = comp["cameras"][0]
        self.assertEqual(cam_info["id"], "sony_a6700")
        self.assertAlmostEqual(cam_info["offset_ms"], 800, delta=30)
        self.assertGreater(cam_info["correlation"], 0.7)


if __name__ == "__main__":
    unittest.main()
