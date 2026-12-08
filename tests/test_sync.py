"""Testes de comportamento para editing.sync."""
from array import array
import math
from pathlib import Path
import random
import tempfile
import unittest
import wave

from editing.sync import sincronizar_camera, sincronizar_cameras


def _gerar_sinal(duracao_s: float, taxa: int = 8000, seed: int = 42) -> list[int]:
    """Gera rajadas aperiódicas moduladas (semelhantes a fala/palmas) com pico único."""
    rng = random.Random(seed)
    n = int(duracao_s * taxa)
    amostras = [0] * n
    t = 0.25
    while t < duracao_s - 0.35:
        largura = rng.uniform(0.12, 0.28)
        freq = rng.uniform(180.0, 520.0)
        amp = rng.uniform(9000.0, 18000.0)
        i0 = int(t * taxa)
        i1 = min(n, int((t + largura) * taxa))
        for i in range(i0, i1):
            env = math.sin(math.pi * (i - i0) / max(1, i1 - i0))
            val = amp * env * (0.7 * math.sin(2 * math.pi * freq * i / taxa) + 0.3 * rng.uniform(-1, 1))
            amostras[i] = max(-32767, min(32767, int(val)))
        t += largura + rng.uniform(0.18, 0.45)
    return amostras


def _salvar_wav(path: Path, amostras: list[int], taxa: int = 8000) -> None:
    arr = array("h", amostras)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(taxa)
        wf.writeframes(arr.tobytes())


class TestSync(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_offset_positivo_exato(self):
        taxa = 8000
        tela_sinal = _gerar_sinal(10.0, taxa=taxa, seed=101)
        # Câmera começa 1200 ms depois da tela => screen_t = cam_t + 1200
        desloc = int(1.2 * taxa)
        cam_sinal = tela_sinal[desloc:]

        tela_wav = self.tmp / "tela.wav"
        cam_wav = self.tmp / "cam_a.wav"
        _salvar_wav(tela_wav, tela_sinal, taxa)
        _salvar_wav(cam_wav, cam_sinal, taxa)

        res = sincronizar_camera(tela_wav, cam_wav)
        self.assertEqual(res["id"], "cam_a")
        self.assertEqual(res["path"], str(cam_wav))
        self.assertAlmostEqual(res["offset_ms"], 1200, delta=5)
        self.assertLessEqual(abs(res["drift_ms"]), 10)
        self.assertGreater(res["correlation"], 0.85)
        self.assertAlmostEqual(res["duracao_ms"], 8800, delta=20)
        self.assertIsNone(res["aviso"])

    def test_offset_negativo_exato(self):
        taxa = 8000
        cam_sinal = _gerar_sinal(10.0, taxa=taxa, seed=202)
        # Câmera começa 750 ms ANTES da tela => screen_t = cam_t - 750
        desloc = int(0.75 * taxa)
        tela_sinal = cam_sinal[desloc:]

        tela_wav = self.tmp / "tela.wav"
        cam_wav = self.tmp / "cam_b.wav"
        _salvar_wav(tela_wav, tela_sinal, taxa)
        _salvar_wav(cam_wav, cam_sinal, taxa)

        res = sincronizar_camera(tela_wav, cam_wav)
        self.assertAlmostEqual(res["offset_ms"], -750, delta=5)
        self.assertGreater(res["correlation"], 0.85)
        self.assertIsNone(res["aviso"])

    def test_detecta_deriva_e_emite_aviso(self):
        taxa = 8000
        tela_sinal = _gerar_sinal(16.0, taxa=taxa, seed=303)
        # Reamostragem linear simulando relógio da câmera 0,8% mais lento (~128 ms em 16 s)
        fator = 1.008
        n_cam = int(len(tela_sinal) / fator)
        cam_sinal = [tela_sinal[min(len(tela_sinal) - 1, int(i * fator))] for i in range(n_cam)]

        tela_wav = self.tmp / "tela.wav"
        cam_wav = self.tmp / "cam_drift.wav"
        _salvar_wav(tela_wav, tela_sinal, taxa)
        _salvar_wav(cam_wav, cam_sinal, taxa)

        res = sincronizar_camera(tela_wav, cam_wav, janela_s=4.0)
        self.assertGreater(abs(res["drift_ms"]), 30)
        self.assertIsNotNone(res["aviso"])

    def test_sinais_nao_correlacionados_emitem_aviso(self):
        taxa = 8000
        tela_sinal = _gerar_sinal(8.0, taxa=taxa, seed=404)
        cam_sinal = _gerar_sinal(8.0, taxa=taxa, seed=999)

        tela_wav = self.tmp / "tela.wav"
        cam_wav = self.tmp / "cam_unrelated.wav"
        _salvar_wav(tela_wav, tela_sinal, taxa)
        _salvar_wav(cam_wav, cam_sinal, taxa)

        res = sincronizar_camera(tela_wav, cam_wav)
        self.assertLess(res["correlation"], 0.35)
        self.assertIsNotNone(res["aviso"])

    def test_sincronizar_multiplas_cameras(self):
        taxa = 8000
        tela_sinal = _gerar_sinal(9.0, taxa=taxa, seed=505)
        cam1 = tela_sinal[int(0.5 * taxa):]
        cam2 = tela_sinal[int(1.5 * taxa):]

        tela_wav = self.tmp / "tela.wav"
        c1 = self.tmp / "sony.wav"
        c2 = self.tmp / "webcam.wav"
        _salvar_wav(tela_wav, tela_sinal, taxa)
        _salvar_wav(c1, cam1, taxa)
        _salvar_wav(c2, cam2, taxa)

        resultados = sincronizar_cameras(tela_wav, [c1, c2])
        self.assertEqual([r["id"] for r in resultados], ["sony", "webcam"])
        self.assertAlmostEqual(resultados[0]["offset_ms"], 500, delta=5)
        self.assertAlmostEqual(resultados[1]["offset_ms"], 1500, delta=5)

    def test_arquivo_inexistente_lanca_erro(self):
        with self.assertRaises(ValueError):
            sincronizar_camera(self.tmp / "nao_existe.wav", self.tmp / "tambem_nao.wav")


if __name__ == "__main__":
    unittest.main()
