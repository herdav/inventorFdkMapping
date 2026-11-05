"""
Die Navigation über der 3D-Ansicht: der ViewCube oben rechts, mittig darunter
der Umschalter der Projektion, unten links das Achsenkreuz.  Sie sind keine
Widgets, sondern Teil des Bildes: Viewer3D malt sie mit QPainter über die Szene
und fragt hier, was unter dem Mauszeiger liegt.  Wie der Würfel liegt und wo
ein Klick ihn trifft, rechnet viewcube.py; ist die Ansicht perspektivisch, ist
es auch der Würfel.  Wo die Namen am Achsenkreuz stehen, rechnet triad_labels.
Die Farben kommen bei jedem Zeichnen aus common.theme, so folgen sie einem
Wechsel des Themes; runde Ecken hat hier nichts.
"""

from __future__ import annotations

import math

import numpy as np
from PySide6 import QtCore, QtGui

from common.theme import COLOURS
from common.widgets import blend
from ifcSimulation.gui.viewcube import FACES, CubeView, fitting_scale

MARGIN = 12                          # Abstand von Würfel und Achsenkreuz zum Rand
CUBE_BOX = 104                       # das Quadrat, in das der Würfel in jeder Lage passt
TRIAD_BOX = 76                       # das Quadrat des Achsenkreuzes
LABEL = QtCore.QRectF(0.0, 0.0, 100.0, 100.0)      # eine Fläche des Würfels in Schriftkoordinaten
AXES = (("x", (1, 0, 0), "#d0584f"),               # mittlere Töne, auf dunklem wie auf hellem Grund lesbar
        ("y", (0, 1, 0), "#3f9a4a"),
        ("z", (0, 0, 1), "#3d7fd6"))
TOGGLE_TIPS = {False: "Perspektivische Projektion; ein Klick oder die Taste P schaltet auf orthogonal um.",
               True: "Orthogonale Projektion; ein Klick oder die Taste P schaltet auf perspektivisch um."}

# Die Namen am Achsenkreuz, in Pixeln; triad_labels erklärt sie
AXIS = TRIAD_BOX * 0.34              # die Länge einer Achse quer zum Blick
GAP = 9.0                            # von der Spitze einer Achse bis zur Mitte ihres Namens
DODGE = 17.0                         # so weit von der Mitte steht der Name einer Achse längs zum Blick
SHORT = (0.06, 0.33)                 # zwischen diesen Längen (Anteil von AXIS) gleitet er an die Spitze
TOGETHER = (8.0, 30.0)               # zwei Achsen in einem kleineren Winkel (Grad) liegen beisammen ...
APART = 7.0                          # ... und ihre Namen rücken je so weit quer zur Seite
SWAP = (1.0, 9.0)                    # so weit zur dritten Achse hin (von, bis) tauschen sie die Seiten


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


def _smooth(low: float, high: float, value: float) -> float:
    """0 bis low, 1 ab high, dazwischen ein weicher Übergang ohne Knick."""
    t = min(1.0, max(0.0, (value - low) / (high - low)))
    return t * t * (3.0 - 2.0 * t)


def triad_labels(right, up, back) -> dict[str, tuple[float, float]]:
    """Wo die Namen x, y und z am Achsenkreuz stehen, als Versatz (x nach rechts, y
    nach unten) von seiner Mitte, für die Basis right, up, back der Kamera.  Jeder
    Platz hängt stetig vom Blick ab, so springt kein Name, wenn die Ansicht dreht.

    Ein Name steht GAP hinter der Spitze seiner Achse.  Zeigt die Achse fast zum Auge
    oder von ihm weg, ist ihre Richtung auf dem Bildschirm unbestimmt; dann steht der
    Name DODGE von der Mitte gegenüber den beiden anderen Achsen, in den Ansichten
    Vorne, Rechts, Oben usw. also frei, und gleitet an die Spitze, während die Achse
    von SHORT[0] auf SHORT[1] wächst.  Zeigt die kurze Achse in den Winkel zwischen
    den beiden anderen, gleitet ihr Name dabei einmal nahe der Mitte über eine von
    ihnen: Stetig kommt er nicht anders aus dem Winkel auf die freie Seite.

    Zeigen zwei Achsen auf dem Bildschirm in dieselbe Richtung, weist die eine zum
    Auge, die andere von ihm weg.  Ihre Namen rücken quer auseinander: der Name der
    vorderen Achse von der dritten weg, der der hinteren zu ihr hin.  Liegt der
    vordere Name um SWAP zur dritten Achse hin, tauschen die beiden die Seiten.
    Einmal müssen sie sich dabei kreuzen, stetig geht es nicht anders; das geschieht
    knapp neben den sechs Ansichten, in denen zwei Achsen genau übereinander liegen
    (etwa Rechts-Vorne oder Vorne-Oben), nicht in ihnen.
    """
    ends = [(float(right[i]), -float(up[i])) for i in range(3)]
    depth = [float(back[i]) for i in range(3)]         # > 0: die Achse zeigt zum Auge
    lengths = [math.hypot(x, y) for x, y in ends]
    unit = [(x / n, y / n) if n > 1e-12 else (0.0, 0.0) for (x, y), n in zip(ends, lengths)]
    sure = [_smooth(*SHORT, n) for n in lengths]       # 0: Richtung unbestimmt, 1: Name an der Spitze
    spots = []
    for i in range(3):
        j, k = (a for a in range(3) if a != i)
        fx, fy = -(ends[j][0] + ends[k][0]), -(ends[j][1] + ends[k][1])    # weg von den beiden anderen
        far = max(math.hypot(fx, fy), 1e-9)
        reach = lengths[i] * AXIS + GAP
        spots.append([sure[i] * reach * unit[i][0] + (1 - sure[i]) * DODGE * fx / far,
                      sure[i] * reach * unit[i][1] + (1 - sure[i]) * DODGE * fy / far])
    placed = [list(spot) for spot in spots]
    near, wide = math.cos(math.radians(TOGETHER[0])), math.cos(math.radians(TOGETHER[1]))
    for i, j in ((0, 1), (0, 2), (1, 2)):
        together = sure[i] * sure[j] * _smooth(wide, near, unit[i][0] * unit[j][0] + unit[i][1] * unit[j][1])
        if together <= 0.0:
            continue
        third = 3 - i - j
        front, rear = (i, j) if depth[i] > depth[j] else (j, i)
        mx, my = unit[i][0] + unit[j][0], unit[i][1] + unit[j][1]
        norm = math.hypot(mx, my)
        nx, ny = -my / norm, mx / norm                  # quer zu beiden, weg von der dritten Achse
        if nx * ends[third][0] + ny * ends[third][1] > 0:
            nx, ny = -nx, -ny
        towards = (spots[rear][0] - spots[front][0]) * nx + (spots[rear][1] - spots[front][1]) * ny
        shift = APART * together * (1.0 - 2.0 * _smooth(*SWAP, towards))
        placed[front][0] += shift * nx
        placed[front][1] += shift * ny
        placed[rear][0] -= shift * nx
        placed[rear][1] -= shift * ny
    return {name: (x, y) for (name, _, _), (x, y) in zip(AXES, placed)}


