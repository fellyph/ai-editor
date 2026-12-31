"""Emendas reais da montagem, seleção de arte e proteção de revisões."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from editing.approved_transitions import janela
from editing.framing import (montar_video_composto, planejar_transicoes, transicoes_em_quadros,
                             validar_composicao)
from editing.media import assinatura, ff, sondar, video_editado
from editing.plan import relatorio
from editing.quality import amostras


def criar_mov(raiz, arquivo, segundos, vertical=False):
    mov = raiz/"assets/transitions"/("9x16" if vertical else "16x9")/arquivo
    mov.parent.mkdir(parents=True, exist_ok=True)
    tamanho = "90x160" if vertical else "160x90"
    ff("-f", "lavfi", "-i", f"color=black:s={tamanho}:r=60:d={segundos},format=argb",
       "-c:v", "qtrle", mov)
    return mov


class Transicoes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pasta = tempfile.TemporaryDirectory()
        cls.addClassCleanup(pasta.cleanup)
        cls.raiz = Path(pasta.name)
        criar_mov(cls.raiz, "01-barras-16x9.mov", .6)
        criar_mov(cls.raiz, "03-pixels-16x9.mov", .8)
        criar_mov(cls.raiz, "02-colchetes-9x16.mov", .8, True)
        criar_mov(cls.raiz, "03-pixels-9x16.mov", .8, True)
        criar_mov(cls.raiz, "04-assinatura-9x16.mov", 1.4, True)

    def setUp(self):
        self.meta = dict(duracao_ms=18000, video=0, dimensoes=[320, 180])
        self.cam = dict(id="cam", path="cam.mp4")

    def test_biblioteca_local_opcional_e_escolha_explicita_obrigatoria(self):
        mantidos = [(0, 1000), (6000, 18000)]
        with tempfile.TemporaryDirectory() as nome:
            raiz = Path(nome)
            self.assertEqual(planejar_transicoes(self.meta, None, mantidos, raiz), [])
            opcoes = dict(overrides=[dict(source_ms=6000, effect="pixels")])
            comp = validar_composicao(dict(channel_transitions=opcoes), 18000)
            with self.assertRaisesRegex(ValueError, "03-pixels"):
                planejar_transicoes(self.meta, comp, mantidos, raiz)
            mov = criar_mov(raiz, "03-pixels-16x9.mov", .8)
            clipes = planejar_transicoes(self.meta, None, mantidos, raiz)
            self.assertEqual(len(clipes), 1)
            mov.write_bytes(b"modificado")
            with self.assertRaisesRegex(ValueError, "transição mudou"):
                video_editado(self.meta, [(1000, 6000)], raiz/"out.mp4", raiz/"graph",
                              transicoes=clipes, raiz=raiz)

    def test_troca_dentro_do_corte_e_lacuna_de_tela(self):
        comp = validar_composicao(dict(
            preview_height=480, cameras=[self.cam], transitions_ms=[9000, 12000],
            segments=[dict(start_ms=a, end_ms=b, camera="cam", layout="fullscreen_cam")
                      for a, b in [(6000, 10000), (10000, 11000), (14000, 18000)]]), 18000)
        mantidos = [(118, 2000), (9000, 18000)]
        clipes = planejar_transicoes(self.meta, comp, mantidos, self.raiz)
        self.assertEqual([(t["source_ms"], t["cut_ms"]) for t in clipes], [(9000, 1882), (14000, 6882)])
        self.assertTrue(all("01-barras-16x9.mov" in t["path"] for t in clipes))
        self.assertEqual(janela(clipes[0], 30), (48, 66))
        self.assertEqual(transicoes_em_quadros(comp, mantidos, clipes), [(147, 151)])
        plano = relatorio(dict(self.meta, perfil="Educational"), [], [(2000, 9000)],
                          "abc", comp, mantidos, clipes)
        self.assertEqual(plano.count("· transição de tela."), 1)
        pontos = amostras(dict(composicao=comp, mantidos=mantidos, transicoes=clipes),
                          [n*1000/30 for n in range(327)])
        self.assertEqual([p["frame"] for p in pontos if any("Barras" in m and "emenda" in m
                                                           for m in p["motivos"])], [57, 207])

    def test_nao_sobrepoe_assinatura_bordas_ou_outras_artes(self):
        comp = validar_composicao(dict(
            signature=dict(duration_s=1), cameras=[self.cam],
            segments=[dict(start_ms=a, end_ms=b, camera="cam", layout="fullscreen_cam")
                      for a, b in [(1100, 1700), (8400, 11000), (17900, 18000)]]), 18000)
        # A volta à câmera 400 ms após uma espera longa tem prioridade sobre Pixels.
        mantidos = [(0, 3000), (8000, 18000)]
        clipes = planejar_transicoes(self.meta, comp, mantidos, self.raiz)
        self.assertEqual([t["source_ms"] for t in clipes], [8400])
        comp["channel_transitions"] = {"enabled": False}
        self.assertFalse(planejar_transicoes(self.meta, comp, mantidos, self.raiz))

    def test_limiar_vertical_escolhas_e_cortes_nas_pontas(self):
        opcoes = dict(long_cut_ms=2000, overrides=[
            dict(source_ms=7200, effect="colchetes"), dict(source_ms=11200, effect="none"),
            dict(source_ms=13500, effect="assinatura")])
        comp = validar_composicao(dict(output=dict(width=1080, height=1920, fps=60),
                                       channel_transitions=opcoes), 18000)
        mantidos = [(2000, 3000), (5000, 7000), (7200, 9200), (11200, 13000), (13500, 15000)]
        clipes = planejar_transicoes(self.meta, comp, mantidos, self.raiz)
        self.assertEqual([t["path"] for t in clipes], [
            f"assets/transitions/9x16/{nome}-9x16.mov" for nome in ("03-pixels", "02-colchetes", "04-assinatura")])
        self.assertEqual([janela(t, 60) for t in clipes], [(36, 84), (156, 204), (366, 450)])
        self.assertEqual(planejar_transicoes(self.meta, None, mantidos, self.raiz), [])

    def test_recusa_escolhas_invalidas_ou_sem_emenda(self):
        escolha = dict(source_ms=5000, effect="pixels")
        for opcoes in [None, dict(enabled=1), dict(long_cut_ms=True), dict(long_cut_ms=0),
                       dict(overrides=[escolha, escolha]), dict(overrides=[dict(escolha, effect="outro")])]:
            with self.subTest(opcoes=opcoes), self.assertRaises(ValueError):
                validar_composicao(dict(channel_transitions=opcoes), 18000)
        comp = validar_composicao(dict(channel_transitions=dict(overrides=[escolha])), 18000)
        with self.assertRaisesRegex(ValueError, "source_ms"):
            planejar_transicoes(self.meta, comp, [(0, 1000), (6000, 18000)], self.raiz)
        with self.assertRaisesRegex(ValueError, "Sem espaço"):
            planejar_transicoes(self.meta, comp, [(0, 200), (5000, 18000)], self.raiz)
        with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, "transição"):
            planejar_transicoes(self.meta, comp, [(0, 1000), (5000, 18000)], Path(tmp))

    def test_timestamps_variaveis_preservados_ao_sobrepor_mov(self):
        with tempfile.TemporaryDirectory() as nome:
            raiz = Path(nome)
            tela = raiz/"vfr.mp4"
            ff("-f", "lavfi", "-i", "color=white:s=160x90:r=30:d=8",
               "-vf", "select='if(lt(t,1),not(mod(n,2)),1)'", "-fps_mode", "vfr", tela)
            meta = dict(self.meta, fonte=str(tela), duracao_ms=8000, dimensoes=[160, 90])
            clipes = planejar_transicoes(meta, None, [(0, 1500), (6500, 8000)], self.raiz)
            self.assertEqual(len(clipes), 1)
            tempos = []
            for i, artes in enumerate([[], clipes]):
                video = raiz/f"{i}.mp4"
                video_editado(meta, [(1500, 6500)], video, raiz/"graph", "libx264",
                              transicoes=artes, raiz=self.raiz)
                tempos.append(subprocess.check_output([
                    "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                    "frame=pts_time", "-of", "csv=p=0", video]))
            self.assertIn(b"1.500000", tempos[0])
            self.assertEqual(tempos[0], tempos[1])

    def test_pixels_repetidos_preservam_quadros_e_intervalo_transparente(self):
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            tela = pasta/"tela.mp4"
            ff("-f", "lavfi", "-i", "color=white:s=320x180:r=24:d=18", "-c:v", "libx264", tela)
            self.meta.update(fonte=str(tela))
            cortes = [(1000, 6000), (8000, 13000)]
            mantidos = [(0, 1000), (6000, 8000), (13000, 18000)]
            for comp in (None, validar_composicao(dict(output=dict(width=320, height=180, fps=24)), 18000)):
                video = pasta/("comp.mp4" if comp else "simples.mp4")
                graph = pasta/"graph.ff"
                clipes = planejar_transicoes(self.meta, comp, mantidos, self.raiz)
                self.assertEqual([t["cut_ms"] for t in clipes], [1000, 3000])
                self.assertEqual(clipes[0]["sha256"], assinatura(self.raiz/clipes[0]["path"]))
                if comp:
                    montar_video_composto(self.meta, comp, cortes, mantidos, video, graph,
                                          self.raiz, "libx264", transicoes=clipes)
                else:
                    video_editado(self.meta, cortes, video, graph, "libx264", transicoes=clipes, raiz=self.raiz)
                self.assertEqual(sondar(video)["streams"][0]["avg_frame_rate"], "24/1")
                valores = subprocess.check_output(["ffmpeg", "-v", "error", "-i", video,
                    "-vf", "scale=1:1", "-pix_fmt", "gray", "-f", "rawvideo", "-"])
                self.assertEqual(len(valores), 8*24)
                self.assertLess(max(valores[24], valores[72]), 100)
                self.assertGreater(min(valores[:14] + valores[34:62] + valores[82:]), 245)
