"""
Der ViewCube der 3D-Ansicht als reine Rechnung, ohne Fenster: ein Würfel um
den Ursprung mit halber Kantenlänge 1, der sich mit der Kamera dreht und auf
den Bildschirm fällt (x nach rechts, y nach unten, in Pixeln), orthogonal oder,
wenn die Ansicht perspektivisch ist, aus EYE halben Kanten Abstand
perspektivisch.  Seine Flächen tragen die Ansichten Oben (+Z), Unten (-Z),
Vorne (-Y), Hinten (+Y), Rechts (+X) und Links (-X).

Jede Fläche zerfällt wie beim ViewCube von Autodesk in neun Felder: Die Mitte
steht für die Fläche, die vier Randstreifen für die Kanten, die vier Ecken für
die Ecken des Würfels.  Ein Feld heisst hier nach der Richtung vom Würfel zum
Auge, ein Tripel aus -1, 0 und 1: (0, -1, 0) ist Vorne, (1, -1, 0) die Kante
Rechts-Vorne, (1, -1, 1) die Ecke Rechts-Vorne-Oben; zusammen 26 Ansichten.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass

import numpy as np

from ifcSimulation.gui.camera import angles, basis

CENTRE = 0.6                  # halbe Breite des Mittelfelds einer Fläche, in halben Kantenlängen
LEVEL = math.radians(0.5)     # so nah an ±90° gilt eine Ansicht schon als Drauf- oder Untersicht
EYE = 6.0                     # so weit steht das Auge in der Perspektive vor der Mitte, in halben
                              # Kanten: die nahe Fläche wird 1.4-mal so gross wie die ferne

# Name -> (Normale, Leserichtung, oben der Schrift).  Von aussen gesehen steht die
# Schrift aufrecht; Oben liest sich in der Draufsicht mit Vorne unten, Unten in
# der Untersicht mit Vorne oben.
FACES = {
    "Oben":   ((0, 0, 1), (1, 0, 0), (0, 1, 0)),
    "Unten":  ((0, 0, -1), (1, 0, 0), (0, -1, 0)),
    "Vorne":  ((0, -1, 0), (1, 0, 0), (0, 0, 1)),
    "Hinten": ((0, 1, 0), (-1, 0, 0), (0, 0, 1)),
    "Rechts": ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
    "Links":  ((-1, 0, 0), (0, -1, 0), (0, 0, 1)),
}

Region = tuple[int, int, int]


def regions() -> list[Region]:
    """Alle 26 Felder: 6 Flächen, 12 Kanten, 8 Ecken."""
    return [r for r in itertools.product((-1, 0, 1), repeat=3) if any(r)]


def name_of(region: Region) -> str:
    """Die Ansicht in Worten, etwa «Vorne» oder «Rechts-Vorne-Oben»."""
    words = (("Links", "", "Rechts")[region[0] + 1], ("Vorne", "", "Hinten")[region[1] + 1],
             ("Unten", "", "Oben")[region[2] + 1])
    return "-".join(word for word in words if word)


def view_of(region: Region, yaw: float, pitch: float, aligned: float) -> tuple[float, float]:
    """Drehwinkel und Neigung, auf die ein Klick auf dieses Feld die Kamera dreht.
    Eine Seitenfläche, Kante oder Ecke blickt aus ihrer Richtung, der Summe der
    Flächennormalen.  Oben und Unten geben die Drauf- oder Untersicht mit dem
    bisherigen Drehwinkel yaw; steht die Ansicht schon dort, dreht der Klick auf
    aligned, den Drehwinkel, unter dem die Anlage waagrecht liegt."""
    if region[0] == 0 and region[1] == 0:
        level = math.copysign(math.pi / 2, region[2])
        return (aligned if abs(pitch - level) <= LEVEL else yaw), level
    return angles(region)


def _span(i: int) -> tuple[float, float]:
    """Der Bereich eines Felds auf einer Flächenachse: Rand, Mitte, Rand."""
    return ((-1.0, -CENTRE), (-CENTRE, CENTRE), (CENTRE, 1.0))[i + 1]


def fitting_scale(box: float, perspective: bool) -> float:
    """Die halbe Kantenlänge in Pixeln, mit der der Würfel in jeder Lage in ein
    Quadrat der Seite box passt: Seine Ecken liegen auf einer Kugel vom Radius
    √3, und deren Umriss wird in der Perspektive um EYE / √(EYE² − 3) grösser."""
    reach = math.sqrt(3) * (EYE / math.sqrt(EYE * EYE - 3) if perspective else 1.0)
    return box / (2 * reach)


@dataclass(frozen=True)
class Face:
    """Eine sichtbare Fläche auf dem Bildschirm."""
    name: str
    normal: Region
    corners: tuple      # oben links, oben rechts, unten rechts, unten links der Schrift
    facing: float       # 1 frontal, gegen 0 streifend: wie das Auge die Fläche von ihrer Mitte aus sieht


class CubeView:
    """Der Würfel für eine Kamerastellung: centre ist seine Mitte auf dem
    Bildschirm, scale die halbe Kantenlänge in Pixeln, in der Perspektive in der
    Ebene durch die Mitte.  perspective zeigt ihn aus EYE halben Kanten Abstand;
    ein Punkt in der Tiefe z (zum Auge hin positiv) erscheint dann 1 / (1 − z/EYE)
    mal so gross."""

    def __init__(self, yaw: float, pitch: float, centre: tuple[float, float], scale: float,
                 perspective: bool = False) -> None:
        self.right, self.up, self.back = basis(yaw, pitch)
        self.centre = (float(centre[0]), float(centre[1]))
        self.scale = float(scale)
        self.near = 1.0 / EYE if perspective else 0.0     # 0: orthogonal

    def to_screen(self, point) -> tuple[float, float]:
        """Ein Punkt des Würfels auf dem Bildschirm."""
        p = np.asarray(point, dtype=float)
        grow = self.scale / (1.0 - self.near * float(p @ self.back))
        return (self.centre[0] + grow * float(p @ self.right),
                self.centre[1] - grow * float(p @ self.up))

    def _point(self, name: str, a: float, b: float) -> tuple[float, float]:
        """Der Punkt (a, b) einer Fläche, in ihren Achsen von -1 bis 1, auf dem Bildschirm."""
        normal, across, upward = (np.array(v, dtype=float) for v in FACES[name])
        return self.to_screen(normal + a * across + b * upward)

    def faces(self) -> list[Face]:
        """Die Flächen, die zum Auge zeigen, in der Perspektive die, vor deren Ebene
        das Auge steht; sie überdecken sich nie, der Würfel ist konvex."""
        shown = []
        w = self.near
        for name, (normal, _, _) in FACES.items():
            toward = float(np.dot(normal, self.back))
            if toward > w + 1e-6:
                corners = tuple(self._point(name, a, b) for a, b in ((-1, 1), (1, 1), (1, -1), (-1, -1)))
                facing = (toward - w) / math.sqrt(1.0 - 2.0 * w * toward + w * w)
                shown.append(Face(name, normal, corners, facing))
        return shown

    def region_at(self, x: float, y: float) -> Region | None:
        """Das Feld unter einem Bildschirmpunkt, oder None neben dem Würfel."""
        sx = (x - self.centre[0]) / self.scale
        sy = (self.centre[1] - y) / self.scale
        w = self.near
        for face in self.faces():
            normal, across, upward = (np.array(v, dtype=float) for v in FACES[face.name])
            # normal + a·across + b·upward fällt auf (sx, sy), wenn p·right = sx (1 − w p·back)
            # und p·up = sy (1 − w p·back): zwei lineare Gleichungen für a und b
            m00 = across @ self.right + sx * w * (across @ self.back)
            m01 = upward @ self.right + sx * w * (upward @ self.back)
            m10 = across @ self.up + sy * w * (across @ self.back)
            m11 = upward @ self.up + sy * w * (upward @ self.back)
            rx = sx - normal @ self.right - sx * w * (normal @ self.back)
            ry = sy - normal @ self.up - sy * w * (normal @ self.back)
            det = m00 * m11 - m01 * m10
            if abs(det) < 1e-12:
                continue
            a = (rx * m11 - m01 * ry) / det
            b = (m00 * ry - rx * m10) / det
            if abs(a) <= 1 + 1e-9 and abs(b) <= 1 + 1e-9:
                i = 0 if abs(a) <= CENTRE else int(math.copysign(1, a))
                j = 0 if abs(b) <= CENTRE else int(math.copysign(1, b))
                return tuple(int(v) for v in normal + i * across + j * upward)
        return None

    def quads(self, region: Region) -> list[tuple]:
        """Die Vierecke, die ein Feld auf den sichtbaren Flächen einnimmt: eines für
        eine Fläche, bis zu zwei für eine Kante, bis zu drei für eine Ecke."""
        found = []
        for face in self.faces():
            normal, across, upward = FACES[face.name]
            if np.dot(region, normal) != 1:
                continue
            (a0, a1), (b0, b1) = _span(int(np.dot(region, across))), _span(int(np.dot(region, upward)))
            found.append(tuple(self._point(face.name, a, b)
                               for a, b in ((a0, b1), (a1, b1), (a1, b0), (a0, b0))))
        return found

    def centre_of(self, region: Region) -> tuple[float, float] | None:
        """Wohin ein Klick dieses Feld trifft: die Mitte seines Vierecks auf der
        Fläche, die am meisten zum Auge zeigt; None, wenn es nicht zu sehen ist."""
        best = None
        for face in self.faces():
            normal, across, upward = FACES[face.name]
            if np.dot(region, normal) != 1:
                continue
            a, b = (sum(_span(int(np.dot(region, axis)))) / 2 for axis in (across, upward))
            if best is None or face.facing > best[0]:
                best = (face.facing, self._point(face.name, a, b))
        return best[1] if best else None

    def extent(self) -> float:
        """Die halbe Breite des Würfels auf dem Bildschirm, in Pixeln."""
        corners = [self.to_screen(c) for c in itertools.product((-1, 1), repeat=3)]
        return max(max(abs(x - self.centre[0]), abs(y - self.centre[1])) for x, y in corners)
