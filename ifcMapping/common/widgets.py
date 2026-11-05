"""
widgets — die kleinen Bausteine, die alle Fenster von ifcMapping teilen:
Beschriftungen mit einer Rolle, ein Kippschalter, ein Umschalter aus
aneinanderstossenden Knöpfen, Chips, ein «i» für einen erklärenden Text, ein
umbrechendes Layout, ein scrollender Dialog und ein Weg, eine Datei mit dem System zu öffnen.  Nichts hier weiss
von Projekten, Schritten oder Modellen; das lebt in app/ und in den Paketen.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from common.theme import COLOURS, set_tone

# Der Rand einer Seite in einem Reiter, die mehr trägt als einen Editor: links und
# rechts so viel, wie der Text eines Reiters von dessen Kante absteht (12 px
# Polster im Reiter), so beginnen Hinweis, Felder und Baum unter seinem Namen und
# nicht am Rahmen
PAGE_MARGINS = (12, 8, 12, 12)


def heading(text: str) -> QtWidgets.QLabel:
    """Eine Zwischenüberschrift, geschrieben, wie sie übergeben wird, nie in
    Grossbuchstaben; als Überschrift erkennbar macht sie QLabel#heading im
    Stylesheet (halbfett, gedämpft)."""
    label = QtWidgets.QLabel(text)
    label.setObjectName("heading")
    return label


def muted(text: str) -> QtWidgets.QLabel:
    """Ein gedämpfter, umbrechender Hinweistext."""
    label = QtWidgets.QLabel(text)
    label.setObjectName("muted")
    label.setWordWrap(True)
    return label


def open_path(parent: QtWidgets.QWidget, path: Path) -> None:
    """Öffnet eine Datei oder einen Ordner mit dem, was das System dafür verwendet."""
    if not Path(path).exists():
        QtWidgets.QMessageBox.information(parent, "Nicht vorhanden", f"Es gibt noch kein\n{path}")
        return
    QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(path)))


def blend(a: str, b: str, t: float) -> QtGui.QColor:
    """Die Mischfarbe aus a und b; t = 0 ergibt a, t = 1 ergibt b."""
    ca, cb = QtGui.QColor(a), QtGui.QColor(b)
    return QtGui.QColor(int(ca.red() + (cb.red() - ca.red()) * t),
                        int(ca.green() + (cb.green() - ca.green()) * t),
                        int(ca.blue() + (cb.blue() - ca.blue()) * t))


class ToggleSwitch(QtWidgets.QAbstractButton):
    """Ein Ein/Aus-Schalter: eine Pille mit einem gleitenden Knopf, die Beschriftung
    rechts daneben.  Verhält sich wie eine QCheckBox (isChecked, setChecked, toggled)."""

    TRACK = QtCore.QSize(34, 18)
    GAP = 8

    def __init__(self, text: str = "", parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setText(text)
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.TabFocus)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred,
                           QtWidgets.QSizePolicy.Policy.Fixed)
        self._knob = 0.0                                  # 0 = links/aus, 1 = rechts/ein
        self._anim = QtCore.QVariantAnimation(self)
        self._anim.setDuration(120)
        self._anim.setEasingCurve(QtCore.QEasingCurve.Type.InOutQuad)
        self._anim.valueChanged.connect(self._move_knob)
        self.toggled.connect(self._slide)

    def setChecked(self, on: bool) -> None:               # noqa: N802  Qt-Name
        """Änderungen aus dem Programm springen, Klicks gleiten."""
        super().setChecked(on)
        self._anim.stop()
        self._knob = 1.0 if on else 0.0
        self.update()

    def _slide(self, on: bool) -> None:
        """Lässt den Knopf in die neue Stellung gleiten."""
        self._anim.stop()
        self._anim.setStartValue(self._knob)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def _move_knob(self, value) -> None:
        """Ein Animationsschritt: Knopfposition setzen und neu zeichnen."""
        self._knob = float(value)
        self.update()

    def sizeHint(self) -> QtCore.QSize:                   # noqa: N802
        """Breite aus Schiene, Abstand und Beschriftung."""
        metrics = self.fontMetrics()
        width = self.TRACK.width() + 2
        if self.text():
            width += self.GAP + metrics.horizontalAdvance(self.text())
        return QtCore.QSize(width, max(self.TRACK.height(), metrics.height()) + 6)

    def minimumSizeHint(self) -> QtCore.QSize:            # noqa: N802
        return self.sizeHint()

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:   # noqa: N802
        """Zeichnet Schiene, Fokusrahmen, Knopf und Beschriftung."""
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        track = QtCore.QRectF(1.0, (self.height() - self.TRACK.height()) / 2.0,
                              self.TRACK.width(), self.TRACK.height())
        enabled = self.isEnabled()
        fill = (blend(COLOURS["track"], COLOURS["accent"], self._knob)
                if enabled else QtGui.QColor(COLOURS["raised"]))
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(fill)
        painter.drawRoundedRect(track, track.height() / 2, track.height() / 2)
        if self.hasFocus():
            painter.setPen(QtGui.QPen(QtGui.QColor(COLOURS["accent_hover"]), 1))
            painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(track.adjusted(-1, -1, 1, 1),
                                    track.height() / 2 + 1, track.height() / 2 + 1)
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
        radius = track.height() / 2 - 2.5
        x = track.left() + 2.5 + radius + self._knob * (track.width() - 5 - 2 * radius)
        painter.setBrush(QtGui.QColor(COLOURS["on_accent"] if enabled and self._knob > 0.5
                                      else COLOURS["knob"] if enabled else COLOURS["muted"]))
        painter.drawEllipse(QtCore.QPointF(x, track.center().y()), radius, radius)
        if self.text():
            painter.setPen(QtGui.QColor(COLOURS["text"] if enabled else COLOURS["muted"]))
            rect = QtCore.QRectF(track.right() + self.GAP, 0,
                                 self.width() - track.right() - self.GAP, self.height())
            painter.drawText(rect, QtCore.Qt.AlignmentFlag.AlignVCenter
                             | QtCore.Qt.AlignmentFlag.AlignLeft, self.text())


class SegmentedSwitch(QtWidgets.QWidget):
    """Ein Umschalter aus aneinanderstossenden, eckigen Knöpfen, von denen genau
    einer gewählt ist: [ Probelauf | Schreiben ] in Schritt 2, die Linsen in
    Schritt 3.

    Jede Option ist ein ankreuzbarer QPushButton in einer QButtonGroup, so gehen
    Tabulator, Pfeiltasten, Leertaste, Tooltips und der gesperrte Zustand wie bei
    jedem Knopf; Grund und Schrift gibt QPushButton#segment im Stylesheet.  Um
    jeden Knopf bleibt ein Pixel frei: Dort zeichnet der Umschalter Rahmen und
    Fugen in der Randfarbe und um den gewählten Knopf und den unter der Maus einen
    Rand in der Akzentfarbe, aus COLOURS beim Zeichnen.  chosen(key) kommt nur,
    wenn der Benutzer eine andere Option wählt; set_current wählt still."""

    chosen = QtCore.Signal(str)

    def __init__(self, options: Iterable[tuple[str, ...]] = (), current: str | None = None,
                 parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.row = QtWidgets.QHBoxLayout(self)
        self.row.setContentsMargins(1, 1, 1, 1)           # die Fugen, siehe paintEvent
        self.row.setSpacing(1)
        self.group = QtWidgets.QButtonGroup(self)
        self.buttons: dict[str, QtWidgets.QPushButton] = {}
        self._current: str | None = None
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Fixed,
                           QtWidgets.QSizePolicy.Policy.Fixed)
        self.set_options(options, current)

    def set_options(self, options: Iterable[tuple[str, ...]], current: str | None = None) -> None:
        """Baut die Knöpfe neu, einen pro Option (Schlüssel, Text) oder (Schlüssel,
        Text, Tooltip); gewählt ist current, sonst die erste."""
        for button in self.buttons.values():
            self.group.removeButton(button)
        clear_layout(self.row)
        self.buttons = {}
        for key, text, *tip in options:
            button = QtWidgets.QPushButton(text)
            button.setObjectName("segment")
            button.setCheckable(True)
            button.setToolTip(tip[0] if tip else "")
            button.installEventFilter(self)
            button.clicked.connect(lambda _=False, k=key: self._click(k))
            self.group.addButton(button)
            self.row.addWidget(button)
            self.buttons[key] = button
        self._current = None
        self.set_current(current if current in self.buttons else next(iter(self.buttons), None))

    def current(self) -> str | None:
        """Der Schlüssel der gewählten Option."""
        return self._current

    def set_current(self, key: str | None) -> None:
        """Wählt eine Option, ohne chosen zu senden; ein unbekannter Schlüssel ändert nichts."""
        button = self.buttons.get(key)
        if button is None:
            return
        button.setChecked(True)
        self._current = key
        self.update()

    def _click(self, key: str) -> None:
        """Ein Klick, die Leertaste oder eine Pfeiltaste hat key gewählt."""
        if key == self._current:
            return
        self._current = key
        self.update()
        self.chosen.emit(key)

    def eventFilter(self, obj: QtCore.QObject, event: QtCore.QEvent) -> bool:   # noqa: N802
        """Betritt oder verlässt die Maus einen Knopf, wandert sein Rand mit."""
        if event.type() in (QtCore.QEvent.Type.Enter, QtCore.QEvent.Type.Leave):
            self.update()
        return False

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:   # noqa: N802
        """Rahmen und Fugen in der Randfarbe; um den gewählten Knopf und den unter der
        Maus ein Rand in der Akzentfarbe, gesperrt nur um den gewählten, gedämpft.
        Die Knöpfe decken alles übrige."""
        painter = QtGui.QPainter(self)
        painter.fillRect(self.rect(), QtGui.QColor(COLOURS["border"]))
        enabled = self.isEnabled()
        for button in self.buttons.values():
            if button.isChecked():
                ring = COLOURS["accent"] if enabled else COLOURS["muted"]
            elif enabled and button.underMouse():
                ring = COLOURS["accent"]
            else:
                continue
            painter.fillRect(button.geometry().adjusted(-1, -1, 1, 1), QtGui.QColor(ring))


class LinkChip(QtWidgets.QLabel):
    """Ein Chip, der auf einen Klick eine Adresse im Browser öffnet."""

    def __init__(self, text: str, url: str) -> None:
        super().__init__(text)
        self.url = url
        self.setProperty("link", "true")
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_Hover)
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.setToolTip(url)

    def mouseReleaseEvent(self, event: QtGui.QMouseEvent) -> None:  # noqa: N802
        if event.button() == QtCore.Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            QtGui.QDesktopServices.openUrl(QtCore.QUrl(self.url))
        super().mouseReleaseEvent(event)


def chip(text: str, tone: str = "accent", mono: bool = False, link: str | None = None) -> QtWidgets.QLabel:
    """Ein Chip: ein umrandetes Etikett in der Farbe einer Stufe (siehe
    theme.set_tone), auf Wunsch in Festbreitenschrift.  Mit link ist er ein Link:
    Ein Klick öffnet die Adresse im Browser.  Form und Farbe stehen im
    Stylesheet unter QLabel#chip."""
    label = LinkChip(text, link) if link else QtWidgets.QLabel(text)
    label.setObjectName("chip")
    if mono:
        label.setProperty("mono", "true")
    set_tone(label, tone)
    return label


