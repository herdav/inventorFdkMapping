"""
findbar — die Suchleiste über dem Text der Hilfe: ein Feld, «Weiter» und
«Zurück» und daneben, der wievielte Treffer von wie vielen gezeigt ist.  Sie
sucht schon beim Tippen; Enter springt zum nächsten Treffer, Umschalt+Enter
zum vorigen, Esc schliesst sie, solange sie offen ist, von überall im Fenster.
F3 und Umschalt+F3 springen ebenso und öffnen sie dafür, wenn sie zu ist: Kein
Treffer ist markiert, ohne dass die Leiste zu sehen ist und Esc ihn wegnimmt.
Kommt ein anderes Dokument, bleibt sie offen und sucht erst auf Enter darin,
so springt die Seite nicht vom Ziel des Links weg.
"""

from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from app.widgets import TabCloseButton
from common.theme import set_tone


class FindBar(QtWidgets.QWidget):
    """Die Suchleiste; meldet search(text, rückwärts) und closed().  Die Treffer
    zeigt show_result(), sobald die Seite sie gezählt hat."""

    search = QtCore.Signal(str, bool)
    closed = QtCore.Signal()

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        column = QtWidgets.QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        layout = QtWidgets.QHBoxLayout()
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(6)
        column.addLayout(layout)
        line = QtWidgets.QFrame()
        line.setObjectName("divider")                 # trennt die Leiste vom Text darunter
        line.setFixedHeight(1)
        column.addWidget(line)
        self.field = QtWidgets.QLineEdit()
        self.field.setPlaceholderText("Im Text suchen")
        self.field.setMinimumWidth(260)
        self.field.textChanged.connect(self._typed)
        self.field.installEventFilter(self)
        layout.addWidget(self.field)
        self.next_button = QtWidgets.QPushButton("Weiter")
        self.previous_button = QtWidgets.QPushButton("Zurück")
        for button, tip, slot in ((self.next_button, "Nächster Treffer (Enter)", self.find_next),
                                  (self.previous_button, "Voriger Treffer (Umschalt+Enter)", self.find_previous)):
            button.setObjectName("small")
            button.setToolTip(tip)
            button.clicked.connect(slot)
            layout.addWidget(button)
        # Gedämpft über die Stufe, nicht über muted(): Dessen Name im Stylesheet ginge
        # der Stufe vor, und «Nicht gefunden» bliebe grau statt in der Farbe der Warnung
        self.count = QtWidgets.QLabel()
        set_tone(self.count, "muted")
        layout.addWidget(self.count)
        layout.addStretch(1)
        close = TabCloseButton("Suche schliessen (Esc)")    # das ruhige Kreuz der Projektreiter
        close.clicked.connect(self.close_bar)
        layout.addWidget(close)
        # Esc gilt im ganzen Fenster, aber nur, solange die Leiste zu sehen ist
        QtGui.QShortcut(QtGui.QKeySequence(QtCore.Qt.Key.Key_Escape), self, self.close_bar,
                        context=QtCore.Qt.ShortcutContext.WindowShortcut)
        self.hide()

    def open(self) -> None:
        """Zeigt die Leiste, setzt den Fokus ins Feld und markiert, was dort steht;
        ein Text von früher wird gleich wieder gesucht.  Ist sie schon offen, holt
        sie nur den Fokus."""
        again = not self.isVisible() and bool(self.field.text())
        self._show()
        if again:
            self.search.emit(self.field.text(), False)

    def close_bar(self) -> None:
        """Schliesst die Leiste; closed sagt dem Fenster, die Markierungen wegzunehmen."""
        if self.isVisible():
            self.hide()
            self.closed.emit()

    def find_next(self) -> None:
        """Springt zum nächsten Treffer (F3); ist die Leiste zu, geht sie dafür auf."""
        self._find(False)

    def find_previous(self) -> None:
        """Springt zum vorigen Treffer (Umschalt+F3); ist die Leiste zu, geht sie dafür auf."""
        self._find(True)

    def _find(self, backward: bool) -> None:
        """Sucht weiter, nie hinter der geschlossenen Leiste: Ihre Markierungen nähme
        sonst kein Esc mehr weg."""
        if not self.isVisible():
            self._show()
        self.search.emit(self.field.text(), backward)

    def _show(self) -> None:
        """Zeigt die Leiste mit dem Fokus im Feld und markiert, was dort steht."""
        self.show()
        self.field.setFocus()
        self.field.selectAll()

    def reset(self) -> None:
        """Ein anderes Dokument: Die Zahl gilt nicht mehr; Enter sucht darin."""
        self.count.setText("")
        set_tone(self.count, "muted")

    def show_result(self, active: int, total: int) -> None:
        """«3 von 12», «Nicht gefunden» oder, bei leerem Feld, nichts."""
        if not self.field.text():
            text, tone = "", "muted"
        elif total == 0:
            text, tone = "Nicht gefunden", "warn"
        else:
            text, tone = f"{active} von {total}", "muted"
        self.count.setText(text)
        set_tone(self.count, tone)

    def _typed(self, text: str) -> None:
        """Sucht beim Tippen; ein leeres Feld nimmt die Markierungen weg."""
        self.search.emit(text, False)
        if not text:
            self.show_result(0, 0)

    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:   # noqa: N802
        """Enter im Feld sucht weiter, Umschalt+Enter zurück."""
        if (watched is self.field and event.type() == QtCore.QEvent.Type.KeyPress
                and event.key() in (QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter)):
            backward = bool(event.modifiers() & QtCore.Qt.KeyboardModifier.ShiftModifier)
            self.search.emit(self.field.text(), backward)
            return True
        return super().eventFilter(watched, event)
