"""
Ebene Geometrie mit Toleranz und Union-Find über Punkte auf einem Raster.
"""

from __future__ import annotations

import math
from collections import defaultdict


def near(a, b, tol: float) -> bool:
    """True, wenn zwei Punkte in x und y höchstens tol auseinander liegen."""
    return abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol


def point_on_segment(p, a, b, tol: float) -> bool:
    """True, wenn p auf der Strecke a-b liegt, Endpunkte eingeschlossen."""
    ax, ay = a
    bx, by = b
    px, py = p
    dx, dy = bx - ax, by - ay
    length2 = dx * dx + dy * dy
    if length2 == 0:
        return near(p, a, tol)
    t = ((px - ax) * dx + (py - ay) * dy) / length2
    if t < -tol or t > 1 + tol:
        return False
    t = max(0.0, min(1.0, t))
    return math.dist(p, (ax + t * dx, ay + t * dy)) <= tol


class Nodes:
    """Union-Find über 2D-Punkte mit Toleranz, auf einem Raster indexiert, damit
    eine grosse Zeichnung nicht jede Suche zu einem vollen Durchlauf macht."""

    def __init__(self, tol: float) -> None:
        self.tol = tol
        self.points: list[tuple[float, float]] = []
        self.parent: list[int] = []
        self.grid: dict[tuple[int, int], list[int]] = defaultdict(list)

    def _cell(self, p):
        """Die Rasterzelle eines Punkts; eine Zelle ist tol gross."""
        return math.floor(p[0] / self.tol), math.floor(p[1] / self.tol)

    def lookup(self, p) -> int | None:
        """Der Index eines schon bekannten Punkts innerhalb der Toleranz, sonst None."""
        cx, cy = self._cell(p)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for i in self.grid.get((cx + dx, cy + dy), ()):
                    if near(p, self.points[i], self.tol):
                        return i
        return None

    def id(self, p) -> int:
        """Der Index des Punkts; ein neuer Punkt wird angelegt."""
        found = self.lookup(p)
        if found is not None:
            return found
        i = len(self.points)
        self.points.append(p)
        self.parent.append(i)
        self.grid[self._cell(p)].append(i)
        return i

    def in_bbox(self, xmin, ymin, xmax, ymax):
        """Die Indizes aller Punkte in den Rasterzellen eines Rechtecks."""
        x0, y0 = self._cell((xmin, ymin))
        x1, y1 = self._cell((xmax, ymax))
        for cx in range(x0, x1 + 1):
            for cy in range(y0, y1 + 1):
                yield from self.grid.get((cx, cy), ())

    def find(self, i: int) -> int:
        """Die Wurzel der Menge von i, mit Pfadverkürzung."""
        while self.parent[i] != i:
            self.parent[i] = self.parent[self.parent[i]]
            i = self.parent[i]
        return i

    def union(self, a: int, b: int) -> None:
        """Vereinigt die Mengen von a und b."""
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra
