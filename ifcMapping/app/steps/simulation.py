"""
Schritt 3: die Schaltsimulation und die IDS-Prüfung.  Die Arbeit macht das
SimulationPanel von ifcSimulation; diese Seite bindet es an das Projekt: das
angereicherte IFC aus out/mapping/, die geltende IDS, Szenario und
Prüfergebnis nach out/simulation/.

Die geltende IDS ist die, die die Konfiguration nennt, ausser das Projekt hat
eine eigene gewählt, geändert oder geschrieben; diese liegen unter
config/ids/ (siehe app.config.projectids).  Eine andere IDS oder eine
gespeicherte Änderung an ihr verwirft das Prüfergebnis, und der Schritt wird
über seinen Fingerabdruck veraltet.

Der Schritt gilt als erledigt, wenn die Prüfung am eigenen angereicherten IFC
des Projekts lief.  Dieses Modell neu zu laden verwirft das Ergebnis, so wird
der Schritt veraltet, bis die Prüfung wieder läuft.  Ein Modell von anderswo
wird gezeigt und lässt sich prüfen, schliesst den Schritt aber nie ab.

Verschwindet die Seite (ein anderer Schritt, die Konfiguration, ein anderer
Reiter, der Reiter oder das Fenster schliesst), schreibt sie das Vorschaubild
der Startseite nach out/simulation/vorschau.png: das eigene Modell, wie es die
3D-Ansicht zuletzt zeigte, auf durchsichtigem Grund.  Kein Schritt hängt davon ab.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from app.config import projectids
from app.project import PREVIEW_SIZE
from app.steps import StepContext, StepPage
from app.widgets import Header, NavBar
from common.theme import set_tone
from common.widgets import open_path
from ifcSimulation.gui.dialogs import save_image_dialog
from ifcSimulation.gui.idseditor import IdsEditor
from ifcSimulation.gui.panel import SimulationPanel
from ifcSimulation.ids import IdsResult, new_ids_text, result_from_json, result_markdown, result_to_json
from ifcSimulation.model import Loaded

RELOADED = "Modell neu geladen, Prüfung ausstehend"
LOCKED_IDS = "Vorgabe der Variante unter variants/, hier schreibgeschützt."

log = logging.getLogger(__name__)


class SimulationStep(StepPage):
    """Die Seite von Schritt 3."""

    step = "simulation"

    def __init__(self, ctx: StepContext) -> None:
        super().__init__(ctx)
        self._foreign = False              # das gezeigte Modell ist nicht das eigene des Projekts
        self.ids_editor: IdsEditor | None = None
        self._build()

    # ── Aufbau ────────────────────────────────────────────────────────────────

    @staticmethod
    def _row_label(text: str) -> QtWidgets.QLabel:
        """Eine Zeilenbeschriftung mit fester Mindestbreite."""
        label = QtWidgets.QLabel(text)
        label.setMinimumWidth(52)
        return label

    def _build(self) -> None:
        """Kopf, Modellzeile, IDS-Zeile, das SimulationPanel und die NavBar."""
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 12)
        layout.setSpacing(10)
        layout.addWidget(Header("3  Simulation und Prüfung",
                                "Klick auf ein Schaltgerät, der zugehörige Sektor wird "
                                "spannungsfrei. Dazu die Prüfung des Modells gegen die IDS, "
                                "die der Variante oder eine eigene des Projekts."))

        source = QtWidgets.QHBoxLayout()
        source.setSpacing(8)
        source.addWidget(self._row_label("Modell"))
        self.source_label = QtWidgets.QLabel("noch keines geladen")
        set_tone(self.source_label, "muted")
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

        ids_row = QtWidgets.QHBoxLayout()
        ids_row.setSpacing(8)
        ids_row.addWidget(self._row_label("IDS"))
        self.ids_label = QtWidgets.QLabel("")
        ids_row.addWidget(self.ids_label, 1)
        for text, handler, tip in (
                ("Wählen …", self.choose_ids,
                 "Eine andere IDS-Datei nehmen; sie wird nach config/ids/ kopiert"),
                ("Neu …", self.new_ids,
                 "Eine neue IDS unter config/ids/ anlegen und bearbeiten"),
                ("Bearbeiten …", self.edit_ids,
                 "Die IDS öffnen und ändern; die Vorgabe der Variante wird dafür ins Projekt kopiert")):
            button = QtWidgets.QPushButton(text)
            button.setToolTip(tip)
            button.clicked.connect(handler)
            ids_row.addWidget(button)
        self.default_ids_button = QtWidgets.QPushButton("Vorgabe verwenden")
        self.default_ids_button.setToolTip("Wieder gegen die IDS der Konfiguration prüfen; "
                                           "die eigene Datei bleibt unter config/ids/")
        self.default_ids_button.clicked.connect(self.use_default_ids)
        ids_row.addWidget(self.default_ids_button)
        layout.addLayout(ids_row)

        self.panel = SimulationPanel(self.ctx.simulation)
        self.panel.status.connect(lambda text, level: self.nav.status.set(text, level))
        self.panel.model_loaded.connect(self._on_loaded)
        self.panel.checked.connect(self._on_checked)
        self.panel.scenario_changed.connect(self._save_scenario)
        self.panel.ids_requested.connect(self.edit_ids)
        layout.addWidget(self.panel, 1)
        self._bind_ids()

        self.nav = NavBar("Zurück zu Schritt 2", None)
        self.nav.back.connect(lambda: self.go.emit("mapping"))
        self.nav.add_button("Ansicht als Bild …", self.save_image, "Die 3D-Ansicht als PNG speichern")
        self.nav.add_button("Prüfbericht öffnen", lambda: open_path(self, self.project.check_report_path))
        layout.addWidget(self.nav)

    # ── Bindung ans Projekt ───────────────────────────────────────────────────

    def enter(self) -> None:
        """Lädt beim ersten Betreten das angereicherte IFC und warnt, wenn Schritt 2 veraltet ist."""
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
        """Dateien oder Konfiguration haben sich darunter geändert: das Modell
        verwerfen, Konventionen und geltende IDS übernehmen; das nächste enter() lädt."""
        self.panel.clear()
        self._foreign = False
        self.source_label.setText("noch keines geladen")
        set_tone(self.source_label, "muted")
        self.panel.set_conventions(self.ctx.simulation)
        self._bind_ids()
        if self.ids_editor is not None and not self.ids_editor.editor.dirty:
            self._follow_editor()

    # ── die IDS ───────────────────────────────────────────────────────────────

    def _ids_path(self) -> Path | None:
        """Die geltende IDS: die eigene des Projekts, sonst die der Konfiguration."""
        if self.project.ids:
            return self.project.path(self.project.ids)
        return self.ctx.simulation.ids_path

    def _bind_ids(self) -> None:
        """Die geltende IDS ins Panel und in die Zeile darüber."""
        path = self._ids_path()
        self.panel.set_ids(path)
        own = bool(self.project.ids)
        self.ids_label.setText(f"{path.name}   ({projectids.describe(self.project, path)})" if path
                               else "keine, die Konfiguration nennt keine (simulation.ids)")
        self.ids_label.setToolTip(str(path) if path else "")
        set_tone(self.ids_label, "accent" if own else None)
        self.default_ids_button.setVisible(own)

    def _ids_changed(self) -> None:
        """Eine andere IDS oder dieselbe gespeichert: Das Panel liest sie, das alte
        Ergebnis ist weg.  Ist die IDS noch die, gegen die der Schritt geprüft
        wurde, kommt das gespeicherte Ergebnis zurück."""
        self.project.save()
        self._bind_ids()
        self.project.refresh_status()
        self.project_changed.emit()
        if self.panel.current is not None and not self._foreign:
            self._restore_result()
        if self.panel.result is None:
            path = self._ids_path()
            self.nav.status.set(f"IDS {path.name if path else 'keine'}: die Prüfung steht aus.", "muted")

    def choose_ids(self) -> None:
        """Nimmt eine andere IDS-Datei; sie wird nach config/ids/ kopiert."""
        current = self._ids_path()
        start = str(current.parent if current else self.project.folder)
        chosen, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "IDS wählen", start, "IDS (*.ids *.xml);;Alle Dateien (*)")
        if not chosen or not self._editor_may_switch():
            return
        try:
            projectids.use(self.project, Path(chosen))
        except OSError as exc:
            QtWidgets.QMessageBox.warning(self, "IDS nicht übernommen", str(exc))
            return
        self._ids_changed()
        self._follow_editor()

    def new_ids(self) -> None:
        """Legt eine neue IDS unter config/ids/ an und öffnet sie zum Bearbeiten."""
        if not self._editor_may_switch():
            return
        title, ok = QtWidgets.QInputDialog.getText(
            self, "Neue IDS", "Titel der IDS; er gibt auch den Dateinamen unter config/ids/:",
            QtWidgets.QLineEdit.EchoMode.Normal, f"{self.project.name} Prüfregeln")
        title = title.strip()
        if not ok or not title:
            return
        conv = self.ctx.simulation
        try:
            projectids.create(self.project, title,
                              new_ids_text(title, conv.pset_designation, conv.designation_key))
        except OSError as exc:
            QtWidgets.QMessageBox.warning(self, "IDS nicht angelegt", str(exc))
            return
        self._ids_changed()
        self.edit_ids()

    def edit_ids(self) -> None:
        """Öffnet die geltende IDS in einem eigenen Fenster.  Die Vorgabe der
        Variante öffnet schreibgeschützt, mit einem Knopf, der sie ins Projekt
        kopiert, um sie dort zu ändern."""
        path = self._ids_path()
        if path is None:
            self.new_ids()
            return
        if self.ids_editor is None:
            self.ids_editor = IdsEditor(self)
            self.ids_editor.saved.connect(lambda _: self._ids_changed())
            self.ids_editor.copy_requested.connect(self._copy_ids_into_project)
        editor = self.ids_editor
        if editor.path != path:
            if editor.isVisible() and not editor.confirm_close():
                return
            self._load_editor(path)
        elif not editor.editor.dirty:
            self._load_editor(path)                      # die Datei kann sich auf der Platte geändert haben
        editor.show()
        editor.raise_()
        editor.activateWindow()

    def use_default_ids(self) -> None:
        """Prüft wieder gegen die IDS der Konfiguration; die eigene Datei bleibt liegen."""
        if not self._editor_may_switch():
            return
        projectids.use(self.project, None)
        self._ids_changed()
        self._follow_editor()

    def _load_editor(self, path: Path | None) -> None:
        """Lädt eine IDS in den Editor; eine von ausserhalb des Projekts schreibgeschützt."""
        if path is None:
            self.ids_editor.close()
        elif projectids.inside(self.project, path):
            self.ids_editor.load(path, note=f"{projectids.relative(self.project, path)} im Projekt")
        else:
            self.ids_editor.load(path, read_only=LOCKED_IDS, note=str(path),
                                 copy_text="Ins Projekt kopieren und bearbeiten")

    def _copy_ids_into_project(self) -> None:
        """Kopiert die IDS aus dem Editor ins Projekt und setzt die Kopie in Kraft."""
        source = self.ids_editor.path if self.ids_editor is not None else None
        if source is None:
            return
        try:
            copy = projectids.use(self.project, source)
        except OSError as exc:
            QtWidgets.QMessageBox.warning(self, "IDS nicht kopiert", str(exc))
            return
        self._ids_changed()
        self._load_editor(copy)

    def _editor_may_switch(self) -> bool:
        """Ein offener Editor mit ungespeicherten Änderungen fragt, bevor die IDS wechselt."""
        editor = self.ids_editor
        return editor is None or not editor.isVisible() or editor.confirm_close()

    def _follow_editor(self) -> None:
        """Ein offener Editor zeigt die geltende IDS."""
        if self.ids_editor is not None and self.ids_editor.isVisible():
            self._load_editor(self._ids_path())

    # ── Laden ─────────────────────────────────────────────────────────────────

    def _load_own(self, auto: bool) -> None:
        """Das angereicherte IFC des Projekts.  Neu laden von Hand macht den Schritt
        ungültig; das erste Laden beim Öffnen der Seite nicht."""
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
        """Öffnet ein IFC von irgendwo."""
        start = str(self.project.out_dir("mapping"))
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "IFC öffnen", start, "IFC-Dateien (*.ifc)")
        if path:
            self._load_other(Path(path), is_json=False)

    def open_model_json(self) -> None:
        """Öffnet eine model.json von irgendwo."""
        start = str(self.project.out_dir("mapping"))
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "model.json öffnen", start, "JSON (*.json)")
        if path:
            self._load_other(Path(path), is_json=True)

    def _load_other(self, path: Path, is_json: bool) -> None:
        """Lädt ein fremdes Modell; eine Prüfung daran zählt nicht für das Projekt."""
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
        """Zeigt das geladene Modell in der Modellzeile und stellt das gespeicherte Szenario her."""
        self.source_label.setText(f"{self.panel.index.name}   ({Path(loaded.source).name})")
        set_tone(self.source_label, None)
        self._restore_scenario()

    # ── Szenario: Schalterstellungen und Linse, pro Modelldatei ───────────────

    def _restore_scenario(self) -> None:
        """Übernimmt Stellungen, Linse und Palette aus szenario.json, wenn sie zum Modell passt."""
        path = self.project.scenario_path
        if not path.exists():
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        self.panel.apply_scenario(data)

    def _save_scenario(self) -> None:
        """Schreibt Stellungen, Linse und Palette nach szenario.json."""
        if self.panel.current is None:
            return
        path = self.project.scenario_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.panel.scenario(), indent=2), encoding="utf-8")

    # ── die Prüfung und damit der Schritt ─────────────────────────────────────

    def _restore_result(self) -> None:
        """Ein Ergebnis aus einer früheren Sitzung, wieder gezeigt, wenn der Schritt
        auf genau dieser Datei noch erledigt ist."""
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
        """Nach einer Prüfung: am eigenen Modell Bericht und Ergebnis schreiben und den
        Schritt abschliessen, an einem fremden nur den Bericht zeigen.
        """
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
        """Speichert die 3D-Ansicht als PNG unter out/simulation/."""
        if self.panel.current is None:
            return
        target = self.project.out_dir("simulation") / "ansicht.png"
        target.parent.mkdir(parents=True, exist_ok=True)
        saved = save_image_dialog(self, self.panel.snapshot(), target)
        if saved:
            self.nav.status.set(f"Ansicht gespeichert: {saved}", "step")

    # ── das Vorschaubild der Startseite ───────────────────────────────────────

    def hideEvent(self, event: QtGui.QHideEvent) -> None:              # noqa: N802
        """Die Seite verschwindet (ein anderer Schritt, die Konfiguration, ein anderer
        Reiter, der Reiter oder das Fenster schliesst): Zeit für das Vorschaubild.  Das
        Fenster zu minimieren, ein spontanes Ereignis des Fenstersystems, zählt nicht."""
        super().hideEvent(event)
        if not event.spontaneous():
            self.save_preview()

    def save_preview(self) -> bool:
        """Schreibt das Vorschaubild nach out/simulation/vorschau.png: das ganze Modell
        mit Drehung, Neigung, Projektion und Farben, die die 3D-Ansicht gerade hat,
        auf durchsichtigem Grund.  Nur für das eigene Modell des Projekts, nur, wenn
        die Ansicht schon gezeichnet wurde, und nie in einen Projektordner, den es
        nicht mehr gibt.  project.json und der Schrittstatus bleiben, wie sie sind;
        misslingt das Schreiben, steht es nur im Protokoll.  True, wenn das Bild
        geschrieben wurde."""
        if self.panel.current is None or self._foreign or not self.project.file.exists():
            return False
        image = self.panel.preview(*PREVIEW_SIZE)
        if image.isNull():                       # noch nie gezeichnet, oder ohne Geometrie
            return False
        target = self.project.preview_path
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            log.warning("Vorschaubild nicht geschrieben: %s", exc)
            return False
        # QSaveFile schreibt in eine temporäre Datei daneben und ersetzt die alte erst
        # mit commit(); ohne commit() verwirft es sie.  Die Startseite liest so nie
        # ein halbes Bild.
        file = QtCore.QSaveFile(str(target))
        if file.open(QtCore.QIODevice.OpenModeFlag.WriteOnly) and image.save(file, "PNG") and file.commit():
            return True
        log.warning("Vorschaubild nicht geschrieben: %s: %s", target, file.errorString())
        return False
