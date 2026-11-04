"""
MappingPanel: die Bedienung des Laufs, der Bericht, der plant.yaml-Editor,
der Modellbaum (das Eingangs-IFC, wie es ankommt, um einen Befund zu einem
Teil zurückzuverfolgen) und die model.json, die der Lauf schrieb, roh und als
Adjazenz.  Dateien kennt es nur über configure(); das eigenständige Fenster
und die ifcMapping-App legen ihre eigenen Dateizeilen darum.

Ein Lauf ist ein Probelauf oder schreibt, je nach dem Umschalter «Probelauf |
Schreiben» links über dem Bericht.  Ein neues Panel steht auf Probelauf; dann
liegt über dem Bericht ein gelber Balken, und der Knopf heisst «Probelauf
starten», auf Schreiben «Ausführen und schreiben».
"""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtCore, QtWidgets

from common.theme import COLOURS, append_log, make_log_pane
from common.widgets import SegmentedSwitch
from fdkMapping.conventions import Conventions
from fdkMapping.gui.modeljsonview import ModelJsonView
from fdkMapping.gui.modeltree import ModelTree
from fdkMapping.gui.worker import MappingWorker, WorkerHandle
from fdkMapping.gui.yamledit import PlantYamlEditor
from fdkMapping.pipeline import MappingResult, output_targets

DRY_RUN, WRITE = "dry_run", "write"                 # die Schlüssel der beiden Stellungen des Umschalters


