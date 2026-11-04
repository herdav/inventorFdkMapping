"""
Der ViewCube der 3D-Ansicht als reine Rechnung, ohne Fenster: ein Würfel um
den Ursprung mit halber Kantenlänge 1, der sich mit der Kamera dreht und
orthogonal auf den Bildschirm fällt (x nach rechts, y nach unten, in Pixeln).
Seine Flächen tragen die Ansichten Oben (+Z), Unten (-Z), Vorne (-Y), Hinten
(+Y), Rechts (+X) und Links (-X).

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


@dataclass(frozen=True)
class Face:
    """Eine sichtbare Fläche auf dem Bildschirm."""
    name: str
    normal: Region
    corners: tuple      # oben links, oben rechts, unten rechts, unten links der Schrift
    facing: float       # 1 frontal, gegen 0 streifend


class CubeView:
    """Der Würfel für eine Kamerastellung: centre ist seine Mitte auf dem
    Bildschirm, scale die halbe Kantenlänge in Pixeln."""

    def __init__(self, yaw: float, pitch: float, centre: tuple[float, float], scale: float) -> None:
        self.right, self.up, self.back = basis(yaw, pitch)
        self.centre = (float(centre[0]), float(centre[1]))
        self.scale = float(scale)

    def to_screen(self, point) -> tuple[float, float]:
        """Ein Punkt des Würfels auf dem Bildschirm."""
        p = np.asarray(point, dtype=float)
        return (self.centre[0] + self.scale * float(p @ self.right),
                self.centre[1] - self.scale * float(p @ self.up))

    def _point(self, name: str, a: float, b: float) -> tuple[float, float]:
        """Der Punkt (a, b) einer Fläche, in ihren Achsen von -1 bis 1, auf dem Bildschirm."""
        normal, across, upward = (np.array(v, dtype=float) for v in FACES[name])
        return self.to_screen(normal + a * across + b * upward)

    def faces(self) -> list[Face]:
        """Die Flächen, die zum Auge zeigen; orthogonal überdecken sie sich nie."""
        shown = []
        for name, (normal, _, _) in FACES.items():
            facing = float(np.dot(normal, self.back))
            if facing > 1e-6:
                corners = tuple(self._point(name, a, b) for a, b in ((-1, 1), (1, 1), (1, -1), (-1, -1)))
                shown.append(Face(name, normal, corners, facing))
        return shown

    def region_at(self, x: float, y: float) -> Region | None:
        """Das Feld unter einem Bildschirmpunkt, oder None neben dem Würfel."""
        sx = (x - self.centre[0]) / self.scale
        sy = (self.centre[1] - y) / self.scale
        for face in self.faces():
            normal, across, upward = (np.array(v, dtype=float) for v in FACES[face.name])
            # normal + a·across + b·upward fällt auf (sx, sy): zwei Gleichungen für a
            # und b; ihre Determinante ist face.facing
            m00, m01 = across @ self.right, upward @ self.right
            m10, m11 = across @ self.up, upward @ self.up
            rx, ry = sx - normal @ self.right, sy - normal @ self.up
            a = (rx * m11 - m01 * ry) / face.facing
            b = (m00 * ry - rx * m10) / face.facing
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
