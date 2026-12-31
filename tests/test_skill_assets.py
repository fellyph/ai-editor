"""Inventário local da skill, sem depender de mídia do canal."""
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1]/".agents/skills/edit-channel-video/scripts/check_assets.py"


class RecursosDoCanal(unittest.TestCase):
    def test_inventario_sem_biblioteca_e_com_identidade_local(self):
        with patch.object(sys, "path", sys.path.copy()):
            inventory = runpy.run_path(str(SCRIPT))["inventory"]
        with tempfile.TemporaryDirectory() as nome:
            raiz = Path(nome)
            linhas = list(inventory(raiz, ["9x16"], {}))
            self.assertIn("Design system · ausente", linhas)
            self.assertIn("Label de abertura · ausente", linhas)
            self.assertEqual(len([s for s in linhas if "ausente · assets/transitions/9x16/" in s]), 4)
            self.assertEqual(list(raiz.iterdir()), [])

            guia = raiz/"assets/design-system/demo/README.md"
            perfil = raiz/"assets/branding/demo.json"
            for arquivo in (guia, perfil):
                arquivo.parent.mkdir(parents=True)
                arquivo.write_text("conteúdo privado")
            comp = dict(signature=dict(enabled=False), channel_transitions=dict(enabled=False))
            texto = "\n".join(inventory(raiz, ["16x9"], comp))
            self.assertIn("assets/design-system/", texto)
            self.assertIn("assets/branding/demo.json", texto)
            self.assertIn("Transições · desativadas", texto)
            self.assertIn("Label de abertura · desativado", texto)
            self.assertNotIn("conteúdo privado", texto)
