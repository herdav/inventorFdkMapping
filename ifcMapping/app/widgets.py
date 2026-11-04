"""
Die Widgets, die alle Seiten der App teilen: ein Kopf, eine Pfadzeile, die
Schrittkarten links, der Verlaufsbereich, eine Statuszeile, die untere
Navigationsleiste; dazu die Zeile oben im Hauptfenster mit den Menüs und dem
Schalter des Themes.  Die allgemeinen (Beschriftungen, Chips, der Kippschalter)
liegen in common.widgets.
"""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from app.history import Snapshot
from app.project import STATUS_WORDS, STEP_SUBTITLES, STEP_TITLES, STEPS
from common.theme import THEMES, current_theme, notifier, set_theme, set_tone, tint
from common.widgets import ToggleSwitch, heading


class Header(QtWidgets.QWidget):
    """Titel und Untertitel einer Seite."""

    def __init__(self, title: str, subtitle: str = "") -> None:
        super().__init__()
        column = QtWidgets.QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(2)
        self.title = QtWidgets.QLabel(title)
        self.title.setObjectName("title")
        column.addWidget(self.title)
        self.subtitle = QtWidgets.QLabel(subtitle)
        self.subtitle.setObjectName("subtitle")
        self.subtitle.setWordWrap(True)
        column.addWidget(self.subtitle)
        self.subtitle.setVisible(bool(subtitle))     # erst im Layout, sonst ginge es als Fenster auf


class StatusLabel(QtWidgets.QLabel):
    """Eine Statuszeile, deren Farbe der Stufe folgt."""

    def __init__(self, text: str = "Bereit") -> None:
        super().__init__(text)
        self.setWordWrap(True)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored,
                           QtWidgets.QSizePolicy.Policy.Preferred)
        self.set(text, "muted")

    def set(self, text: str, level: str = "muted") -> None:
        """Setzt Text und Farbe der Stufe."""
        self.setText(text)
        set_tone(self, level)


class TabCloseButton(QtWidgets.QToolButton):
    """Das Schliesszeichen eines Projektreiters und der Suchleiste der Hilfe: ein
    ruhiges Kreuz, das erst unter dem Mauszeiger aufleuchtet.  Gestaltet über
    QToolButton#tabclose im Theme."""

    def __init__(self, tip: str = "Projekt schliessen") -> None:
        super().__init__()
        self.setObjectName("tabclose")
        self.setText("✕")
        self.setAutoRaise(True)
        self.setFixedSize(16, 16)
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.setToolTip(tip)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)


class ThemeSwitch(QtWidgets.QWidget):
    """Der Schalter des Themes: «Hell», ein Kippschalter, «Dunkel».  Eingeschaltet
    heisst Dunkel; das Wort des geltenden Themes steht in der Textfarbe, das andere
    gedämpft, und ein Klick auf ein Wort wählt es, wie beim Kippschalter mit der
    linken Taste und beim Loslassen über dem Wort.  Der Kippschalter ist mit Tab
    erreichbar, die Leertaste schaltet um.  Nach einem Klick gleitet zuerst der
    Knopf, nach SETTLE wechselt set_theme das Theme und merkt die Wahl: Der Wechsel
    poliert jedes Widget neu und hielte den Knopf sonst bis zu einer Sekunde an.
    Ein Wechsel von anderswo stellt den Schalter nur nach."""

    TIP = "Zwischen hellem und dunklem Aussehen wechseln"
    SETTLE = 160                   # ms, etwas länger, als der Knopf gleitet (120 ms)

    def __init__(self) -> None:
        super().__init__()
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.light = QtWidgets.QLabel(THEMES["light"])
        self.toggle = ToggleSwitch()
        self.toggle.setAccessibleName("Dunkles Aussehen")
        self.dark = QtWidgets.QLabel(THEMES["dark"])
        # Die Wörter nehmen die ganze Höhe der Zeile und stehen darin mittig wie die
        # Menütitel in ihrem Eintrag: So teilen sie deren Grundlinie bei jeder
        # Skalierung, in kleineren Kästen rundete ihr Text anders
        row.addWidget(self.light)
        row.addWidget(self.toggle, 0, QtCore.Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.dark)
        for widget in (self.light, self.toggle, self.dark):
            widget.setToolTip(self.TIP)
        for word in (self.light, self.dark):
            word.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._pressed: QtWidgets.QLabel | None = None    # das Wort unter der gedrückten Taste
        self._settle = QtCore.QTimer(self)
        self._settle.setSingleShot(True)
        self._settle.setInterval(self.SETTLE)
        self._settle.timeout.connect(self._apply)
        self.show_theme(current_theme())
        self.toggle.toggled.connect(self._choose)
        notifier.changed.connect(self.show_theme)

    def show_theme(self, name: str) -> None:
        """Stellt Schalter und Wörter auf das Theme name, ohne es zu wählen."""
        dark = name == "dark"
        if self.toggle.isChecked() != dark:
            blocked = self.toggle.blockSignals(True)
            self.toggle.setChecked(dark)
            self.toggle.blockSignals(blocked)
        set_tone(self.dark, "text" if dark else "muted")
        set_tone(self.light, "muted" if dark else "text")

    def _choose(self, _dark: bool) -> None:
        """Der Schalter wurde umgelegt: Das Theme folgt nach SETTLE.  Wer zweimal
        rasch klickt, startet die Frist neu, so wird höchstens einmal gewechselt."""
        self._settle.start()

    def _apply(self) -> None:
        """Wechselt auf das Theme, auf das der Schalter steht; gilt es schon, geschieht
        nichts.  Hat das Gleiten gestockt, setzt setChecked den Knopf zuerst ans Ende."""
        dark = self.toggle.isChecked()
        self.toggle.setChecked(dark)
        set_theme("dark" if dark else "light")

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:     # noqa: N802
        """Merkt sich das Wort unter der linken Taste; andere Tasten gehen weiter."""
        if event.button() != QtCore.Qt.MouseButton.LeftButton:
            event.ignore()
            return
        word = self.childAt(event.position().toPoint())
        self._pressed = word if word in (self.light, self.dark) else None
        event.accept()

    def mouseReleaseEvent(self, event: QtGui.QMouseEvent) -> None:   # noqa: N802
        """Losgelassen über dem gedrückten Wort: schaltet auf sein Theme, wenn es nicht
        schon gilt.  Wer vom Wort wegzieht, bricht ab wie bei einem Knopf."""
        if event.button() != QtCore.Qt.MouseButton.LeftButton:
            event.ignore()
            return
        word, self._pressed = self._pressed, None
        if (word is not None and self.childAt(event.position().toPoint()) is word
                and self.toggle.isChecked() != (word is self.dark)):
            self.toggle.click()
        event.accept()


