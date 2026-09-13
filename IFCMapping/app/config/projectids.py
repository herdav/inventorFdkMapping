"""
The IDS step 3 checks against.  By default the one the configuration in
force names (simulation.ids of the variant, or of the project's copy of
it); a project may choose another IDS, change one or write a new one.
Those files live under config/ids/, project.json names the one in force
(`ids`), and they go with every snapshot.  A file under variants/ is never
written: to change the default IDS, it is copied into the project first.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from app.project import Project, slug

SUFFIX = ".ids"


def inside(project: Project, path: Path) -> bool:
    """Whether a file belongs to the project, and so may be written here."""
    try:
        return Path(path).resolve().is_relative_to(project.folder.resolve())
    except (OSError, ValueError):
        return False


def relative(project: Project, path: Path) -> str:
    """The path as the project names it, config/ids/x.ids; the full path
    for a file outside."""
    try:
        return Path(path).resolve().relative_to(project.folder.resolve()).as_posix()
    except ValueError:
        return str(path)


def free_target(folder: Path, name: str, content: bytes | None = None) -> Path:
    """folder/name, or name-2, name-3 … while a different file has that
    name.  A file with the same content is taken as it is."""
    stem, suffix = Path(name).stem, Path(name).suffix
    target, n = folder / name, 2
    while target.exists() and (content is None or target.read_bytes() != content):
        target = folder / f"{stem}-{n}{suffix}"
        n += 1
    return target


def use(project: Project, path: Path | None) -> Path | None:
    """Puts an IDS in force for step 3 and returns where it is.  A file
    from outside the project is copied into config/ids/ first; None goes
    back to the IDS of the configuration.  The caller saves the project."""
    if path is None:
        project.ids = None
        project.touch()
        return project.ids_in_force()
    path = Path(path)
    if not inside(project, path):
        target = free_target(project.ids_dir, path.name, path.read_bytes())
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
        path = target
    project.ids = relative(project, path)
    project.touch()
    return path


def create(project: Project, title: str, text: str) -> Path:
    """Writes a new IDS under config/ids/, named after its title, and puts
    it in force."""
    target = free_target(project.ids_dir, slug(title) + SUFFIX)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return use(project, target)


def describe(project: Project, path: Path | None) -> str:
    """Where the IDS in force comes from, in a few words."""
    if project.ids:
        return "eigene des Projekts"
    if path is not None and inside(project, path):
        return "aus der eigenen Konfiguration"
    return "Vorgabe der Variante"
