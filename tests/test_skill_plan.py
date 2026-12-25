"""Comportamento da revisão de plano da skill, sem mídia nem renderização."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from editing.plan import item


SKILL = Path(__file__).resolve().parents[1] / ".agents/skills/edit-channel-video"


class TestSkillPlan(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        (self.work / "_technical").mkdir()
        self.write("_technical/fonte.json", {"duracao_ms": 10000, "dimensoes": [1280, 800]})
        self.write("_technical/transcricao.json", [
            {"inicio_ms": 0, "fim_ms": 900, "texto": "private-example"}
        ])
        self.cut = item("pausa", 1000, 3000, "Pausa", "Sem ação")
        self.cut.update(decisao="cortar", justificativa="Silêncio sem ação")
        self.write("decisoes.json", [self.cut])
        self.comp = {
            "output": {"width": 640, "height": 360},
            "screen_crop": {"x": 0, "y": 80, "w": 1280, "h": 720},
            "blurs": [{"start_ms": 500, "end_ms": 3500, "x": 540, "y": 320,
                       "w": 100, "h": 40, "reason": "private-example"}],
        }

    def write(self, name, data):
        (self.work / name).write_text(json.dumps(data), encoding="utf-8")

    def check_plan(self, *args):
        result = subprocess.run([sys.executable, SKILL / "scripts/check_plan.py", self.work, *args],
                                capture_output=True, text=True, cwd=self.work)
        self.assertNotIn("private-example", result.stdout + result.stderr)
        return result

    def test_dispensa_varredura_mas_confere_mascaras_existentes(self):
        self.write("_technical/fonte.json", dict(duracao_ms=10000, dimensoes=[1280, 800],
                                                  privacidade=False, rastreamento_facial=False))
        self.write("composition.json", self.comp)
        result = self.check_plan("--referencias", self.work/"inexistente.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("enquadramento fixo", result.stdout)
        self.assertIn("Varredura de referências desativada", result.stdout)
        self.assertIn("blurs[0]", result.stdout)
        self.comp["blurs"][0]["x"] += 1
        self.write("composition.json", self.comp)
        self.assertNotEqual(self.check_plan().returncode, 0)

    def test_mapeia_tempos_sem_alterar_projeto(self):
        def snapshot():
            return {p: p.read_bytes() for p in self.work.rglob("*") if p.is_file()}

        self.comp["blurs"].append(dict(self.comp["blurs"][0], start_ms=1200, end_ms=2700))
        self.write("composition.json", self.comp)
        self.write("decisoes.json", [self.cut, dict(self.cut, inicio_ms=6000, fim_ms=6500)])
        before = snapshot()
        result = self.check_plan()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("00:00:06.000–00:00:06.500 → 00:00:04.000", result.stdout)
        self.assertIn("blurs[0] → 00:00:00.500–00:00:01.500", result.stdout)
        self.assertIn("blurs[1] → removed by cuts", result.stdout)
        self.assertEqual(snapshot(), before)

    def test_distingue_limites_da_fonte_e_da_saida(self):
        for field, rect in [("screen_crop", self.comp["screen_crop"]),
                            ("blurs[0]", self.comp["blurs"][0])]:
            with self.subTest(field=field):
                rect["x"] += 1
                self.write("composition.json", self.comp)
                result = self.check_plan()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(field, result.stderr)
                rect["x"] -= 1

    def test_rejeita_pendencias_e_corte_de_palavra_sem_expor_texto(self):
        self.assertEqual(self.check_plan().returncode, 0)
        for change in ({"decisao": "pendente"}, {"justificativa": " "}, {"inicio_ms": 800}):
            with self.subTest(change=change):
                self.write("decisoes.json", [dict(self.cut, **change)])
                self.assertNotEqual(self.check_plan().returncode, 0)
