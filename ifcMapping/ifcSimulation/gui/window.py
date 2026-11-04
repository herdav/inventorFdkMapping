"""
Das eigenständige Fenster von ifcSimulation: eine Modellzeile und eine
IDS-Zeile über dem SimulationPanel, Knöpfe für Bericht und Bild darunter.  Die
IDS öffnet in einem eigenen Editor; die IDS einer Variante bleibt dort, wie
sie ist, eine geänderte Kopie wird anderswo gespeichert.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6 import QtGui, QtWidgets

from common.theme import apply_theme, set_tone
from common.translation import install_translations
from common.variant import VARIANTS_DIR, default_variant
from ifcSimulation.conventions import Conventions
from ifcSimulation.gui.dialogs import save_image_dialog
from ifcSimulation.gui.idseditor import IdsEditor
from ifcSimulation.gui.panel import SimulationPanel
from ifcSimulation.ids import result_markdown
from ifcSimulation.locate import DEFAULT_INPUT, DEFAULT_OUT, newest_model

LOCKED_IDS = "Die IDS einer Variante unter variants/, hier schreibgeschützt."


class MainWindow(QtWidgets.QMainWindow):
    """Hauptfenster: Dateizeilen, SimulationPanel und Ergebniszeile."""

    def __init__(self, preset: Path | None = None) -> None:
        super().__init__()
        self.setWindowTitle("ifcSimulation: Schaltsimulation")
        self.resize(1500, 920)
        self.setAcceptDrops(True)
        self.ids_editor: IdsEditor | None = None
        # Konventionen aus der ersten Variante; ohne lesbare Variante gelten die Vorgaben
        variant = None
        try:
            variant = default_variant()
        except Exception:                                 # noqa: BLE001
            pass
        self.conv = Conventions.from_variant(variant)
        self._build_ui()
        if self.conv.ids_path is not None:
            self.ids_field.setText(str(self.conv.ids_path))
        self._ids_changed()
        # Ohne Vorgabe das neueste angereicherte IFC unter projects/ laden
        model = preset or newest_model(DEFAULT_INPUT)
        if model:
            self.model_field.setText(str(model))
            self._load()

    # ── Aufbau ────────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        """Kopf, Dateizeilen, Panel und Ergebniszeile untereinander."""
        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        layout = QtWidgets.QVBoxLayout(central)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(12)
        layout.addWidget(self._header())
        layout.addWidget(self._paths_box())
        self.panel = SimulationPanel(self.conv)
        self.panel.status.connect(self._set_status)
        self.panel.checked.connect(lambda _: self._update_buttons())
        self.panel.model_loaded.connect(lambda _: self._update_buttons())
        self.panel.ids_requested.connect(self._edit_ids)
        layout.addWidget(self.panel, 1)
        layout.addLayout(self._result_row())
        self._update_buttons()

    def _header(self) -> QtWidgets.QWidget:
        """Titel und Untertitel des Fensters."""
        box = QtWidgets.QWidget()
        column = QtWidgets.QVBoxLayout(box)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(2)
        title = QtWidgets.QLabel("Schaltsimulation und IDS-Prüfung")
        title.setObjectName("title")
        column.addWidget(title)
        subtitle = QtWidgets.QLabel(
            "Liest das angereicherte IFC (oder ein model.json), schaltet Sektoren "
            "spannungsfrei und prüft das Modell gegen eine IDS")
        subtitle.setObjectName("subtitle")
        column.addWidget(subtitle)
        return box

    def _path_row(self, grid, row, label, placeholder, chooser) -> QtWidgets.QLineEdit:
        """Eine Zeile mit Beschriftung, Pfadfeld und Knopf «Wählen …»; gibt das Feld zurück."""
        grid.addWidget(QtWidgets.QLabel(label), row, 0)
        field = QtWidgets.QLineEdit()
        field.setPlaceholderText(placeholder)
        grid.addWidget(field, row, 1)
        button = QtWidgets.QPushButton("Wählen …")
        button.clicked.connect(chooser)
        grid.addWidget(button, row, 2)
        return field

    def _paths_box(self) -> QtWidgets.QGroupBox:
        """Die Dateizeilen für Modell und IDS mit ihren Knöpfen."""
        box = QtWidgets.QGroupBox("Dateien")
        grid = QtWidgets.QGridLayout(box)
        grid.setColumnStretch(1, 1)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        self.model_field = self._path_row(
            grid, 0, "Modell", "angereichertes IFC oder model.json, wählen oder hierher ziehen",
            self._choose_model)
        self.model_field.returnPressed.connect(self._load)
        self.load_button = QtWidgets.QPushButton("Laden")
        self.load_button.setObjectName("run")
        self.load_button.clicked.connect(self._load)
        grid.addWidget(self.load_button, 0, 3)
        self.ids_field = self._path_row(
            grid, 1, "IDS", "Regeln für die Prüfung, Vorgabe aus der Variante", self._choose_ids)
        self.ids_field.editingFinished.connect(self._ids_changed)
        edit_button = QtWidgets.QPushButton("Bearbeiten …")
        edit_button.clicked.connect(self._edit_ids)
        grid.addWidget(edit_button, 1, 3)
        return box

    def _result_row(self) -> QtWidgets.QHBoxLayout:
        """Statuszeile und die Knöpfe für Prüfbericht und Bild."""
        row = QtWidgets.QHBoxLayout()
        self.status = QtWidgets.QLabel("Bereit")
        set_tone(self.status, "muted")
        self.status.setWordWrap(True)
        row.addWidget(self.status, 1)
        self.report_button = QtWidgets.QPushButton("Prüfbericht speichern …")
        self.report_button.clicked.connect(self._save_report)
        row.addWidget(self.report_button)
        self.image_button = QtWidgets.QPushButton("Ansicht als Bild …")
        self.image_button.clicked.connect(self._save_image)
        row.addWidget(self.image_button)
        return row

    # ── Dateien ───────────────────────────────────────────────────────────────

    def _choose_model(self) -> None:
        """Fragt nach einem Modell und lädt es."""
        start = self.model_field.text() or str(DEFAULT_INPUT)
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Modell wählen", start, "IFC oder model.json (*.ifc *.json);;Alle Dateien (*)")
        if path:
            self.model_field.setText(path)
            self._load()

    def _choose_ids(self) -> None:
        """Fragt nach einer IDS und übernimmt sie."""
        start = self.ids_field.text() or str(DEFAULT_INPUT)
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "IDS wählen", start, "IDS (*.ids *.xml);;Alle Dateien (*)")
        if path:
            self.ids_field.setText(path)
            self._ids_changed()

    def _ids_changed(self) -> None:
        """Gibt die IDS im Feld an das Panel weiter."""
        text = self.ids_field.text().strip()
        self.panel.set_ids(Path(text) if text else None)
        self._update_buttons()

    def _edit_ids(self) -> None:
        """Öffnet die IDS im Editor; ohne Pfad zuerst die Dateiauswahl."""
        text = self.ids_field.text().strip()
        if not text:
            self._choose_ids()
            return
        path = Path(text)
        if self.ids_editor is None:
            self.ids_editor = IdsEditor(self)
            self.ids_editor.saved.connect(lambda _: self._ids_changed())
            self.ids_editor.copy_requested.connect(self._save_ids_copy)
        # Neu laden, wenn eine andere Datei verlangt ist oder nichts ungespeichert ist
        if self.ids_editor.path != path or not self.ids_editor.editor.dirty:
            if self.ids_editor.isVisible() and not self.ids_editor.confirm_close():
                return
            self._load_editor(path)
        self.ids_editor.show()
        self.ids_editor.raise_()
        self.ids_editor.activateWindow()

    def _load_editor(self, path: Path) -> None:
        """Lädt eine IDS in den Editor; die IDS einer Variante schreibgeschützt."""
        try:
            locked = path.resolve().is_relative_to(VARIANTS_DIR.resolve())
        except OSError:
            locked = False
        if locked:
            self.ids_editor.load(path, read_only=LOCKED_IDS, copy_text="Kopie speichern unter …")
        else:
            self.ids_editor.load(path)

    def _save_ids_copy(self) -> None:
        """Speichert die IDS aus dem Editor als Kopie und arbeitet mit der Kopie weiter."""
        source = self.ids_editor.path if self.ids_editor is not None else None
        if source is None:
            return
        DEFAULT_OUT.mkdir(parents=True, exist_ok=True)
        target, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Kopie der IDS speichern", str(DEFAULT_OUT / source.name), "IDS (*.ids)")
        if not target:
            return
        Path(target).write_text(self.ids_editor.editor.text(), encoding="utf-8")
        self.ids_field.setText(target)
        self._ids_changed()
        self._load_editor(Path(target))

    def _load(self) -> None:
        """Lädt die Datei aus der Modellzeile: .json als model.json, sonst als IFC."""
        text = self.model_field.text().strip()
        if not text:
            return
        path = Path(text)
        if not path.is_file():
            QtWidgets.QMessageBox.warning(self, "Datei fehlt", f"Nicht gefunden:\n{path}")
            return
        if path.suffix.lower() == ".json":
            self.panel.load_json(path)
        else:
            self.panel.load_ifc(path)
        self._update_buttons()

    def dragEnterEvent(self, event: QtGui.QDragEnterEvent) -> None:    # noqa: N802
        """Nimmt gezogene IFC-, JSON- und IDS-Dateien an."""
        urls = event.mimeData().urls()
        if urls and urls[0].toLocalFile().lower().endswith((".ifc", ".json", ".ids")):
            event.acceptProposedAction()

    def dropEvent(self, event: QtGui.QDropEvent) -> None:              # noqa: N802
        """Eine gezogene IDS kommt in die IDS-Zeile, alles andere wird als Modell geladen."""
        path = event.mimeData().urls()[0].toLocalFile()
        if path.lower().endswith(".ids"):
            self.ids_field.setText(path)
            self._ids_changed()
        else:
            self.model_field.setText(path)
            self._load()

    # ── Ergebnisse ────────────────────────────────────────────────────────────

    def _set_status(self, text: str, level: str) -> None:
        """Zeigt eine Statuszeile in der Farbe der Stufe und führt den Fenstertitel nach."""
        self.status.setText(text)
        set_tone(self.status, level)
        self.setWindowTitle(f"ifcSimulation: {self.panel.source_name}" if self.panel.source_name
                            else "ifcSimulation: Schaltsimulation")

    def _update_buttons(self) -> None:
        """Bericht und Bild gehen nur, wenn es ein Ergebnis bzw. ein Modell gibt."""
        self.report_button.setEnabled(self.panel.result is not None)
        self.image_button.setEnabled(self.panel.current is not None)

    def _save_report(self) -> None:
        """Speichert den Prüfbericht als Markdown."""
        if self.panel.result is None or self.panel.index is None:
            return
        DEFAULT_OUT.mkdir(parents=True, exist_ok=True)
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Prüfbericht speichern", str(DEFAULT_OUT / "pruefbericht.md"), "Markdown (*.md)")
        if not path:
            return
        Path(path).write_text(result_markdown(self.panel.result, self.panel.index.name),
                              encoding="utf-8")
        self._set_status(f"Prüfbericht gespeichert: {path}", "step")

    def _save_image(self) -> None:
        """Speichert die 3D-Ansicht als PNG."""
        if self.panel.current is None:
            return
        DEFAULT_OUT.mkdir(parents=True, exist_ok=True)
        saved = save_image_dialog(self, self.panel.snapshot(), DEFAULT_OUT / "ansicht.png")
        if saved:
            self._set_status(f"Ansicht gespeichert: {saved}", "step")


def main() -> int:
    # OpenGL 3.3 Core für die 3D-Ansicht, gesetzt bevor die Anwendung entsteht
    """Startet das Fenster; ein erstes Argument ist das Modell, das geladen wird."""
    fmt = QtGui.QSurfaceFormat()
    fmt.setVersion(3, 3)
    fmt.setProfile(QtGui.QSurfaceFormat.OpenGLContextProfile.CoreProfile)
    fmt.setDepthBufferSize(24)
    fmt.setSamples(4)
    QtGui.QSurfaceFormat.setDefaultFormat(fmt)
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName("ifcSimulation")
    install_translations(app)            # die Texte von Qt selbst auf Deutsch
    apply_theme(app)                     # die Wahl aus der App, sonst Dunkel
    preset = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    window = MainWindow(preset)
    window.show()
    return app.exec()
