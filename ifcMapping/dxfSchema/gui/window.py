"""
Das eigenständige Fenster von dxfSchema: Dateizeilen über dem SchemaPanel,
Knöpfe zum Schreiben und Exportieren darunter.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from common.theme import apply_theme, set_tone
from common.translation import install_translations
from common.variant import default_variant
from dxfSchema.conventions import Conventions
from dxfSchema.gui.panel import SchemaPanel
from dxfSchema.modelcheck import newest_ifc
from dxfSchema.export.outputs import write_outputs
from dxfSchema.pipeline import DEFAULT_INPUT, DEFAULT_OUT, newest_dxf
from dxfSchema.export.plantyaml import export_plant_yaml, template_candidates


class MainWindow(QtWidgets.QMainWindow):
    """Hauptfenster: Dateizeilen, SchemaPanel und Ergebniszeile."""

    def __init__(self, preset: Path | None = None) -> None:
        super().__init__()
        self.setWindowTitle("dxfSchema: Anlagenschema")
        self.resize(1380, 900)
        self.setAcceptDrops(True)
        try:
            self.conv = Conventions.from_variant(default_variant())
        except Exception:                                 # noqa: BLE001
            self.conv = Conventions()
        self._build_ui()
        preset = preset or newest_dxf()
        if preset:
            self.input_field.setText(str(preset))
            self._read()
        self._update_buttons()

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
        self.panel = SchemaPanel()
        self.panel.status.connect(self._set_status)
        self.panel.changed.connect(self._update_title)
        self.panel.loaded.connect(lambda _: self._update_buttons())
        layout.addWidget(self.panel, 1)
        layout.addLayout(self._result_row())

    def _header(self) -> QtWidgets.QWidget:
        """Titel und Untertitel des Fensters."""
        box = QtWidgets.QWidget()
        column = QtWidgets.QVBoxLayout(box)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(2)
        title = QtWidgets.QLabel("Anlagenschema aus DXF")
        title.setObjectName("title")
        column.addWidget(title)
        subtitle = QtWidgets.QLabel(
            "Liest ein einpoliges Schema, leitet die Topologie ab, prüft "
            "Schaltzustände und schreibt plant.yaml für fdkMapping")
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
        """Die Dateizeilen für DXF, IFC-Modell und Ausgabeordner mit «Einlesen»."""
        box = QtWidgets.QGroupBox("Dateien")
        grid = QtWidgets.QGridLayout(box)
        grid.setColumnStretch(1, 1)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        self.input_field = self._path_row(
            grid, 0, "Schema (DXF)", "Datei wählen oder hierher ziehen", self._choose_input)
        self.input_field.textChanged.connect(self._update_buttons)
        self.model_field = self._path_row(
            grid, 1, "IFC-Modell", "optional: IFC oder model.json, gegen das die "
            "Bezeichnungen geprüft werden", self._choose_model)
        self.model_field.setToolTip(
            "Jeder Name in plant.yaml muss ein Bauteil im IFC treffen. Mit "
            "Modell zeigt das Schema, welche Namen es dort nicht gibt.")
        newest = newest_ifc(DEFAULT_INPUT)
        if newest:
            self.model_field.setText(str(newest))
        self.model_field.editingFinished.connect(self._model_changed)
        self.out_field = self._path_row(grid, 2, "Ausgabe", "out/", self._choose_out)
        self.out_field.setText(str(DEFAULT_OUT))
        self.read_button = QtWidgets.QPushButton("Einlesen")
        self.read_button.setObjectName("run")
        self.read_button.clicked.connect(self._read)
        grid.addWidget(self.read_button, 0, 3)
        return box

    def _result_row(self) -> QtWidgets.QHBoxLayout:
        """Statuszeile und die Knöpfe Schreiben, Exportieren, Bericht und Ausgabeordner."""
        row = QtWidgets.QHBoxLayout()
        self.status = QtWidgets.QLabel("Bereit")
        set_tone(self.status, "muted")
        row.addWidget(self.status)
        row.addStretch(1)
        self.write_button = QtWidgets.QPushButton("Schreiben (out/)")
        self.write_button.setToolTip("plant.yaml, schema.json, schema.svg und bericht.md "
                                     "in den Ausgabeordner")
        self.write_button.clicked.connect(self._write)
        row.addWidget(self.write_button)
        self.export_button = QtWidgets.QPushButton("plant.yaml exportieren …")
        self.export_button.setObjectName("run")
        self.export_button.setToolTip("Schreibt plant.yaml in einen Projekt- oder Konfigurationsordner")
        self.export_button.clicked.connect(self._export)
        row.addWidget(self.export_button)
        self.open_report_button = QtWidgets.QPushButton("Bericht öffnen")
        self.open_report_button.clicked.connect(
            lambda: self._open(Path(self.out_field.text()) / "bericht.md"))
        row.addWidget(self.open_report_button)
        self.open_out_button = QtWidgets.QPushButton("Ausgabeordner öffnen")
        self.open_out_button.clicked.connect(lambda: self._open(Path(self.out_field.text())))
        row.addWidget(self.open_out_button)
        return row

    # ── Dateiwahl ─────────────────────────────────────────────────────────────

    def _choose_input(self) -> None:
        """Fragt nach einer DXF und liest sie ein."""
        start = self.input_field.text() or str(DEFAULT_INPUT)
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Schema wählen", start, "DXF-Zeichnungen (*.dxf)")
        if path:
            self.input_field.setText(path)
            self._read()

    def _choose_out(self) -> None:
        """Fragt nach dem Ausgabeordner."""
        path = QtWidgets.QFileDialog.getExistingDirectory(
            self, "Ausgabeordner wählen", self.out_field.text())
        if path:
            self.out_field.setText(path)

    def _choose_model(self) -> None:
        """Fragt nach dem Modell für den Namensabgleich."""
        start = self.model_field.text() or str(DEFAULT_INPUT)
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "IFC-Modell wählen", start,
            "IFC oder model.json (*.ifc *.json);;Alle Dateien (*)")
        if path:
            self.model_field.setText(path)
            self._model_changed()

    def _model_path(self) -> Path | None:
        """Der Pfad aus der Modellzeile, oder None."""
        text = self.model_field.text().strip()
        return Path(text) if text else None

    def _model_changed(self) -> None:
        """Gibt das Modell an das Panel weiter, das die Bezeichnungen neu abgleicht."""
        self.panel.set_model(self._model_path())

    def dragEnterEvent(self, event: QtGui.QDragEnterEvent) -> None:
        """Nimmt gezogene DXF-Dateien an."""
        urls = event.mimeData().urls()
        if urls and urls[0].toLocalFile().lower().endswith(".dxf"):
            event.acceptProposedAction()

    def dropEvent(self, event: QtGui.QDropEvent) -> None:
        """Liest eine gezogene DXF ein."""
        self.input_field.setText(event.mimeData().urls()[0].toLocalFile())
        self._read()

    # ── Lesen und Schreiben ───────────────────────────────────────────────────

    def _update_buttons(self) -> None:
        """Schaltet die Knöpfe nach Dateilage und geladenem Schema."""
        text = self.input_field.text().strip()
        self.read_button.setEnabled(bool(text) and Path(text).is_file())
        loaded = self.panel.schema is not None
        for button in (self.write_button, self.export_button):
            button.setEnabled(loaded)
        out = Path(self.out_field.text())
        self.open_report_button.setEnabled((out / "bericht.md").exists())
        self.open_out_button.setEnabled(out.exists())
        self._update_title()

    def _read(self) -> None:
        """Liest die DXF neu, nach Rückfrage bei ungespeicherten Setzungen."""
        if not self.panel.confirm_discard():
            return
        path = Path(self.input_field.text().strip())
        if not path.is_file():
            QtWidgets.QMessageBox.warning(self, "Datei fehlt", f"Nicht gefunden:\n{path}")
            return
        self.panel.load(path, None, self._model_path(), self.conv)
        self._update_buttons()

    def _set_status(self, text: str, level: str) -> None:
        """Zeigt eine Statuszeile in der Farbe der Stufe."""
        self.status.setText(text)
        set_tone(self.status, level)

    def _update_title(self) -> None:
        """Fenstertitel mit Dateiname und Stern bei ungespeicherten Setzungen."""
        name = self.panel.schema.source if self.panel.schema else ""
        star = " *" if self.panel.dirty else ""
        self.setWindowTitle(f"dxfSchema: {name}{star}" if name else "dxfSchema: Anlagenschema")

    def _write(self) -> None:
        """Speichert die Setzungen und schreibt alle Ausgaben in den Ausgabeordner."""
        if self.panel.schema is None:
            return
        self.panel.save_edits()
        r = self.panel.report()
        try:
            write_outputs(self.panel.schema, Path(self.out_field.text().strip()), r,
                          self.panel.edits_path.name if self.panel.edits_path else None)
        except Exception as exc:                          # noqa: BLE001
            self.panel.append("error", f"Schreiben fehlgeschlagen: {exc}")
            return
        self.panel.append("step", "Ausgabe geschrieben")
        self._update_buttons()

    def _export(self) -> None:
        """Exportiert plant.yaml in einen gewählten Ordner, nach Rückfrage bei offenen
        Verknüpfungen und mit der gewählten Vorlage für die Handabschnitte.
        """
        schema = self.panel.schema
        if schema is None:
            return
        pending = self.panel.open_items()
        if pending:
            answer = QtWidgets.QMessageBox.warning(
                self, "Offene Verknüpfungen",
                f"{len(pending)} Verknüpfungen sind noch offen:\n\n- "
                + "\n- ".join(pending)
                + "\n\nTrotzdem exportieren? Die offenen Stellen fehlen dann in plant.yaml.",
                QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No,
                QtWidgets.QMessageBox.StandardButton.No)
            if answer != QtWidgets.QMessageBox.StandardButton.Yes:
                return
        folder = QtWidgets.QFileDialog.getExistingDirectory(
            self, "Zielordner für plant.yaml wählen", str(DEFAULT_INPUT))
        if not folder:
            return
        target = Path(folder) / "plant.yaml"
        keep_from = ask_template(self, Path(folder), target, schema.model is not None)
        if keep_from is False:
            return
        self.panel.save_edits()
        r = self.panel.report()
        try:
            export_plant_yaml(schema, target, r, keep_from,
                              self.panel.edits_path.name if self.panel.edits_path else None)
        except Exception as exc:                          # noqa: BLE001
            self.panel.append("error", f"Export fehlgeschlagen: {exc}")
            return
        self._set_status(f"plant.yaml exportiert nach {folder}", "step")

    def _open(self, path: Path) -> None:
        """Öffnet eine Datei oder einen Ordner mit dem Standardprogramm."""
        if not path.exists():
            QtWidgets.QMessageBox.information(self, "Nicht vorhanden", f"Es gibt noch kein\n{path}")
            return
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(path)))

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        """Schliesst nur, wenn ungespeicherte Setzungen gespeichert oder verworfen sind."""
        if self.panel.confirm_discard():
            event.accept()
        else:
            event.ignore()


def ask_template(parent, folder: Path, target: Path, has_model: bool):
    """Welche Datei control, drives und assembly liefert.  Gibt einen Path
    zurück, None für «herleiten» oder False, wenn der Benutzer abgebrochen hat."""
    candidates = template_candidates(folder)
    dialog = QtWidgets.QDialog(parent)
    dialog.setWindowTitle("plant.yaml exportieren")
    layout = QtWidgets.QVBoxLayout(dialog)
    layout.setSpacing(10)
    intro = QtWidgets.QLabel(
        (f"<b>{target}</b> gibt es schon und wird als plant.yaml.bak gesichert.<br><br>"
         if target.exists() else f"Schreibt <b>{target}</b>.<br><br>")
        + "Die Abschnitte <b>control</b>, <b>drives</b> und <b>assembly</b> "
          "stehen nicht in der Zeichnung. Woher sollen sie kommen?")
    intro.setWordWrap(True)
    layout.addWidget(intro)
    combo = QtWidgets.QComboBox()
    for path in candidates:
        combo.addItem(f"{path.name}  (Abschnitte übernehmen)", str(path))
    combo.addItem("Ableiten: Antrieb je Schalter, Baugruppe ohne Fahrleitung"
                  + (", Steuerung aus dem Modell" if has_model else ""), "")
    layout.addWidget(combo)
    hint = QtWidgets.QLabel(
        "Übernommen wird unverändert; abgeleitet wird nach den Konventionen "
        "der Variante und, wenn ein Modell geladen ist, nach dem, "
        "was es an Antrieben und Schalterschrank hat.")
    hint.setWordWrap(True)
    hint.setObjectName("muted")
    layout.addWidget(hint)
    buttons = QtWidgets.QDialogButtonBox(
        QtWidgets.QDialogButtonBox.StandardButton.Ok
        | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
    buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setText("Exportieren")
    buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Cancel).setText("Abbrechen")
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    dialog.resize(560, dialog.sizeHint().height())
    if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
        return False
    chosen = combo.currentData()
    return Path(chosen) if chosen else None


def main() -> int:
    """Startet das Fenster; ein erstes Argument ist die DXF, die eingelesen wird."""
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName("dxfSchema")
    install_translations(app)            # die Texte von Qt selbst auf Deutsch
    apply_theme(app)                     # die Wahl aus der App, sonst Dunkel
    preset = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    window = MainWindow(preset)
    window.show()
    return app.exec()