class MenuRow(QtWidgets.QFrame):
    """Die Zeile oben im Hauptfenster: die Menüleiste (bar) und knapp rechts von
    ihrem letzten Menü der Schalter des Themes (theme), so hoch wie die Leiste;
    seine Wörter stehen auf der Grundlinie der Menütitel.  QMainWindow nimmt die
    Zeile als menuWidget; Grund und Linie darunter trägt sie selbst
    (QFrame#menurow im Stylesheet), so reichen sie über die ganze Breite."""

    GAP = 14                       # Abstand vom letzten Menü bis zum Schalter

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("menurow")
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.bar = QtWidgets.QMenuBar()
        row.addWidget(self.bar)
        row.addSpacing(self.GAP)
        self.theme = ThemeSwitch()
        row.addWidget(self.theme)
        row.addStretch(1)


class PathRow(QtWidgets.QWidget):
    """Beschriftung, Eingabefeld und ein Wählknopf; meldet changed(Path oder None)."""

    changed = QtCore.Signal(object)

    def __init__(self, label: str, placeholder: str = "", mode: str = "file",
                 filter_: str = "Alle Dateien (*)", title: str = "", read_only: bool = False) -> None:
        super().__init__()
        self.mode = mode
        self.filter = filter_
        self.title = title or label
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        self.label = QtWidgets.QLabel(label)
        self.label.setMinimumWidth(110)
        row.addWidget(self.label)
        self.field = QtWidgets.QLineEdit()
        self.field.setPlaceholderText(placeholder)
        self.field.setReadOnly(read_only)
        self.field.setMinimumWidth(120)
        self.field.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored,
                                 QtWidgets.QSizePolicy.Policy.Fixed)
        self.field.editingFinished.connect(self._emit)
        row.addWidget(self.field, 1)
        self.button = QtWidgets.QPushButton("Wählen")
        self.button.clicked.connect(self.choose)
        row.addWidget(self.button)

    def path(self) -> Path | None:
        """Der Pfad im Feld, oder None."""
        text = self.field.text().strip()
        return Path(text) if text else None

    def set_path(self, path: Path | None) -> None:
        """Setzt den Pfad, ohne changed auszulösen."""
        self.field.blockSignals(True)
        self.field.setText(str(path) if path else "")
        self.field.blockSignals(False)

    def choose(self) -> None:
        """Öffnet den Datei- oder Ordnerdialog und übernimmt die Wahl."""
        start = self.field.text() or ""
        if self.mode == "dir":
            chosen = QtWidgets.QFileDialog.getExistingDirectory(self, self.title, start)
        else:
            chosen, _ = QtWidgets.QFileDialog.getOpenFileName(self, self.title, start, self.filter)
        if chosen:
            self.field.setText(chosen)
            self._emit()

    def _emit(self) -> None:
        self.changed.emit(self.path())


