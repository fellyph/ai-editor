"""Análise concorrente, preferências por projeto e publicação do plano."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import DEFAULT, patch

import editor
from editing.media import ler
from editing.plan import revisao_projeto


class Analise(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.fonte = self.root/"tela.mp4"
        self.camera = self.root/"cam.mp4"
        self.modelo = self.root/"modelo"
        for path in (self.fonte, self.camera, self.modelo):
            path.touch()
        probe = dict(format={"duration": "10"}, streams=[
            dict(codec_type="video", index=0, width=1280, height=720),
            dict(codec_type="audio", index=1), dict(codec_type="audio", index=2)])
        self.enterContext(patch("editor.sondar", return_value=probe))
        self.palavras = [dict(inicio_ms=0, fim_ms=1000, texto="Exemplo")]
        self.pausas = [(2000, 3400)]
        self.enterContext(patch("editor.assinatura", return_value="hash"))
        self.enterContext(patch("editor.transcrever", return_value=self.palavras))
        self.enterContext(patch("editor.detectar_pausas", return_value=self.pausas))
        self.recuperar = self.enterContext(patch("editor.recuperar", return_value=(self.palavras, [])))

    def analisar(self, nome, *extras):
        work = self.root/nome
        argv = ["editor.py", "analisar", str(self.fonte), str(work), "--modelo", str(self.modelo),
                "--audio", "1", *map(str, extras)]
        with patch("sys.argv", argv), redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            editor.main()
        return work

    def test_quatro_tarefas_concorrentes_e_resultado_identico_ao_sequencial(self):
        barreira = threading.Barrier(4, timeout=5)

        def esperar(*args, **kwargs):
            barreira.wait()
            return DEFAULT

        def sincronizar(fonte, cameras, audio_tela, tempos):
            self.assertEqual((fonte, cameras, audio_tela), (self.fonte.resolve(), [self.camera.resolve()], 2))
            tempos.update(extracao=.01, alinhamento=.02)
            return [dict(id="cam", path=str(self.camera), offset_ms=200, drift_ms=2, correlation=.82)]

        def sincronizar_em_paralelo(*args, **kwargs):
            esperar()
            return sincronizar(*args, **kwargs)

        sync = self.enterContext(patch("editor.sincronizar_cameras", side_effect=sincronizar_em_paralelo))
        args = ("--cameras", self.camera, "--privacidade", "sim", "--rastreamento-facial", "nao")
        for tarefa in (editor.transcrever, editor.detectar_pausas, editor.assinatura):
            tarefa.side_effect = esperar
        paralelo = self.analisar("paralelo", *args)
        self.assertEqual(editor.transcrever.call_args.args[1], 2)
        self.assertEqual(editor.detectar_pausas.call_args.args[1], 2)
        self.assertEqual(self.recuperar.call_args.args[1:3], (self.palavras, self.pausas))
        for tarefa in (editor.transcrever, editor.detectar_pausas, editor.assinatura):
            tarefa.side_effect = None
        sync.side_effect = sincronizar
        serial = self.analisar("serial", *args, "--sequencial")
        for nome in ("_technical/fonte.json", "_technical/transcricao.json", "_technical/pausas.json",
                     "decisoes.json", "composition.json", "plano.md"):
            self.assertEqual((paralelo/nome).read_bytes(), (serial/nome).read_bytes())
        meta, palavras, itens = editor.carregar(paralelo)
        comp = editor.carregar_composicao(paralelo, meta["duracao_ms"])
        self.assertEqual(comp["preview_height"], 480)
        plano = (paralelo/"plano.md").read_text()
        self.assertIn(revisao_projeto(meta, palavras, itens, comp), plano)
        self.assertIn("enquadramento fixo", plano)
        self.assertIn("privacidade · solicitada", plano)
        log = ler(paralelo/"_technical/analysis-timings.json")
        self.assertTrue(log["paralelo"])
        self.assertEqual(log["etapas"]["sync"]["alinhamento_s"], .02)
        self.assertEqual(log["revisao_inicial"]["candidatos"], len(itens))
        self.assertEqual(log["revisao_inicial"]["janelas"], 1)
        self.assertFalse(ler(serial/"_technical/analysis-timings.json")["paralelo"])

    def test_escolhas_independentes_e_projeto_sem_cameras(self):
        with patch("editor.sincronizar_cameras") as sync, patch("editor.conferir") as scan:
            for retrato in ("sim", "nao"):
                for privacidade in ("sim", "não"):
                    work = self.analisar(retrato+privacidade, "--rastreamento-facial", retrato,
                                         "--privacidade", privacidade, "--sem-recuperacao")
                    meta, _, _ = editor.carregar(work)
                    self.assertIs(meta["privacidade"], privacidade == "sim")
                    self.assertIs(meta["rastreamento_facial"], retrato == "sim")
                    self.assertEqual("dispensada" in (work/"plano.md").read_text(), privacidade == "não")
                    self.assertFalse((work/"composition.json").exists())
            self.recuperar.assert_not_called()
            legado, _, _ = editor.carregar(self.analisar("legado"))
            self.assertNotIn("privacidade", legado)
            self.assertNotIn("rastreamento_facial", legado)
            sync.assert_not_called()
            scan.assert_not_called()

    def test_falha_de_sincronia_nao_publica_projeto_parcial(self):
        with patch("editor.sincronizar_cameras", side_effect=ValueError("áudio inválido")):
            with self.assertRaisesRegex(SystemExit, "áudio inválido"):
                self.analisar("falha", "--cameras", self.camera)
        self.assertFalse((self.root/"falha").exists())
        self.assertTrue(self.fonte.exists())
        self.assertTrue(self.camera.exists())
