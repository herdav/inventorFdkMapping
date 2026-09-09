"""
FlowDiagram: how the three steps and their files hang together, painted
from the same step titles the rest of the app uses.  Four rows: the
configuration of the variant that every step reads, the inputs from
outside, the steps, and what every step leaves behind.  A file that one
step writes and the next one reads sits between the two steps as a
handover box, drawn in the accent colour, so it appears once and the
chain reads left to right.
"""

from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from app.project import STEP_TITLES, STEPS
from common.theme import COLOURS

VARIANT = "Vorgabe der Variante: variant.yaml, mapping.csv, IDS   (oder die eigene Kopie des Projekts)"
INPUTS = {"schema": "Anlagenschema (DXF)", "mapping": "IFC-Export aus Revit", "simulation": None}
HANDOVER = {"schema": "plant.yaml", "mapping": "IFC nach FDK\nmodel.json"}
OUTPUTS = {"schema": "schema.json, schema.svg, Bericht",
           "mapping": "Bericht",
           "simulation": "Prüfbericht, Szenario, Ansicht als Bild"}
ROW_NAMES = ("Vorgabe", "Eingabe", "Schritt", "Ergebnis")

LABEL_W = 84          # the row names on the left
ARROW = 24            # room for an arrow between two boxes in the step row
HEIGHTS = (34, 36, 52, 40)
GAP = 24              # between rows, room for a vertical arrow
STEP_W, HANDOVER_W = 1.0, 0.58    # weights of the boxes in the step row
INPUT_SHARE = 0.62    # an input box takes the left part of its step column


class FlowDiagram(QtWidgets.QWidget):

    def __init__(self) -> None:
        super().__init__()
        height = sum(HEIGHTS) + GAP * (len(HEIGHTS) - 1) + 10
        self.setMinimumHeight(height)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding,
                           QtWidgets.QSizePolicy.Policy.Fixed)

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

    # ── painting ───────────────────────────────────────────────────────────

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:    # noqa: N802
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing)
        (y_var, h_var), (y_in, h_in), (y_step, h_step), (y_out, h_out) = self._rows()
        steps, hands = self._slots()

        for (y, h), name in zip(self._rows(), ROW_NAMES):
            self._row_name(painter, QtCore.QRectF(0, y, LABEL_W, h), name)

        first_left = steps[0][0]
        last_right = steps[-1][0] + steps[-1][1]
        variant = QtCore.QRectF(first_left, y_var, last_right - first_left, h_var)
        self._box(painter, variant, VARIANT, COLOURS["surface"], COLOURS["border"], COLOURS["text"])

        for i, (step, (left, width)) in enumerate(zip(STEPS, steps)):
            box = QtCore.QRectF(left, y_step, width, h_step)
            self._step(painter, box, i + 1, STEP_TITLES[step])
            # the variant reaches every step, down the right part of the column
            x = left + width * 0.86
            self._arrow(painter, QtCore.QPointF(x, variant.bottom() + 2), QtCore.QPointF(x, box.top() - 2))
            text = INPUTS.get(step)
            if text:
                inp = QtCore.QRectF(left, y_in, width * INPUT_SHARE, h_in)
                self._box(painter, inp, text, COLOURS["surface"], COLOURS["border"], COLOURS["text"])
                self._arrow(painter, QtCore.QPointF(inp.center().x(), inp.bottom() + 2),
                            QtCore.QPointF(inp.center().x(), box.top() - 2))
            out = QtCore.QRectF(left, y_out, width, h_out)
            self._box(painter, out, OUTPUTS[step], COLOURS["surface"], COLOURS["border"], COLOURS["text"])
            self._arrow(painter, QtCore.QPointF(box.center().x(), box.bottom() + 2),
                        QtCore.QPointF(box.center().x(), out.top() - 2))
            if i < len(hands):
                h_left, h_width = hands[i]
                hand = QtCore.QRectF(h_left, y_step + 6, h_width, h_step - 12)
                self._handover(painter, hand, HANDOVER[step])
                y = box.center().y()
                self._arrow(painter, QtCore.QPointF(box.right() + 2, y), QtCore.QPointF(hand.left() - 2, y))
                self._arrow(painter, QtCore.QPointF(hand.right() + 2, y),
                            QtCore.QPointF(steps[i + 1][0] - 2, y))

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

    def _handover(self, painter: QtGui.QPainter, rect: QtCore.QRectF, text: str) -> None:
        """A file one step writes and the next one reads: accent tinted."""
        fill = QtGui.QColor(COLOURS["accent"])
        fill.setAlpha(60)
        painter.setPen(QtGui.QPen(QtGui.QColor(COLOURS["accent"]), 1))
        painter.setBrush(fill)
        painter.drawRoundedRect(rect, 6, 6)
        painter.setPen(QtGui.QColor(COLOURS["text"]))
        painter.drawText(rect.adjusted(6, 1, -6, -1),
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

    def _arrow(self, painter: QtGui.QPainter, start: QtCore.QPointF, end: QtCore.QPointF) -> None:
        colour = QtGui.QColor(COLOURS["muted"])
        painter.setPen(QtGui.QPen(colour, 1.2))
        painter.drawLine(start, end)
        line = QtCore.QLineF(start, end)
        if line.length() < 1:
            return
        direction = line.unitVector()
        dx, dy = direction.dx(), direction.dy()
        left = QtCore.QPointF(end.x() - 6 * dx + 3.5 * dy, end.y() - 6 * dy - 3.5 * dx)
        right = QtCore.QPointF(end.x() - 6 * dx - 3.5 * dy, end.y() - 6 * dy + 3.5 * dx)
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(colour)
        painter.drawPolygon(QtGui.QPolygonF([end, left, right]))
