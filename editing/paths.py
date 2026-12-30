"""English output folders with read support for existing projects."""
from pathlib import Path

TECHNICAL = "_technical"
ASSEMBLIES = "assemblies"
DELIVERIES = "deliveries"
LEGACY = {TECHNICAL: "_tecnico", ASSEMBLIES: "montagens", DELIVERIES: "entregas"}


def validate_new_work_dir(path: Path, root: Path) -> None:
    """Keep new in-repository analyses in their own project. Legacy reads are unaffected."""
    requested = path.absolute()
    repo = root.resolve()
    target = requested.resolve()
    # Locate the repository even when invoked through an alias. Keep the requested
    # project and work subtree so a symlink cannot turn them into an external output.
    for base in reversed(requested.parents):
        if base.resolve() == repo:
            parts = requested.relative_to(base).parts
            if parts[0] != "..":
                break
    else:
        if not target.is_relative_to(repo):
            return
        parts = target.relative_to(repo).parts

    if (len(parts) >= 3 and parts[0] == "projects" and parts[2] == "work"
            and ".." not in parts and "raw" not in parts[3:]):
        projects = repo / "projects"
        project = (projects / parts[1]).resolve()
        work = project / "work"
        # A legacy slug may point to a renamed sibling, never to a different tree.
        if (project.parent == projects and target.is_relative_to(work)
                and "raw" not in target.relative_to(work).parts):
            return
    raise ValueError("Neste repositório, use projects/<slug>/work ou uma subpasta para a análise.")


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
        return [path] if path.is_dir() and not path.is_symlink() else []
    candidates = (path.with_name(name) for name in names)
    return [root for root in candidates if root.is_dir() and not root.is_symlink()]
