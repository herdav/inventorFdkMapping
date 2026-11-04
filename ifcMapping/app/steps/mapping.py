"""
Schritt 2: das FDK-Mapping.  Die Arbeit macht das MappingPanel von
fdkMapping; diese Seite bindet es an das Projekt: das IFC aus input/,
plant.yaml aus config/, mapping.csv aus der Variante, die Ergebnisse nach
out/mapping/.
"""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtWidgets

from app.steps import StepContext, StepPage
from app.widgets import Header, NavBar, PathRow
from common.widgets import open_path
from fdkMapping.gui.panel import MappingPanel
from fdkMapping.pipeline import MappingResult


class MappingStep(StepPage):
    """Die Seite von Schritt 2."""

    step = "mapping"

    def __init__(self, ctx: StepContext) -> None:
        super().__init__(ctx)
        # Was die Statuszeile vor dem nächsten Lauf sagt: (Ergebnis eines Probelaufs
        # oder "", Stufe); None, solange sie etwas anderes zeigt
        self._waiting: tuple[str, str] | None = None
        self._build()

    def _build(self) -> None:
        """Kopf, Dateizeilen für IFC, plant.yaml und mapping.csv, das MappingPanel und die NavBar."""
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 12)
        layout.setSpacing(10)
        layout.addWidget(Header("2  FDK-Mapping",
                                "Reichert den IFC-Export nach dem Fachdatenkatalog an: Klassen, "
                                "Property Sets, Ports, Sektoren, Antriebssysteme, Baugruppe. "
                                "Erst als Probelauf prüfen, dann schreiben."))

        files = QtWidgets.QGroupBox("Dateien")
        grid = QtWidgets.QVBoxLayout(files)
        grid.setSpacing(6)
        self.ifc_row = PathRow("IFC-Modell", "der Export aus Revit, wird nach input/ kopiert",
                               filter_="IFC-Dateien (*.ifc)", title="IFC-Modell wählen")
        self.ifc_row.changed.connect(self._set_ifc)
        grid.addWidget(self.ifc_row)
        self.plant_row = PathRow("plant.yaml", "aus Schritt 1, im Reiter plant.yaml unten zu bearbeiten",
                                 read_only=True)
        self.plant_row.button.setText("Öffnen")
        self.plant_row.button.clicked.disconnect()
        self.plant_row.button.clicked.connect(lambda: open_path(self, self.project.plant_path))
        grid.addWidget(self.plant_row)
        self.mapping_row = PathRow("mapping.csv", "aus der Variante", read_only=True)
        self.mapping_row.button.setText("Öffnen")
        self.mapping_row.button.clicked.disconnect()
        self.mapping_row.button.clicked.connect(
            lambda: open_path(self, self.ctx.variant.file("mapping", "table")))
        grid.addWidget(self.mapping_row)
        layout.addWidget(files)

        self.panel = MappingPanel()
        self.panel.status.connect(self._panel_status)
        self.panel.finished.connect(self._on_finished)
        self.panel.dry_run_switch.chosen.connect(self._follow_switch)
        self.panel.yaml_editor.saved.connect(lambda _: self._on_yaml_saved())
        layout.addWidget(self.panel, 1)

        self.nav = NavBar("Zurück zu Schritt 1", "Weiter zur Simulation")
        self.nav.back.connect(lambda: self.go.emit("schema"))
        self.nav.next.connect(lambda: self.go.emit("simulation"))
        self.nav.add_button("Bericht öffnen", lambda: open_path(self, self.project.out_dir("mapping") / "bericht.md"))
        self.nav.add_button("Ausgabeordner", lambda: open_path(self, self.project.out_dir("mapping")))
        layout.addWidget(self.nav)

    # ── Bindung ans Projekt ───────────────────────────────────────────────────

    def enter(self) -> None:
        """Gibt dem Panel die Dateien des Projekts und zeigt den Stand des Schritts."""
        self.ifc_row.set_path(self.project.input_path("ifc"))
        self.plant_row.set_path(self.project.plant_path)
        self.mapping_row.set_path(self.ctx.variant.file("mapping", "table"))
        self.panel.configure(self.project.input_path("ifc"),
                             self.ctx.variant.file("mapping", "table"),
                             self.project.plant_path, self.project.out_dir("mapping"),
                             self.ctx.mapping)
        problems = self.panel.missing()
        state = self.project.steps["mapping"]
        self._waiting = None
        if problems:
            self.nav.status.set("; ".join(problems) + ". " + (
                "Schritt 1 erzeugt plant.yaml." if any("plant" in p for p in problems) else ""),
                "warn")
        elif state.status == "done":
            self.nav.status.set(f"Erledigt: {state.summary}", "step")
        elif state.status == "stale":
            self.nav.status.set("Veraltet: plant.yaml oder IFC haben sich seit dem Lauf geändert", "warn")
        else:
            self._wait("", "muted")
        self._update_next()

    def reload(self) -> None:
        """Verwirft den geladenen Editorinhalt; das nächste enter() konfiguriert neu."""
        self.panel.yaml_editor.load(None)  # das nächste enter() konfiguriert neu

    def can_leave(self) -> bool:
        """Nicht während eines Laufs; fragt nach ungespeicherter plant.yaml."""
        if self.panel.handle is not None:
            QtWidgets.QMessageBox.information(self, "Lauf aktiv", "Das Mapping läuft noch.")
            return False
        editor = self.panel.yaml_editor
        if editor.dirty:
            answer = QtWidgets.QMessageBox.question(
                self, "plant.yaml geändert",
                "Die plant.yaml im Editor ist nicht gespeichert. Jetzt speichern?",
                QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No
                | QtWidgets.QMessageBox.StandardButton.Cancel)
            if answer == QtWidgets.QMessageBox.StandardButton.Cancel:
                return False
            if answer == QtWidgets.QMessageBox.StandardButton.Yes:
                return editor.save()
            editor.reload()
        return True

    def _set_ifc(self, path: Path | None) -> None:
        """Übernimmt ein neues IFC ins Projekt."""
        if path is not None and not path.is_file():
            QtWidgets.QMessageBox.warning(self, "Datei fehlt", f"Nicht gefunden:\n{path}")
            self.ifc_row.set_path(self.project.input_path("ifc"))
            return
        self.project.set_input("ifc", path)
        self.project.save()
        self.project_changed.emit()
        self.enter()

    def _on_yaml_saved(self) -> None:
        """Nach dem Speichern der plant.yaml: Projekt speichern und den Modellbaum auffrischen."""
        self.project.touch()
        self.project.save()
        self.project_changed.emit()
        self._update_next()
        if self.panel.model_tree.isVisible():
            self.panel.model_tree.refresh()

    def _update_next(self) -> None:
        """«Weiter» geht erst, wenn das angereicherte IFC existiert."""
        enriched = self.project.enriched_ifc
        self.nav.next_button.setEnabled(enriched is not None and enriched.exists())

    # ── die Statuszeile vor dem nächsten Lauf ─────────────────────────────────

    def _wait(self, summary: str, level: str) -> None:
        """Die Statuszeile wartet auf den nächsten Lauf: bereit oder, nach einem
        Probelauf, sein Ergebnis (summary).  Was sie dazu sagt, folgt dem Umschalter."""
        self._waiting = (summary, level)
        self._follow_switch()

    def _follow_switch(self, _key: str = "") -> None:
        """Der Umschalter hat gewechselt (oder die Zeile ist neu): Wartet sie auf den
        nächsten Lauf, nennt sie, was er tun wird."""
        if self._waiting is None:
            return
        summary, level = self._waiting
        dry_run = self.panel.dry_run
        if not summary:
            text = "Bereit für den Probelauf" if dry_run else "Bereit zum Schreiben"
        elif dry_run:
            text = f"{summary}, Probelauf. Auf „Schreiben“ umstellen und erneut ausführen, um zu schreiben."
        else:
            text = f"{summary}, Probelauf. Erneut ausführen, um zu schreiben."
        self.nav.status.set(text, level)

    def _panel_status(self, text: str, level: str) -> None:
        """Was das Panel meldet (der Lauf beginnt, endet oder bricht ab), ersetzt die
        wartende Zeile."""
        self._waiting = None
        self.nav.status.set(text, level)

    # ── den Schritt abschliessen ──────────────────────────────────────────────

    def _on_finished(self, result: MappingResult) -> None:
        """Ein Probelauf meldet nur; ein schreibender Lauf schliesst den Schritt ab."""
        r = result.report
        if result.dry_run:
            self._wait(r.summary(), "warn" if r.warnings or r.errors else "step")
            return
        if r.errors:
            self.nav.status.set(r.summary() + ", die Ausgabe ist unvollständig", "error")
        summary = (f"{result.products} Produkte, {r.summary()}")
        self._update_next()
        self.completed.emit(summary)
