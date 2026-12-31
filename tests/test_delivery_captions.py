"""Revisão e QC devem usar as mesmas legendas que a entrega."""
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from editor import qualidade
from editing.media import assinatura, ler, salvar
from editing.review import Revisao


class LegendasEntrega(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.rev = Path(tmp.name)/"assemblies"/"abc"
        self.dest = self.rev/"deliveries"/"xyz"
        self.dest.mkdir(parents=True)
        self.video = self.dest/"final.mp4"
        self.video.write_bytes(b"final")
        self.base = self.rev/"montagem.mp4"
        self.base.write_bytes(b"base")
        self.draft = [[100, 400, "Bom"], [400, 900, "dia!"]]
        self.edited = [[0, 1000, "Bom\ndia!"]]
        salvar(self.rev/"registro.json", dict(revisao="abc", fonte={}, decisoes=[],
               legendas=self.draft, mantidos=[[500, 1500]], sha256_montagem=assinatura(self.base)))
        self.srt = self.dest/"legendas.srt"
        self.srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nBom\ndia!\n")
        self.vtt = self.dest/"legendas.vtt"
        self.vtt.write_text("WEBVTT\n\n00:00:00.000 --> 00:00:01.000\nBom\ndia!\n")
        self.receipt = self.dest/"delivery.json"
        self.receber()

    def receber(self):
        salvar(self.receipt, dict(revisao="abc", sha256_video=assinatura(self.video),
               sha256_montagem=assinatura(self.base), srt_revisado=True,
               legendas={p.name: assinatura(p) for p in (self.srt, self.vtt)}))

    def qc(self):
        args = SimpleNamespace(pasta=self.rev, video=self.video, frames=False, comparar_video=None)
        with patch("editor.relatorio_qc", return_value="OK") as report, redirect_stdout(StringIO()):
            qualidade(args)
            return report.call_args.args[4]

    def test_player_qc_e_montagem(self):
        self.assertEqual(Revisao(self.video).estado()["cues"], self.edited)
        self.assertEqual(self.qc(), self.edited)
        self.assertEqual(Revisao(self.base).estado()["cues"], self.draft)
        self.assertEqual(ler(self.rev/"registro.json")["legendas"], self.draft)

    def test_recibo_4k_e_pasta_legada(self):
        dados = ler(self.receipt)
        dados.pop("sha256_montagem")
        salvar(self.dest/"exportacao-4k.json", dict(dados, output=dict(width=3840, height=2160, fps=30)))
        self.receipt.unlink()
        legado = self.rev/"entregas"/"xyz"
        self.dest.parent.rename(legado.parent)
        self.assertEqual(Revisao(legado).estado()["cues"], self.edited)
        (legado/"exportacao-4k.json").unlink()
        self.assertEqual(Revisao(legado).estado()["cues"], self.draft)

    def test_alteracoes_e_arquivos_ausentes(self):
        for arquivo in (self.video, self.srt, self.vtt):
            original = arquivo.read_bytes()
            for payload in (None, b"alterado"):
                if payload is None and arquivo == self.video:
                    continue
                if payload is None:
                    arquivo.unlink()
                else:
                    arquivo.write_bytes(payload)
                for abrir in (lambda: Revisao(self.dest), self.qc):
                    with self.subTest(arquivo=arquivo.name, payload=payload), self.assertRaises(ValueError):
                        abrir()
                arquivo.write_bytes(original)

    def test_recibo_errado_ambiguo_ou_sem_identidade(self):
        dados = ler(self.receipt)
        for campo in ("revisao", "sha256_montagem", "sha256_video"):
            salvar(self.receipt, {k: v for k, v in dados.items() if k != campo})
            with self.assertRaises(ValueError):
                Revisao(self.video)
        self.receber()
        salvar(self.dest/"exportacao-4k.json", dados)
        with self.assertRaises(ValueError):
            Revisao(self.dest)

    def test_listagem_nao_le_o_video_e_entrega_nao_herda_efeitos_futuros(self):
        with patch("editing.delivery.assinatura", side_effect=AssertionError):
            Revisao(self.dest, listar=True)
        salvar(self.rev/"overlays.json", dict(overlays=[], screen_zooms=[[]]))
        self.assertEqual(Revisao(self.video).estado()["efeitos"], [])

    def test_marcadores_planejados_da_montagem_nao_vazam_para_a_entrega(self):
        item = dict(type="chapter-pill", title="Teste", number=1, total=2, start=.2, duration=.5)
        salvar(self.rev/"overlays.json", dict(overlays=[item]))
        self.assertEqual(Revisao(self.rev).estado()["efeitos"], [[200, "chapter-pill"]])
        self.assertEqual(Revisao(self.dest).estado()["efeitos"], [])
        salvar(self.dest/"overlays.json", dict(overlays=[dict(item, start=.4)]))
        self.assertEqual(Revisao(self.dest).estado()["efeitos"], [[400, "chapter-pill"]])

    def test_texto_tempo_e_ordem_mesmo_com_hash_atualizado(self):
        for texto in ("Outro", "Bom dia!"):
            fim = "01,001" if texto.startswith("Bom") else "01,000"
            self.srt.write_text(f"1\n00:00:00,000 --> 00:00:{fim}\n{texto}\n")
            self.receber()
            with self.assertRaises(ValueError):
                Revisao(self.dest)
        self.srt.write_text("1\n00:00:00,000 --> 00:00:00,600\nBom\n\n"
                            "2\n00:00:00,500 --> 00:00:00,900\ndia!\n")
        self.receber()
        with self.assertRaises(ValueError):
            Revisao(self.dest)
