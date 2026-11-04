"""
SchemaPanel: die Zeichenfläche des Schemas, die Verknüpfungstabellen, die
Simulationszeile und der Bericht in einem Widget, mit Rückgängig und
Wiederholen über die manuellen Setzungen.  Dateien kennt es nur über load();
das eigenständige Fenster und die ifcMapping-App legen ihre eigenen
Dateizeilen und Knöpfe darum.
"""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from common.report import Report
from common.theme import COLOURS, append_log, make_log_pane, notifier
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


def legend_text() -> str:
    """Die Legende unter der Zeichnung, in den Farben des geltenden Themes."""
    return (f'<span style="color:{COLOURS["dead"]}">━━</span> spannungsfrei &nbsp; '
            f'<span style="color:{COLOURS["feed"]}">━━</span> Einspeisung &nbsp; '
            f'<span style="color:{COLOURS["accent"]}">┅┅</span> manuell gesetzt &nbsp; '
            f'<span style="color:{COLOURS["missing"]}">?</span> Verknüpfung offen &nbsp; '
            f'<span style="color:{COLOURS["error"]}">≠</span> Name nicht im Modell &nbsp; '
            f'<span style="color:{COLOURS["warn"]}">vermutet</span> vom Skript angenommen')


class EditHistory:
    """Rückgängig und Wiederholen über das Bearbeitungs-dict eines Schemas."""

    def __init__(self) -> None:
        self.undo_stack: list[dict] = []
        self.redo_stack: list[dict] = []

    def clear(self) -> None:
        """Leert beide Stapel."""
        self.undo_stack.clear()
        self.redo_stack.clear()

    def push(self, before: dict) -> None:
        """Legt den Stand vor einer Änderung ab; ein neuer Schritt löscht das Wiederholen."""
        self.undo_stack.append(before)
        self.redo_stack.clear()

    @property
    def can_undo(self) -> bool:
        """True, wenn es etwas zurückzunehmen gibt."""
        return bool(self.undo_stack)

    @property
    def can_redo(self) -> bool:
        """True, wenn es etwas zu wiederholen gibt."""
        return bool(self.redo_stack)


