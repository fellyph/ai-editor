"""Inventories delivered video revisions for a recording and suggests space cleanup."""
import argparse
from pathlib import Path


def inventory(folder: Path):
    revisions = []
    for revision in folder.iterdir():
        if revision.name.startswith(".") or revision.is_symlink() or not revision.is_dir():
            continue
        videos = [revision / "montagem.mp4", revision / "final.mp4"]
        videos.extend(sorted(revision.glob("entregas/*/final.mp4")))
        videos = [p for p in videos if p.is_file() and not p.is_symlink()]
        if videos:
            timestamp = min(getattr(p.stat(), "st_birthtime", p.stat().st_mtime) for p in videos)
            revisions.append((timestamp, revision, videos))
    return sorted(revisions, key=lambda item: (item[0], item[1].name))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("montagens", type=Path, help="Montagens directory for this recording")
    folder = parser.parse_args().montagens
    if not folder.is_dir():
        parser.error("Provide an existing montagens directory.")
    revisions = inventory(folder)
    print(f"{len(revisions)} video revision(s) in {folder}")
    for index, (_, revision, videos) in enumerate(revisions, 1):
        mib = sum(p.stat().st_size for p in videos) / 2**20
        print(f"{index}. {revision.name} · {mib:.1f} MiB of video")
    if len(revisions) >= 3:
        if len(revisions) == 3:
            print("To free space for the next revision, consider removing the oldest one:")
        else:
            print("To keep only the three most recent revisions, consider removing these older videos:")
        for _, _, videos in revisions[:max(1, len(revisions) - 3)]:
            for video in videos:
                print(video.resolve())
        print("Deletion requires explicit user approval.")


if __name__ == "__main__":
    main()
