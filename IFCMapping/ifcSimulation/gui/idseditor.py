"""
IdsEditor: one IDS as text, in a window of its own that stays open next to
the simulation.  The text must read as an IDS before it is saved, and its
rules are a click away.  A file that must not be written here, the default
of a variant, opens read-only; copy_requested() lets the host put a
writable copy in its place (the app copies it into the project, the
standalone window asks where to save it) and load that.
"""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from common.editor import TextFileEditor
from common.widgets import muted
from ifcSimulation.gui.dialogs import IdsRulesDialog
from ifcSimulation.ids import parse_ids


def ids_validator(text: str) -> None:
    """Raises when the text is not an IDS ifcSimulation can read."""
    parse_ids(text, "IDS")


class IdsEditor(QtWidgets.QDialog):

    saved = QtCore.Signal(Path)
    copy_requested = QtCore.Signal()

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("IDS")
        self.setModal(False)
        self.resize(900, 760)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 12)
        layout.setSpacing(8)
        self.title = QtWidgets.QLabel("IDS")
        self.title.setObjectName("title")
        layout.addWidget(self.title)
        self.where = muted("")
        layout.addWidget(self.where)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(8)
        self.copy_button = QtWidgets.QPushButton("Kopie bearbeiten")
        self.copy_button.setObjectName("run")
        self.copy_button.clicked.connect(self.copy_requested.emit)
        row.addWidget(self.copy_button)
        rules = QtWidgets.QPushButton("Regeln anzeigen …")
        rules.setObjectName("small")
        rules.setToolTip("Die Regeln des Texts im Editor, so wie die Prüfung sie liest")
        rules.clicked.connect(self.show_rules)
        row.addWidget(rules)
        row.addStretch(1)
        layout.addLayout(row)
        self.editor = TextFileEditor(ids_validator, save_text="IDS speichern")
        self.editor.saved.connect(self.saved.emit)
        layout.addWidget(self.editor, 1)
        footer = QtWidgets.QHBoxLayout()
        footer.addStretch(1)
        close = QtWidgets.QPushButton("Schliessen")
        close.clicked.connect(self.close)
        footer.addWidget(close)
        layout.addLayout(footer)

    @property
    def path(self) -> Path | None:
        return self.editor.path

    def load(self, path: Path | None, read_only: str | None = None, note: str = "",
             copy_text: str = "Kopie bearbeiten") -> None:
        """Shows a file.  read_only says why it stays as it is; None makes
        it editable.  note is the line under the title, the path by default."""
        self.editor.load(path)
        self.editor.set_read_only(read_only is not None, read_only or "")
        self.copy_button.setVisible(read_only is not None)
        self.copy_button.setText(copy_text)
        name = Path(path).name if path else "keine IDS"
        self.title.setText(name)
        self.setWindowTitle(f"IDS: {name}")
        self.where.setText(note or (str(path) if path else ""))

    def show_rules(self) -> None:
        text = self.editor.text()
        if not text.strip():
            return
        try:
            ids = parse_ids(text, self.path.stem if self.path else "IDS")
        except ValueError as exc:
            QtWidgets.QMessageBox.warning(self, "IDS nicht lesbar", str(exc))
            return
        IdsRulesDialog(self, ids, None).exec()

    def confirm_close(self) -> bool:
        """Asks about unsaved changes.  False means the user wants to stay."""
        editor = self.editor
        if not editor.dirty or editor.read_only:
            return True
        buttons = QtWidgets.QMessageBox.StandardButton
        answer = QtWidgets.QMessageBox.question(
            self, "IDS geändert", "Die Änderungen an der IDS sind nicht gespeichert. Jetzt speichern?",
            buttons.Yes | buttons.No | buttons.Cancel)
        if answer == buttons.Cancel:
            return False
        if answer == buttons.Yes:
            return editor.save()
        editor.reload()
        return True

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:              # noqa: N802
        if self.confirm_close():
            event.accept()
        else:
            event.ignore()

    def reject(self) -> None:
        if self.confirm_close():
            super().reject()
