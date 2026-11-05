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
PAIRS = (("x", "y"), ("x", "z"), ("y", "z"))
TOGGLE_TIPS = {False: "Perspektivische Projektion; ein Klick oder die Taste P schaltet auf orthogonal um.",
               True: "Orthogonale Projektion; ein Klick oder die Taste P schaltet auf perspektivisch um."}

# Das Achsenkreuz, in Pixeln; triad_labels erklärt die Namen
AXIS = TRIAD_BOX * 0.34              # die Länge einer Achse quer zum Blick
HEAD = (6.0, 3.0)                    # Länge und halbe Breite der Pfeilspitze
GAP = 9.0                            # von der Spitze einer Achse bis zur Mitte ihres Namens
NEAR = 13.0                          # so nah an der Mitte steht ein Name höchstens
APART = 12.0                         # so weit stehen zwei Namen mindestens auseinander
HOLD = 1e-6                          # kürzer gilt eine Achse oder ein Abstand als ohne Richtung
TURN = (25.0, 90.0, 10.0)            # ein Name gleitet, dreht seine Richtung von einem Bild zum
                                     # nächsten weiter als 25° (Achse kürzer als 10 px) oder 90°
TAU = 0.06                           # s: so schnell gleitet er (siehe TriadGlide) ...
SETTLE = 0.25                        # ... bis er so nah an seinem Platz ist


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


def _unit(x: float, y: float) -> tuple[float, float] | None:
    """Die Richtung von (x, y), oder None, wenn es keine hat."""
    n = math.hypot(x, y)
    return (x / n, y / n) if n > HOLD else None


def _turned(before: tuple[float, float] | None, now: tuple[float, float], degrees: float) -> bool:
    """Ob eine Richtung seit before um mehr als degrees gedreht hat."""
    return before is not None and before[0] * now[0] + before[1] * now[1] < math.cos(math.radians(degrees))


def triad_labels(right, up, back, memory: dict | None = None,
                 flips: set | None = None) -> dict[str, tuple[float, float]]:
    """Wo die Namen x, y und z am Achsenkreuz stehen, als Versatz (x nach rechts, y
    nach unten) von seiner Mitte, für die Basis right, up, back der Kamera.

    Ein Name steht GAP hinter der Spitze seiner Achse, in ihrer Richtung, und geht
    mit ihr.  Zeigt die Achse fast zum Auge oder von ihm weg, bleibt er NEAR von
    der Mitte.  Zeigt sie genau dorthin, hat sie keine Richtung: Dann bleibt der
    Name, wo er zuletzt stand, auf der Seite, von der die Ansicht kam.  memory hält
    das fest; Viewer3D gibt bei jedem Bild dasselbe dict mit.  Ohne Vorgeschichte
    steht er gegenüber den beiden anderen Achsen, frei.

    Kommen sich zwei Namen näher als APART, etwa wenn zwei Achsen auf dem
    Bildschirm übereinander liegen (Rechts-Vorne: x und y), rücken sie längs ihrer
    Verbindung auseinander, je zur Hälfte.  Stehen sie genau aufeinander, gilt auch
    hier die letzte Richtung, ohne Vorgeschichte quer zu ihren Achsen.

    Dreht die Ansicht durch die Richtung einer Achse hindurch, wechselt ihr Name
    die Seite der Mitte; ebenso zwei Namen, die nah aneinander vorbeigehen.  Das
    geht nicht stetig; flips nimmt die Namen auf, deren Richtung seit dem letzten
    Bild weiter drehte als TURN, und TriadGlide lässt sie hinübergleiten."""
    memory = {} if memory is None else memory
    flips = set() if flips is None else flips
    ends = [(float(right[i]), -float(up[i])) for i in range(3)]
    spots = {}
    for i, (name, _, _) in enumerate(AXES):
        unit = _unit(*ends[i])
        if unit is not None:
            short = math.hypot(*ends[i]) * AXIS < TURN[2]
            if _turned(memory.get(name), unit, TURN[0] if short else TURN[1]):
                flips.add(name)
            memory[name] = unit
        elif name in memory:
            unit = memory[name]
        else:
            j, k = (a for a in range(3) if a != i)
            unit = _unit(-(ends[j][0] + ends[k][0]), -(ends[j][1] + ends[k][1])) or (-1.0, 0.0)
            memory[name] = unit
        reach = max(math.hypot(*ends[i]) * AXIS + GAP, NEAR)
        spots[name] = [unit[0] * reach, unit[1] * reach]
    for a, b in PAIRS:
        key = a + b
        apart = _unit(spots[b][0] - spots[a][0], spots[b][1] - spots[a][1])
        if apart is not None:
            if _turned(memory.get(key), apart, TURN[1]) and math.dist(spots[a], spots[b]) < APART:
                flips.update((a, b))
            memory[key] = apart
        elif key in memory:
            apart = memory[key]
        else:
            along = _unit(spots[a][0], spots[a][1]) or (1.0, 0.0)
            apart = (-along[1], along[0])
            memory[key] = apart
        distance = (spots[b][0] - spots[a][0]) * apart[0] + (spots[b][1] - spots[a][1]) * apart[1]
        if distance < APART:
            push = (APART - distance) / 2
            spots[a] = [spots[a][0] - push * apart[0], spots[a][1] - push * apart[1]]
            spots[b] = [spots[b][0] + push * apart[0], spots[b][1] + push * apart[1]]
    return {name: (spots[name][0], spots[name][1]) for name, _, _ in AXES}


