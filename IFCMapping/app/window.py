"""
MainWindow: the start page plus one tab per open project.  The app opens
on the start page; a project is loaded when it is chosen there or named
on the command line.
"""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from app.config import variants
from app.dialogs import NewProjectDialog
from app.project import Project
from app.projectview import ProjectView
from app.startpage import StartPage
from app.workspace import Workspace
from common.variant import find_variants


class MainWindow(QtWidgets.QMainWindow):

    def __init__(self, workspace: Workspace) -> None:
        super().__init__()
        self.workspace = workspace
        self.setWindowTitle("IFCMapping")
        self.resize(1560, 960)
        geometry = workspace.geometry()
        if geometry is not None:
            self.restoreGeometry(geometry)

        self.tabs = QtWidgets.QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.setDocumentMode(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self.setCentralWidget(self.tabs)

        self.start = StartPage(workspace)
        self.start.open_requested.connect(self.open_project)
        self.start.new_requested.connect(self.new_project)
        self.start.browse_requested.connect(self.browse_project)
        self.tabs.addTab(self.start, "Start")
        self.tabs.tabBar().setTabButton(0, QtWidgets.QTabBar.ButtonPosition.RightSide, None)
        self.tabs.tabBar().setTabButton(0, QtWidgets.QTabBar.ButtonPosition.LeftSide, None)

        corner = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(corner)
        row.setContentsMargins(0, 2, 6, 2)
        row.setSpacing(6)
        new_button = QtWidgets.QPushButton("Neues Projekt …")
        new_button.setObjectName("small")
        new_button.clicked.connect(self.new_project)
        row.addWidget(new_button)
        open_button = QtWidgets.QPushButton("Projekt öffnen …")
        open_button.setObjectName("small")
        open_button.clicked.connect(self.browse_project)
        row.addWidget(open_button)
        self.tabs.setCornerWidget(corner, QtCore.Qt.Corner.TopRightCorner)

        self.start.refresh()

    # ── projects ───────────────────────────────────────────────────────────

    def views(self) -> list[ProjectView]:
        return [self.tabs.widget(i) for i in range(1, self.tabs.count())]

    def open_project(self, folder: Path) -> ProjectView | None:
        folder = Path(folder)
        for i, view in enumerate(self.views(), 1):
            if view.project.folder.resolve() == folder.resolve():
                self.tabs.setCurrentIndex(i)
                return view
        try:
            project = Project.load(folder)
            variant = variants.resolve_variant(project)
        except Exception as exc:                          # noqa: BLE001
            QtWidgets.QMessageBox.warning(self, "Projekt nicht lesbar", str(exc))
            return None
        if variant.folder.resolve() != project.variant_folder().resolve():
            QtWidgets.QMessageBox.warning(
                self, "Vorgabe fehlt",
                f"Das Projekt nennt die Variante „{project.variant}“, die es unter variants/ nicht "
                f"gibt. Es wird mit „{variant.id}“ geöffnet.")
        view = ProjectView(project, variant)
        view.changed.connect(lambda v=view: self._refresh_tab(v))
        index = self.tabs.addTab(view, project.name)
        self.tabs.setTabToolTip(index, str(folder))
        self.tabs.setCurrentIndex(index)
        self.workspace.remember(folder)
        self.start.refresh()
        return view

    def new_project(self) -> None:
        found = find_variants()
        if not found:
            QtWidgets.QMessageBox.warning(self, "Keine Vorgabe",
                                          "Unter variants/ gibt es keinen Ordner mit einer variant.yaml.")
            return
        dialog = NewProjectDialog(self, found)
        if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return
        values = dialog.values()
        try:
            project = Project.create(values["folder"], values["name"], values["variant"],
                                     values["dxf"], values["ifc"])
        except Exception as exc:                          # noqa: BLE001
            QtWidgets.QMessageBox.warning(self, "Projekt nicht angelegt", str(exc))
            return
        self.open_project(project.folder)

    def browse_project(self) -> None:
        folder = QtWidgets.QFileDialog.getExistingDirectory(self, "Projektordner öffnen")
        if not folder:
            return
        if not Project.is_project(Path(folder)):
            QtWidgets.QMessageBox.warning(self, "Kein Projekt",
                                          f"Im Ordner gibt es keine project.json:\n{folder}")
            return
        self.open_project(Path(folder))

    def close_tab(self, index: int) -> None:
        if index == 0:
            return
        view = self.tabs.widget(index)
        if isinstance(view, ProjectView) and not view.can_close():
            return
        self.tabs.removeTab(index)
        view.deleteLater()
        self.start.refresh()

    def _refresh_tab(self, view: ProjectView) -> None:
        index = self.tabs.indexOf(view)
        if index >= 0:
            self.tabs.setTabText(index, view.project.name)
        self.start.refresh()

    def _on_tab_changed(self, index: int) -> None:
        if index == 0:
            self.start.refresh()
            self.setWindowTitle("IFCMapping")
        else:
            view = self.tabs.widget(index)
            if isinstance(view, ProjectView):
                self.setWindowTitle(f"IFCMapping: {view.project.name}")

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        for view in self.views():
            if not view.can_close():
                event.ignore()
                return
        self.workspace.set_geometry(self.saveGeometry())
        event.accept()
