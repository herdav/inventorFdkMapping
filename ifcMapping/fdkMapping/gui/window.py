"""
Das eigenständige Fenster von fdkMapping: Dateizeilen über dem MappingPanel,
Knöpfe für Bericht und Ausgabeordner darunter.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from common.theme import apply_theme, set_tone
from common.translation import install_translations
from common.variant import default_variant
from fdkMapping.conventions import Conventions
from fdkMapping.gui.panel import MappingPanel
from fdkMapping.pipeline import DEFAULT_INPUT, DEFAULT_OUT, MappingResult


def newest(folder: Path, pattern: str) -> Path | None:
    """Die neueste Datei nach Muster unter folder, ohne schon angereicherte (*_fdk)."""
    candidates = sorted((p for p in Path(folder).rglob(pattern)
                         if not p.stem.endswith("_fdk")),
                        key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates[0] if candidates else None


class MainWindow(QtWidgets.QMainWindow):
    """Hauptfenster: Dateizeilen, MappingPanel und Ergebniszeile."""

    def __init__(self, preset: Path | None = None) -> None:
        super().__init__()
        self.setWindowTitle("fdkMapping: Schaltposten")
        self.resize(1000, 760)
        self.setAcceptDrops(True)
        self.variant = None
        try:
            self.variant = default_variant()
        except Exception:                                 # noqa: BLE001
            pass
        self.conv = Conventions.from_variant(self.variant)
        self._build_ui()
        # Vorbelegung: das übergebene oder neueste IFC, die neueste plant.yaml, die mapping.csv der Variante
        if preset:
            self.input_field.setText(str(preset))
        else:
            found = newest(DEFAULT_INPUT, "*.ifc")
            if found:
                self.input_field.setText(str(found))
        plant = newest(DEFAULT_INPUT, "plant.yaml")
        if plant:
            self.plant_field.setText(str(plant))
        mapping = self.variant.file("mapping", "table") if self.variant else None
        if mapping:
            self.mapping_field.setText(str(mapping))
        self._configure()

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
        self.panel = MappingPanel()
        self.panel.status.connect(self._set_status)
        self.panel.finished.connect(self._on_finished)
        layout.addWidget(self.panel, 1)
        layout.addLayout(self._result_row())

    def _header(self) -> QtWidgets.QWidget:
        """Titel und Untertitel des Fensters."""
        box = QtWidgets.QWidget()
        column = QtWidgets.QVBoxLayout(box)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(2)
        title = QtWidgets.QLabel("FDK-Mapping Schaltposten")
        title.setObjectName("title")
        column.addWidget(title)
        subtitle = QtWidgets.QLabel(
            "Reichert einen IFC4.3-Export nach SBB-Fachdatenkatalog "
            "R17.0.0 an, Fachbereich 03 Fahrstrom")
        subtitle.setObjectName("subtitle")
        column.addWidget(subtitle)
        return box

    def _path_row(self, grid, row, label, placeholder, chooser) -> QtWidgets.QLineEdit:
        """Eine Zeile mit Beschriftung, Pfadfeld und Knopf «Wählen …»; gibt das Feld zurück."""
        grid.addWidget(QtWidgets.QLabel(label), row, 0)
        field = QtWidgets.QLineEdit()
        field.setPlaceholderText(placeholder)
        field.textChanged.connect(self._configure)
        grid.addWidget(field, row, 1)
        button = QtWidgets.QPushButton("Wählen …")
        button.clicked.connect(chooser)
        grid.addWidget(button, row, 2)
        return field

    def _paths_box(self) -> QtWidgets.QGroupBox:
        """Die Dateizeilen für IFC, plant.yaml, mapping.csv und Ausgabeordner."""
        box = QtWidgets.QGroupBox("Dateien")
        grid = QtWidgets.QGridLayout(box)
        grid.setColumnStretch(1, 1)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        self.input_field = self._path_row(
            grid, 0, "IFC-Modell", "Datei wählen oder hierher ziehen",
            lambda: self._choose_file(self.input_field, "IFC-Modell wählen", "IFC-Dateien (*.ifc)"))
        self.plant_field = self._path_row(
            grid, 1, "plant.yaml", "die Anlagenkonfiguration dieser Anlage",
            lambda: self._choose_file(self.plant_field, "plant.yaml wählen", "YAML (*.yaml *.yml)"))
        self.mapping_field = self._path_row(
            grid, 2, "mapping.csv", "Revit type, FDK-Objekttyp, Entity",
            lambda: self._choose_file(self.mapping_field, "mapping.csv wählen", "CSV (*.csv)"))
        self.out_field = self._path_row(grid, 3, "Ausgabe", "out/", self._choose_out)
        self.out_field.setText(str(DEFAULT_OUT))
        return box

    def _result_row(self) -> QtWidgets.QHBoxLayout:
        """Statuszeile und die Knöpfe für Bericht und Ausgabeordner."""
        row = QtWidgets.QHBoxLayout()
        self.status = QtWidgets.QLabel("Bereit")
        set_tone(self.status, "muted")
        row.addWidget(self.status)
        row.addStretch(1)
        self.open_report_button = QtWidgets.QPushButton("Bericht öffnen")
        self.open_report_button.clicked.connect(
            lambda: self._open(Path(self.out_field.text()) / "bericht.md"))
        self.open_report_button.setEnabled(False)
        row.addWidget(self.open_report_button)
        self.open_out_button = QtWidgets.QPushButton("Ausgabeordner öffnen")
        self.open_out_button.clicked.connect(lambda: self._open(Path(self.out_field.text())))
        self.open_out_button.setEnabled(False)
        row.addWidget(self.open_out_button)
        return row

    # ── Dateien ───────────────────────────────────────────────────────────────

    def _choose_file(self, field: QtWidgets.QLineEdit, title: str, filt: str) -> None:
        """Fragt nach einer Datei und schreibt sie ins Feld."""
        start = field.text() or str(DEFAULT_INPUT)
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, title, start, filt)
        if path:
            field.setText(path)

    def _choose_out(self) -> None:
        """Fragt nach dem Ausgabeordner."""
        path = QtWidgets.QFileDialog.getExistingDirectory(
            self, "Ausgabeordner wählen", self.out_field.text())
        if path:
            self.out_field.setText(path)

    def _configure(self) -> None:
        """Gibt die Pfade aus den Feldern an das Panel weiter."""
        if not hasattr(self, "panel"):
            return                                     # die Zeilen werden noch gebaut

        def p(field: QtWidgets.QLineEdit) -> Path | None:
            text = field.text().strip()
            return Path(text) if text else None
        self.panel.configure(p(self.input_field), p(self.mapping_field),
                             p(self.plant_field), p(self.out_field), self.conv)

    def dragEnterEvent(self, event: QtGui.QDragEnterEvent) -> None:
        """Nimmt gezogene IFC- und YAML-Dateien an."""
        urls = event.mimeData().urls()
        if urls and urls[0].toLocalFile().lower().endswith((".ifc", ".yaml", ".yml")):
            event.acceptProposedAction()

    def dropEvent(self, event: QtGui.QDropEvent) -> None:
        """Ein gezogenes IFC kommt in die Modellzeile, alles andere in die plant.yaml-Zeile."""
        path = event.mimeData().urls()[0].toLocalFile()
        (self.input_field if path.lower().endswith(".ifc") else self.plant_field).setText(path)

    # ── Ergebnisse ────────────────────────────────────────────────────────────

    def _set_status(self, text: str, level: str) -> None:
        """Zeigt eine Statuszeile in der Farbe der Stufe."""
        self.status.setText(text)
        set_tone(self.status, level)

    def _on_finished(self, result: MappingResult) -> None:
        """Nach einem Lauf, der geschrieben hat, lassen sich Bericht und Ordner öffnen."""
        wrote = bool(result.written)
        self.open_out_button.setEnabled(wrote)
        self.open_report_button.setEnabled(wrote)

    def _open(self, path: Path) -> None:
        """Öffnet eine Datei oder einen Ordner mit dem Standardprogramm."""
        if not path.exists():
            QtWidgets.QMessageBox.information(
                self, "Nicht vorhanden", f"Es gibt noch kein\n{path}")
            return
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(path)))

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        """Beendet einen laufenden Lauf, bevor das Fenster schliesst."""
        self.panel.shutdown()
        super().closeEvent(event)


def main() -> int:
    """Startet das Fenster; ein erstes Argument ist das IFC, das vorgewählt wird."""
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName("fdkMapping")
    install_translations(app)            # die Texte von Qt selbst auf Deutsch
    apply_theme(app)                     # die Wahl aus der App, sonst Dunkel
    preset = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    window = MainWindow(preset)
    window.show()
    return app.exec()
