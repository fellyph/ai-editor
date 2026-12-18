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

    def test_conta_camada_4k_e_cache_sem_duplicar_hardlinks(self):
        hf = self.tmp / "rev" / "hyperframes"
        _escrever_bytes(hf / "graphics-4k.mov", 42)
        _escrever_bytes(hf / "cache" / "beat.mov", 20)
        os.link(hf / "graphics-4k.mov", hf / "cache" / "layer.mov")
        self.assertEqual(inventario(self.tmp)[0]["bytes_total"], 62)

    def test_inventario_misto_preserva_revisoes_antigas(self):
        older = self.tmp / "montagens" / "old"
        newer = self.tmp / "assemblies" / "new"
        _escrever_bytes(older / "entregas" / "one" / "final.mp4", 17)
        self.assertEqual(inventario(newer.parent)[0]["caminho"], older)
        _escrever_bytes(older / "deliveries" / "two" / "final.mp4", 13)
        _escrever_bytes(newer / "deliveries" / "three" / "final.mp4", 42)
        for root in (older.parent, newer.parent):
            sizes = {r["caminho"]: r["bytes_total"] for r in inventario(root)}
            self.assertEqual(sizes, {older: 30, newer: 42})


if __name__ == "__main__":
    unittest.main()