class InfoMark(QtWidgets.QLabel):
    """Ein «i» in einem Kästchen für einen erklärenden Text, der sonst als Absatz
    dastünde: Er erscheint als Tooltip über dem «i», auf einen Klick sofort.  Der
    Text ist HTML (Farben dürfen darin stehen) und bricht um wie ein Absatz."""

    def __init__(self, html: str = "") -> None:
        super().__init__("i")
        self.setObjectName("info")
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_Hover)
        self.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.setFixedSize(16, 16)
        self.set_text(html)

    def set_text(self, html: str) -> None:
        """Der Text des Tooltips; als Absatz gesetzt, damit er umbricht."""
        self.setToolTip(f"<p>{html}</p>" if html else "")

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:  # noqa: N802
        if event.button() == QtCore.Qt.MouseButton.LeftButton and self.toolTip():
            QtWidgets.QToolTip.showText(self.mapToGlobal(QtCore.QPoint(0, self.height())), self.toolTip(), self)
        super().mousePressEvent(event)


class FlowLayout(QtWidgets.QLayout):
    """Ordnet Widgets von links nach rechts an und bricht auf die nächste Zeile um, wie Text."""

    def __init__(self, parent=None, spacing: int = 6) -> None:
        super().__init__(parent)
        self._items: list[QtWidgets.QLayoutItem] = []
        self._space = spacing
        self.setContentsMargins(0, 2, 0, 2)

    def addItem(self, item: QtWidgets.QLayoutItem) -> None:       # noqa: N802
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):                                # noqa: N802
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int):                                # noqa: N802
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):                               # noqa: N802
        return QtCore.Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:                         # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:                 # noqa: N802
        return self._arrange(QtCore.QRect(0, 0, width, 0), test=True)

    def setGeometry(self, rect: QtCore.QRect) -> None:           # noqa: N802
        super().setGeometry(rect)
        self._arrange(rect, test=False)

    def sizeHint(self) -> QtCore.QSize:                          # noqa: N802
        return self.minimumSize()

    def minimumSize(self) -> QtCore.QSize:                       # noqa: N802
        size = QtCore.QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        return size + QtCore.QSize(margins.left() + margins.right(),
                                   margins.top() + margins.bottom())

    def _arrange(self, rect: QtCore.QRect, test: bool) -> int:
        """Setzt die Elemente zeilenweise; mit test=True wird nur die Höhe berechnet."""
        margins = self.contentsMargins()
        x, y = rect.x() + margins.left(), rect.y() + margins.top()
        right = rect.right() - margins.right()
        line_height = 0
        for item in self._items:
            hint = item.sizeHint()
            if x + hint.width() > right and line_height > 0:
                x = rect.x() + margins.left()
                y += line_height + self._space
                line_height = 0
            if not test:
                item.setGeometry(QtCore.QRect(QtCore.QPoint(x, y), hint))
            x += hint.width() + self._space
            line_height = max(line_height, hint.height())
        return y + line_height + margins.bottom() - rect.y()


