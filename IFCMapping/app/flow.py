"""
FlowDiagram: how the three steps and their files hang together, painted
from the same step titles the rest of the app uses.  Four rows: the
configuration of the variant that every step reads, the inputs from
outside, the steps, and what every step leaves behind.  A file that one
step writes and the next one reads sits between the two steps as a
handover box, drawn in the accent colour, so it appears once and the
chain reads left to right.  The inputs carry a colour of their own.

Every box answers the pointer: it lights up under it together with the
arrows that leave it, and a click opens a small window with a short
description (app.flowtexts) that stays open and follows the next click.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6 import QtCore, QtGui, QtWidgets

from app.flowtexts import DETAILS, KIND_WORDS
from app.project import STEP_TITLES, STEPS
from common.theme import COLOURS

VARIANT = "Vorgabe der Variante: variant.yaml, mapping.csv, IDS   (oder die eigene Kopie des Projekts)"
INPUTS = {"schema": "Anlagenschema als DXF", "mapping": "Modell als IFC4X3_ADD2", "simulation": None}
HANDOVER = {"schema": "plant.yaml", "mapping": "IFC nach FDK\n<Name>_fdk.ifc\nmodel.json"}
OUTPUTS = {"schema": "schema.json, schema.svg, Bericht",
           "mapping": "Bericht",
           "simulation": "Prüfbericht, Szenario, Ansicht als Bild"}
ROW_NAMES = ("Vorgabe", "Eingabe", "Schritt", "Ergebnis")

LABEL_W = 84          # the row names on the left
ARROW = 24            # room for an arrow between two boxes in the step row
HEIGHTS = (34, 36, 66, 40)
GAP = 24              # between rows, room for a vertical arrow
STEP_W, HANDOVER_W = 1.0, 0.58    # weights of the boxes in the step row
INPUT_SHARE = 0.62    # an input box takes the left part of its step column


@dataclass
class Box:
    key: str               # the key into app.flowtexts.DETAILS
    kind: str              # variant | input | step | handover | output
    rect: QtCore.QRectF
    text: str
    number: int = 0        # the step number of a step box

    @property
    def title(self) -> str:
        if self.kind == "step":
            return f"Schritt {self.number}: {self.text}"
        if self.kind == "variant":
            return "Vorgabe der Variante"
        return self.text.replace("\n", ", ")


@dataclass
class Arrow:
    source: str            # the key of the box the arrow leaves
    start: QtCore.QPointF
    end: QtCore.QPointF


class FlowDiagram(QtWidgets.QWidget):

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

    # ── geometry ───────────────────────────────────────────────────────────

    def _rows(self) -> list[tuple[float, float]]:
        """(top, height) per row."""
        out, y = [], 5.0
        for h in HEIGHTS:
            out.append((y, h))
            y += h + GAP
        return out

    def _slots(self) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
        """(left, width) of every step box and of every handover box."""
        x0 = LABEL_W + 6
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
        """Every box and every arrow at the current width; an arrow knows
        the box it leaves."""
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
            # the variant reaches every step, down the right part of the column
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
        return next((b for b in self.layout_boxes()[0] if b.rect.contains(pos)), None)

    # ── the pointer ────────────────────────────────────────────────────────

    def hover_at(self, pos: QtCore.QPointF) -> str | None:
        """Lights up the box under a position and its arrows; returns its key."""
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
        """The description of a box, in a window that stays open."""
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

    # ── painting ───────────────────────────────────────────────────────────

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:    # noqa: N802
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing)
        for (y, h), name in zip(self._rows(), ROW_NAMES):
            self._row_name(painter, QtCore.QRectF(0, y, LABEL_W, h), name)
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
        font = QtGui.QFont(painter.font())
        font.setPointSizeF(max(7.5, font.pointSizeF() - 1.5))
        font.setLetterSpacing(QtGui.QFont.SpacingType.AbsoluteSpacing, 1.0)
        painter.setFont(font)
        painter.setPen(QtGui.QColor(COLOURS["muted"]))
        painter.drawText(rect, int(QtCore.Qt.AlignmentFlag.AlignVCenter | QtCore.Qt.AlignmentFlag.AlignLeft),
                         name.upper())
        painter.setFont(QtGui.QFont())

    def _box(self, painter: QtGui.QPainter, rect: QtCore.QRectF, text: str,
             fill: str | None, border: str, colour: str) -> None:
        painter.setPen(QtGui.QPen(QtGui.QColor(border), 1))
        painter.setBrush(QtGui.QColor(fill) if fill else QtCore.Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect, 6, 6)
        painter.setPen(QtGui.QColor(colour))
        painter.drawText(rect.adjusted(10, 2, -10, -2),
                         int(QtCore.Qt.AlignmentFlag.AlignCenter | QtCore.Qt.TextFlag.TextWordWrap), text)

    def _tinted(self, painter: QtGui.QPainter, rect: QtCore.QRectF, text: str,
                colour: str, padding: int) -> None:
        """A box in a colour of its own: the handover (a file one step
        writes and the next one reads) in the accent, an input in the
        input colour."""
        fill = QtGui.QColor(colour)
        fill.setAlpha(60)
        painter.setPen(QtGui.QPen(QtGui.QColor(colour), 1.2))
        painter.setBrush(fill)
        painter.drawRoundedRect(rect, 6, 6)
        painter.setPen(QtGui.QColor(COLOURS["text"]))
        painter.drawText(rect.adjusted(padding, 1, -padding, -1),
                         int(QtCore.Qt.AlignmentFlag.AlignCenter | QtCore.Qt.TextFlag.TextWordWrap), text)

    def _step(self, painter: QtGui.QPainter, rect: QtCore.QRectF, number: int, title: str) -> None:
        painter.setPen(QtGui.QPen(QtGui.QColor(COLOURS["accent"]), 1.5))
        painter.setBrush(QtGui.QColor(COLOURS["raised"]))
        painter.drawRoundedRect(rect, 6, 6)
        badge = QtCore.QRectF(rect.left() + 12, rect.center().y() - 12, 24, 24)
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(QtGui.QColor(COLOURS["accent"]))
        painter.drawEllipse(badge)
        bold = QtGui.QFont(painter.font())
        bold.setBold(True)
        painter.setFont(bold)
        painter.setPen(QtGui.QColor(COLOURS["window"]))
        painter.drawText(badge, int(QtCore.Qt.AlignmentFlag.AlignCenter), str(number))
        painter.setPen(QtGui.QColor(COLOURS["text"]))
        painter.drawText(rect.adjusted(badge.right() - rect.left() + 10, 2, -10, -2),
                         int(QtCore.Qt.AlignmentFlag.AlignVCenter | QtCore.Qt.AlignmentFlag.AlignLeft
                             | QtCore.Qt.TextFlag.TextWordWrap), title)
        painter.setFont(QtGui.QFont())

    def _hover(self, painter: QtGui.QPainter, rect: QtCore.QRectF) -> None:
        """The box under the pointer: a little lighter, with a bright edge."""
        painter.setPen(QtGui.QPen(QtGui.QColor(COLOURS["text"]), 1.6))
        painter.setBrush(QtGui.QColor(255, 255, 255, 22))
        painter.drawRoundedRect(rect.adjusted(-1, -1, 1, 1), 7, 7)

    def _arrow(self, painter: QtGui.QPainter, start: QtCore.QPointF, end: QtCore.QPointF,
               lit: bool) -> None:
        """An arrow; a lit one (leaving the box under the pointer) is
        brighter, thicker and has a larger head."""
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
    """The description of one box in a small window that stays open; a
    click on the next box replaces what it says."""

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
        self.kind.setText(kind.upper())
        self.title.setText(title)
        self.text.setText(text)
        self.setWindowTitle(title)
        self.adjustSize()
