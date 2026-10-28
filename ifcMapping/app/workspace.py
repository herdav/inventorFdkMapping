"""
Workspace: welche Projekte die App kennt.  Der Ordner projects/ wird
durchsucht, Projekte von anderswo werden in den Benutzereinstellungen
gemerkt, ebenso die Fenstergeometrie.  Nichts wird von selbst geöffnet.
"""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtCore

from app.project import PROJECTS_DIR, Project, find_projects

MAX_RECENT = 12


class Workspace:
    """Die gemerkten Projekte und die Fenstergeometrie, in QSettings abgelegt."""

    def __init__(self) -> None:
        self.settings = QtCore.QSettings("ifcMapping", "ifcMapping")

    def recent(self) -> list[Path]:
        """Die zuletzt geöffneten Projekte, soweit es sie noch gibt."""
        raw = self.settings.value("recent", [])
        if isinstance(raw, str):
            raw = [raw]
        out = []
        for item in raw or []:
            path = Path(str(item))
            if Project.is_project(path) and path not in out:
                out.append(path)
        return out

    def remember(self, folder: Path) -> None:
        """Setzt ein Projekt an die Spitze der zuletzt geöffneten."""
        folder = Path(folder).resolve()
        items = [p for p in self.recent() if p.resolve() != folder]
        items.insert(0, folder)
        self.settings.setValue("recent", [str(p) for p in items[:MAX_RECENT]])

    def forget(self, folder: Path) -> None:
        """Streicht ein Projekt aus den zuletzt geöffneten."""
        folder = Path(folder).resolve()
        self.settings.setValue("recent", [str(p) for p in self.recent()
                                          if p.resolve() != folder])

    @staticmethod
    def is_scanned(folder: Path) -> bool:
        """True für ein Projekt, das die Suche in projects/ von selbst findet."""
        try:
            return Path(folder).resolve().parent == PROJECTS_DIR.resolve()
        except OSError:
            return False

    def known_projects(self) -> list[Path]:
        """Zuerst projects/, dann die gemerkten von anderswo."""
        out = list(find_projects(PROJECTS_DIR))
        for path in self.recent():
            if path.resolve() not in {p.resolve() for p in out}:
                out.append(path)
        return out

    def geometry(self) -> QtCore.QByteArray | None:
        """Die gespeicherte Fenstergeometrie, oder None."""
        value = self.settings.value("geometry")
        return value if isinstance(value, QtCore.QByteArray) else None

    def set_geometry(self, value: QtCore.QByteArray) -> None:
        """Merkt sich die Fenstergeometrie."""
        self.settings.setValue("geometry", value)