def chips_row(items: list[QtWidgets.QWidget]) -> QtWidgets.QWidget:
    """Eine umbrechende Zeile aus diesen Widgets."""
    box = QtWidgets.QWidget()
    flow = FlowLayout(box)
    for item in items:
        flow.addWidget(item)
    return box


class ScrollDialog(QtWidgets.QDialog):
    """Ein Dialog mit Kopf, scrollendem Inhalt und einer Fusszeile mit Knöpfen."""

    def __init__(self, parent, title: str, subtitle: str = "") -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(880, 720)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)
        head = QtWidgets.QLabel(title)
        head.setObjectName("title")
        self.head_row = QtWidgets.QHBoxLayout()
        self.head_row.setSpacing(8)
        self.head_row.addWidget(head)
        self.head_row.addStretch(1)
        layout.addLayout(self.head_row)
        if subtitle:
            layout.addWidget(muted(subtitle))
        self.scroll = QtWidgets.QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.body = QtWidgets.QWidget()
        self.body_layout = QtWidgets.QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(0, 0, 8, 0)
        self.body_layout.setSpacing(10)
        self.scroll.setWidget(self.body)
        layout.addWidget(self.scroll, 1)
        self.footer = QtWidgets.QHBoxLayout()
        self.footer.addStretch(1)
        layout.addLayout(self.footer)

    def add_head_info(self, html: str) -> InfoMark:
        """Setzt ein «i» hinter den Titel, das diesen Text zeigt."""
        mark = InfoMark(html)
        self.head_row.insertWidget(self.head_row.count() - 1, mark, 0, QtCore.Qt.AlignmentFlag.AlignVCenter)
        return mark

    def add_footer_button(self, text: str, handler, primary: bool = False) -> QtWidgets.QPushButton:
        """Fügt der Fusszeile einen Knopf hinzu; primary hebt ihn hervor."""
        button = QtWidgets.QPushButton(text)
        if primary:
            button.setObjectName("run")
        button.clicked.connect(handler)
        self.footer.addWidget(button)
        return button

    def finish_body(self) -> None:
        """Schliesst den Inhalt ab, damit er oben beginnt."""
        self.body_layout.addStretch(1)


def clear_layout(layout: QtWidgets.QLayout) -> None:
    """Entfernt und löscht alles in einem Layout, verschachtelte Layouts
    eingeschlossen.  Ein Widget wird sofort versteckt: deleteLater wartet auf die
    Ereignisschleife, aus der es aufgerufen wurde, und ein gleich danach
    geöffneter modaler Dialog zeigte sonst die alten Widgets unter den neuen."""
    while layout.count():
        item = layout.takeAt(0)
        if item.widget() is not None:
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())
