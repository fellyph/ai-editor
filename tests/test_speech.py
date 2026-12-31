"""Reconhecimento local sem depender de modelo ou GPU."""
import json
import shutil
import tempfile
import unittest
import wave
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

import editor
from editing.media import ler, reconhecer, salvar, transcrever
from editing.recovery import recuperar
from editing.speech import FalhaWhisper, SessaoWhisper


class Fala(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name)
        self.wav = self.pasta/"voz-16k.wav"
        self.sessao = SessaoWhisper()
        # Duração não inteira em ms para testar a divisão até a última amostra.
        self.pcm = bytes(range(256))*5000 + b"\x01\x00"
        with wave.open(str(self.wav), "wb") as w:
            w.setparams((1, 2, 16000, 0, "NONE", ""))
            w.writeframes(self.pcm)
        self.ff = self.enterContext(patch("editing.media.ff"))
        self.run_cli = self.enterContext(patch("editing.media.subprocess.run"))
        self.amostras = []

    def cli(self, mensagens):
        chamadas = iter(mensagens)

        def responder(args, **kwargs):
            codigo, log = next(chamadas)
            if not codigo:
                with wave.open(args[args.index("-f")+1], "rb") as src:
                    self.amostras.append(src.readframes(src.getnframes()))
                salvar(Path(args[args.index("-of")+1]+".json"), {
                    "transcription": [{"text": " privado", "offsets": {"from": 100, "to": 500}}]})
            return CompletedProcess(args, codigo, stderr=log)
        self.run_cli.side_effect = responder

    def transcrever(self, **kw):
        return transcrever("fonte", 0, self.pasta, "modelo", "pt", sessao=self.sessao, **kw)

    def test_fallback_uma_vez_por_analise_e_dados_sem_texto(self):
        erro = "ggml_metal_buffer_init: error: failed to allocate buffer\n" + "privado"*600
        self.cli([(-6, erro)] + [(0, "privado")]*3)
        palavras = self.transcrever()
        _, relatorio = recuperar(self.pasta, palavras, [], 40000, "modelo", "pt", False,
                                  "privado", self.sessao)
        self.assertEqual(len(relatorio), 2)
        resumo = self.sessao.resumo()
        self.assertEqual(resumo["motivo_cpu"], "memoria_gpu")
        self.assertEqual(resumo["total_tentativas"], 4)
        self.assertTrue(all(i["duracao_s"] >= 0 for i in resumo["tentativas"]))
        self.assertEqual([i["backend"] for i in resumo["tentativas"][1:]], ["cpu"]*3)
        self.assertNotIn("privado", json.dumps(resumo))
        nova = SessaoWhisper()
        self.cli([(0, "whisper_backend_init_gpu: using Metal backend")])
        reconhecer(self.wav, self.pasta/"nova", "modelo", "pt", False, sessao=nova)
        self.assertEqual(nova.resumo()["tentativas"][0]["backend"], "metal")
        self.assertEqual(["-ng" in c.args[0] for c in self.run_cli.call_args_list],
                         [False, True, True, True, False])

    def test_falha_na_recuperacao_reutiliza_cpu_ate_o_fim(self):
        self.cli([(0, "using device MTL0"), (1, "failed to initialize GPU"),
                  (0, "cpu"), (0, "cpu")])
        palavras = self.transcrever()
        recuperar(self.pasta, palavras, [], 40000, "modelo", "pt", False, sessao=self.sessao)
        self.assertEqual(self.sessao.motivo_cpu, "inicializacao_gpu")
        self.assertEqual(["-ng" in c.args[0] for c in self.run_cli.call_args_list],
                         [False, False, True, True])

    def test_cpu_automatica_sem_repetir_tentativa(self):
        self.cli([(0, "whisper_backend_init_gpu: no GPU found"), (0, "cpu")])
        self.transcrever()
        self.transcrever()
        self.assertEqual(self.sessao.motivo_cpu, "cpu_automatica")
        self.assertEqual(["-ng" in c.args[0] for c in self.run_cli.call_args_list], [False, True])

    def test_nao_repete_erros_nao_relacionados_a_gpu(self):
        for log in ["failed to load model", "no space left on device", "invalid WAV", "out of memory",
                    "whisper_backend_init_gpu: no GPU found\nfailed to load model",
                    "failed to initialize Whisper model 'metal.bin'", "failed to allocate CPU buffer"]:
            with self.subTest(log=log):
                self.run_cli.reset_mock()
                self.cli([(1, "loaded Metal backend\n" + log)])
                with self.assertRaises(FalhaWhisper):
                    self.transcrever()
                self.run_cli.assert_called_once()
                self.assertIsNone(self.sessao.motivo_cpu)
        self.cli([(1, "failed to open model")])
        with self.assertRaisesRegex(FalhaWhisper, "arquivo"):
            recuperar(self.pasta, [], [], 40000, "modelo", "pt", False)

    def test_cpu_forcada_ou_tentativa_em_cpu_nao_repete(self):
        self.cli([(1, "failed to initialize GPU"), (1, "invalid model")])
        with self.assertRaisesRegex(FalhaWhisper, "modelo"):
            self.transcrever()
        self.assertEqual(self.run_cli.call_count, 2)
        self.cli([(1, "failed to initialize GPU")])
        with self.assertRaises(FalhaWhisper):
            self.transcrever(cpu=True)
        self.assertEqual(self.run_cli.call_count, 3)

    def test_reinicio_preserva_amostras_e_relogio(self):
        self.cli([(0, "using device MTL0")]*2)
        palavras = self.transcrever(obter_pausas=lambda: [(0, 1000), (2000, 20123)])
        self.assertEqual(self.sessao.reinicio_ms, 18123)
        self.assertEqual(len(self.amostras[0]), 18123*32)
        self.assertEqual(b"".join(self.amostras), self.pcm)
        self.assertEqual([(i["inicio_ms"], i["fim_ms"]) for i in palavras],
                         [(100, 500), (18223, 18623)])
        self.assertFalse(any(f.is_dir() for f in self.pasta.iterdir()))

    def test_passagem_unica_por_padrao_e_sem_pausa_inicial(self):
        self.cli([(0, "")]*2)
        self.transcrever()
        self.transcrever(obter_pausas=lambda: [(0, 14999), (50000, 80000)])
        self.assertIsNone(self.sessao.reinicio_ms)
        self.assertEqual(self.amostras, [self.pcm, self.pcm])

    def test_cli_sequencial_registra_reinicio_e_uma_falha_sem_conteudo(self):
        work = self.pasta/"work"
        modelo = self.pasta/"modelo"
        modelo.touch()
        self.cli([(1, "failed to initialize GPU")] + [(0, "privado")]*3)
        self.ff.side_effect = lambda *args: shutil.copyfile(self.wav, args[-1])
        probe = dict(format={"duration": "40"}, streams=[
            dict(codec_type="video", index=0, width=1280, height=720),
            dict(codec_type="audio", index=1)])
        self.enterContext(patch("editor.sondar", return_value=probe))
        self.enterContext(patch("editor.detectar_pausas", return_value=[(0, 20000)]))
        argv = ["editor.py", "analisar", str(self.wav), str(work), "--modelo", str(modelo),
                "--sequencial", "--reiniciar-apos-pausa"]
        with patch("sys.argv", argv):
            editor.main()
        log = ler(work/"_technical/analysis-timings.json")["whisper"]
        self.assertEqual(log["reinicio_ms"], 18000)
        self.assertEqual(log["total_tentativas"], 4)
        self.assertEqual(["-ng" in c.args[0] for c in self.run_cli.call_args_list],
                         [False, True, True, True])
        self.assertNotIn("privado", json.dumps(log))
