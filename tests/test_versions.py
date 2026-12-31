"""Testes de comportamento para editing.versions."""
import os
from pathlib import Path
import tempfile
import unittest

from editing.media import assinatura, ler, salvar
from editing.plan import revisao
from editing.quality import chave_quadros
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
        hf_legado = rev / "hyperframes" / "versao-com-efeitos.mp4"
        entrega = rev / "entregas" / "yt" / "final.mp4"
        final = rev / "final.mp4"

        _escrever_bytes(mont, 1024 * 1024)  # 1 MiB
        hf_mont.parent.mkdir(parents=True, exist_ok=True)
        os.link(mont, hf_mont)  # hardlink: mesmo inode, não deve duplicar bytes
        _escrever_bytes(hf_fx, 512 * 1024)  # 0.5 MiB
        os.link(hf_fx, hf_legado)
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
        self.assertEqual(set(item["arquivos"]), {mont, hf_mont, hf_fx, hf_legado, entrega, final})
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

        # A idade serve para priorizar revisões, nunca para liberar mídias.
        _escrever_bytes(self.tmp / "rev-c" / "montagem.mp4", 1024 * 1024)
        rel_3 = relatorio_versoes(self.tmp, limite=3)
        self.assertIn("3 video revision(s)", rel_3)
        self.assertIn("Older revisions to review · rev-a\n", rel_3)
        self.assertNotIn("montagem.mp4", rel_3)
        self.assertIn("No cleanup candidates.", rel_3)

        # 5 revisões -> alerta sobre as 2 mais antigas
        _escrever_bytes(self.tmp / "rev-d" / "montagem.mp4", 1024 * 1024)
        _escrever_bytes(self.tmp / "rev-e" / "montagem.mp4", 1024 * 1024)
        rel_5 = relatorio_versoes(self.tmp, limite=3)
        self.assertIn("5 video revision(s)", rel_5)
        self.assertIn("Older revisions to review · rev-a, rev-b\n", rel_5)
        self.assertNotIn("montagem.mp4", rel_5)

    def test_nao_segue_links_de_pastas_intermediarias(self):
        rev = self.tmp/"assemblies"/"rev"
        _escrever_bytes(rev/"montagem.mp4", 1)
        _escrever_bytes(self.tmp/"external"/"cache"/"layer.mov", 42)
        _escrever_bytes(self.tmp/"external"/"output"/"final.mp4", 42)
        for pasta in ("hyperframes", "deliveries"):
            (rev/pasta).symlink_to(self.tmp/"external", target_is_directory=True)
        self.assertEqual(inventario(rev.parent)[0]["bytes_total"], 1)
        rel = relatorio_versoes(rev.parent, limite=1)
        self.assertNotIn("Older revisions", rel)
        self.assertNotIn("external", rel)
        self.assertIn("No cleanup candidates.", rel)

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


