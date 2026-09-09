"""
Step 3: the switching simulation and the IDS check.  The SimulationPanel
of railbim does the work; this page binds it to the project: the enriched
IFC from out/mapping/, the IDS of the variant, the scenario and the check
result into out/simulation/.

The step counts as done when the check ran on the project's own enriched
IFC.  Loading that model again throws the result away, so the step turns
stale until the check runs again.  A model opened from elsewhere is shown
and can be checked, but never completes the step.
"""

from __future__ import annotations

import json
from pathlib import Path

from PySide6 import QtWidgets

from app.steps import StepContext, StepPage
from app.widgets import Header, NavBar
from common.theme import COLOURS
from common.widgets import open_path
from railbim.gui.dialogs import save_image_dialog
from railbim.gui.panel import SimulationPanel
from railbim.ids import IdsResult, result_from_json, result_markdown, result_to_json
from railbim.model import Loaded

RELOADED = "Modell neu geladen, Prüfung ausstehend"


class SimulationStep(StepPage):

    step = "simulation"

    def __init__(self, ctx: StepContext) -> None:
        super().__init__(ctx)
        self._foreign = False              # the shown model is not the project's own
        self._build()

    # ── layout ─────────────────────────────────────────────────────────────

    def _build(self) -> None:
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 12)
        layout.setSpacing(10)
        layout.addWidget(Header("3  Simulation und Prüfung",
                                "Klick auf ein Schaltgerät, der zugehörige Sektor wird "
                                "spannungsfrei. Dazu die Prüfung des Modells gegen die IDS "
                                "der Variante."))

        source = QtWidgets.QHBoxLayout()
        source.setSpacing(8)
        source.addWidget(QtWidgets.QLabel("Modell"))
        self.source_label = QtWidgets.QLabel("noch keines geladen")
        self.source_label.setObjectName("muted")
        source.addWidget(self.source_label, 1)
        self.from_step_button = QtWidgets.QPushButton("Aus Schritt 2 laden")
        self.from_step_button.setObjectName("run")
        self.from_step_button.setToolTip("Das angereicherte IFC aus out/mapping/ neu lesen. "
                                         "Ein Prüfergebnis verfällt dabei.")
        self.from_step_button.clicked.connect(lambda: self._load_own(auto=False))
        source.addWidget(self.from_step_button)
        other = QtWidgets.QPushButton("IFC öffnen …")
        other.clicked.connect(self.open_ifc)
        source.addWidget(other)
        json_button = QtWidgets.QPushButton("model.json öffnen …")
        json_button.clicked.connect(self.open_model_json)
        source.addWidget(json_button)
        layout.addLayout(source)

        self.panel = SimulationPanel(self.ctx.simulation)
        self.panel.set_ids(self.ctx.simulation.ids_path)
        self.panel.status.connect(lambda text, level: self.nav.status.set(text, level))
        self.panel.model_loaded.connect(self._on_loaded)
        self.panel.checked.connect(self._on_checked)
        self.panel.scenario_changed.connect(self._save_scenario)
        layout.addWidget(self.panel, 1)

        self.nav = NavBar("Zurück zu Schritt 2", None)
        self.nav.back.connect(lambda: self.go.emit("mapping"))
        self.nav.add_button("Ansicht als Bild …", self.save_image, "Die 3D-Ansicht als PNG speichern")
        self.nav.add_button("Prüfbericht öffnen", lambda: open_path(self, self.project.check_report_path))
        layout.addWidget(self.nav)

    # ── project binding ────────────────────────────────────────────────────

    def enter(self) -> None:
        enriched = self.project.enriched_ifc
        available = enriched is not None and enriched.exists()
        self.from_step_button.setEnabled(available)
        if self.panel.current is None:
            if available:
                self._load_own(auto=True)
            else:
                self.nav.status.set("Kein angereichertes IFC. Schritt 2 schreibt es nach out/mapping/, "
                                    "oder ein IFC von der Platte öffnen.", "warn")
        elif self.project.status_of("mapping") == "stale" and not self._foreign:
            self.nav.status.set("Schritt 2 ist veraltet: das Modell entspricht nicht mehr der "
                                "aktuellen plant.yaml.", "warn")

    def reload(self) -> None:
        """Files or configuration changed underneath: drop the model, take
        the conventions and the IDS in force; the next enter() loads."""
        self.panel.clear()
        self._foreign = False
        self.source_label.setText("noch keines geladen")
        self.source_label.setStyleSheet(f"color: {COLOURS['muted']};")
        self.panel.set_conventions(self.ctx.simulation)
        self.panel.set_ids(self.ctx.simulation.ids_path)

    # ── loading ────────────────────────────────────────────────────────────

    def _load_own(self, auto: bool) -> None:
        """The project's enriched IFC.  A reload by hand invalidates the
        step; the first load when the page opens does not."""
        enriched = self.project.enriched_ifc
        if enriched is None or not enriched.exists():
            return
        had_result = self.panel.result is not None
        if not self.panel.load_ifc(enriched):
            return
        self._foreign = False
        if auto:
            self._restore_result()
        elif had_result or self.project.status_of("simulation") == "done":
            self.project.invalidate_step("simulation", RELOADED)
            self.project.save()
            self.project_changed.emit()
        if self.project.status_of("mapping") == "stale":
            self.nav.status.set("Geladen, aber Schritt 2 ist veraltet: das Modell entspricht "
                                "nicht mehr der aktuellen plant.yaml.", "warn")

    def open_ifc(self) -> None:
        start = str(self.project.out_dir("mapping"))
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "IFC öffnen", start, "IFC-Dateien (*.ifc)")
        if path:
            self._load_other(Path(path), is_json=False)

    def open_model_json(self) -> None:
        start = str(self.project.out_dir("mapping"))
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "model.json öffnen", start, "JSON (*.json)")
        if path:
            self._load_other(Path(path), is_json=True)

    def _load_other(self, path: Path, is_json: bool) -> None:
        enriched = self.project.enriched_ifc
        if not is_json and enriched is not None and path.resolve() == enriched.resolve():
            self._load_own(auto=False)
            return
        ok = self.panel.load_json(path) if is_json else self.panel.load_ifc(path)
        if ok:
            self._foreign = True
            self.nav.status.set(f"Geladen: {self.panel.summary()}. Fremdes Modell, eine Prüfung "
                                f"zählt nicht für das Projekt.", "warn")

    def _on_loaded(self, loaded: Loaded) -> None:
        self.source_label.setText(f"{self.panel.index.name}   ({Path(loaded.source).name})")
        self.source_label.setStyleSheet(f"color: {COLOURS['text']};")
        self._restore_scenario()

    # ── scenario: switch positions and lens, per model file ────────────────

    def _restore_scenario(self) -> None:
        path = self.project.scenario_path
        if not path.exists():
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        self.panel.apply_scenario(data)

    def _save_scenario(self) -> None:
        if self.panel.current is None:
            return
        path = self.project.scenario_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.panel.scenario(), indent=2), encoding="utf-8")

    # ── the check, and with it the step ────────────────────────────────────

    def _restore_result(self) -> None:
        """A result from an earlier session, shown again when the step is
        still done on this very file."""
        path = self.project.check_result_path
        if self.project.status_of("simulation") != "done" or not path.exists():
            return
        try:
            result = result_from_json(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            return
        self.panel.set_result(result)
        self.nav.status.set(f"Erledigt: {self.panel.check_summary()}", "step")

    def _on_checked(self, result: IdsResult) -> None:
        if self._foreign:
            self.nav.status.set(f"Prüfung des fremden Modells: {self.panel.check_summary()}. "
                                f"Nicht gespeichert.", "warn" if result.failed else "step")
            self.panel.show_report()
            return
        report = self.project.check_report_path
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(result_markdown(result, self.panel.index.name), encoding="utf-8")
        self.project.check_result_path.write_text(
            json.dumps(result_to_json(result), indent=2, ensure_ascii=False), encoding="utf-8")
        self.completed.emit(self.panel.check_summary())
        self.panel.show_report()

    def save_image(self) -> None:
        if self.panel.current is None:
            return
        target = self.project.out_dir("simulation") / "ansicht.png"
        target.parent.mkdir(parents=True, exist_ok=True)
        saved = save_image_dialog(self, self.panel.snapshot(), target)
        if saved:
            self.nav.status.set(f"Ansicht gespeichert: {saved}", "step")
