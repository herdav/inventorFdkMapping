"""
Step 1: the schema from the drawing.  The SchemaPanel of dxfSchema does the
work; this page binds it to the project: the DXF and the IFC from input/,
the manual settings in config/edits.json, plant.yaml into config/, the
other outputs into out/schema/.
"""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtWidgets

from app.steps import StepContext, StepPage
from app.widgets import Header, NavBar, PathRow
from dxfSchema.gui.panel import SchemaPanel
from dxfSchema.export.outputs import write_outputs
from dxfSchema.export.plantyaml import export_plant_yaml


def same_file(a: Path | None, b: Path | None) -> bool:
    if a is None or b is None:
        return a is b
    try:
        return a.resolve() == b.resolve()
    except OSError:
        return False


class SchemaStep(StepPage):

    step = "schema"

    def __init__(self, ctx: StepContext) -> None:
        super().__init__(ctx)
        self._build()

    def _build(self) -> None:
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 12)
        layout.setSpacing(10)
        layout.addWidget(Header("1  Schema aus DXF",
                                "Liest das einpolige Schema, leitet die Topologie ab, prüft "
                                "Schaltzustände und schreibt plant.yaml in den Projektordner."))

        files = QtWidgets.QGroupBox("Dateien des Projekts")
        grid = QtWidgets.QGridLayout(files)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        self.dxf_row = PathRow("Schema (DXF)", "die Zeichnung, wird nach input/ kopiert",
                               filter_="DXF-Zeichnungen (*.dxf)", title="Schema wählen")
        self.dxf_row.changed.connect(lambda p: self._set_input("dxf", p))
        grid.addWidget(self.dxf_row, 0, 0)
        self.ifc_row = PathRow("IFC-Modell", "optional, prüft die Bezeichnungen gegen das Modell",
                               filter_="IFC-Dateien (*.ifc)", title="IFC-Modell wählen")
        self.ifc_row.changed.connect(lambda p: self._set_input("ifc", p))
        grid.addWidget(self.ifc_row, 1, 0)
        self.read_button = QtWidgets.QPushButton("Einlesen")
        self.read_button.setObjectName("run")
        self.read_button.setToolTip("Zeichnung lesen, gespeicherte Setzungen anwenden, prüfen")
        self.read_button.clicked.connect(self.read)
        grid.addWidget(self.read_button, 0, 1, 2, 1)
        layout.addWidget(files)

        self.panel = SchemaPanel()
        self.panel.status.connect(self._on_panel_status)
        self.panel.changed.connect(self._on_panel_changed)
        layout.addWidget(self.panel, 1)

        self.nav = NavBar(None, "Weiter zu Schritt 2")
        self.nav.next.connect(lambda: self.go.emit("mapping"))
        self.generate_button = self.nav.add_button(
            "plant.yaml erzeugen", self.generate,
            "Setzungen speichern, Ausgaben nach out/schema/ schreiben und "
            "config/plant.yaml für Schritt 2 erzeugen")
        layout.addWidget(self.nav)

    # ── project binding ────────────────────────────────────────────────────

    def enter(self) -> None:
        self.dxf_row.set_path(self.project.input_path("dxf"))
        self.ifc_row.set_path(self.project.input_path("ifc"))
        dxf = self.project.input_path("dxf")
        self.read_button.setEnabled(dxf is not None and dxf.is_file())
        if self.panel.schema is None and dxf is not None and dxf.is_file():
            self.read()
        self._update_buttons()

    def reload(self) -> None:
        self.panel.dirty = False
        self.panel.clear()                 # the next enter() reads again

    def can_leave(self) -> bool:
        return self.panel.confirm_discard()

    def _set_input(self, kind: str, path: Path | None) -> None:
        """A new file for the project.  The row also reports when the focus
        merely left the field, so an unchanged path is no change; a new
        drawing asks about unsaved settings before it replaces the schema."""
        row = self.dxf_row if kind == "dxf" else self.ifc_row
        current = self.project.input_path(kind)
        if path is not None and not path.is_file():
            QtWidgets.QMessageBox.warning(self, "Datei fehlt", f"Nicht gefunden:\n{path}")
            row.set_path(current)
            return
        if same_file(path, current):
            row.set_path(current)
            return
        if kind == "dxf" and not self.panel.confirm_discard():
            row.set_path(current)
            return
        target = self.project.set_input(kind, path)
        self.project.save()
        row.set_path(target)
        if kind == "dxf":
            self.panel.dirty = False
            self.panel.clear()
            self.read_button.setEnabled(target is not None)
            if target is not None:
                self.read()
        else:
            self.panel.set_model(target)
        self.project_changed.emit()

    def read(self) -> None:
        if not self.panel.confirm_discard():
            return
        dxf = self.project.input_path("dxf")
        if dxf is None or not dxf.is_file():
            return
        self.panel.load(dxf, self.project.edits_path, self.project.input_path("ifc"),
                        self.ctx.drawing)
        self._update_buttons()

    def _on_panel_status(self, text: str, level: str) -> None:
        self.nav.status.set(text, level)

    def _on_panel_changed(self) -> None:
        self._update_buttons()
        if not self.panel.dirty:                     # saved: the edits file changed
            self.project_changed.emit()

    def _update_buttons(self) -> None:
        self.generate_button.setEnabled(self.panel.schema is not None)

    # ── completing the step ────────────────────────────────────────────────

    def generate(self) -> None:
        schema = self.panel.schema
        if schema is None:
            return
        pending = self.panel.open_items()
        if pending:
            answer = QtWidgets.QMessageBox.warning(
                self, "Offene Verknüpfungen",
                f"{len(pending)} Verknüpfungen sind noch offen:\n\n- " + "\n- ".join(pending)
                + "\n\nTrotzdem plant.yaml erzeugen? Die offenen Stellen fehlen dann darin.",
                QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No,
                QtWidgets.QMessageBox.StandardButton.No)
            if answer != QtWidgets.QMessageBox.StandardButton.Yes:
                return
        self.panel.save_edits()
        r = self.panel.report()
        plant = self.project.plant_path
        keep_from = plant if plant.exists() else None
        edits_name = self.project.edits_path.name
        try:
            write_outputs(schema, self.project.out_dir("schema"), r, edits_name)
            export_plant_yaml(schema, plant, r, keep_from, edits_name)
        except Exception as exc:                          # noqa: BLE001
            self.panel.append("error", f"Schreiben fehlgeschlagen: {exc}")
            self.nav.status.set("Schreiben fehlgeschlagen", "error")
            return
        summary = (f"{len(schema.switches)} Schalter, {len(schema.sectors)} Sektoren, "
                   f"plant.yaml erzeugt" + (f", {len(pending)} offen" if pending else ""))
        self.nav.status.set("plant.yaml erzeugt, weiter mit Schritt 2", "step")
        self.completed.emit(summary)