class TestPostExport(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.work = root/"work"
        self.rev = self.work/"assemblies"/"abc"
        self.delivery = self.rev/"deliveries"/"one"
        self.raw = root/"raw"/"screen.mp4"
        _escrever_bytes(self.raw, 123)
        fonte = dict(fonte=str(self.raw), sha256=assinatura(self.raw))
        self.proxy = self.work/"_technical"/f"review-{revisao(fonte)}.mp4"
        _escrever_bytes(self.proxy, 2**20)
        salvar(self.proxy.parent/"fonte.json", fonte)
        _escrever_bytes(self.rev/"montagem.mp4", 9)
        _escrever_bytes(self.rev/"hyperframes/cache/layer.mov", 17)
        _escrever_bytes(self.rev/"storyboards/board/0.png", 13)
        reg = dict(fonte=fonte, revisao="abc", sha256_montagem=assinatura(self.rev/"montagem.mp4"),
                   legendas=[])
        salvar(self.rev/"registro.json", reg)
        _escrever_bytes(self.delivery/"final.mp4", 22)
        _escrever_bytes(self.delivery/"legendas.srt", 0)
        (self.delivery/"legendas.vtt").write_text("WEBVTT\n")
        (self.delivery/"qualidade.md").write_text(
            "## Revisão da entrega\n\nVídeo e áudio conferidos.\n\n"
            "### Verificação independente\n\nO revisor independente conferiu as amostras.\n")
        video = assinatura(self.delivery/"final.mp4")
        self.receipt = self.delivery/"delivery.json"
        salvar(self.receipt, dict(revisao="abc", sha256_montagem=reg["sha256_montagem"],
                                  sha256_video=video, legendas={
                                      n: assinatura(self.delivery/n) for n in ("legendas.srt", "legendas.vtt")}))
        frames = [dict(frame=0, ms=0, motivos=["Início"], png="0001.png")]
        self.frames = self.rev/"qc-frames"/chave_quadros(video, "abc", frames)
        _escrever_bytes(self.frames/"0001.png", 2**20)
        salvar(self.frames/"frames.json", dict(sha256_video=video, revisao="abc", frames=frames,
                                             sha256_png={"0001.png": assinatura(self.frames/"0001.png")}))

    def report(self):
        return relatorio_versoes(self.rev.parent)

    def test_sugere_so_pacotes_regeneraveis_antes_do_limite_sem_excluir(self):
        for i in range(2):
            rel = self.report()
            self.assertIn("2.0 MiB recoverable", rel)
            self.assertIn(str(self.proxy.resolve()), rel)
            self.assertIn(str(self.frames.resolve()), rel)
            self.assertIn("Deletion requires explicit user approval.", rel)
            for nome in ("final.mp4", "montagem.mp4", "layer.mov", "screen.mp4",
                         "0001.png", "storyboards", "registro.json"):
                self.assertNotIn(nome, rel)
            self.assertTrue((self.frames/"0001.png").exists())
            self.assertTrue((self.delivery/"final.mp4").exists())

    def test_entregas_incompletas_ou_alteradas_bloqueiam_sugestoes(self):
        for arquivo in (self.delivery/"final.mp4", self.delivery/"legendas.srt",
                        self.delivery/"legendas.vtt", self.rev/"montagem.mp4", self.receipt,
                        self.delivery/"qualidade.md", self.rev/"registro.json"):
            with self.subTest(arquivo=arquivo):
                original = arquivo.read_bytes()
                arquivo.write_bytes(b"alterado")
                self.assertIn("No cleanup candidates.", self.report())
                arquivo.write_bytes(original)
        (self.rev/"entregas"/"two").mkdir(parents=True)
        self.assertIn("No cleanup candidates.", self.report())

    def test_exige_revisao_manual_e_recibo_da_mesma_montagem(self):
        qc = self.delivery/"qualidade.md"
        revisado = qc.read_text()
        for incompleto in ("", "- [x] Outra tarefa", "## Revisão da entrega\n\n### Verificação independente\n",
                           revisado + "Revisão de áudio pendente.\n",
                           revisado + "- [ ] Ouvir emendas.\n"):
            qc.write_text(incompleto)
            self.assertIn("manual QC pending", self.report())
            self.assertIn("No cleanup candidates.", self.report())
        qc.write_text(revisado)
        dados = ler(self.receipt)
        for campo in ("revisao", "sha256_montagem"):
            salvar(self.receipt, {**dados, campo: "outra"})
            self.assertIn("No cleanup candidates.", self.report())
        dados.pop("sha256_montagem")
        salvar(self.receipt, dados)
        self.assertIn("No cleanup candidates.", self.report())
        self.receipt.rename(self.delivery/"exportacao-4k.json")
        self.delivery.parent.rename(self.rev/"entregas")
        self.rev.parent.rename(self.work/"montagens")
        (self.work/"_technical").rename(self.work/"_tecnico")
        self.assertIn("2.0 MiB recoverable", self.report())

    def test_protege_arquivos_compartilhados_e_pacotes_com_extras_ou_alteracoes(self):
        os.link(self.proxy, self.work/"retained.mp4")
        estranho = self.frames/"notes.md"
        estranho.write_text("Manter")
        self.assertIn("No cleanup candidates.", self.report())
        estranho.rename(self.work/"notes.md")
        png = self.frames/"0001.png"
        png.write_bytes(b"alterado")
        self.assertIn("No cleanup candidates.", self.report())
        png.rename(self.work/"outside.png")
        png.symlink_to(self.work/"outside.png")
        self.assertIn("No cleanup candidates.", self.report())

    def test_fonte_ausente_protege_previa_e_mantem_so_quadros_recriaveis(self):
        self.raw.rename(self.raw.with_suffix(".offline"))
        rel = self.report()
        self.assertIn("review proxy retained", rel)
        self.assertNotIn(self.proxy.name, rel)
        self.assertIn(str(self.frames.resolve()), rel)
        self.assertIn("1.0 MiB recoverable", rel)
        self.assertTrue(self.proxy.is_file())

    def test_protege_proxy_se_a_analise_ou_a_fonte_mudar(self):
        fonte = self.proxy.parent/"fonte.json"
        dados = ler(fonte)
        salvar(fonte, dict(dados, audio=1))
        self.assertNotIn(self.proxy.name, self.report())
        salvar(fonte, dados)
        self.raw.write_bytes(b"nova fonte")
        self.assertNotIn(self.proxy.name, self.report())


if __name__ == "__main__":
    unittest.main()
