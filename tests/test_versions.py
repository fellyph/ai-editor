"""Testes de comportamento para editing.versions."""
import os
from pathlib import Path
import tempfile
import unittest

from editing.versions import inventario, relatorio_versoes


def _escrever_bytes(path: Path, tamanho: int, mtime: float | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x00" * tamanho)
    if mtime is not None:
        os.utime(path, (mtime, mtime))


class TestVersions(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_coleta_todos_padroes_e_deduplica_hardlinks(self):
        rev = self.tmp / "rev-01"
        mont = rev / "montagem.mp4"
        hf_mont = rev / "hyperframes" / "montagem.mp4"
        hf_fx = rev / "hyperframes" / "version-with-effects-v2.mp4"
        entrega = rev / "entregas" / "yt" / "final.mp4"
        final = rev / "final.mp4"

        _escrever_bytes(mont, 1024 * 1024)  # 1 MiB
        hf_mont.parent.mkdir(parents=True, exist_ok=True)
        os.link(mont, hf_mont)  # hardlink: mesmo inode, não deve duplicar bytes
        _escrever_bytes(hf_fx, 512 * 1024)  # 0.5 MiB
        _escrever_bytes(entrega, 256 * 1024)  # 0.25 MiB
        _escrever_bytes(final, 256 * 1024)  # 0.25 MiB

        # Diretório oculto, vazio e symlink devem ser ignorados
        _escrever_bytes(self.tmp / ".oculta" / "montagem.mp4", 1024)
        (self.tmp / "vazia").mkdir()
        os.symlink(rev, self.tmp / "rev-link")

        revisoes = inventario(self.tmp)
        self.assertEqual(len(revisoes), 1)
        item = revisoes[0]
        self.assertEqual(item["nome"], "rev-01")
        self.assertEqual(item["caminho"], rev)
        self.assertEqual(set(item["arquivos"]), {mont, hf_mont, hf_fx, entrega, final})
        # 1 MiB (deduplicado) + 0.5 + 0.25 + 0.25 = 2 MiB
        self.assertEqual(item["bytes_total"], 2 * 1024 * 1024)
        self.assertAlmostEqual(item["mib_total"], 2.0, places=4)

    def test_relatorio_versoes_recomendacoes_por_limite(self):
        # 2 revisões -> sem recomendação de remoção
        _escrever_bytes(self.tmp / "rev-a" / "montagem.mp4", 1024 * 1024)
        _escrever_bytes(self.tmp / "rev-b" / "montagem.mp4", 1024 * 1024)
        rel_2 = relatorio_versoes(self.tmp, limite=3)
        self.assertIn("2 video revision(s)", rel_2)
        self.assertNotIn("Deletion requires explicit user approval.", rel_2)

        # 3 revisões -> recomenda remover a mais antiga
        _escrever_bytes(self.tmp / "rev-c" / "montagem.mp4", 1024 * 1024)
        rel_3 = relatorio_versoes(self.tmp, limite=3)
        self.assertIn("3 video revision(s)", rel_3)
        self.assertIn("consider removing the oldest one:", rel_3)
        self.assertIn(str((self.tmp / "rev-a" / "montagem.mp4").resolve()), rel_3)
        self.assertNotIn(str((self.tmp / "rev-c" / "montagem.mp4").resolve()), rel_3)
        self.assertIn("Deletion requires explicit user approval.", rel_3)

        # 5 revisões -> recomenda remover as 2 mais antigas
        _escrever_bytes(self.tmp / "rev-d" / "montagem.mp4", 1024 * 1024)
        _escrever_bytes(self.tmp / "rev-e" / "montagem.mp4", 1024 * 1024)
        rel_5 = relatorio_versoes(self.tmp, limite=3)
        self.assertIn("5 video revision(s)", rel_5)
        self.assertIn(str((self.tmp / "rev-a" / "montagem.mp4").resolve()), rel_5)
        self.assertIn(str((self.tmp / "rev-b" / "montagem.mp4").resolve()), rel_5)
        self.assertNotIn(str((self.tmp / "rev-e" / "montagem.mp4").resolve()), rel_5)

    def test_diretorio_inexistente_lanca_erro(self):
        with self.assertRaises(ValueError):
            inventario(self.tmp / "nao_existe")


if __name__ == "__main__":
    unittest.main()
