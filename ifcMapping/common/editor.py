"""
TextFileEditor — eine Textdatei in einem schlichten Editor mit Neu laden und
Speichern, einer Prüfung vor dem Speichern (YAML muss sich lesen lassen, eine
IDS auch) und einer Zeile, die sagt, ob der Text von der Datei abweicht.  Die
Pakete und die App setzen ihn um ihre Konfigurationsdateien; die Datei selbst
bleibt die Schnittstelle.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from PySide6 import QtCore, QtGui, QtWidgets

from common.theme import set_tone

Validator = Callable[[str], None]        # wirft eine Ausnahme mit deutscher Meldung, wenn der Text nicht taugt


class TextFileEditor(QtWidgets.QWidget):
    """Der Editor für eine Datei; meldet saved(Pfad) nach jedem Speichern."""

    saved = QtCore.Signal(Path)

    def __init__(self, validator: Validator | None = None, placeholder: str = "",
                 save_text: str = "Speichern") -> None:
        super().__init__()
        self.path: Path | None = None
        self.validator = validator
        self._loaded_text = ""
        self._read_only = False
        self._why = ""
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.editor = QtWidgets.QPlainTextEdit()
        self.editor.setFont(QtGui.QFontDatabase.systemFont(
            QtGui.QFontDatabase.SystemFont.FixedFont))
        self.editor.setPlaceholderText(placeholder)
        self.editor.setLineWrapMode(QtWidgets.QPlainTextEdit.LineWrapMode.NoWrap)
        self.editor.textChanged.connect(self._update_buttons)
        layout.addWidget(self.editor, 1)
        row = QtWidgets.QHBoxLayout()
        self.state = QtWidgets.QLabel("")
        set_tone(self.state, "muted")
        self.state.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored,
                                 QtWidgets.QSizePolicy.Policy.Preferred)
        row.addWidget(self.state, 1)
        self.reload_button = QtWidgets.QPushButton("Neu laden")
        self.reload_button.setObjectName("small")
        self.reload_button.clicked.connect(self.reload)
        row.addWidget(self.reload_button)
        self.save_button = QtWidgets.QPushButton(save_text)
        self.save_button.setObjectName("small")
        self.save_button.clicked.connect(self.save)
        row.addWidget(self.save_button)
        layout.addLayout(row)
        self._update_buttons()

    # ── Zustand ───────────────────────────────────────────────────────────────

    @property
    def dirty(self) -> bool:
        """True, wenn der Text im Editor von der geladenen Datei abweicht."""
        return self.editor.toPlainText() != self._loaded_text

    @property
    def read_only(self) -> bool:
        """True, wenn die Datei hier nicht geschrieben werden darf."""
        return self._read_only

    def text(self) -> str:
        """Der Text im Editor."""
        return self.editor.toPlainText()

    def set_read_only(self, read_only: bool, why: str = "") -> None:
        """Eine Datei, die hier nicht geschrieben werden darf: Der Text lässt sich
        lesen und kopieren, der Speicherknopf ist weg, die Zustandszeile sagt warum.
        Ohne why bleibt sie leer, wo die Umgebung es schon sagt."""
        self._read_only = read_only
        self._why = why
        self.editor.setReadOnly(read_only)
        self.save_button.setVisible(not read_only)
        self._update_buttons()

    # ── Dateien ───────────────────────────────────────────────────────────────

    def load(self, path: Path | None) -> None:
        """Lädt eine Datei in den Editor; eine fehlende Datei ergibt einen leeren Text."""
        self.path = Path(path) if path else None
        text = ""
        if self.path is not None and self.path.exists():
            text = self.path.read_text(encoding="utf-8")
        self._loaded_text = text
        self.editor.blockSignals(True)
        self.editor.setPlainText(text)
        self.editor.blockSignals(False)
        self._update_buttons()

    def reload(self) -> None:
        """Lädt die Datei neu und verwirft Änderungen im Editor."""
        self.load(self.path)

    def save(self) -> bool:
        """Prüft den Text und schreibt ihn; False, wenn nicht gespeichert wurde."""
        if self.path is None or self._read_only:
            return False
        text = self.editor.toPlainText()
        if self.validator is not None:
            try:
                self.validator(text)
            except Exception as exc:                      # noqa: BLE001
                QtWidgets.QMessageBox.warning(self, "Nicht gespeichert", str(exc))
                return False
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(text, encoding="utf-8")
        self._loaded_text = text
        self._update_buttons()
        self.saved.emit(self.path)
        return True

    def _update_buttons(self) -> None:
        """Knöpfe und Zustandszeile nach Datei, Änderungen und Schreibschutz."""
        has = self.path is not None
        self.save_button.setEnabled(has and self.dirty and not self._read_only)
        self.reload_button.setEnabled(has and self.path.exists())
        if not has:
            self.state.setText("")
            self.state.setToolTip("")
            return
        if self._read_only:
            self.state.setText(self._why)
            set_tone(self.state, "muted")
        elif self.dirty:
            self.state.setText("Geändert, noch nicht gespeichert")
            set_tone(self.state, "warn")
        else:
            self.state.setText(self.path.name if self.path.exists()
                               else f"{self.path.name} gibt es noch nicht")
            set_tone(self.state, "muted")
        self.state.setToolTip(str(self.path) if self.state.text() else "")     # keiner über leerer Zeile


def yaml_validator(text: str) -> None:
    """Wirft eine Ausnahme, wenn der Text kein YAML ist."""
    try:
        import yaml
    except ImportError:                                  # pragma: no cover
        return
    try:
        yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ValueError(f"Kein gültiges YAML:\n{exc}") from exc


def json_validator(text: str) -> None:
    """Wirft eine Ausnahme, wenn der Text kein JSON ist."""
    import json
    try:
        json.loads(text)
    except ValueError as exc:
        raise ValueError(f"Kein gültiges JSON:\n{exc}") from exc
