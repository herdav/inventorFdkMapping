"""
StartPage: was die App tut, als Ablaufdiagramm, und die Projekte, die sie
kennt.  Das Fenster ist zweigeteilt: oben das Ablaufdiagramm, unten die
Projekte auf eigenem Grund.
"""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from app.flow import FlowDiagram
from app.project import PROJECTS_DIR, STATUS_WORDS, STEPS, Project
from app.widgets import Header
from app.workspace import Workspace
from common.theme import COLOURS, STATUS_COLOURS
from common.widgets import heading, muted


def short_path(folder: Path) -> str:
    """projects/<name> für den eigenen Ordner der App, sonst der volle Pfad."""
    try:
        return "projects/" + folder.resolve().relative_to(PROJECTS_DIR.resolve()).as_posix()
    except ValueError:
        return str(folder)


class StartPage(QtWidgets.QWidget):
    """Die Startseite; meldet, welches Projekt geöffnet, gelöscht oder neu angelegt werden soll."""

    open_requested = QtCore.Signal(object)     # Path
    delete_requested = QtCore.Signal(object)   # Path, das Fenster schliesst und löscht
    new_requested = QtCore.Signal()
    browse_requested = QtCore.Signal()

    def __init__(self, workspace: Workspace) -> None:
        super().__init__()
        self.workspace = workspace
        self._build()

    def _build(self) -> None:
        """Oben Kopf und Ablaufdiagramm, unten die Projektliste mit ihren Knöpfen."""
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        top = QtWidgets.QWidget()
        column = QtWidgets.QVBoxLayout(top)
        column.setContentsMargins(24, 16, 24, 18)
        column.setSpacing(12)
        column.addWidget(Header("IFCMapping"))
        self.flow = FlowDiagram()
        column.addWidget(self.flow)
        layout.addWidget(top)

        line = QtWidgets.QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background: {COLOURS['border']};")
        layout.addWidget(line)

        bottom = QtWidgets.QFrame()
        bottom.setObjectName("zone")
        column = QtWidgets.QVBoxLayout(bottom)
        column.setContentsMargins(24, 14, 24, 14)
        column.setSpacing(12)
        head = QtWidgets.QHBoxLayout()
        head.addWidget(heading("Projekte"), 1)
        new_button = QtWidgets.QPushButton("Neues Projekt …")
        new_button.setObjectName("run")
        new_button.clicked.connect(self.new_requested.emit)
        head.addWidget(new_button)
        browse_button = QtWidgets.QPushButton("Ordner öffnen …")
        browse_button.clicked.connect(self.browse_requested.emit)
        head.addWidget(browse_button)
        column.addLayout(head)

        self.list = QtWidgets.QListWidget()
        self.list.setAlternatingRowColors(True)
        self.list.itemDoubleClicked.connect(lambda item: self._open(item))
        self.list.itemSelectionChanged.connect(self._update_buttons)
        column.addWidget(self.list, 1)

        row = QtWidgets.QHBoxLayout()
        row.addWidget(muted("Projekte unter projects/ erscheinen von selbst, andere über „Ordner öffnen“. "
                            "Die Vorgaben unter variants/ verändert die App nie; ein Projekt passt "
                            "sie in einer eigenen Kopie an."), 1)
        self.forget_button = QtWidgets.QPushButton("Aus der Liste entfernen")
        self.forget_button.setObjectName("small")
        self.forget_button.clicked.connect(self._forget)
        row.addWidget(self.forget_button)
        self.delete_button = QtWidgets.QPushButton("Projekt löschen …")
        self.delete_button.setObjectName("small")
        self.delete_button.setToolTip("Den Projektordner mit allem darin löschen")
        self.delete_button.clicked.connect(self._delete)
        row.addWidget(self.delete_button)
        self.open_button = QtWidgets.QPushButton("Öffnen")
        self.open_button.setObjectName("run")
        self.open_button.clicked.connect(lambda: self._open(self.list.currentItem()))
        row.addWidget(self.open_button)
        column.addLayout(row)
        layout.addWidget(bottom, 1)
        self._update_buttons()

    def refresh(self) -> None:
        """Füllt die Projektliste neu: Name, Schrittstatus, Konfiguration und Ordner."""
        self.list.clear()
        for folder in self.workspace.known_projects():
            try:
                project = Project.load(folder)
            except Exception:                            # noqa: BLE001
                continue
            item = QtWidgets.QListWidgetItem()
            item.setData(QtCore.Qt.ItemDataRole.UserRole, str(folder))
            states = " · ".join(
                f"{i} {STATUS_WORDS[project.status_of(s)]}" for i, s in enumerate(STEPS, 1))
            try:
                variant_name = project.load_variant().name
            except Exception:                        # noqa: BLE001
                variant_name = project.variant
            config = (f"eigene Konfiguration, aus {variant_name}" if project.has_own_variant
                      else f"Vorgabe {variant_name}")
            item.setText(f"{project.name}\n{states} · {config} · {short_path(Path(folder))}")
            item.setToolTip(f"{folder}\nzuletzt geändert {project.modified}")
            done = sum(1 for s in STEPS if project.status_of(s) == "done")
            colour = STATUS_COLOURS["done"] if done == len(STEPS) else COLOURS["text"]
            item.setForeground(QtGui.QColor(colour))
            self.list.addItem(item)
        self._update_buttons()

    def current_folder(self) -> Path | None:
        """Der Ordner des gewählten Projekts, oder None."""
        item = self.list.currentItem()
        return Path(item.data(QtCore.Qt.ItemDataRole.UserRole)) if item else None

    def _update_buttons(self) -> None:
        """Ein Projekt unter projects/ findet die Suche jedes Mal, darum lässt es sich
        nur löschen, nicht vergessen; eines von anderswo kann aus der Liste genommen
        werden."""
        folder = self.current_folder()
        has = folder is not None
        self.open_button.setEnabled(has)
        self.delete_button.setEnabled(has)
        scanned = has and self.workspace.is_scanned(folder)
        self.forget_button.setEnabled(has and not scanned)
        self.forget_button.setToolTip(
            "Liegt unter projects/ und erscheint darum immer; zum Entfernen löschen"
            if scanned else "Nur aus der Liste nehmen, der Ordner bleibt")

    def _open(self, item: QtWidgets.QListWidgetItem | None) -> None:
        """Verlangt das Öffnen des Projekts dieser Zeile."""
        if item is None:
            return
        self.open_requested.emit(Path(item.data(QtCore.Qt.ItemDataRole.UserRole)))

    def _forget(self) -> None:
        """Nimmt das gewählte Projekt aus der Liste, der Ordner bleibt."""
        folder = self.current_folder()
        if folder is None:
            return
        self.workspace.forget(folder)
        self.refresh()

    def _delete(self) -> None:
        """Verlangt das Löschen des gewählten Projekts; das Fenster fragt nach."""
        folder = self.current_folder()
        if folder is not None:
            self.delete_requested.emit(folder)
