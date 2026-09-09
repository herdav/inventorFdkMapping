"""
Workspace: which projects the app knows.  The projects/ folder is scanned,
projects opened from elsewhere are remembered in the user's settings, as
is the window geometry.  Nothing is opened by itself.
"""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtCore

from app.project import PROJECTS_DIR, Project, find_projects

MAX_RECENT = 12


class Workspace:

    def __init__(self) -> None:
        self.settings = QtCore.QSettings("IFCMapping", "IFCMapping")

    def recent(self) -> list[Path]:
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
        folder = Path(folder).resolve()
        items = [p for p in self.recent() if p.resolve() != folder]
        items.insert(0, folder)
        self.settings.setValue("recent", [str(p) for p in items[:MAX_RECENT]])

    def forget(self, folder: Path) -> None:
        folder = Path(folder).resolve()
        self.settings.setValue("recent", [str(p) for p in self.recent()
                                          if p.resolve() != folder])

    @staticmethod
    def is_scanned(folder: Path) -> bool:
        """True for a project the scan of projects/ finds by itself."""
        try:
            return Path(folder).resolve().parent == PROJECTS_DIR.resolve()
        except OSError:
            return False

    def known_projects(self) -> list[Path]:
        """projects/ first, then the remembered ones from elsewhere."""
        out = list(find_projects(PROJECTS_DIR))
        for path in self.recent():
            if path.resolve() not in {p.resolve() for p in out}:
                out.append(path)
        return out

    def geometry(self) -> QtCore.QByteArray | None:
        value = self.settings.value("geometry")
        return value if isinstance(value, QtCore.QByteArray) else None

    def set_geometry(self, value: QtCore.QByteArray) -> None:
        self.settings.setValue("geometry", value)
