"""English output folders with read support for existing projects."""
from pathlib import Path

TECHNICAL = "_technical"
ASSEMBLIES = "assemblies"
DELIVERIES = "deliveries"
LEGACY = {TECHNICAL: "_tecnico", ASSEMBLIES: "montagens", DELIVERIES: "entregas"}


def technical_dir(work: Path) -> Path:
    current = work / TECHNICAL
    legacy = work / LEGACY[TECHNICAL]
    return legacy if not current.exists() and legacy.is_dir() else current


def new_revision(parent: Path, folder: str, code: str) -> Path:
    """Keep approved exports unique even when the previous build used a legacy name."""
    for name in (folder, LEGACY[folder]):
        path = parent / name / code
        if path.exists():
            raise ValueError(f"Esta versão já existe em {path}.")
    return parent / folder / code


def assembly_roots(path: Path) -> list[Path]:
    names = (ASSEMBLIES, LEGACY[ASSEMBLIES])
    if path.name not in names:
        return [path] if path.is_dir() else []
    candidates = (path.with_name(name) for name in names)
    return [root for root in candidates if root.is_dir() and not root.is_symlink()]
