"""
Die Navigation über der 3D-Ansicht: der ViewCube oben rechts, mittig darunter
der Umschalter der Projektion, unten links das Achsenkreuz.  Sie sind keine
Widgets, sondern Teil des Bildes: Viewer3D malt sie mit QPainter über die Szene
und fragt hier, was unter dem Mauszeiger liegt.  Wie der Würfel liegt und wo
ein Klick ihn trifft, rechnet viewcube.py.  Die Farben kommen bei jedem Zeichnen
aus common.theme, so folgen sie einem Wechsel des Themes; runde Ecken hat hier
nichts.
"""

from __future__ import annotations

import math

import numpy as np
from PySide6 import QtCore, QtGui

from common.theme import COLOURS
from common.widgets import blend
from ifcSimulation.gui.viewcube import FACES, CubeView

MARGIN = 12                          # Abstand von Würfel und Achsenkreuz zum Rand
CUBE_BOX = 104                       # das Quadrat, in das der Würfel in jeder Lage passt
TRIAD_BOX = 76                       # das Quadrat des Achsenkreuzes
LABEL = QtCore.QRectF(0.0, 0.0, 100.0, 100.0)      # eine Fläche des Würfels in Schriftkoordinaten
AXES = (("x", (1, 0, 0), "#d0584f"),               # mittlere Töne, auf dunklem wie auf hellem Grund lesbar
        ("y", (0, 1, 0), "#3f9a4a"),
        ("z", (0, 0, 1), "#3d7fd6"))
TOGGLE_TIPS = {False: "Perspektivische Projektion; ein Klick oder die Taste P schaltet auf orthogonal um.",
               True: "Orthogonale Projektion; ein Klick oder die Taste P schaltet auf perspektivisch um."}


def _polygon(points) -> QtGui.QPolygonF:
    """Bildschirmpunkte (x, y) als QPolygonF."""
    return QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in points])


def _label(text: str, font: QtGui.QFont) -> QtGui.QPainterPath:
    """Der Name einer Fläche als Umriss, mittig in LABEL.  Ein Umriss behält unter der
    schrägen Abbildung auf die Fläche die Abstände der Buchstaben; drawText setzte
    sie dort ungleichmässig («Vorn e»)."""
    metrics = QtGui.QFontMetricsF(font)
    path = QtGui.QPainterPath()
    path.addText(QtCore.QPointF(LABEL.center().x() - metrics.horizontalAdvance(text) / 2,
                                LABEL.center().y() + (metrics.ascent() - metrics.descent()) / 2),
                 font, text)
    return path


