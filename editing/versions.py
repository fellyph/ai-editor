"""Inventário de revisões de vídeo de uma gravação e recomendação de limpeza."""
import argparse
from itertools import chain
from pathlib import Path

from .cleanup import EntregaPendente, conferir_limpeza
from .paths import ASSEMBLIES, DELIVERIES, LEGACY, assembly_roots


def _arquivos(pasta: Path, padrao: str):
    """Visite um nível por vez para nunca enumerar o destino de um link."""
    nome, _, restante = padrao.partition("/")
    for path in pasta.glob(nome):
        if path.name.startswith(".") or path.is_symlink():
            continue
        if restante and path.is_dir():
            yield from _arquivos(path, restante)
        elif not restante and path.is_file():
            yield path


def _coletar_videos(revisao: Path) -> list[Path]:
    padroes = (
        "montagem.mp4", "final.mp4", f"{DELIVERIES}/*/final.mp4", f"{LEGACY[DELIVERIES]}/*/final.mp4",
        "hyperframes/montagem.mp4", "hyperframes/version-with-effects*.mp4",
        "hyperframes/versao-com-efeitos*.mp4",
        "hyperframes/efeitos-*.mp4", "hyperframes/*.mov", "hyperframes/cache/*.mov",
        "hyperframes/preview-*/*.mp4", "storyboards/*/*.png", "qc-frames/*/*.png",
    )
    return sorted({p for padrao in padroes for p in _arquivos(revisao, padrao)})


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


def _relatorio_limpeza(montagens: list[Path]) -> list[str]:
    linhas = ["Post-export checks (read-only)"]
    candidatos = {}
    for montagem in montagens:
        try:
            status, arquivos = conferir_limpeza(montagem)
            candidatos.update(arquivos)
        except EntregaPendente as exc:
            status = str(exc)
        except (OSError, KeyError, TypeError, ValueError, AttributeError):
            status = "incomplete or unreadable records"
        linhas.append(f"- {montagem.parent.name}/{montagem.name} · {status}")
    if candidatos:
        linhas.append(f"Regenerable files · {sum(candidatos.values()) / 2**20:.1f} MiB recoverable")
        for path, tamanho in candidatos.items():
            linhas.append(f"- {path.resolve()} · {tamanho / 2**20:.1f} MiB")
        linhas.append("Removing a QC frame folder breaks review links until it is regenerated. "
                      "Deletion requires explicit user approval.")
    else:
        linhas.append("No cleanup candidates.")
    return linhas


def relatorio_pos_entrega(montagem: Path) -> str:
    """Uma falha de inventário após a publicação não invalida a entrega."""
    try:
        if montagem.parent.name in (ASSEMBLIES, LEGACY[ASSEMBLIES]):
            return relatorio_versoes(montagem.parent)
        # A API também aceita montagens isoladas. Não examine pastas vizinhas.
        return "\n".join(_relatorio_limpeza([montagem])) + "\n"
    except (OSError, ValueError):
        return "Could not check disk usage. No cleanup candidates.\n"


def relatorio_versoes(pasta: Path, limite: int = 3) -> str:
    """Gera relatório legível do inventário de revisões e sugestão de limpeza."""
    if isinstance(limite, bool) or not isinstance(limite, int) or limite < 1:
        raise ValueError("limite deve ser um inteiro >= 1.")
    pasta = Path(pasta)
    revisoes = inventario(pasta)
    folders = ", ".join(map(str, assembly_roots(pasta)))
    linhas = [f"{len(revisoes)} video revision(s) in {folders}"]
    for idx, rev in enumerate(revisoes, 1):
        linhas.append(f"{idx}. {rev['nome']} · {rev['mib_total']:.1f} MiB of media")

    if len(revisoes) >= limite and len(revisoes) > 1:
        antigas = revisoes[:max(1, len(revisoes) - limite)]
        linhas.append("Older revisions to review · " + ", ".join(r["nome"] for r in antigas))
    linhas.extend(_relatorio_limpeza([rev["caminho"] for rev in revisoes]))

    return "\n".join(linhas) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assemblies", type=Path, help="Diretório assemblies da gravação")
    parser.add_argument("--limite", type=int, default=3, help="Limiar para o aviso de revisões antigas")
    args = parser.parse_args()
    print(relatorio_versoes(args.assemblies, limite=args.limite), end="")


if __name__ == "__main__":
    main()