def arrow(end: QtCore.QPointF) -> tuple[QtCore.QPointF, QtGui.QPolygonF] | None:
    """Für eine Achse von der Mitte (0, 0) bis end: wo ihr Strich endet und ihre
    Pfeilspitze, ein Dreieck mit der Spitze in end.  Auf einer kurzen Achse wird
    die Spitze kleiner, nie länger als die halbe Achse; ohne Länge gibt es keine."""
    length = math.hypot(end.x(), end.y())
    if length <= HOLD:
        return None
    ux, uy = end.x() / length, end.y() / length
    scale = min(1.0, length / (2 * HEAD[0]))
    long, half = HEAD[0] * scale, HEAD[1] * scale
    base = QtCore.QPointF(end.x() - ux * long, end.y() - uy * long)
    side = QtCore.QPointF(-uy * half, ux * half)
    return base, QtGui.QPolygonF([end, base + side, base - side])


class TriadGlide:
    """Die Namen am Achsenkreuz, wie Viewer3D sie zeigt (shown, Versatz von der Mitte
    als (x, y)).  Sie stehen, wo triad_labels sie hinsetzt; nur ein Name aus flips
    gleitet von dort, wo er gerade steht, an seinen Platz: In jeder Zeitspanne
    TAU schrumpft der Rest auf gut einen Drittel, auch wenn der Platz dabei
    weiterwandert oder der Name noch einmal die Seite wechselt; näher als SETTLE
    steht er.  Die Zeit kommt von aussen, so lässt sich die Rechnung ohne Uhr
    prüfen."""

    def __init__(self) -> None:
        self.shown: dict[str, tuple[float, float]] = {}
        self._gliding: set[str] = set()
        self._last: float | None = None

    def update(self, places: dict[str, tuple[float, float]], flips: set, now: float) -> bool:
        """Rückt shown für die Zeit now (Sekunden) nach; True heisst, ein Name gleitet
        noch, und es braucht ein weiteres Bild."""
        step = 0.0 if self._last is None else max(0.0, now - self._last)
        self._last = now
        share = 1.0 - math.exp(-step / TAU)
        for name, place in places.items():
            if name in flips and name in self.shown:
                self._gliding.add(name)
            if name not in self._gliding:
                self.shown[name] = place
                continue
            x, y = self.shown[name]
            x, y = x + (place[0] - x) * share, y + (place[1] - y) * share
            if math.hypot(place[0] - x, place[1] - y) < SETTLE:
                self._gliding.discard(name)
                x, y = place
            self.shown[name] = (x, y)
        return bool(self._gliding)


