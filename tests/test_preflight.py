"""Verificações de análise e revisão sem depender da gravação local."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

from editing.framing import validar_composicao
from editing.media import ler, salvar
from editing.privacy import conferir, geometria, validar_padroes, _amostrar
from editing.recovery import blocos, recuperar, suspeitas
from editing.review import Revisao, janelas_revisao


def palavra(inicio, fim, texto="voz"):
    return dict(inicio_ms=inicio, fim_ms=fim, texto=texto)


class Pasta(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.t = self.work/"_technical"
        self.t.mkdir()


class Recuperacao(Pasta):
    def setUp(self):
        super().setUp()
        with wave.open(str(self.t/"voz-16k.wav"), "wb") as w:
            w.setparams((1, 2, 16000, 0, "NONE", ""))
            w.writeframes(bytes(32000*20))

    def test_silencio_real_e_marcadores_curtos(self):
        itens = [palavra(0, 1000), palavra(1000, 4000, "[a]"), palavra(4000, 6500, "[b]"),
                 palavra(6500, 7000)]
        self.assertEqual(list(suspeitas(itens, [(7000, 20000)], 20000)), [(1000, 6500)])
        self.assertEqual(list(suspeitas(itens, [(1000, 6500)], 20000)), [(7000, 20000)])
        self.assertEqual(list(suspeitas([], [(0, 20000)], 20000)), [])

    def test_fala_preservada_entre_falhas_e_limites(self):
        itens = [palavra(0, 6000), palavra(6000, 7000), palavra(7000, 80000, "[som]")]
        trechos = list(blocos(itens, [(27000, 29000)], 80000))
        self.assertEqual(trechos[:2], [(0, 0, 6000), (7000, 7000, 28000)])
        self.assertEqual(trechos[-1][-1], 80000)
        self.assertTrue(all(0 <= l <= a < b and b-l <= 27000 for l, a, b in trechos))

    @patch("editing.recovery.reconhecer")
    def test_recupera_so_a_falha_e_preserva_primeira_passagem(self, asr):
        original = [palavra(0, 1000), palavra(1000, 1000, ","), palavra(2500, 3000),
                    palavra(3000, 10500, "[som]"), palavra(10500, 12000)]
        asr.return_value = [palavra(500, 1400), palavra(1600, 2000, "teste")]
        resultado, log = recuperar(self.t, original, [(1000, 2000)], 12000, "modelo", "pt", True, "CLI")
        self.assertEqual(ler(self.t/"words-initial.json"), original)
        self.assertEqual(resultado, [palavra(0, 1000, "voz,"), original[2],
                                     palavra(3100, 3500, "teste"), original[-1]])
        self.assertEqual(asr.call_args.args[-1][-2:], ["--prompt", "CLI"])
        self.assertEqual(log[0]["estado"], "proposta")
        self.assertEqual(ler(self.t/"recovery.json"), log)
        self.assertNotIn("teste", json.dumps(log))

    @patch("editing.recovery.reconhecer")
    def test_recusa_falhas_e_tempos_sobrepostos(self, asr):
        original = [palavra(0, 9000, "[som]")]
        for tentativa in ([], [palavra(0, 500, "[som]")], [palavra(0, 500), palavra(400, 800)],
                          [palavra(0, 8000)], ValueError("erro")):
            asr.side_effect = [tentativa]
            palavras, log = recuperar(self.t, original, [], 9000, "modelo", "pt", False)
            self.assertEqual(palavras, original)
            self.assertNotEqual(log[0]["estado"], "proposta")


class Janelas(Pasta):
    def test_agrupa_sem_perder_indices(self):
        itens = [palavra(5000, 5500), palavra(0, 1000), palavra(5100, 5200), palavra(11000, 11500)]
        j = janelas_revisao(itens, [(0, 12000)])
        self.assertEqual(j["janelas"], [dict(inicio_ms=0, fim_ms=7500, ids=[1, 0, 2]),
                                        dict(inicio_ms=9000, fim_ms=12000, ids=[3])])
        self.assertEqual((j["individual_ms"], j["agrupado_ms"]), (14600, 10500))
        with self.assertRaises(ValueError):
            janelas_revisao([], [], 0)

    def test_emenda_na_montagem(self):
        j = janelas_revisao([palavra(5000, 12000)], [(0, 5000), (12000, 13000)])
        self.assertEqual(j["tempos"], [5000])
        self.assertEqual(j["janelas"], [dict(inicio_ms=3000, fim_ms=6000, ids=[0])])

    @patch("editing.review._previa", side_effect=AssertionError)
    def test_listagem_sem_previa(self, previa):
        salvar(self.t/"fonte.json", {"duracao_ms": 2000})
        salvar(self.t/"transcricao.json", [])
        salvar(self.work/"decisoes.json", [])
        self.assertEqual(Revisao(self.work, listar=True).dados["agrupado_ms"], 0)


class Privacidade(Pasta):
    def setUp(self):
        super().setUp()
        self.meta = dict(duracao_ms=3000, dimensoes=[1280, 800])
        self.comp = validar_composicao(dict(
            output=dict(width=640, height=360), screen_crop=dict(x=0, y=80, w=1280, h=720),
            blurs=[dict(start_ms=500, end_ms=2500, x=10, y=15, w=40, h=50)]), 3000)

    def test_projeta_mascara_e_exclui_cortes_e_camera(self):
        s = dict(start_ms=1000, end_ms=2000, layout="fullscreen_cam", camera="cam",
                 pip_corner="top_right", pip_size=[20, 20])
        self.comp["segments"] = [s, dict(s, start_ms=2000, end_ms=3000, layout="screen_pip")]
        c = geometria(self.meta, self.comp, [(100, 2200), (2700, 3000)])
        self.assertEqual(c["windows"], [[100, 1000], [2000, 2200], [2700, 3000]])
        self.assertEqual(c["masks"], [[500, 2500, 20, 30, 100, 130]])
        self.comp["screen_crop"]["y"] = 82
        with self.assertRaises(ValueError):
            geometria(self.meta, self.comp, [(0, 3000)])

    def test_valida_limites_antes_da_leitura_nativa(self):
        for par in ([-1, 0, 0, 0, 100], [0, 0, 1280, 0, 100], [1, 720, 1, 0, 100],
                    [0, 1, 0, 0, 256], [0, 0, 0, 0, True]):
            with self.assertRaises(ValueError):
                validar_padroes([[par]*30], 1280, 720)

    def test_amostra_temporaria(self):
        def extrair(*args):
            args[-1].write_bytes(bytes([0, 255])*30)
        with patch("editing.privacy.ff", side_effect=extrair):
            padrao = _amostrar("x", [0, 80, 1280, 720], dict(ms=100, x=2, y=1, w=60, h=1),
                               3000, self.t)
        validar_padroes([padrao], 1280, 720)
        self.assertEqual(padrao[0], [3, 0, 2, 0, 255])
        self.assertFalse(list(self.t.iterdir()))

    @patch("editing.privacy.shutil.which", return_value="swiftc")
    @patch("editing.privacy._previa", return_value="x")
    @patch("editing.privacy.sondar", return_value=dict(streams=[
        dict(codec_type="video", nb_frames="90", duration="3")]))
    @patch("editing.privacy.executar")
    def test_nao_confirma_sem_evidencia(self, executar, *_):
        ref = self.t/"refs.json"
        salvar(ref, dict(templates=[[[1, 1, 2, 2, 140]]*30], windows=[], masks=[]))
        def rodar(frames):
            executar.return_value.stdout = json.dumps(dict(frames=frames, visible=90, hits=[0], alerts=[]))
            return conferir(self.work, self.meta, [], [], self.comp, ref)
        self.assertEqual(rodar(90)["ausentes"], [0])
        with self.assertRaises(ValueError):
            rodar(89)
