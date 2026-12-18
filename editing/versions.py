"""Inventário de revisões de vídeo de uma gravação e recomendação de limpeza."""
import argparse
from itertools import chain
from pathlib import Path

from .paths import DELIVERIES, LEGACY, assembly_roots


def _coletar_videos(revisao: Path) -> list[Path]:
    candidatos = [
        revisao / "montagem.mp4",
        revisao / "final.mp4",
        revisao / "hyperframes" / "montagem.mp4",
    ]
    for folder in (DELIVERIES, LEGACY[DELIVERIES]):
        candidatos.extend(sorted(revisao.glob(f"{folder}/*/final.mp4")))
    candidatos.extend(sorted(revisao.glob("hyperframes/version-with-effects*.mp4")))

    for pattern in ("hyperframes/efeitos-*.mp4", "hyperframes/*.mov", "hyperframes/cache/*.mov",
                    "hyperframes/preview-*/*.mp4", "storyboards/*/*.png", "qc-frames/*/*.png"):
        candidatos.extend(sorted(revisao.glob(pattern)))

    vistos: set[Path] = set()
    arquivos: list[Path] = []
    for p in candidatos:
        if p in vistos:
            continue
        if p.is_file() and not p.is_symlink():
            vistos.add(p)
            arquivos.append(p)
    return arquivos


def _bytes_deduplicados(arquivos: list[Path]) -> int:
    inodes: set[tuple[int, int]] = set()
    total = 0
    for p in arquivos:
        st = p.stat()
        chave = (st.st_dev, st.st_ino)
        if chave not in inodes:
            inodes.add(chave)
            total += st.st_size
    return total


def inventario(pasta: Path) -> list[dict]:
    """Lista revisões de vídeo em `pasta` ordenadas da mais antiga para a mais recente."""
    pasta = Path(pasta)
    roots = assembly_roots(pasta)
    if not roots:
        raise ValueError(f"Diretório de montagens não encontrado: {pasta}")

    revisoes: list[dict] = []
    for rev in chain.from_iterable(root.iterdir() for root in roots):
        if rev.name.startswith(".") or rev.is_symlink() or not rev.is_dir():
            continue
        arquivos = _coletar_videos(rev)
        if not arquivos:
            continue
        stats = [p.stat() for p in arquivos]
        timestamp = min(getattr(st, "st_birthtime", st.st_mtime) for st in stats)
        bytes_total = _bytes_deduplicados(arquivos)
        revisoes.append({
            "nome": rev.name,
            "caminho": rev,
            "timestamp": float(timestamp),
            "arquivos": arquivos,
            "bytes_total": bytes_total,
            "mib_total": bytes_total / (2**20),
        })

    revisoes.sort(key=lambda item: (item["timestamp"], item["nome"]))
    return revisoes


def relatorio_versoes(pasta: Path, limite: int = 3) -> str:
    """Gera relatório legível do inventário de revisões e sugestão de limpeza."""
    if isinstance(limite, bool) or not isinstance(limite, int) or limite < 1:
        raise ValueError("limite deve ser um inteiro >= 1.")
    pasta = Path(pasta)
    revisoes = inventario(pasta)
    folders = ", ".join(map(str, assembly_roots(pasta)))
    linhas = [f"{len(revisoes)} video revision(s) in {folders}"]
    for idx, rev in enumerate(revisoes, 1):
        linhas.append(f"{idx}. {rev['nome']} · {rev['mib_total']:.1f} MiB of video")

    if len(revisoes) >= limite:
        if len(revisoes) == limite:
            linhas.append(
                "To free space for the next revision, consider removing the oldest one:"
            )
            antigas = revisoes[:1]
        else:
            linhas.append(
                f"To keep only the {limite} most recent revisions, "
                "consider removing these older videos:"
            )
            antigas = revisoes[: len(revisoes) - limite]
        for rev in antigas:
            for video in rev["arquivos"]:
                linhas.append(str(video.resolve()))
        linhas.append("Deletion requires explicit user approval.")

    return "\n".join(linhas) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assemblies", type=Path, help="Diretório assemblies da gravação")
    parser.add_argument("--limite", type=int, default=3, help="Limite de revisões mantidas")
    args = parser.parse_args()
    print(relatorio_versoes(args.assemblies, limite=args.limite), end="")


if __name__ == "__main__":
    main()
