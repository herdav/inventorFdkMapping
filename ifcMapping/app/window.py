"""
MainWindow: eine Menüleiste, die Startseite und ein Reiter pro offenem
Projekt.  Die App öffnet auf der Startseite; ein Projekt wird geladen, wenn
es dort, über das Menü oder auf der Kommandozeile gewählt wird.  Im Menü
«Ansicht» wechselt das Theme (Dunkel oder Hell) sofort und bleibt gemerkt.
F1 öffnet die Hilfe (app.help) bei dem Dokument, das die gezeigte Seite
beschreibt, auch in den Fenstern, die eine Seite öffnet (die IDS oder die
Logiktabelle von Schritt 3).
"""

from __future__ import annotations

import shutil
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from app.config import variants
from app.dialogs import NewProjectDialog
from app.help.docs import ARCHITECTURE, CONTEXTS, START
from app.project import PROJECTS_DIR, Project
from app.projectview import ProjectView
from app.startpage import StartPage
from app.widgets import TabCloseButton
from app.workspace import Workspace
from common.theme import THEMES, current_theme, notifier, set_theme
from common.variant import VARIANTS_DIR, find_variants
from common.widgets import open_path


class MainWindow(QtWidgets.QMainWindow):
    """Das Hauptfenster der App."""

    def __init__(self, workspace: Workspace) -> None:
        super().__init__()
        self.workspace = workspace
        self.setWindowTitle("ifcMapping")
        self.resize(1560, 960)
        geometry = workspace.geometry()
        if geometry is not None:
            self.restoreGeometry(geometry)

        self.tabs = QtWidgets.QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self.setCentralWidget(self.tabs)

        self.start = StartPage(workspace)
        self.start.open_requested.connect(self.open_project)
        self.start.delete_requested.connect(self.delete_project)
        self.start.new_requested.connect(self.new_project)
        self.start.browse_requested.connect(self.browse_project)
        self.tabs.addTab(self.start, "Start")

        self._build_menu()
        self.start.refresh()

    def _build_menu(self) -> None:
        """Die Menüs Projekt, Ansicht und Hilfe."""
        bar = self.menuBar()
        project = bar.addMenu("&Projekt")
        project.addAction("&Neues Projekt …", QtGui.QKeySequence.StandardKey.New, self.new_project)
        project.addAction("Projekt &öffnen …", QtGui.QKeySequence.StandardKey.Open, self.browse_project)
        project.addSeparator()
        self.close_action = project.addAction("Projekt &schliessen",
                                              QtGui.QKeySequence.StandardKey.Close,
                                              self.close_current)
        project.addSeparator()
        project.addAction("Ordner &projects/ öffnen", lambda: open_path(self, PROJECTS_DIR))
        project.addAction("Ordner &variants/ öffnen", lambda: open_path(self, VARIANTS_DIR))
        project.addSeparator()
        project.addAction("&Beenden", QtGui.QKeySequence.StandardKey.Quit, self.close)
        view = bar.addMenu("&Ansicht")
        self.theme_group = QtGui.QActionGroup(self)
        self.theme_group.setExclusive(True)
        self.theme_actions: dict[str, QtGui.QAction] = {}
        for name, word in THEMES.items():
            action = view.addAction(f"&{word}")
            action.setCheckable(True)
            action.setData(name)
            self.theme_group.addAction(action)
            self.theme_actions[name] = action
        self._show_theme(current_theme())
        self.theme_group.triggered.connect(self._choose_theme)
        notifier.changed.connect(self._show_theme)
        help_menu = bar.addMenu("&Hilfe")
        self.help_action = help_menu.addAction("&Hilfe", QtGui.QKeySequence.StandardKey.HelpContents,
                                               lambda: self.show_help())
        # F1 gilt auch in den Fenstern, die eine Seite öffnet (siehe help_target), nur unter
        # einem modalen Dialog nicht
        self.help_action.setShortcutContext(QtCore.Qt.ShortcutContext.ApplicationShortcut)
        help_menu.addAction("&Architektur und Schnittstellen", lambda: self.show_help(ARCHITECTURE))
        help_menu.addSeparator()
        help_menu.addAction("&Über ifcMapping", self.about)

    # ── Projekte ──────────────────────────────────────────────────────────────

    def views(self) -> list[ProjectView]:
        """Die offenen Projektansichten (alle Reiter ausser Start)."""
        return [self.tabs.widget(i) for i in range(1, self.tabs.count())]

    def open_project(self, folder: Path) -> ProjectView | None:
        """Öffnet ein Projekt in einem Reiter, oder wechselt auf seinen, wenn es schon offen ist."""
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
        close = TabCloseButton()
        close.clicked.connect(lambda _=False, v=view: self.close_view(v))
        self.tabs.tabBar().setTabButton(index, QtWidgets.QTabBar.ButtonPosition.RightSide, close)
        self.tabs.setCurrentIndex(index)
        self.workspace.remember(folder)
        self.start.refresh()
        return view

    def new_project(self) -> None:
        """Legt über den Dialog ein neues Projekt an und öffnet es."""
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
        """Öffnet einen Projektordner von irgendwo."""
        folder = QtWidgets.QFileDialog.getExistingDirectory(self, "Projektordner öffnen")
        if not folder:
            return
        if not Project.is_project(Path(folder)):
            QtWidgets.QMessageBox.warning(self, "Kein Projekt",
                                          f"Im Ordner gibt es keine project.json:\n{folder}")
            return
        self.open_project(Path(folder))

    def close_view(self, view: ProjectView) -> bool:
        """Schliesst den Reiter; False, wenn die Ansicht ablehnte (ungespeicherte Arbeit)."""
        index = self.tabs.indexOf(view)
        if index <= 0:
            return True
        if not view.can_close():
            return False
        self.tabs.removeTab(index)
        view.deleteLater()
        self.start.refresh()
        return True

    def delete_project(self, folder: Path) -> bool:
        """Entfernt einen Projektordner von der Platte, nachdem sein Reiter
        geschlossen und einmal nachgefragt wurde.  Gibt True zurück, wenn er weg ist."""
        folder = Path(folder)
        for view in self.views():
            if view.project.folder.resolve() == folder.resolve():
                if not self.close_view(view):
                    return False
        if not Project.is_project(folder):
            QtWidgets.QMessageBox.warning(self, "Kein Projekt",
                                          f"Im Ordner gibt es keine project.json:\n{folder}")
            return False
        answer = QtWidgets.QMessageBox.warning(
            self, "Projekt löschen",
            f"Den Ordner mit allem darin endgültig löschen?\n\n{folder}\n\n"
            "Zeichnung, Modell, Setzungen, plant.yaml, Ausgaben und Arbeitsstände gehen verloren.",
            QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.Cancel,
            QtWidgets.QMessageBox.StandardButton.Cancel)
        if answer != QtWidgets.QMessageBox.StandardButton.Yes:
            return False
        try:
            shutil.rmtree(folder)
        except OSError as exc:
            QtWidgets.QMessageBox.warning(self, "Nicht gelöscht",
                                          f"Der Ordner liess sich nicht löschen:\n{exc}")
            self.start.refresh()
            return False
        self.workspace.forget(folder)
        self.start.refresh()
        return True

    def close_current(self) -> None:
        """Schliesst den aktuellen Projektreiter."""
        view = self.tabs.currentWidget()
        if isinstance(view, ProjectView):
            self.close_view(view)

    def _choose_theme(self, action: QtGui.QAction) -> None:
        """Wechselt auf das Theme der gewählten Aktion; set_theme merkt es sich."""
        set_theme(action.data())

    def _show_theme(self, name: str) -> None:
        """Hakt das geltende Theme im Menü an, auch nach einem Wechsel von anderswo."""
        action = self.theme_actions.get(name)
        if action is not None:
            action.setChecked(True)

    def show_help(self, goal: str = "") -> None:
        """Öffnet das Fenster der Hilfe bei goal (ein Dokument, wahlweise mit #Anker),
        ohne goal bei dem Dokument zur Seite, auf der man ist (F1)."""
        from app.help.window import show_help     # QtWebEngine und markdown-it erst mit der Hilfe
        show_help(goal or self.help_target(), self)

    def help_target(self) -> str:
        """Das Dokument zur Seite, auf der man ist: die Startseite, ein Schritt oder die
        Konfiguration.  Ist ein Fenster aktiv, das eine Seite geöffnet hat (die IDS
        oder die Logiktabelle von Schritt 3), gilt diese Seite, auch wenn das
        Hauptfenster inzwischen eine andere zeigt; sonst, auch in der Hilfe selbst,
        die Seite, die das Hauptfenster zeigt."""
        active = QtWidgets.QApplication.activeWindow()
        for view in self.views():
            step = view.step_of(active)
            if step is not None:
                return CONTEXTS[step]
        view = self.tabs.currentWidget()
        return CONTEXTS[view.current_step() if isinstance(view, ProjectView) else START]

    def about(self) -> None:
        """Der Dialog «Über ifcMapping»."""
        QtWidgets.QMessageBox.about(
            self, "Über ifcMapping",
            "<b>ifcMapping</b><br>Vom einpoligen Anlagenschema über den IFC-Export aus Revit "
            "zum angereicherten IFC4.3-Modell nach dem SBB-Fachdatenkatalog, mit Schaltsimulation "
            "und Prüfung gegen eine IDS.<br><br>Zertifikatsarbeit CAS Digital Construction. "
            "Alles bleibt auf dem Rechner.")

    def _refresh_tab(self, view: ProjectView) -> None:
        """Führt den Reitertitel nach und frischt die Startseite auf."""
        index = self.tabs.indexOf(view)
        if index >= 0:
            self.tabs.setTabText(index, view.project.name)
        self.start.refresh()

    def _on_tab_changed(self, index: int) -> None:
        """Fenstertitel und Menü nach dem gewählten Reiter."""
        if index == 0:
            self.start.refresh()
            self.setWindowTitle("ifcMapping")
        else:
            view = self.tabs.widget(index)
            if isinstance(view, ProjectView):
                self.setWindowTitle(f"ifcMapping: {view.project.name}")
        if hasattr(self, "close_action"):
            self.close_action.setEnabled(index > 0)

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        """Schliesst nur, wenn kein Projekt ungespeicherte Arbeit hat; merkt die Geometrie."""
        for view in self.views():
            if not view.can_close():
                event.ignore()
                return
        self.workspace.set_geometry(self.saveGeometry())
        event.accept()
