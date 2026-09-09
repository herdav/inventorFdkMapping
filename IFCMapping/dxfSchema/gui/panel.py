"""
SchemaPanel: the schema canvas, the link tables, the simulation line and the
report in one widget, with undo and redo over the manual settings.  It knows
files only through load(); the standalone window and the IFCMapping app put
their own file rows and buttons around it.
"""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from common.report import Report
from common.theme import COLOURS, append_log, make_log_pane
from dxfSchema.checks import check
from dxfSchema.conventions import Conventions
from dxfSchema.edits import collect_edits, edits_path_for, replace_edits, save_edits
from dxfSchema.gui.canvas import SchemaView
from dxfSchema.gui.links import LinkPanel
from dxfSchema.model import CLOSED, OPEN, Schema
from dxfSchema.modelcheck import attach_model
from dxfSchema.pipeline import load_schema
from dxfSchema.simulate import reset_states, set_all_states, simulate
from dxfSchema.status import open_items


class EditHistory:
    """Undo and redo over the edits dict of a schema."""

    def __init__(self) -> None:
        self.undo_stack: list[dict] = []
        self.redo_stack: list[dict] = []

    def clear(self) -> None:
        self.undo_stack.clear()
        self.redo_stack.clear()

    def push(self, before: dict) -> None:
        self.undo_stack.append(before)
        self.redo_stack.clear()

    @property
    def can_undo(self) -> bool:
        return bool(self.undo_stack)

    @property
    def can_redo(self) -> bool:
        return bool(self.redo_stack)