class StepCard(QtWidgets.QFrame):
    """Ein Schritt in der linken Spalte: Nummer, Titel, Status."""

    clicked = QtCore.Signal(str)

    def __init__(self, step: str, number: int) -> None:
        super().__init__()
        self.step = step
        self.setObjectName("card")
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(12, 10, 12, 10)
        row.setSpacing(12)
        self.number = QtWidgets.QLabel(str(number))
        self.number.setObjectName("stepnumber")
        self.number.setFixedSize(28, 28)
        self.number.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.number)
        column = QtWidgets.QVBoxLayout()
        column.setSpacing(2)
        self.title = QtWidgets.QLabel(STEP_TITLES[step])
        self.title.setStyleSheet("font-weight: 600;")
        column.addWidget(self.title)
        self.status = QtWidgets.QLabel("offen")
        self.status.setObjectName("cardstatus")
        self.status.setWordWrap(True)
        column.addWidget(self.status)
        row.addLayout(column, 1)
        self.set_status("open", "")
        self.set_active(False)

    def set_status(self, status: str, summary: str = "") -> None:
        """Färbt Nummer und Statuszeile nach dem Status und zeigt die Zusammenfassung."""
        word = STATUS_WORDS.get(status, status)
        self.status.setText(word + (f": {summary}" if summary else ""))
        set_tone(self.status, status)
        set_tone(self.number, status)

    def set_active(self, active: bool) -> None:
        """Hebt die Karte als aktuelle Seite hervor."""
        self.setProperty("active", "true" if active else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        if event.button() == QtCore.Qt.MouseButton.LeftButton:
            self.clicked.emit(self.step)
        super().mousePressEvent(event)


class Stepper(QtWidgets.QWidget):
    """Die drei Schrittkarten untereinander; meldet selected(Schritt)."""

    selected = QtCore.Signal(str)

    def __init__(self) -> None:
        super().__init__()
        column = QtWidgets.QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        self.cards: dict[str, StepCard] = {}
        for i, step in enumerate(STEPS, 1):
            card = StepCard(step, i)
            card.setToolTip(STEP_SUBTITLES[step])
            card.clicked.connect(self.selected.emit)
            column.addWidget(card)
            self.cards[step] = card

    def set_active(self, step: str) -> None:
        """Hebt die Karte des gezeigten Schritts hervor."""
        for key, card in self.cards.items():
            card.set_active(key == step)

    def set_status(self, step: str, status: str, summary: str = "") -> None:
        """Setzt Status und Zusammenfassung eines Schritts."""
        self.cards[step].set_status(status, summary)


class ConfigCard(QtWidgets.QFrame):
    """Die Konfiguration in der linken Spalte: welche gilt, und ein Klick zur
    Seite, die sie zeigt."""

    clicked = QtCore.Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("card")
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Variante, mapping.csv, IDS und die Projektdateien ansehen und anpassen")
        column = QtWidgets.QVBoxLayout(self)
        column.setContentsMargins(12, 10, 12, 10)
        column.setSpacing(2)
        self.title = QtWidgets.QLabel("Konfiguration")
        self.title.setStyleSheet("font-weight: 600;")
        column.addWidget(self.title)
        self.status = QtWidgets.QLabel("")
        self.status.setObjectName("cardstatus")
        self.status.setWordWrap(True)
        column.addWidget(self.status)
        self.set_active(False)

    def set_text(self, text: str, own: bool) -> None:
        """Zeigt, welche Konfiguration gilt; eine eigene Kopie in der Akzentfarbe."""
        self.status.setText(text)
        set_tone(self.status, "accent" if own else "muted")

    def set_active(self, active: bool) -> None:
        """Hebt die Karte als aktuelle Seite hervor."""
        self.setProperty("active", "true" if active else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        if event.button() == QtCore.Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class HistoryPanel(QtWidgets.QWidget):
    """Die Stände eines Projekts, neueste zuerst, mit Wiederherstellen, Löschen
    und dem Aufräumen mehrerer auf einmal."""

    save_requested = QtCore.Signal()
    restore_requested = QtCore.Signal(object)     # Snapshot
    delete_requested = QtCore.Signal(object)      # Snapshot
    cleanup_requested = QtCore.Signal()

    def __init__(self) -> None:
        super().__init__()
        column = QtWidgets.QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)
        head = QtWidgets.QHBoxLayout()
        head.addWidget(heading("Arbeitsstände"), 1)
        self.save_button = QtWidgets.QPushButton("Sichern")
        self.save_button.setObjectName("small")
        self.save_button.setToolTip("Den jetzigen Stand mit einem Namen ablegen")
        self.save_button.clicked.connect(self.save_requested.emit)
        head.addWidget(self.save_button)
        self.cleanup_button = QtWidgets.QPushButton("Bereinigen")
        self.cleanup_button.setObjectName("small")
        self.cleanup_button.setToolTip("Mehrere Stände auf einmal löschen; alte automatische sind vorgewählt")
        self.cleanup_button.clicked.connect(self.cleanup_requested.emit)
        head.addWidget(self.cleanup_button)
        column.addLayout(head)
        self.list = QtWidgets.QListWidget()
        self.list.setAlternatingRowColors(True)
        self.list.setWordWrap(True)
        self.list.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.itemSelectionChanged.connect(self._update_buttons)
        self.list.itemDoubleClicked.connect(lambda _: self._restore())
        column.addWidget(self.list, 1)
        row = QtWidgets.QHBoxLayout()
        self.restore_button = QtWidgets.QPushButton("Zurück zu diesem Stand")
        self.restore_button.setObjectName("small")
        self.restore_button.clicked.connect(self._restore)
        row.addWidget(self.restore_button)
        self.delete_button = QtWidgets.QPushButton("Löschen")
        self.delete_button.setObjectName("small")
        self.delete_button.clicked.connect(self._delete)
        row.addWidget(self.delete_button)
        column.addLayout(row)
        self.hint = QtWidgets.QLabel("Jeder abgeschlossene Schritt legt einen Stand ab. "
                                     "Zurückgehen sichert vorher den jetzigen Stand.")
        self.hint.setObjectName("muted")
        self.hint.setWordWrap(True)
        column.addWidget(self.hint)
        self._update_buttons()

    def show_snapshots(self, snapshots: list[Snapshot]) -> None:
        """Füllt die Liste der Stände; automatische erscheinen gedämpft."""
        self.list.clear()
        for snap in snapshots:
            done = [s for s in STEPS if snap.steps.get(s) == "done"]
            text = f"{snap.when}\n{snap.label}"
            if done:
                text += "\nSchritt " + ", ".join(str(STEPS.index(s) + 1) for s in done) + " erledigt"
            item = QtWidgets.QListWidgetItem(text)
            item.setData(QtCore.Qt.ItemDataRole.UserRole, snap)
            if snap.automatic:
                tint(item, "muted")
            self.list.addItem(item)
        self._update_buttons()

    def current(self) -> Snapshot | None:
        """Der gewählte Stand, oder None."""
        items = self.list.selectedItems()
        return items[0].data(QtCore.Qt.ItemDataRole.UserRole) if items else None

    def _update_buttons(self) -> None:
        """Wiederherstellen und Löschen gehen nur mit einer Auswahl."""
        has = self.current() is not None
        self.restore_button.setEnabled(has)
        self.delete_button.setEnabled(has)

    def _restore(self) -> None:
        snap = self.current()
        if snap is not None:
            self.restore_requested.emit(snap)

    def _delete(self) -> None:
        snap = self.current()
        if snap is not None:
            self.delete_requested.emit(snap)


class NavBar(QtWidgets.QWidget):
    """Links der Status, rechts die eigenen Knöpfe der Seite und Zurück/Weiter."""

    back = QtCore.Signal()
    next = QtCore.Signal()

    def __init__(self, back_text: str | None, next_text: str | None) -> None:
        super().__init__()
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.status = StatusLabel()
        row.addWidget(self.status, 1)
        self.extra = QtWidgets.QHBoxLayout()
        self.extra.setSpacing(8)
        row.addLayout(self.extra)
        # Erst ins Layout, dann sichtbar: Ohne Eltern ginge ein Knopf als eigenes Fenster auf
        self.back_button = QtWidgets.QPushButton(back_text or "")
        self.back_button.clicked.connect(self.back.emit)
        row.addWidget(self.back_button)
        self.back_button.setVisible(bool(back_text))
        self.next_button = QtWidgets.QPushButton(next_text or "")
        self.next_button.setObjectName("run")
        self.next_button.clicked.connect(self.next.emit)
        row.addWidget(self.next_button)
        self.next_button.setVisible(bool(next_text))

    def add_button(self, text: str, handler, tooltip: str = "",
                   primary: bool = False) -> QtWidgets.QPushButton:
        """Fügt einen eigenen Knopf der Seite links von Zurück/Weiter ein."""
        button = QtWidgets.QPushButton(text)
        if primary:
            button.setObjectName("run")
        if tooltip:
            button.setToolTip(tooltip)
        button.clicked.connect(handler)
        self.extra.addWidget(button)
        return button