class SchemaPanel(QtWidgets.QWidget):
    """Das Panel von Schritt 1; meldet changed, loaded und status."""

    changed = QtCore.Signal()          # Setzungen geändert, der ungespeichert-Zustand kann sich geändert haben
    loaded = QtCore.Signal(bool)       # ein Schema ist (nicht) geladen
    status = QtCore.Signal(str, str)   # Text, Stufe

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
        notifier.changed.connect(self._follow_theme)

    # ── Aufbau ────────────────────────────────────────────────────────────────

    def _build(self) -> None:
        """Schema und Verknüpfungen nebeneinander, darunter der Bericht."""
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
        """Die Zeichenfläche mit Umschaltern, Simulationszeile, Schaltknöpfen und Legende."""
        box = QtWidgets.QGroupBox("Schema: Klick auf einen Schalter schaltet, ein Trenner leitet nie")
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
                ("Grundstellung", self._reset_states, "Jeden Schalter schliessen"),
                ("Alle zu", lambda: self._set_all(CLOSED), "Jeden Schalter schliessen"),
                ("Alle auf", lambda: self._set_all(OPEN), "Jeden Schalter öffnen"),
                ("Ansicht", self.fit, "Ansicht einpassen")):
            button = QtWidgets.QPushButton(text)
            button.setObjectName("small")
            button.setToolTip(tip)
            button.clicked.connect(handler)
            states.addWidget(button)
        column.addLayout(states)
        self.legend = QtWidgets.QLabel(legend_text())
        self.legend.setObjectName("muted")
        self.legend.setWordWrap(True)
        column.addWidget(self.legend)
        return box

    def _links_box(self) -> QtWidgets.QGroupBox:
        """Die Verknüpfungstabellen mit offenen Punkten, Rückgängig, Verwerfen und Speichern."""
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
        """Der Bereich für den Bericht."""
        box = QtWidgets.QGroupBox("Bericht")
        column = QtWidgets.QVBoxLayout(box)
        self.log = make_log_pane("Noch nichts gelesen. DXF wählen und auf Einlesen klicken.")
        column.addWidget(self.log)
        return box

    # ── Laden ─────────────────────────────────────────────────────────────────

    def report(self) -> Report:
        """Ein Report, der seine Meldungen in den Bericht dieses Panels schreibt."""
        return Report(sink=self.append)

    def append(self, level: str, text: str) -> None:
        """Hängt eine Meldung in der Farbe ihrer Stufe an den Bericht."""
        append_log(self.log, level, text)

    def load(self, dxf_path: Path, edits_path: Path | None = None,
             model_path: Path | None = None, conv: Conventions | None = None) -> bool:
        """Liest die Zeichnung.  Gibt False zurück, wenn sie nicht lesbar war."""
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
        """Hängt das IFC an (oder löst es), dessen Bezeichnungen abgeglichen werden."""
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
        """Vergisst das Schema und leert alle Ansichten."""
        self.schema = None
        self.dirty = False
        self.history.clear()
        self.log.clear()
        self.refresh(recheck=False)
        self.loaded.emit(False)

    # ── Auffrischen ───────────────────────────────────────────────────────────

    @property
    def org_only(self) -> bool:
        """True, wenn «Original (org)» gewählt ist: nur die Zeichnung, ohne Setzungen."""
        return self.view_org.isChecked()

    def refresh(self, recheck: bool = True) -> None:
        """Führt die Prüfungen erneut aus, füllt die Tabellen neu und zeichnet die
        Zeichenfläche neu.  Der Bericht zeigt immer die Befunde zum aktuellen Stand."""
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
        """Zeichnet die Zeichenfläche und die Simulationszeile neu."""
        self.view.render(self.schema, self.org_only, self.show_raw.isChecked())
        self._update_sim_label()

    def _update_sim_label(self) -> None:
        """Die Zeile unter der Zeichnung: Sektoren unter Spannung, spannungslos, offene Schalter."""
        if self.schema is None:
            self.sim_label.setText("")
            return
        s, org = self.schema, self.org_only
        sim = simulate(s, org)
        live = [s.sector_long_name(sec, org) for sec in s.sectors if sim.sectors[sec.id]]
        dead = [s.sector_long_name(sec, org) for sec in s.sectors if not sim.sectors[sec.id]]
        open_devices = [s.switch_name(sw, org) for sw in s.switches if sw.state == OPEN]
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
        """Die Zeile mit den offenen Punkten und die Statusmeldung nach aussen."""
        pending = self.open_items()
        self._update_open_label(pending)
        if self.schema is None:
            self.status.emit("Bereit", "muted")
            return
        unsaved = ", ungespeicherte Setzungen" if self.dirty else ""
        if pending:
            self.status.emit(f"{len(pending)} offene Verknüpfungen{unsaved}", "missing")
        else:
            self.status.emit(f"Vollständig verknüpft{unsaved}", "step")

    def _update_open_label(self, pending: list[str]) -> None:
        """Die Zeile mit den offenen Punkten unter den Verknüpfungen."""
        if self.schema is None:
            self.open_label.setText("")
        elif pending:
            self.open_label.setText(
                f'<span style="color:{COLOURS["missing"]}"><b>{len(pending)} offen:</b></span> '
                + ", ".join(pending))
        else:
            self.open_label.setText(
                f'<span style="color:{COLOURS["step"]}">Alle Verknüpfungen gesetzt.</span>'
                + (" Manuelle Setzungen sind blau markiert." if self.schema.has_edits() else ""))

    def _follow_theme(self, _theme: str) -> None:
        """Ein anderes Theme: die Texte, deren Farben im HTML stehen, neu setzen; die
        Zeichenfläche folgt von selbst."""
        self.legend.setText(legend_text())
        self._update_sim_label()
        self._update_open_label(self.open_items())

    # ── Bedienung ─────────────────────────────────────────────────────────────

    @QtCore.Slot(str, str)
    def _toggle_device(self, kind: str, ident: str) -> None:
        """Nur ein Schalter hat eine Stellung; ein Trenner leitet nie."""
        if self.schema is None or kind != "switch":
            return
        obj = self.schema.switch(ident)
        if obj is None:
            return
        obj.state = OPEN if obj.state == CLOSED else CLOSED
        self.redraw()

    @QtCore.Slot(str, str)
    def _on_selected(self, kind: str, ident: str) -> None:
        """Wählt das angeklickte Element auch in den Tabellen."""
        self.panel.select(kind, ident)

    def _reset_states(self) -> None:
        """Alle Schalter zurück auf geschlossen."""
        if self.schema:
            reset_states(self.schema)
            self.redraw()

    def _set_all(self, state: str) -> None:
        """Alle Schalter auf state."""
        if self.schema:
            set_all_states(self.schema, state)
            self.redraw()

    def fit(self) -> None:
        """Passt die Zeichnung ins Fenster ein."""
        self.view.reset_zoom()

    def _on_edit(self) -> None:
        """Eine Zelle hat ein Field geändert.  Der Stand davor liegt in _last_edits."""
        if self.schema is None:
            return
        self.history.push(self._last_edits or collect_edits(self.schema))
        self._last_edits = collect_edits(self.schema)
        self.dirty = True
        self.changed.emit()
        # Die Änderung kommt von einem Widget, das das Auffrischen gleich ersetzt.
        QtCore.QTimer.singleShot(0, self.refresh)

    def undo(self) -> None:
        """Nimmt die letzte Setzung zurück."""
        if self.schema is None or not self.history.can_undo:
            return
        self.history.redo_stack.append(collect_edits(self.schema))
        replace_edits(self.schema, self.history.undo_stack.pop())
        self._after_history_step()

    def redo(self) -> None:
        """Wiederholt die zuletzt zurückgenommene Setzung."""
        if self.schema is None or not self.history.can_redo:
            return
        self.history.undo_stack.append(collect_edits(self.schema))
        replace_edits(self.schema, self.history.redo_stack.pop())
        self._after_history_step()

    def _after_history_step(self) -> None:
        """Nach Rückgängig oder Wiederholen: Stand merken, als ungespeichert melden, neu zeichnen."""
        self._last_edits = collect_edits(self.schema)
        self.dirty = True
        self.changed.emit()
        self.refresh()

    def discard_edits(self) -> None:
        """Setzt nach Rückfrage alle Setzungen auf die Zeichnung zurück (rückgängig machbar)."""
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
        """Schreibt die Bearbeitungsdatei, oder entfernt sie, wenn nichts mehr übrig ist."""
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
        """True, wenn das aktuelle Schema verworfen werden darf."""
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
        """Die offenen Punkte des Schemas, eine Zeile pro Punkt."""
        return open_items(self.schema) if self.schema else []
