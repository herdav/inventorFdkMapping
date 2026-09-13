"""
ProjectView: one open project.  Left the project card, the configuration
card, the three step cards and the snapshots; right the current page: a
step, or the configuration.
"""

from __future__ import annotations

from PySide6 import QtCore, QtWidgets

from app.config import variants
from app.config.page import ConfigPage
from app.dialogs import CleanupSnapshotsDialog, SnapshotNameDialog
from app.history import (Snapshot, delete_snapshot, delete_snapshots, list_snapshots,
                         restore_snapshot, take_snapshot)
from app.project import STEP_TITLES, STEPS, Project
from app.steps import StepContext, StepPage
from app.steps.mapping import MappingStep
from app.steps.schema import SchemaStep
from app.steps.simulation import SimulationStep
from app.widgets import ConfigCard, HistoryPanel, Stepper
from common.variant import Variant
from common.widgets import heading, muted, open_path

CONFIG = "config"


class ProjectView(QtWidgets.QWidget):

    changed = QtCore.Signal()

    def __init__(self, project: Project, variant: Variant) -> None:
        super().__init__()
        self.ctx = StepContext.build(project, variant)
        self._build()
        self.refresh_sidebar()
        self.show_step(project.current_step, force=True)

    @property
    def project(self) -> Project:
        return self.ctx.project

    # ── layout ─────────────────────────────────────────────────────────────

    def _build(self) -> None:
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        sidebar = QtWidgets.QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(320)
        column = QtWidgets.QVBoxLayout(sidebar)
        column.setContentsMargins(16, 16, 16, 12)
        column.setSpacing(12)

        column.addWidget(heading("Projekt"))
        self.name_label = QtWidgets.QLabel(self.project.name)
        self.name_label.setStyleSheet("font-size: 16px; font-weight: 600;")
        self.name_label.setWordWrap(True)
        column.addWidget(self.name_label)
        self.meta_label = muted("")
        column.addWidget(self.meta_label)
        folder_button = QtWidgets.QPushButton("Projektordner öffnen")
        folder_button.setObjectName("small")
        folder_button.clicked.connect(lambda: open_path(self, self.project.folder))
        column.addWidget(folder_button, 0, QtCore.Qt.AlignmentFlag.AlignLeft)
        self.config_card = ConfigCard()
        self.config_card.clicked.connect(self.show_config)
        column.addWidget(self.config_card)

        column.addSpacing(6)
        column.addWidget(heading("Schritte"))
        self.stepper = Stepper()
        self.stepper.selected.connect(self.show_step)
        column.addWidget(self.stepper)

        column.addSpacing(6)
        self.history = HistoryPanel()
        self.history.save_requested.connect(self.save_snapshot)
        self.history.restore_requested.connect(self.restore)
        self.history.delete_requested.connect(self.delete)
        self.history.cleanup_requested.connect(self.cleanup_snapshots)
        column.addWidget(self.history, 1)
        layout.addWidget(sidebar)

        line = QtWidgets.QFrame()
        line.setFrameShape(QtWidgets.QFrame.Shape.VLine)
        line.setFixedWidth(1)
        line.setStyleSheet("background: #3a414d;")
        layout.addWidget(line)

        self.stack = QtWidgets.QStackedWidget()
        self.pages: dict[str, StepPage] = {
            "schema": SchemaStep(self.ctx),
            "mapping": MappingStep(self.ctx),
            "simulation": SimulationStep(self.ctx),
        }
        for step in STEPS:
            page = self.pages[step]
            page.completed.connect(lambda summary, s=step: self.on_completed(s, summary))
            page.go.connect(self.show_step)
            page.project_changed.connect(self.on_project_changed)
            self.stack.addWidget(page)
        self.config_page = ConfigPage(self.ctx)
        self.config_page.changed.connect(self.on_config_changed)
        self.config_page.go.connect(self.show_step)
        self.stack.addWidget(self.config_page)
        layout.addWidget(self.stack, 1)

    # ── navigation ─────────────────────────────────────────────────────────

    def current_page(self):
        return self.stack.currentWidget()

    def current_step(self) -> str:
        """The step shown, or "config"."""
        index = self.stack.currentIndex()
        return STEPS[index] if index < len(STEPS) else CONFIG

    def show_step(self, step: str, force: bool = False) -> None:
        if step not in STEPS:
            return
        if not force and step != self.current_step() and not self.current_page().can_leave():
            return
        self.stack.setCurrentIndex(STEPS.index(step))
        self.stepper.set_active(step)
        self.config_card.set_active(False)
        self.project.current_step = step
        self.project.save()
        self.pages[step].enter()
        self.refresh_sidebar()

    def show_config(self) -> None:
        if self.current_step() == CONFIG:
            return
        if not self.current_page().can_leave():
            return
        self.stack.setCurrentWidget(self.config_page)
        self.stepper.set_active("")
        self.config_card.set_active(True)
        self.config_page.enter()

    # ── state ──────────────────────────────────────────────────────────────

    def refresh_sidebar(self) -> None:
        self.project.refresh_status()
        for step in STEPS:
            state = self.project.steps[step]
            self.stepper.set_status(step, state.status, state.summary)
        self.name_label.setText(self.project.name)
        self.meta_label.setText(f"Variante {self.ctx.variant.name}\nOrdner {self.project.folder.name}")
        self.meta_label.setToolTip(str(self.project.folder))
        self.config_card.set_text(variants.describe(self.project, self.ctx.variant),
                                  self.project.has_own_variant)
        self.history.show_snapshots(list_snapshots(self.project))
        self.changed.emit()

    def on_project_changed(self) -> None:
        self.project.save()
        self.refresh_sidebar()

    def on_config_changed(self) -> None:
        """The configuration in force changed: adapted, saved, taken back
        or laid down as a default.  Every page reads it again."""
        self.project.save()
        self.reload_pages()
        if self.current_step() == CONFIG:
            self.config_page.reload()
        else:
            self.pages[self.current_step()].enter()
        self.refresh_sidebar()

    def reload_pages(self) -> None:
        """Conventions from the configuration in force, and every page
        drops what it holds; the current one is entered by the caller."""
        self.ctx.rebind(variants.resolve_variant(self.project))
        for page in self.pages.values():
            page.reload()

    def on_completed(self, step: str, summary: str) -> None:
        self.project.complete_step(step, summary)
        # A later step that was done on the old files is stale now.
        self.project.refresh_status()
        self.project.save()
        # Steps 1 and 2 produce the files the later steps build on; those are
        # the states worth going back to.  Step 3 only records its result.
        if step in ("schema", "mapping"):
            take_snapshot(self.project, f"{STEP_TITLES[step]} abgeschlossen", automatic=True)
        self.refresh_sidebar()

    def can_close(self) -> bool:
        return all(page.can_leave() for page in self.pages.values()) and self.config_page.can_leave()

    # ── snapshots ──────────────────────────────────────────────────────────

    def save_snapshot(self) -> None:
        if not self.current_page().can_leave():
            return
        dialog = SnapshotNameDialog(self)
        if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return
        label = dialog.textValue().strip() or "Zwischenstand"
        take_snapshot(self.project, label)
        self.refresh_sidebar()

    def restore(self, snapshot: Snapshot) -> None:
        answer = QtWidgets.QMessageBox.question(
            self, "Arbeitsstand wiederherstellen",
            f"Zurück zu „{snapshot.label}“ vom {snapshot.when}?\n\n"
            "config/ und out/ werden auf diesen Stand gesetzt, die Konfiguration eingeschlossen. "
            "Der jetzige Stand wird vorher als „vor Wiederherstellung“ gesichert.")
        if answer != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        for page in self.pages.values():
            if hasattr(page, "panel") and hasattr(page.panel, "dirty"):
                page.panel.dirty = False
        self.ctx.project = restore_snapshot(self.project, snapshot)
        self.reload_pages()
        if self.current_step() == CONFIG:
            self.config_page.reload()
            self.refresh_sidebar()
        else:
            self.show_step(self.project.current_step, force=True)

    def delete(self, snapshot: Snapshot) -> None:
        answer = QtWidgets.QMessageBox.question(
            self, "Arbeitsstand löschen", f"„{snapshot.label}“ vom {snapshot.when} löschen?")
        if answer == QtWidgets.QMessageBox.StandardButton.Yes:
            delete_snapshot(snapshot)
            self.refresh_sidebar()

    def cleanup_snapshots(self) -> None:
        """Several snapshots at once; the dialog suggests old automatic ones."""
        snapshots = list_snapshots(self.project)
        if not snapshots:
            QtWidgets.QMessageBox.information(self, "Arbeitsstände bereinigen",
                                              "Es gibt noch keine Arbeitsstände.")
            return
        dialog = CleanupSnapshotsDialog(self, snapshots)
        if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted or not dialog.chosen():
            return
        delete_snapshots(dialog.chosen())
        self.refresh_sidebar()
