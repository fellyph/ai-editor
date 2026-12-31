#!/usr/bin/env python3
"""List reusable channel artwork before a project exists. Never write media or settings."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from editing.media import ler, sondar
from editing.transitions import EFEITOS


def status(path, duration_ms=None):
    if path.is_symlink():
        return "conferir link simbólico"
    if not path.is_file():
        return "ausente"
    try:
        video = next(s for s in sondar(path)["streams"] if s["codec_type"] == "video")
        if not video["pix_fmt"].startswith(("yuva", "rgba", "gbrap", "argb", "bgra")):
            return "sem canal alfa"
        if duration_ms and round(float(video["duration"])*1000) != duration_ms:
            return f"conferir duração (esperada {duration_ms} ms)"
    except (StopIteration, KeyError, ValueError, OSError):
        return "verificação inconclusiva"
    return "disponível"


def inventory(root, formats, comp):
    assets = root/"assets"
    if any(p.is_file() and p.suffix.lower() in {".css", ".md", ".html", ".json"}
           for p in (assets/"design-system").rglob("*")):
        yield "Design system · conferir identidade · assets/design-system/"
    else:
        yield "Design system · ausente"
    for profile in sorted((assets/"branding").glob("*.json")):
        yield f"Perfil do canal · {profile.relative_to(root)}"

    signature = comp.get("signature") or {}
    if not signature.get("enabled", True):
        yield "Label de abertura · desativado"
    else:
        labels = {p for pattern in ("channel-signature-*.mov", "label*.mov", "labels/*.mov")
                  for p in (root/"assets").glob(pattern)}
        if signature.get("path"):
            labels.add(root/signature["path"])
        if not labels:
            yield "Label de abertura · ausente"
        for path in sorted(labels):
            name = path.relative_to(root) if path.is_relative_to(root) else path
            yield f"Label de abertura · {status(path)} · {name}"

    if not (comp.get("channel_transitions") or {}).get("enabled", True):
        yield "Transições · desativadas"
        return
    for aspect in formats:
        for effect, (prefix, duration) in EFEITOS.items():
            path = Path("assets/transitions")/aspect/f"{prefix}-{aspect}.mov"
            yield f"Transição {effect} · {status(root/path, duration)} · {path}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", choices=("16x9", "9x16"), help="Default: check both formats")
    parser.add_argument("--composition", type=Path, help="Existing composition.json, if any")
    args = parser.parse_args()
    comp = ler(args.composition) if args.composition else {}
    formats = [args.format] if args.format else ["16x9", "9x16"]
    for row in inventory(ROOT, formats, comp):
        print(row)
