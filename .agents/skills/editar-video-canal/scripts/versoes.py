"""Inventaria as revisões entregues de uma gravação e sugere liberação de espaço."""
import argparse
from pathlib import Path


def inventariar(pasta):
    revisoes = []
    for revisao in pasta.iterdir():
        if revisao.name.startswith(".") or revisao.is_symlink() or not revisao.is_dir():
            continue
        videos = [revisao / "montagem.mp4", revisao / "final.mp4"]
        videos.extend(sorted(revisao.glob("entregas/*/final.mp4")))
        videos = [p for p in videos if p.is_file() and not p.is_symlink()]
        if videos:
            data = min(getattr(p.stat(), "st_birthtime", p.stat().st_mtime) for p in videos)
            revisoes.append((data, revisao, videos))
    return sorted(revisoes, key=lambda item: (item[0], item[1].name))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("montagens", type=Path, help="Diretório de montagens desta gravação")
    pasta = parser.parse_args().montagens
    if not pasta.is_dir():
        parser.error("Indique um diretório de montagens existente.")
    revisoes = inventariar(pasta)
    print(f"{len(revisoes)} revisões de vídeo em {pasta}")
    for numero, (_, revisao, videos) in enumerate(revisoes, 1):
        mib = sum(p.stat().st_size for p in videos) / 2**20
        print(f"{numero}. {revisao.name} · {mib:.1f} MiB de vídeo")
    if len(revisoes) >= 3:
        if len(revisoes) == 3:
            print("Para abrir espaço para a próxima revisão, considere a mais antiga.")
        else:
            print("Para manter as três revisões mais recentes, considere excluir estes vídeos antigos.")
        for _, _, videos in revisoes[:max(1, len(revisoes) - 3)]:
            for video in videos:
                print(video.resolve())
        print("A exclusão depende da escolha explícita do usuário.")


if __name__ == "__main__":
    main()