class Navigation:
    """Würfel, Umschalter und Achsenkreuz für eine Ansicht von width x height
    logischen Pixeln und eine Kamerastellung."""

    def __init__(self, width: float, height: float, yaw: float, pitch: float) -> None:
        self.cube = CubeView(yaw, pitch, (width - MARGIN - CUBE_BOX / 2, MARGIN + CUBE_BOX / 2),
                             CUBE_BOX / (2 * math.sqrt(3)))
        self.toggle = QtCore.QRectF(width - MARGIN - CUBE_BOX / 2 - 26, MARGIN + CUBE_BOX + 4, 52, 22)
        self.triad = QtCore.QRectF(MARGIN, height - MARGIN - TRIAD_BOX, TRIAD_BOX, TRIAD_BOX)

    def item_at(self, pos: QtCore.QPointF) -> tuple | None:
        """Was an dieser Stelle liegt: ("cube", Feld), ("toggle", None) oder
        ("triad", None); None heisst, die Szene."""
        region = self.cube.region_at(pos.x(), pos.y())
        if region is not None:
            return "cube", region
        if self.toggle.contains(pos):
            return "toggle", None
        if self.triad.contains(pos):
            return "triad", None
        return None

    def paint(self, painter: QtGui.QPainter, font: QtGui.QFont, ortho: bool, lit: tuple | None) -> None:
        """Malt alles mit der Schrift font; lit ist, was unter dem Mauszeiger liegt
        (wie von item_at) und in der Akzentfarbe erscheint."""
        self._paint_cube(painter, font, lit[1] if lit is not None and lit[0] == "cube" else None)
        self._paint_toggle(painter, font, ortho, lit is not None and lit[0] == "toggle")
        self._paint_triad(painter, font)

    def _paint_cube(self, painter: QtGui.QPainter, font: QtGui.QFont, lit) -> None:
        """Die sichtbaren Flächen des Würfels mit ihren Namen; das Feld lit auf allen
        Flächen, die es berührt."""
        faces = self.cube.faces()
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        for face in faces:
            # Eine Fläche, die schräg zum Auge steht, rückt zur Randfarbe hin: Tiefe ohne Licht
            painter.setBrush(blend(COLOURS["raised"], COLOURS["border"], 0.7 * (1.0 - face.facing)))
            painter.drawPolygon(_polygon(face.corners))
        if lit is not None:
            painter.setBrush(QtGui.QColor(COLOURS["accent"]))
            for quad in self.cube.quads(lit):
                painter.drawPolygon(_polygon(quad))

        label = QtGui.QFont(font)
        label.setPixelSize(20)
        metrics = QtGui.QFontMetricsF(label)
        box = _polygon(((0, 0), (100, 0), (100, 100), (0, 100)))
        for face in faces:
            transform = QtGui.QTransform()
            if face.facing < 0.2 or not QtGui.QTransform.quadToQuad(box, _polygon(face.corners), transform):
                continue                                   # streifend: die Schrift wäre nur ein Strich
            fitted = QtGui.QFont(label)                    # lange Namen werden kleiner
            width = max(metrics.horizontalAdvance(face.name), 1.0)
            fitted.setPixelSize(max(1, round(20 * min(1.0, 80.0 / width))))
            on_accent = lit == FACES[face.name][0]
            colour = QtGui.QColor(COLOURS["on_accent" if on_accent else "text"])
            painter.setTransform(transform)
            painter.fillPath(_label(face.name, fitted), colour)
            painter.resetTransform()

        pen = QtGui.QPen(QtGui.QColor(COLOURS["border"]), 1.0)
        pen.setJoinStyle(QtCore.Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        for face in faces:
            painter.drawPolygon(_polygon(face.corners))

    def _paint_toggle(self, painter: QtGui.QPainter, font: QtGui.QFont, ortho: bool, lit: bool) -> None:
        """Der Umschalter der Projektion: ein eckiger Knopf mit der, die gilt."""
        pen = QtGui.QPen(QtGui.QColor(COLOURS["accent" if lit else "border"]), 1.0)
        pen.setJoinStyle(QtCore.Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(QtGui.QColor(COLOURS["raised"]))
        painter.drawRect(self.toggle.adjusted(0.5, 0.5, -0.5, -0.5))
        text = QtGui.QFont(font)
        text.setPixelSize(11)
        painter.setFont(text)
        painter.setPen(QtGui.QColor(COLOURS["text"]))
        painter.drawText(self.toggle, QtCore.Qt.AlignmentFlag.AlignCenter, "Ortho" if ortho else "Persp")

    def _paint_triad(self, painter: QtGui.QPainter, font: QtGui.QFont) -> None:
        """Das Achsenkreuz: x, y und z, wie sie gerade auf dem Bildschirm liegen,
        die hinterste Achse zuerst."""
        right, up, back = self.cube.right, self.cube.up, self.cube.back
        centre = self.triad.center()
        length = TRIAD_BOX * 0.34
        text = QtGui.QFont(font)
        text.setPixelSize(12)
        text.setWeight(QtGui.QFont.Weight.DemiBold)
        painter.setFont(text)
        ends = {label: QtCore.QPointF(float(np.dot(axis, right)), -float(np.dot(axis, up)))
                for label, axis, _ in AXES}
        for label, axis, colour in sorted(AXES, key=lambda a: float(np.dot(a[1], back))):
            end = ends[label]
            pen = QtGui.QPen(QtGui.QColor(colour), 2.0)
            pen.setCapStyle(QtCore.Qt.PenCapStyle.FlatCap)
            painter.setPen(pen)
            painter.drawLine(centre, centre + end * length)
            if math.hypot(end.x(), end.y()) < 0.3:
                # Zeigt die Achse fast zum Auge, weicht ihr Name den beiden anderen aus
                away = -sum((ends[other] for other in ends if other != label), QtCore.QPointF())
                end = away * (0.5 / max(math.hypot(away.x(), away.y()), 1e-6))
            tip = centre + end * (length + 9)
            painter.drawText(QtCore.QRectF(tip.x() - 8, tip.y() - 8, 16, 16),
                             QtCore.Qt.AlignmentFlag.AlignCenter, label)
