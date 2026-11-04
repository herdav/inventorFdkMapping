"""
FlowDiagram: wie die drei Schritte und ihre Dateien zusammenhängen, gezeichnet
aus denselben Schritttiteln, die der Rest der App verwendet.  Vier Zeilen: die
Konfiguration der Variante, die jeder Schritt liest, die Eingaben von aussen,
die Schritte und was jeder Schritt hinterlässt.  Eine Datei, die ein Schritt
schreibt und der nächste liest, sitzt als Übergabefeld zwischen den beiden
Schritten, in der Akzentfarbe gezeichnet, so erscheint sie einmal, und die
Kette liest sich von links nach rechts.  Die Eingaben tragen eine eigene Farbe.

Jedes Feld reagiert auf den Mauszeiger: Es leuchtet darunter auf, zusammen
mit den Pfeilen, die es verlassen, und ein Klick öffnet ein kleines Fenster
mit einer kurzen Beschreibung (app.flowtexts), das offen bleibt und dem
nächsten Klick folgt.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6 import QtCore, QtGui, QtWidgets

from app.flowtexts import DETAILS, KIND_WORDS
from app.project import STEP_TITLES, STEPS
from common.theme import COLOURS

VARIANT_FILES = "variant.yaml, mapping.csv, IDS"
VARIANT = f"{VARIANT_FILES}: Vorgabe der Variante oder eigene Kopie des Projekts"
INPUTS = {"schema": "Anlagenschema als DXF", "mapping": "Modell als IFC4X3_ADD2", "simulation": None}
HANDOVER = {"schema": "plant.yaml", "mapping": "IFC nach FDK\n<Name>_fdk.ifc\nmodel.json"}
OUTPUTS = {"schema": "schema.json, schema.svg, Bericht",
           "mapping": "Bericht",
           "simulation": "Prüfbericht, Szenario, Ansicht als Bild"}
ROW_NAMES = ("Konfiguration", "Eingabe", "Schritt", "Ergebnis")

LABEL_GAP = 40        # vom Ende des längsten Zeilennamens bis zu den Feldern
ARROW = 24            # Platz für einen Pfeil zwischen zwei Feldern in der Schrittzeile
HEIGHTS = (34, 36, 66, 40)
GAP = 24              # zwischen den Zeilen, Platz für einen senkrechten Pfeil
STEP_W, HANDOVER_W = 1.0, 0.58    # Gewichte der Felder in der Schrittzeile
INPUT_SHARE = 0.62    # ein Eingabefeld nimmt den linken Teil seiner Schrittspalte


def label_font(font: QtGui.QFont) -> QtGui.QFont:
    """Die Schrift der Zeilennamen: die des Diagramms, halbfett."""
    bold = QtGui.QFont(font)
    bold.setWeight(QtGui.QFont.Weight.DemiBold)
    return bold


@dataclass
class Box:
    """Ein Feld des Diagramms mit Schlüssel, Art, Rechteck und Text."""
    key: str               # der Schlüssel in app.flowtexts.DETAILS
    kind: str              # variant | input | step | handover | output
    rect: QtCore.QRectF
    text: str
    number: int = 0        # die Schrittnummer eines Schrittfelds

    @property
    def title(self) -> str:
        """Der Titel im Beschreibungsfenster."""
        if self.kind == "step":
            return f"Schritt {self.number}: {self.text}"
        if self.kind == "variant":
            return VARIANT_FILES        # «Konfiguration» steht schon darüber, als Art
        return self.text.replace("\n", ", ")


@dataclass
class Arrow:
    """Ein Pfeil mit dem Feld, das er verlässt."""
    source: str            # der Schlüssel des Felds, das der Pfeil verlässt
    start: QtCore.QPointF
    end: QtCore.QPointF


class FlowDiagram(QtWidgets.QWidget):
    """Das Ablaufdiagramm auf der Startseite."""

    def __init__(self) -> None:
        super().__init__()
        height = sum(HEIGHTS) + GAP * (len(HEIGHTS) - 1) + 10
        self.setMinimumHeight(height)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding,
                           QtWidgets.QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)
        self.hovered: str | None = None
        self.detail: FlowDetailDialog | None = None

    def sizeHint(self) -> QtCore.QSize:                       # noqa: N802
        return QtCore.QSize(1000, self.minimumHeight())

    # ── Geometrie ─────────────────────────────────────────────────────────────

    def _rows(self) -> list[tuple[float, float]]:
        """(oben, Höhe) pro Zeile."""
        out, y = [], 5.0
        for h in HEIGHTS:
            out.append((y, h))
            y += h + GAP
        return out

    def _label_width(self) -> float:
        """Die Breite der Spalte mit den Zeilennamen: der längste Name, gemessen in der
        Schrift, in der _row_name ihn zeichnet, und LABEL_GAP bis zu den Feldern.  So
        bleibt der Abstand in jeder Schrift und Skalierung derselbe."""
        self.ensurePolished()                     # die Schrift aus dem Stylesheet
        metrics = QtGui.QFontMetricsF(label_font(self.font()))
        return max(metrics.horizontalAdvance(name) for name in ROW_NAMES) + LABEL_GAP

    def _slots(self) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
        """(links, Breite) jedes Schrittfelds und jedes Übergabefelds."""
        x0 = self._label_width()
        usable = self.width() - x0 - 4
        handovers = len(STEPS) - 1
        unit = (usable - ARROW * 2 * handovers) / (STEP_W * len(STEPS) + HANDOVER_W * handovers)
        steps, hands, x = [], [], x0
        for i in range(len(STEPS)):
            steps.append((x, unit * STEP_W))
            x += unit * STEP_W + ARROW
            if i < handovers:
                hands.append((x, unit * HANDOVER_W))
                x += unit * HANDOVER_W + ARROW
        return steps, hands

    def layout_boxes(self) -> tuple[list[Box], list[Arrow]]:
        """Jedes Feld und jeder Pfeil bei der aktuellen Breite; ein Pfeil kennt das
        Feld, das er verlässt."""
        (y_var, h_var), (y_in, h_in), (y_step, h_step), (y_out, h_out) = self._rows()
        steps, hands = self._slots()
        P = QtCore.QPointF
        first_left = steps[0][0]
        last_right = steps[-1][0] + steps[-1][1]
        variant = QtCore.QRectF(first_left, y_var, last_right - first_left, h_var)
        boxes = [Box("variant", "variant", variant, VARIANT)]
        arrows: list[Arrow] = []
        for i, (step, (left, width)) in enumerate(zip(STEPS, steps)):
            key = f"step:{step}"
            box = QtCore.QRectF(left, y_step, width, h_step)
            boxes.append(Box(key, "step", box, STEP_TITLES[step], i + 1))
            # die Variante erreicht jeden Schritt, rechts in der Spalte hinunter
            x = left + width * 0.86
            arrows.append(Arrow("variant", P(x, variant.bottom() + 2), P(x, box.top() - 2)))
            text = INPUTS.get(step)
            if text:
                inp = QtCore.QRectF(left, y_in, width * INPUT_SHARE, h_in)
                boxes.append(Box(f"input:{step}", "input", inp, text))
                arrows.append(Arrow(f"input:{step}", P(inp.center().x(), inp.bottom() + 2),
                                    P(inp.center().x(), box.top() - 2)))
            out = QtCore.QRectF(left, y_out, width, h_out)
            boxes.append(Box(f"output:{step}", "output", out, OUTPUTS[step]))
            arrows.append(Arrow(key, P(box.center().x(), box.bottom() + 2),
                                P(box.center().x(), out.top() - 2)))
            if i < len(hands):
                h_left, h_width = hands[i]
                hand = QtCore.QRectF(h_left, y_step + 6, h_width, h_step - 12)
                boxes.append(Box(f"handover:{step}", "handover", hand, HANDOVER[step]))
                y = box.center().y()
                arrows.append(Arrow(key, P(box.right() + 2, y), P(hand.left() - 2, y)))
                arrows.append(Arrow(f"handover:{step}", P(hand.right() + 2, y),
                                    P(steps[i + 1][0] - 2, y)))
        return boxes, arrows

    def box_at(self, pos: QtCore.QPointF) -> Box | None:
        """Das Feld an einer Position, oder None."""
        return next((b for b in self.layout_boxes()[0] if b.rect.contains(pos)), None)

    # ── der Mauszeiger ────────────────────────────────────────────────────────

    def hover_at(self, pos: QtCore.QPointF) -> str | None:
        """Lässt das Feld unter einer Position samt Pfeilen aufleuchten; gibt seinen Schlüssel zurück."""
        box = self.box_at(pos)
        key = box.key if box else None
        if key != self.hovered:
            self.hovered = key
            if box is None:
                self.unsetCursor()
            else:
                self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            self.update()
        return key

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:       # noqa: N802
        self.hover_at(event.position())

    def leaveEvent(self, event: QtCore.QEvent) -> None:               # noqa: N802
        self.hovered = None
        self.unsetCursor()
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event: QtGui.QMouseEvent) -> None:    # noqa: N802
        if event.button() == QtCore.Qt.MouseButton.LeftButton:
            box = self.box_at(event.position())
            if box is not None:
                self.open_detail(box.key)

    def open_detail(self, key: str) -> "FlowDetailDialog | None":
        """Die Beschreibung eines Felds, in einem Fenster, das offen bleibt."""
        box = next((b for b in self.layout_boxes()[0] if b.key == key), None)
        if box is None:
            return None
        if self.detail is None:
            self.detail = FlowDetailDialog(self)
        self.detail.show_box(KIND_WORDS[box.kind], box.title, DETAILS.get(key, ""))
        self.detail.show()
        self.detail.raise_()
        self.detail.activateWindow()
        return self.detail

    # ── Zeichnen ──────────────────────────────────────────────────────────────

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:    # noqa: N802
        """Zeichnet Zeilennamen, Pfeile (die hervorgehobenen zuletzt) und Felder."""
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing)
        column = self._label_width()
        for (y, h), name in zip(self._rows(), ROW_NAMES):
            self._row_name(painter, QtCore.QRectF(0, y, column, h), name)
        boxes, arrows = self.layout_boxes()
        for arrow in arrows:
            if arrow.source != self.hovered:
                self._arrow(painter, arrow.start, arrow.end, False)
        for arrow in arrows:
            if arrow.source == self.hovered:
                self._arrow(painter, arrow.start, arrow.end, True)
        for box in boxes:
            if box.kind == "step":
                self._step(painter, box.rect, box.number, box.text)
            elif box.kind == "handover":
                self._tinted(painter, box.rect, box.text, COLOURS["accent"], 6)
            elif box.kind == "input":
                self._tinted(painter, box.rect, box.text, COLOURS["input"], 10)
            else:
                self._box(painter, box.rect, box.text, COLOURS["surface"], COLOURS["border"], COLOURS["text"])
            if box.key == self.hovered:
                self._hover(painter, box.rect)

    def _row_name(self, painter: QtGui.QPainter, rect: QtCore.QRectF, name: str) -> None:
        """Ein Zeilenname links, halbfett und gedämpft wie eine Zwischenüberschrift."""
        painter.setFont(label_font(painter.font()))
        painter.setPen(QtGui.QColor(COLOURS["muted"]))
        painter.drawText(rect, int(QtCore.Qt.AlignmentFlag.AlignVCenter | QtCore.Qt.AlignmentFlag.AlignLeft),
                         name)
        painter.setFont(QtGui.QFont())

    def _box(self, painter: QtGui.QPainter, rect: QtCore.QRectF, text: str,
             fill: str | None, border: str, colour: str) -> None:
        """Ein schlichtes Feld mit Rahmen und zentriertem Text."""
        painter.setPen(QtGui.QPen(QtGui.QColor(border), 1))
        painter.setBrush(QtGui.QColor(fill) if fill else QtCore.Qt.BrushStyle.NoBrush)
        painter.drawRect(rect)
        painter.setPen(QtGui.QColor(colour))
        painter.drawText(rect.adjusted(10, 2, -10, -2),
                         int(QtCore.Qt.AlignmentFlag.AlignCenter | QtCore.Qt.TextFlag.TextWordWrap), text)

    def _tinted(self, painter: QtGui.QPainter, rect: QtCore.QRectF, text: str,
                colour: str, padding: int) -> None:
        """Ein Feld in eigener Farbe: die Übergabe (eine Datei, die ein Schritt
        schreibt und der nächste liest) in der Akzentfarbe, eine Eingabe in der
        Eingabefarbe."""
        fill = QtGui.QColor(colour)
        fill.setAlpha(60)
        painter.setPen(QtGui.QPen(QtGui.QColor(colour), 1.2))
        painter.setBrush(fill)
        painter.drawRect(rect)
        painter.setPen(QtGui.QColor(COLOURS["text"]))
        painter.drawText(rect.adjusted(padding, 1, -padding, -1),
                         int(QtCore.Qt.AlignmentFlag.AlignCenter | QtCore.Qt.TextFlag.TextWordWrap), text)

    def _step(self, painter: QtGui.QPainter, rect: QtCore.QRectF, number: int, title: str) -> None:
        """Ein Schrittfeld mit Nummernkreis und Titel; eckig wie jedes Feld, nur die
        Nummer sitzt in einem Kreis."""
        painter.setPen(QtGui.QPen(QtGui.QColor(COLOURS["accent"]), 1.5))
        painter.setBrush(QtGui.QColor(COLOURS["raised"]))
        painter.drawRect(rect)
        badge = QtCore.QRectF(rect.left() + 12, rect.center().y() - 12, 24, 24)
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(QtGui.QColor(COLOURS["accent"]))
        painter.drawEllipse(badge)
        bold = QtGui.QFont(painter.font())
        bold.setBold(True)
        painter.setFont(bold)
        painter.setPen(QtGui.QColor(COLOURS["on_accent"]))
        painter.drawText(badge, int(QtCore.Qt.AlignmentFlag.AlignCenter), str(number))
        painter.setPen(QtGui.QColor(COLOURS["text"]))
        painter.drawText(rect.adjusted(badge.right() - rect.left() + 10, 2, -10, -2),
                         int(QtCore.Qt.AlignmentFlag.AlignVCenter | QtCore.Qt.AlignmentFlag.AlignLeft
                             | QtCore.Qt.TextFlag.TextWordWrap), title)
        painter.setFont(QtGui.QFont())

    def _hover(self, painter: QtGui.QPainter, rect: QtCore.QRectF) -> None:
        """Das Feld unter dem Mauszeiger: ein Schleier und ein Rand in der Textfarbe,
        im dunklen Theme also heller, im hellen dunkler."""
        veil = QtGui.QColor(COLOURS["text"])
        veil.setAlpha(22)
        painter.setPen(QtGui.QPen(QtGui.QColor(COLOURS["text"]), 1.6))
        painter.setBrush(veil)
        painter.drawRect(rect.adjusted(-1, -1, 1, 1))

    def _arrow(self, painter: QtGui.QPainter, start: QtCore.QPointF, end: QtCore.QPointF,
               lit: bool) -> None:
        """Ein Pfeil; ein hervorgehobener (er verlässt das Feld unter dem Mauszeiger)
        ist heller, dicker und hat eine grössere Spitze."""
        colour = QtGui.QColor(COLOURS["text"] if lit else COLOURS["muted"])
        painter.setPen(QtGui.QPen(colour, 2.2 if lit else 1.2))
        painter.drawLine(start, end)
        line = QtCore.QLineF(start, end)
        if line.length() < 1:
            return
        length, half = (8.0, 4.5) if lit else (6.0, 3.5)
        direction = line.unitVector()
        dx, dy = direction.dx(), direction.dy()
        left = QtCore.QPointF(end.x() - length * dx + half * dy, end.y() - length * dy - half * dx)
        right = QtCore.QPointF(end.x() - length * dx - half * dy, end.y() - length * dy + half * dx)
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(colour)
        painter.drawPolygon(QtGui.QPolygonF([end, left, right]))


class FlowDetailDialog(QtWidgets.QDialog):
    """Die Beschreibung eines Felds in einem kleinen Fenster, das offen bleibt; ein
    Klick auf das nächste Feld ersetzt, was es sagt."""

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setModal(False)
        self.setWindowTitle("Ablauf")
        self.setMinimumWidth(520)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(8)
        self.kind = QtWidgets.QLabel("")
        self.kind.setObjectName("heading")
        layout.addWidget(self.kind)
        self.title = QtWidgets.QLabel("")
        self.title.setObjectName("title")
        self.title.setWordWrap(True)
        layout.addWidget(self.title)
        self.text = QtWidgets.QLabel("")
        self.text.setWordWrap(True)
        self.text.setAlignment(QtCore.Qt.AlignmentFlag.AlignTop | QtCore.Qt.AlignmentFlag.AlignLeft)
        self.text.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.text, 1)
        row = QtWidgets.QHBoxLayout()
        row.addStretch(1)
        close = QtWidgets.QPushButton("Schliessen")
        close.clicked.connect(self.close)
        row.addWidget(close)
        layout.addLayout(row)

    def show_box(self, kind: str, title: str, text: str) -> None:
        """Zeigt Art, Titel und Beschreibung eines Felds."""
        self.kind.setText(kind)
        self.title.setText(title)
        self.text.setText(text)
        self.setWindowTitle(title)
        self.adjustSize()