class Navigation:
    """Würfel, Umschalter und Achsenkreuz für eine Ansicht von width x height
    logischen Pixeln und eine Kamerastellung; ortho sagt, welche Projektion gilt.
    memory ist das Gedächtnis der Namen am Achsenkreuz (siehe triad_labels)."""

    def __init__(self, width: float, height: float, yaw: float, pitch: float,
                 ortho: bool = False, memory: dict | None = None) -> None:
        self.ortho = bool(ortho)
        self.memory = {} if memory is None else memory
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

    def paint(self, painter: QtGui.QPainter, font: QtGui.QFont, lit: tuple | None,
              labels: dict | None = None) -> None:
        """Malt alles mit der Schrift font; lit ist, was unter dem Mauszeiger liegt
        (wie von item_at) und in der Akzentfarbe erscheint.  labels sind die Plätze
        der Namen am Achsenkreuz von seiner Mitte aus, wie TriadGlide sie zeigt;
        ohne sie stehen die Namen, wo triad_labels sie hinsetzt."""
        self._paint_cube(painter, font, lit[1] if lit is not None and lit[0] == "cube" else None)
        self._paint_toggle(painter, font, lit is not None and lit[0] == "toggle")
        self._paint_triad(painter, font, labels)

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

    def triad_offsets(self, flips: set | None = None) -> dict[str, tuple[float, float]]:
        """Wo die Namen x, y und z stehen, von der Mitte des Achsenkreuzes aus (siehe
        triad_labels); flips nimmt auf, wer die Seite wechselt."""
        return triad_labels(self.cube.right, self.cube.up, self.cube.back, self.memory, flips)

    def triad_labels(self) -> dict[str, QtCore.QPointF]:
        """Wo die Namen x, y und z gerade stehen, auf dem Bildschirm."""
        centre = self.triad.center()
        return {name: centre + QtCore.QPointF(x, y) for name, (x, y) in self.triad_offsets().items()}

    def _paint_triad(self, painter: QtGui.QPainter, font: QtGui.QFont, labels: dict | None) -> None:
        """Das Achsenkreuz: x, y und z als Pfeile, wie sie gerade auf dem Bildschirm
        liegen, die hinterste Achse zuerst; die Namen darüber, so verdeckt keine
        Achse einen."""
        right, up, back = self.cube.right, self.cube.up, self.cube.back
        centre = self.triad.center()
        order = sorted(AXES, key=lambda a: float(np.dot(a[1], back)))
        for _, axis, colour in order:
            end = QtCore.QPointF(float(np.dot(axis, right)), -float(np.dot(axis, up))) * AXIS
            shape = arrow(end)
            if shape is None:
                continue                                   # zeigt genau zum Auge: nur ihr Name
            base, head = shape
            pen = QtGui.QPen(QtGui.QColor(colour), 2.0)
            pen.setCapStyle(QtCore.Qt.PenCapStyle.FlatCap)
            painter.setPen(pen)
            painter.drawLine(centre, centre + base)
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.setBrush(QtGui.QColor(colour))
            painter.drawPolygon(head.translated(centre))
        text = QtGui.QFont(font)
        text.setPixelSize(11)
        text.setWeight(QtGui.QFont.Weight.DemiBold)
        painter.setFont(text)
        metrics = QtGui.QFontMetricsF(text)
        offsets = self.triad_offsets() if labels is None else labels
        spots = {name: centre + QtCore.QPointF(x, y) for name, (x, y) in offsets.items()}
        for name, _, colour in order:
            painter.setPen(QtGui.QColor(colour))
            # Die Tinte mittig auf den Platz; mittig in einem Kasten stünde ein Name
            # zwei bis drei Pixel zu tief, weil die Zeile auch Ober- und Unterlänge hat
            painter.drawText(spots[name] - metrics.tightBoundingRect(name).center(), name)