class Navigation:
    """Würfel, Umschalter und Achsenkreuz für eine Ansicht von width x height
    logischen Pixeln und eine Kamerastellung; ortho sagt, welche Projektion gilt."""

    def __init__(self, width: float, height: float, yaw: float, pitch: float,
                 ortho: bool = False) -> None:
        self.ortho = bool(ortho)
        self.cube = CubeView(yaw, pitch, (width - MARGIN - CUBE_BOX / 2, MARGIN + CUBE_BOX / 2),
                             fitting_scale(CUBE_BOX, not self.ortho), perspective=not self.ortho)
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

    def paint(self, painter: QtGui.QPainter, font: QtGui.QFont, lit: tuple | None) -> None:
        """Malt alles mit der Schrift font; lit ist, was unter dem Mauszeiger liegt
        (wie von item_at) und in der Akzentfarbe erscheint."""
        self._paint_cube(painter, font, lit[1] if lit is not None and lit[0] == "cube" else None)
        self._paint_toggle(painter, font, lit is not None and lit[0] == "toggle")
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
            painter.setTransform(transform)                # in der Perspektive eine projektive Abbildung
            painter.fillPath(_label(face.name, fitted), colour)
            painter.resetTransform()

        pen = QtGui.QPen(QtGui.QColor(COLOURS["border"]), 1.0)
        pen.setJoinStyle(QtCore.Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        for face in faces:
            painter.drawPolygon(_polygon(face.corners))

    def _paint_toggle(self, painter: QtGui.QPainter, font: QtGui.QFont, lit: bool) -> None:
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
        painter.drawText(self.toggle, QtCore.Qt.AlignmentFlag.AlignCenter, "Ortho" if self.ortho else "Persp")

    def triad_labels(self) -> dict[str, QtCore.QPointF]:
        """Wo die Namen x, y und z gerade stehen, auf dem Bildschirm (siehe triad_labels)."""
        centre = self.triad.center()
        return {name: centre + QtCore.QPointF(x, y)
                for name, (x, y) in triad_labels(self.cube.right, self.cube.up, self.cube.back).items()}

    def _paint_triad(self, painter: QtGui.QPainter, font: QtGui.QFont) -> None:
        """Das Achsenkreuz: x, y und z, wie sie gerade auf dem Bildschirm liegen,
        die hinterste Achse zuerst; die Namen darüber, so verdeckt keine Achse einen."""
        right, up, back = self.cube.right, self.cube.up, self.cube.back
        centre = self.triad.center()
        order = sorted(AXES, key=lambda a: float(np.dot(a[1], back)))
        for _, axis, colour in order:
            pen = QtGui.QPen(QtGui.QColor(colour), 2.0)
            pen.setCapStyle(QtCore.Qt.PenCapStyle.FlatCap)
            painter.setPen(pen)
            end = QtCore.QPointF(float(np.dot(axis, right)), -float(np.dot(axis, up)))
            painter.drawLine(centre, centre + end * AXIS)
        text = QtGui.QFont(font)
        text.setPixelSize(12)
        text.setWeight(QtGui.QFont.Weight.DemiBold)
        painter.setFont(text)
        metrics = QtGui.QFontMetricsF(text)
        spots = self.triad_labels()
        for name, _, colour in order:
            painter.setPen(QtGui.QColor(colour))
            # Die Tinte mittig auf den Platz; mittig in einem Kasten stünde ein Name
            # zwei bis drei Pixel zu tief, weil die Zeile auch Ober- und Unterlänge hat
            painter.drawText(spots[name] - metrics.tightBoundingRect(name).center(), name)
