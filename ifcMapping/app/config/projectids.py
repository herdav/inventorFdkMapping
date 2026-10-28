"""
Die IDS, gegen die Schritt 3 prüft.  Vorgegeben ist die, die die geltende
Konfiguration nennt (simulation.ids der Variante oder der Kopie des
Projekts); ein Projekt kann eine andere IDS wählen, eine ändern oder eine
neue schreiben.  Diese Dateien liegen unter config/ids/, project.json nennt
die geltende (`ids`), und sie gehen mit jedem Stand mit.  Eine Datei unter
variants/ wird nie geschrieben: Um die Vorgabe-IDS zu ändern, wird sie zuerst
ins Projekt kopiert.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from app.project import Project, slug

SUFFIX = ".ids"


def inside(project: Project, path: Path) -> bool:
    """Ob eine Datei zum Projekt gehört und darum hier geschrieben werden darf."""
    try:
        return Path(path).resolve().is_relative_to(project.folder.resolve())
    except (OSError, ValueError):
        return False


def relative(project: Project, path: Path) -> str:
    """Der Pfad, wie das Projekt ihn nennt, config/ids/x.ids; der volle Pfad für
    eine Datei ausserhalb."""
    try:
        return Path(path).resolve().relative_to(project.folder.resolve()).as_posix()
    except ValueError:
        return str(path)


def free_target(folder: Path, name: str, content: bytes | None = None) -> Path:
    """folder/name, oder name-2, name-3 …, solange eine andere Datei so heisst.
    Eine Datei mit gleichem Inhalt wird genommen, wie sie ist."""
    stem, suffix = Path(name).stem, Path(name).suffix
    target, n = folder / name, 2
    while target.exists() and (content is None or target.read_bytes() != content):
        target = folder / f"{stem}-{n}{suffix}"
        n += 1
    return target


def use(project: Project, path: Path | None) -> Path | None:
    """Setzt eine IDS für Schritt 3 in Kraft und gibt zurück, wo sie liegt.  Eine
    Datei von ausserhalb des Projekts wird zuerst nach config/ids/ kopiert; None
    geht zurück auf die IDS der Konfiguration.  Der Aufrufer speichert das Projekt."""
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
    """Schreibt eine neue IDS unter config/ids/, nach ihrem Titel benannt, und
    setzt sie in Kraft."""
    target = free_target(project.ids_dir, slug(title) + SUFFIX)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return use(project, target)


def describe(project: Project, path: Path | None) -> str:
    """Woher die geltende IDS kommt, in wenigen Worten."""
    if project.ids:
        return "eigene des Projekts"
    if path is not None and inside(project, path):
        return "aus der eigenen Konfiguration"
    return "Vorgabe der Variante"