class MappingPanel(QtWidgets.QWidget):
    """Das Panel von Schritt 2; meldet finished, failed, status und busy_changed."""

    finished = QtCore.Signal(object)     # MappingResult
    failed = QtCore.Signal(str)
    status = QtCore.Signal(str, str)     # Text, Stufe
    busy_changed = QtCore.Signal(bool)

    def __init__(self) -> None:
        super().__init__()
        self.input_path: Path | None = None
        self.mapping_path: Path | None = None
        self.plant_path: Path | None = None
        self.out_dir: Path | None = None
        self.conv = Conventions()
        self.handle: WorkerHandle | None = None
        self.last_result: MappingResult | None = None
        self._build()

    def _build(self) -> None:
        """Oben der Umschalter, Fortschritt und der Startknopf, darunter der Balken des
        Probelaufs und die vier Reiter."""
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        row = QtWidgets.QHBoxLayout()
        self.dry_run_switch = SegmentedSwitch(
            [(DRY_RUN, "Probelauf", "Rechnet alles durch und prüft die Konfiguration gegen das "
                                    "Modell, schreibt aber keine Datei"),
             (WRITE, "Schreiben", "Schreibt das angereicherte IFC, die model.json und den "
                                  "Bericht in den Ausgabeordner")], DRY_RUN)
        self.dry_run_switch.chosen.connect(self._show_mode)
        row.addWidget(self.dry_run_switch)
        row.addStretch(1)
        self.progress = QtWidgets.QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedWidth(150)
        self.progress.hide()
        row.addWidget(self.progress)
        self.run_button = QtWidgets.QPushButton()
        self.run_button.setObjectName("run")
        self.run_button.setDefault(True)
        self.run_button.clicked.connect(lambda: self.start())
        row.addWidget(self.run_button)
        layout.addLayout(row)

        self.dry_run_bar = QtWidgets.QLabel("Probelauf: Es wird nichts geschrieben.")
        self.dry_run_bar.setObjectName("notice")
        self.dry_run_bar.setWordWrap(True)
        layout.addWidget(self.dry_run_bar)

        self.tabs = QtWidgets.QTabWidget()
        self.log = make_log_pane()
        self.tabs.addTab(self.log, "Bericht")
        self.yaml_editor = PlantYamlEditor()
        self.tabs.addTab(self.yaml_editor, "plant.yaml")
        self.model_tree = ModelTree()
        self.tabs.addTab(self.model_tree, "Modell (IFC-Eingang)")
        self.tabs.setTabToolTip(2, "Vorher: das IFC aus Revit, wie es ankommt, mit Typen, Vorkommnissen, "
                                   "Bezeichnungen, und was plant.yaml nennt, das es im Modell nicht gibt")
        self.model_json = ModelJsonView()
        self.tabs.addTab(self.model_json, "model.json (Ergebnis)")
        self.tabs.setTabToolTip(3, "Nachher: die model.json des letzten Laufs, roh, als Adjazenzliste "
                                   "und als Adjazenzmatrix")
        layout.addWidget(self.tabs, 1)
        self._show_mode()

    # ── Probelauf oder schreiben ──────────────────────────────────────────────

    @property
    def dry_run(self) -> bool:
        """Was der Umschalter sagt: True auf «Probelauf», False auf «Schreiben»."""
        return self.dry_run_switch.current() != WRITE

    def set_dry_run(self, on: bool) -> None:
        """Stellt den Umschalter auf «Probelauf» (True) oder «Schreiben» (False)."""
        self.dry_run_switch.set_current(DRY_RUN if on else WRITE)
        self._show_mode()

    def _show_mode(self) -> None:
        """Knopf, Balken und der Hinweis im leeren Bericht folgen dem Umschalter."""
        self.run_button.setText("Probelauf starten" if self.dry_run else "Ausführen und schreiben")
        self.log.setPlaceholderText(f"Noch nichts gelaufen. IFC wählen und auf „{self.run_button.text()}“ "
                                    f"klicken.")
        self.dry_run_bar.setVisible(self.dry_run)

    # ── Konfiguration ─────────────────────────────────────────────────────────

    def configure(self, input_path: Path | None, mapping_path: Path | None,
                  plant_path: Path | None, out_dir: Path | None,
                  conv: Conventions | None = None) -> None:
        """Setzt die Dateien eines Laufs und lädt Editor, Modellbaum und model.json neu."""
        self.input_path = Path(input_path) if input_path else None
        self.mapping_path = Path(mapping_path) if mapping_path else None
        self.plant_path = Path(plant_path) if plant_path else None
        self.out_dir = Path(out_dir) if out_dir else None
        self.conv = conv or self.conv
        if self.yaml_editor.path != self.plant_path or not self.yaml_editor.dirty:
            self.yaml_editor.load(self.plant_path)
        self.model_tree.set_sources(self.input_path, self.mapping_path, self.plant_path, self.conv)
        self.model_json.set_path(self.model_json_path())
        self.update_buttons()

    def model_json_path(self) -> Path | None:
        """Wohin ein Lauf die model.json schreibt: der Ausgabeordner oder out/ neben
        dem IFC, wie start() es macht."""
        out = self.out_dir or (self.input_path.parent / "out" if self.input_path else None)
        return output_targets(self.input_path or Path("model.ifc"), out)["json"] if out else None

    def missing(self) -> list[str]:
        """Was vor einem Lauf existieren muss, als deutsche Zeilen."""
        out = []
        for path, what in ((self.input_path, "IFC-Modell"),
                           (self.mapping_path, "mapping.csv"),
                           (self.plant_path, "plant.yaml")):
            if path is None or not path.exists():
                out.append(f"{what} fehlt" + (f": {path}" if path else ""))
        return out

    def update_buttons(self) -> None:
        """Der Startknopf geht nur, wenn alle Dateien da sind und nichts läuft."""
        self.run_button.setEnabled(not self.missing() and self.handle is None)

    # ── Ausführen ─────────────────────────────────────────────────────────────

    def start(self, dry_run: bool | None = None) -> None:
        """Startet einen Lauf im Hintergrund; fragt vorher nach ungespeicherter plant.yaml.
        Ohne dry_run gilt der Umschalter; ein ausdrücklicher Wert stellt ihn um, damit
        Balken und Knopf zeigen, was läuft."""
        problems = self.missing()
        if problems:
            QtWidgets.QMessageBox.warning(self, "Datei fehlt", "\n".join(problems))
            return
        if self.yaml_editor.dirty:
            answer = QtWidgets.QMessageBox.question(
                self, "plant.yaml geändert",
                "Die plant.yaml im Editor ist nicht gespeichert. Vor dem Lauf speichern?")
            if answer == QtWidgets.QMessageBox.StandardButton.Yes and not self.yaml_editor.save():
                return
        if dry_run is None:
            dry_run = self.dry_run
        elif dry_run != self.dry_run:
            self.set_dry_run(dry_run)
        self.log.clear()
        self.tabs.setCurrentIndex(0)
        self._set_busy(True)
        self.status.emit("Läuft …", "muted")
        worker = MappingWorker(self.input_path, self.mapping_path, self.plant_path,
                               self.out_dir or self.input_path.parent / "out",
                               dry_run, self.conv)
        worker.message.connect(self.append)
        worker.finished.connect(self._on_finished)
        worker.failed.connect(self._on_failed)
        self.handle = WorkerHandle(self, worker)
        self.handle.start()

    def _set_busy(self, busy: bool) -> None:
        """Schaltet Fortschrittsbalken und Knöpfe für die Dauer eines Laufs um."""
        self.run_button.setEnabled(not busy)
        self.progress.setVisible(busy)
        self.dry_run_switch.setEnabled(not busy)
        self.busy_changed.emit(busy)

    def _stop(self) -> None:
        """Beendet den Worker-Thread eines Laufs."""
        if self.handle is not None:
            self.handle.stop()
            self.handle = None

    @QtCore.Slot(str, str)
    def append(self, level: str, text: str) -> None:
        """Hängt eine Meldung in der Farbe ihrer Stufe an den Bericht."""
        append_log(self.log, level, text)

    @QtCore.Slot(object)
    def _on_finished(self, result: MappingResult) -> None:
        """Ende eines Laufs: Status melden, model.json neu zeigen, finished senden."""
        self._stop()
        self._set_busy(False)
        self.last_result = result
        r = result.report
        level = "error" if r.errors else "warn" if r.warnings else "step"
        text = r.summary() + (" (Probelauf)" if result.dry_run else "")
        self.status.emit(text, level)
        self.update_buttons()
        if not result.dry_run:
            self.model_json.set_path(self.model_json_path())
        self.finished.emit(result)

    @QtCore.Slot(str)
    def _on_failed(self, trace: str) -> None:
        """Ein Lauf ist mit einer Ausnahme abgebrochen: Traceback in den Bericht."""
        self._stop()
        self._set_busy(False)
        self.append("error", "Der Lauf ist abgebrochen:")
        self.append("error", trace.rstrip())
        self.status.emit("Abgebrochen", "error")
        self.update_buttons()
        self.failed.emit(trace)

    def shutdown(self) -> None:
        """Beendet einen laufenden Lauf, etwa beim Schliessen des Fensters."""
        self._stop()

    @staticmethod
    def colour(level: str) -> str:
        """Die Farbe einer Meldungsstufe."""
        return COLOURS.get(level, COLOURS["muted"])