class SchemaPanel(QtWidgets.QWidget):

    changed = QtCore.Signal()          # edits changed, dirty state may have changed
    loaded = QtCore.Signal(bool)       # a schema is (not) loaded
    status = QtCore.Signal(str, str)   # text, level

    def __init__(self) -> None:
        super().__init__()
        self.schema: Schema | None = None
        self.dxf_path: Path | None = None
        self.edits_path: Path | None = None
        self.model_path: Path | None = None
        self.conv = Conventions()
        self.dirty = False
        self.history = EditHistory()
        self._last_edits: dict | None = None
        self._build()

    # ── layout ─────────────────────────────────────────────────────────────

    def _build(self) -> None:
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        top = QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal)
        top.addWidget(self._schema_box())
        top.addWidget(self._links_box())
        top.setStretchFactor(0, 3)
        top.setStretchFactor(1, 2)
        top.setSizes([800, 560])

        outer = QtWidgets.QSplitter(QtCore.Qt.Orientation.Vertical)
        outer.addWidget(top)
        outer.addWidget(self._log_box())
        outer.setStretchFactor(0, 4)
        outer.setStretchFactor(1, 1)
        outer.setSizes([620, 180])
        layout.addWidget(outer, 1)

    def _schema_box(self) -> QtWidgets.QGroupBox:
        box = QtWidgets.QGroupBox("Schema: Klick auf Schalter oder Trenner schaltet")
        column = QtWidgets.QVBoxLayout(box)
        column.setSpacing(8)

        bar = QtWidgets.QHBoxLayout()
        self.view_edit = QtWidgets.QRadioButton("Bearbeitet (edit)")
        self.view_edit.setChecked(True)
        self.view_edit.setToolTip("Zeichnung plus manuelle Setzungen")
        self.view_org = QtWidgets.QRadioButton("Original (org)")
        self.view_org.setToolTip("Nur, was die Zeichnung selbst sagt")
        for radio in (self.view_edit, self.view_org):
            radio.toggled.connect(lambda _=None: self.refresh(recheck=False))
            bar.addWidget(radio)
        bar.addSpacing(16)
        self.show_raw = QtWidgets.QCheckBox("Leiter der Zeichnung")
        self.show_raw.setChecked(True)
        self.show_raw.setToolTip("Zeichnet die Leiter aus dem DXF statt des "
                                 "abgeleiteten Schemas")
        self.show_raw.toggled.connect(self.redraw)
        bar.addWidget(self.show_raw)
        bar.addStretch(1)
        column.addLayout(bar)

        self.view = SchemaView()
        self.view.device_clicked.connect(self._toggle_device)
        self.view.element_selected.connect(self._on_selected)
        column.addWidget(self.view, 1)

        states = QtWidgets.QHBoxLayout()
        self.sim_label = QtWidgets.QLabel("")
        self.sim_label.setWordWrap(True)
        self.sim_label.setTextFormat(QtCore.Qt.TextFormat.RichText)
        self.sim_label.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored,
                                     QtWidgets.QSizePolicy.Policy.Preferred)
        states.addWidget(self.sim_label, 1)
        for text, handler, tip in (
                ("Grundstellung", self._reset_states, "Schalter zu, Trenner in Grundstellung"),
                ("Alle zu", lambda: self._set_all(CLOSED), "Jedes Schaltgerät schliessen"),
                ("Alle auf", lambda: self._set_all(OPEN), "Jedes Schaltgerät öffnen"),
                ("Ansicht", self.fit, "Ansicht einpassen")):
            button = QtWidgets.QPushButton(text)
            button.setObjectName("small")
            button.setToolTip(tip)
            button.clicked.connect(handler)
            states.addWidget(button)
        column.addLayout(states)
        legend = QtWidgets.QLabel(
            f'<span style="color:{COLOURS["dead"]}">━━</span> spannungsfrei &nbsp; '
            f'<span style="color:{COLOURS["feed"]}">━━</span> Einspeisung &nbsp; '
            f'<span style="color:{COLOURS["accent"]}">┅┅</span> manuell gesetzt &nbsp; '
            f'<span style="color:{COLOURS["missing"]}">?</span> Verknüpfung offen &nbsp; '
            f'<span style="color:{COLOURS["error"]}">≠</span> Name nicht im Modell &nbsp; '
            f'<span style="color:{COLOURS["warn"]}">vermutet</span> vom Skript angenommen')
        legend.setObjectName("muted")
        legend.setWordWrap(True)
        column.addWidget(legend)
        return box

    def _links_box(self) -> QtWidgets.QGroupBox:
        box = QtWidgets.QGroupBox("Verknüpfungen: was die Zeichnung nicht sagt, hier setzen")
        column = QtWidgets.QVBoxLayout(box)
        column.setSpacing(8)
        self.panel = LinkPanel()
        self.panel.changed.connect(self._on_edit)
        column.addWidget(self.panel, 1)

        self.open_label = QtWidgets.QLabel("")
        self.open_label.setWordWrap(True)
        self.open_label.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored,
                                      QtWidgets.QSizePolicy.Policy.Preferred)
        column.addWidget(self.open_label)
        row = QtWidgets.QHBoxLayout()
        self.undo_button = QtWidgets.QPushButton("↶ Rückgängig")
        self.undo_button.setObjectName("small")
        self.undo_button.setShortcut(QtGui.QKeySequence.StandardKey.Undo)
        self.undo_button.setToolTip("Letzte Setzung zurücknehmen (Ctrl+Z)")
        self.undo_button.clicked.connect(self.undo)
        self.redo_button = QtWidgets.QPushButton("↷")
        self.redo_button.setObjectName("small")
        self.redo_button.setShortcut(QtGui.QKeySequence.StandardKey.Redo)
        self.redo_button.setToolTip("Zurückgenommene Setzung wiederholen (Ctrl+Y)")
        self.redo_button.clicked.connect(self.redo)
        row.addWidget(self.undo_button)
        row.addWidget(self.redo_button)
        row.addStretch(1)
        self.discard_button = QtWidgets.QPushButton("Setzungen verwerfen")
        self.discard_button.setObjectName("small")
        self.discard_button.setToolTip("Alle manuellen Setzungen zurück auf die Zeichnung")
        self.discard_button.clicked.connect(self.discard_edits)
        row.addWidget(self.discard_button)
        self.save_button = QtWidgets.QPushButton("Setzungen speichern")
        self.save_button.setObjectName("small")
        self.save_button.clicked.connect(self.save_edits)
        row.addWidget(self.save_button)
        column.addLayout(row)
        return box

    def _log_box(self) -> QtWidgets.QGroupBox:
        box = QtWidgets.QGroupBox("Bericht")
        column = QtWidgets.QVBoxLayout(box)
        self.log = make_log_pane("Noch nichts gelesen. DXF wählen und auf Einlesen klicken.")
        column.addWidget(self.log)
        return box

    # ── loading ────────────────────────────────────────────────────────────

    def report(self) -> Report:
        return Report(sink=self.append)

    def append(self, level: str, text: str) -> None:
        append_log(self.log, level, text)

    def load(self, dxf_path: Path, edits_path: Path | None = None,
             model_path: Path | None = None, conv: Conventions | None = None) -> bool:
        """Reads the drawing.  Returns False when it could not be read."""
        self.dxf_path = Path(dxf_path)
        self.edits_path = Path(edits_path) if edits_path else edits_path_for(self.dxf_path)
        self.model_path = Path(model_path) if model_path else None
        self.conv = conv or self.conv
        self.log.clear()
        if self.model_path is not None and not self.model_path.is_file():
            self.append("warn", f"Modell nicht gefunden: {self.model_path}")
            self.model_path = None
        try:
            self.schema = load_schema(self.dxf_path, self.edits_path, self.report(),
                                      self.model_path, self.conv)
        except Exception as exc:                          # noqa: BLE001
            self.schema = None
            self.append("error", f"Die Zeichnung liess sich nicht lesen: {exc}")
            self.status.emit("Fehler beim Lesen", "error")
            self.refresh(recheck=False)
            self.loaded.emit(False)
            return False
        self.dirty = False
        self.history.clear()
        self._last_edits = collect_edits(self.schema)
        self.view.selected = None
        self.view.reset_zoom()
        self.refresh(recheck=False)
        self.loaded.emit(True)
        return True

    def set_model(self, model_path: Path | None) -> None:
        """Attaches (or detaches) the IFC whose designations are checked."""
        self.model_path = Path(model_path) if model_path else None
        if self.schema is None:
            return
        if self.model_path is not None and not self.model_path.is_file():
            self.append("warn", f"Modell nicht gefunden: {self.model_path}")
            self.model_path = None
        try:
            attach_model(self.schema, self.model_path)
        except Exception as exc:                          # noqa: BLE001
            self.append("error", f"Modell liess sich nicht lesen: {exc}")
            attach_model(self.schema, None)
        self.refresh()

    def clear(self) -> None:
        self.schema = None
        self.dirty = False
        self.history.clear()
        self.log.clear()
        self.refresh(recheck=False)
        self.loaded.emit(False)

    # ── refreshing ─────────────────────────────────────────────────────────

    @property
    def org_only(self) -> bool:
        return self.view_org.isChecked()

    def refresh(self, recheck: bool = True) -> None:
        """Re-runs the checks, refills the tables and redraws the canvas.  The
        report pane always shows the findings for the current state."""
        if self.schema is not None and recheck:
            self.log.clear()
            check(self.schema, self.report())
        self.panel.load(self.schema, self.org_only)
        self.redraw()
        self._update_status()
        self.undo_button.setEnabled(self.history.can_undo)
        self.redo_button.setEnabled(self.history.can_redo)
        has = self.schema is not None
        for button in (self.discard_button, self.save_button):
            button.setEnabled(has)

    def redraw(self) -> None:
        self.view.render(self.schema, self.org_only, self.show_raw.isChecked())
        self._update_sim_label()

    def _update_sim_label(self) -> None:
        if self.schema is None:
            self.sim_label.setText("")
            return
        s, org = self.schema, self.org_only
        sim = simulate(s, org)
        live = [s.sector_long_name(sec, org) for sec in s.sectors if sim.sectors[sec.id]]
        dead = [s.sector_long_name(sec, org) for sec in s.sectors if not sim.sectors[sec.id]]
        open_devices = ([s.switch_name(sw, org) for sw in s.switches if sw.state == OPEN]
                        + [s.separator_name(sep, org) for sep in s.separators
                           if sep.state == OPEN])
        parts = []
        if live:
            parts.append(f'<span style="color:{COLOURS["step"]}">unter Spannung:</span> '
                         + ", ".join(live))
        if dead:
            parts.append(f'<span style="color:{COLOURS["dead"]}">spannungsfrei:</span> '
                         + ", ".join(dead))
        parts.append(f'<span style="color:{COLOURS["muted"]}">offen:</span> '
                     + (", ".join(open_devices) or "nichts"))
        self.sim_label.setText(" &nbsp; &nbsp; ".join(parts))

    def _update_status(self) -> None:
        if self.schema is None:
            self.open_label.setText("")
            self.status.emit("Bereit", "muted")
            return
        pending = open_items(self.schema)
        edits = self.schema.has_edits()
        if pending:
            self.open_label.setText(
                f'<span style="color:{COLOURS["missing"]}"><b>{len(pending)} offen:</b></span> '
                + ", ".join(pending))
            self.status.emit(f"{len(pending)} offene Verknüpfungen"
                             + (", ungespeicherte Setzungen" if self.dirty else ""), "missing")
        else:
            self.open_label.setText(
                f'<span style="color:{COLOURS["step"]}">Alle Verknüpfungen gesetzt.</span>'
                + (" Manuelle Setzungen sind blau markiert." if edits else ""))
            self.status.emit("Vollständig verknüpft"
                             + (", ungespeicherte Setzungen" if self.dirty else ""), "step")

    # ── interaction ────────────────────────────────────────────────────────

    @QtCore.Slot(str, str)
    def _toggle_device(self, kind: str, ident: str) -> None:
        if self.schema is None:
            return
        obj = (self.schema.switch(ident) if kind == "switch"
               else self.schema.separator(ident))
        if obj is None:
            return
        obj.state = OPEN if obj.state == CLOSED else CLOSED
        self.redraw()

    @QtCore.Slot(str, str)
    def _on_selected(self, kind: str, ident: str) -> None:
        self.panel.select(kind, ident)

    def _reset_states(self) -> None:
        if self.schema:
            reset_states(self.schema)
            self.redraw()

    def _set_all(self, state: str) -> None:
        if self.schema:
            set_all_states(self.schema, state)
            self.redraw()

    def fit(self) -> None:
        self.view.reset_zoom()

    def _on_edit(self) -> None:
        """A cell changed a Field.  The state before it is on _last_edits."""
        if self.schema is None:
            return
        self.history.push(self._last_edits or collect_edits(self.schema))
        self._last_edits = collect_edits(self.schema)
        self.dirty = True
        self.changed.emit()
        # The change arrives from a widget the refresh is about to replace.
        QtCore.QTimer.singleShot(0, self.refresh)

    def undo(self) -> None:
        if self.schema is None or not self.history.can_undo:
            return
        self.history.redo_stack.append(collect_edits(self.schema))
        replace_edits(self.schema, self.history.undo_stack.pop())
        self._after_history_step()

    def redo(self) -> None:
        if self.schema is None or not self.history.can_redo:
            return
        self.history.undo_stack.append(collect_edits(self.schema))
        replace_edits(self.schema, self.history.redo_stack.pop())
        self._after_history_step()

    def _after_history_step(self) -> None:
        self._last_edits = collect_edits(self.schema)
        self.dirty = True
        self.changed.emit()
        self.refresh()

    def discard_edits(self) -> None:
        if self.schema is None or not self.schema.has_edits():
            return
        answer = QtWidgets.QMessageBox.question(
            self, "Setzungen verwerfen",
            "Alle manuellen Setzungen zurück auf das, was die Zeichnung sagt?\n"
            "Die gespeicherte Datei bleibt, bis erneut gespeichert wird.")
        if answer == QtWidgets.QMessageBox.StandardButton.Yes:
            self.history.push(collect_edits(self.schema))
            replace_edits(self.schema, None)
            self._after_history_step()

    def save_edits(self) -> bool:
        """Writes the edits file, or removes it when there is nothing left."""
        if self.schema is None or self.edits_path is None:
            return False
        path = self.edits_path
        if self.schema.has_edits():
            save_edits(self.schema, path)
            self.append("step", f"Setzungen gespeichert: {path}")
        elif path.exists():
            path.unlink()
            self.append("step", f"Keine Setzungen mehr, {path.name} entfernt")
        self.dirty = False
        self._update_status()
        self.changed.emit()
        return True

    def confirm_discard(self) -> bool:
        """True when it is fine to drop the current schema."""
        if not self.dirty:
            return True
        box = QtWidgets.QMessageBox(self)
        box.setWindowTitle("Ungespeicherte Setzungen")
        box.setText("Die manuellen Setzungen sind nicht gespeichert.")
        save = box.addButton("Speichern", QtWidgets.QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Verwerfen", QtWidgets.QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton("Abbrechen", QtWidgets.QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() == cancel:
            return False
        if box.clickedButton() == save:
            return self.save_edits()
        return True

    def open_items(self) -> list[str]:
        return open_items(self.schema) if self.schema else []
