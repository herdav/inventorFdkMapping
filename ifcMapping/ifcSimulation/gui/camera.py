"""
Die Kamera der 3D-Ansicht als reine Rechnung, ohne Fenster und ohne OpenGL:
eine Kreisbahn um ein Ziel, beschrieben durch den Abstand, den Drehwinkel (yaw,
um die Hochachse Z) und die Neigung (pitch, von -90° senkrecht von unten bis
+90° senkrecht von oben).  Vom Ziel zum Auge zeigt

    back = (cos pitch · cos yaw, cos pitch · sin yaw, sin pitch)

yaw -90° ist der Blick von -Y her (Vorne, wie die Südansicht in Revit), 0° der
von +X her (Rechts).  Rechts und oben auf dem Bildschirm folgen aus yaw und
pitch selbst statt aus der Welt-Z-Achse, darum bleibt die Basis auch senkrecht
von oben und von unten bestimmt.

Dazu kommen die Matrizen (perspektivisch oder orthogonal, mit derselben
Bildhöhe in der Ebene des Ziels), Nah- und Fernebene, das Einpassen von Punkten
ins Bild und die Hauptrichtung eines Grundrisses, nach der die Draufsicht
ausgerichtet wird.  Eine Matrix ist ein numpy-Array 4 x 4 in Zeilen, so wie
QMatrix4x4 seine 16 Werte nimmt.
"""

from __future__ import annotations

import math

import numpy as np

FOV = 45.0                # vertikaler Öffnungswinkel der Perspektive, Grad
ISOTROPIC = 1.1           # Seitenverhältnis, unter dem ein Grundriss keine Hauptrichtung hat


def wrap(angle: float) -> float:
    """Der Winkel im Bereich (-pi, pi]."""
    angle = math.fmod(angle + math.pi, 2 * math.pi)
    if angle <= 0.0:
        angle += 2 * math.pi
    return angle - math.pi


def shortest(start: float, end: float) -> float:
    """end, um ganze Umdrehungen so verschoben, dass der Weg von start dorthin
    der kürzere ist."""
    return start + wrap(end - start)


def basis(yaw: float, pitch: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Rechts, oben und zum Auge hin: eine rechtshändige Orthonormalbasis für jede
    Neigung, auch für ±90°.  Rechts hängt nur vom Drehwinkel ab, oben kippt mit."""
    sy, cy = math.sin(yaw), math.cos(yaw)
    sp, cp = math.sin(pitch), math.cos(pitch)
    right = np.array([-sy, cy, 0.0])
    up = np.array([-sp * cy, -sp * sy, cp])
    return right, up, np.array([cp * cy, cp * sy, sp])


def eye(target, distance: float, yaw: float, pitch: float) -> np.ndarray:
    """Die Position des Auges: vom Ziel aus den Abstand weit in Richtung back."""
    return np.asarray(target, dtype=float) + distance * basis(yaw, pitch)[2]


def angles(direction, yaw: float = 0.0) -> tuple[float, float]:
    """Drehwinkel und Neigung, unter denen das Auge in dieser Richtung vom Ziel
    steht.  Senkrecht nach oben oder unten bleibt der Drehwinkel yaw."""
    x, y, z = np.asarray(direction, dtype=float) / np.linalg.norm(direction)
    horizontal = math.hypot(x, y)
    pitch = math.atan2(z, horizontal)
    if horizontal < 1e-9:
        return yaw, pitch
    return math.atan2(y, x), pitch


def half_height(distance: float) -> float:
    """Die halbe Bildhöhe in der Ebene des Ziels, perspektivisch wie orthogonal."""
    return distance * math.tan(math.radians(FOV / 2))


def view_matrix(target, distance: float, yaw: float, pitch: float) -> np.ndarray:
    """Welt in Kamerakoordinaten: x nach rechts, y nach oben, z zum Auge hin."""
    rotation = np.array(basis(yaw, pitch))
    matrix = np.identity(4)
    matrix[:3, :3] = rotation
    matrix[:3, 3] = -rotation @ eye(target, distance, yaw, pitch)
    return matrix


def projection_matrix(aspect: float, distance: float, ortho: bool,
                      near: float, far: float) -> np.ndarray:
    """Die Projektion wie in OpenGL.  Orthogonal ist das Bild in der Ebene des
    Ziels so gross wie perspektivisch, so springt beim Umschalten nichts; das
    Rad, das den Abstand ändert, zoomt in beiden."""
    matrix = np.zeros((4, 4))
    if ortho:
        h = half_height(distance)
        matrix[0, 0] = 1.0 / (h * aspect)
        matrix[1, 1] = 1.0 / h
        matrix[2, 2] = -2.0 / (far - near)
        matrix[2, 3] = -(far + near) / (far - near)
        matrix[3, 3] = 1.0
    else:
        f = 1.0 / math.tan(math.radians(FOV / 2))
        matrix[0, 0] = f / aspect
        matrix[1, 1] = f
        matrix[2, 2] = (far + near) / (near - far)
        matrix[2, 3] = 2.0 * far * near / (near - far)
        matrix[3, 2] = -1.0
    return matrix


def depth_range(lo, hi, target, distance: float, yaw: float, pitch: float) -> tuple[float, float]:
    """Wie weit die nächste und die fernste Ecke des Quaders lo..hi in
    Blickrichtung vor dem Auge liegen; negativ heisst hinter dem Auge."""
    corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1])
                        for z in (lo[2], hi[2])], dtype=float)
    depth = (eye(target, distance, yaw, pitch) - corners) @ basis(yaw, pitch)[2]
    return float(depth.min()), float(depth.max())


def clip_planes(nearest: float, farthest: float, distance: float, ortho: bool) -> tuple[float, float]:
    """Nah- und Fernebene um alles, was zwischen nearest und farthest vor dem
    Auge liegt, mit etwas Luft.  Orthogonal darf die Nahebene hinter dem Auge
    liegen, so schneidet auch aus der Nähe nichts ab; perspektivisch bleibt sie
    knapp vor dem Auge."""
    pad = 0.02 * max(farthest - nearest, distance) + 1e-3
    near, far = nearest - pad, farthest + pad
    if not ortho:
        near = max(near, distance * 0.01, 1e-3)
        far = max(far, near * 2.0)
    return near, far


def fit(points, yaw: float, pitch: float, aspect: float, ortho: bool,
        margin: float = 0.04) -> tuple[np.ndarray, float]:
    """Ziel und Abstand, mit denen alle Punkte für diesen Blick ins Bild passen;
    margin ist der Anteil des Bildes, der auf jeder Seite frei bleibt.  Die Punkte
    stehen in der Mitte des Bildes, wie sie auf dem Bildschirm erscheinen: In der
    Richtung, die den Abstand bestimmt, reichen sie auf beiden Seiten bis an den
    freien Rand, in der anderen bleibt links und rechts (oben und unten) gleich viel
    frei.  Das Ziel liegt in der Tiefe ihrer Mitte."""
    right, up, back = basis(yaw, pitch)
    p = np.asarray(points, dtype=float).reshape(-1, 3)
    x, y, z = p @ right, p @ up, p @ back
    t = math.tan(math.radians(FOV / 2)) * (1 - 2 * margin)
    middle = (z.max() + z.min()) / 2
    if ortho:
        distance = max((y.max() - y.min()) / 2, (x.max() - x.min()) / (2 * aspect)) / t
        target = (x.max() + x.min()) / 2 * right + (y.max() + y.min()) / 2 * up + middle * back
        return target, max(float(distance), 1e-6)
    # Perspektivisch: das Auge (ex, ey, ez) in den Koordinaten right, up, back.  Ein
    # Punkt liegt links der rechten Bildkante, wenn x - ex <= k · (ez - z) ist, mit
    # k = t · aspect, also x + k · z <= ex + k · ez; ebenso für die linke Kante, oben
    # und unten.  Berühren die Punkte beide Kanten einer Richtung, ergibt die Summe
    # der beiden Bedingungen ez; es gilt das grössere ez der beiden Richtungen.  Quer
    # steht das Auge dort, wo die Punkte auf beiden Seiten gleich weit reichen.
    kx, ky = t * aspect, t
    ez = max(((x + kx * z).max() + (kx * z - x).max()) / (2 * kx),
             ((y + ky * z).max() + (ky * z - y).max()) / (2 * ky))
    depth = np.maximum(ez - z, 1e-12)
    target = _centred(x, depth) * right + _centred(y, depth) * up + middle * back
    return target, max(float(ez - middle), 1e-6)


def _centred(values: np.ndarray, depth: np.ndarray) -> float:
    """Die Stelle c quer zur Blickrichtung, von der aus die Punkte im Bild auf beiden
    Seiten gleich weit reichen: max((v - c) / d) = -min((v - c) / d) für die
    Koordinaten v und Tiefen d.  Beide Seiten sinken, wenn c wächst, darum findet
    Halbieren die Stelle."""
    lo, hi = float(values.min()), float(values.max())
    for _ in range(60):
        c = (lo + hi) / 2
        seen = (values - c) / depth
        if seen.max() + seen.min() > 0:
            lo = c
        else:
            hi = c
    return (lo + hi) / 2


# ── Hauptrichtung des Grundrisses ─────────────────────────────────────────────

def _turn(o, a, b) -> float:
    """Positiv, wenn o → a → b nach links abbiegt."""
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _outer(points: np.ndarray) -> np.ndarray:
    """Wirft die Punkte weg, die sicher innen liegen: alle im Inneren des
    Vielecks aus den äussersten Punkten in acht Richtungen (Akl-Toussaint).  So
    bleiben für die Hülle auch bei grossen Modellen nur wenige Punkte übrig; die
    Reihenfolge der übrigen bleibt."""
    steps = np.arange(8) * math.pi / 4
    corners = points[np.unique(np.argmax(points @ np.array([np.cos(steps), np.sin(steps)]), axis=0))]
    if len(corners) < 3:
        return points
    centre = corners.mean(axis=0)
    corners = corners[np.argsort(np.arctan2(corners[:, 1] - centre[1], corners[:, 0] - centre[0]))]
    inside = np.ones(len(points), dtype=bool)
    for a, b in zip(corners, np.roll(corners, -1, axis=0)):
        inside &= ((b[0] - a[0]) * (points[:, 1] - a[1])
                   - (b[1] - a[1]) * (points[:, 0] - a[0])) > 0
    return points[~inside]


def hull(points) -> np.ndarray:
    """Die konvexe Hülle von Punkten in der Ebene, gegen den Uhrzeigersinn
    (Andrews Monotone Chain), Punkte auf 0.1 mm gerundet."""
    p = np.unique(np.round(np.asarray(points, dtype=float).reshape(-1, 2), 4), axis=0)
    if len(p) < 3:
        return p
    ordered = _outer(p).tolist()                  # bleibt nach x, dann y sortiert

    def chain(seq: list) -> list:
        kept: list = []
        for point in seq:
            while len(kept) >= 2 and _turn(kept[-2], kept[-1], point) <= 0:
                kept.pop()
            kept.append(point)
        return kept[:-1]

    return np.array(chain(ordered) + chain(ordered[::-1]))


def main_direction(points) -> np.ndarray:
    """Die Hauptrichtung eines Grundrisses als Einheitsvektor in der Ebene: die
    lange Seite des kleinsten Rechtecks um die konvexe Hülle.  Anders als die
    Hauptachse der Eckpunkte (PCA) hängt sie nicht davon ab, welches Bauteil fein
    vernetzt ist, und liegt bei einer Anlage längs der Achsen genau auf x oder y.
    Ist der Grundriss fast quadratisch (Seitenverhältnis unter ISOTROPIC, das
    entspricht einem Verhältnis der Hauptachsen von etwa 1.2), gilt die
    Welt-X-Achse.  Das Vorzeichen zeigt nach +x, bei x = 0 nach +y, so ändert ein
    zweites Ausrichten nichts."""
    outline = hull(points)
    best = None
    for a, b in zip(outline, np.roll(outline, -1, axis=0)):
        length = float(np.hypot(*(b - a)))
        if length < 1e-9:
            continue
        u = (b - a) / length
        v = np.array([-u[1], u[0]])
        along, across = np.ptp(outline @ u), np.ptp(outline @ v)
        if best is None or along * across < best[0] - 1e-9:
            best = (along * across, u if along >= across else v,
                    max(along, across) / max(min(along, across), 1e-12))
    if best is None or best[2] < ISOTROPIC:
        return np.array([1.0, 0.0])
    main = best[1]
    if main[0] < -1e-9 or (abs(main[0]) <= 1e-9 and main[1] < 0):
        main = -main
    return main


def align_yaw(main) -> float:
    """Der Drehwinkel, unter dem die Richtung main in der Draufsicht (und in der
    Untersicht) von links nach rechts über den Bildschirm läuft: rechts ist dort
    (-sin yaw, cos yaw, 0)."""
    return math.atan2(-float(main[0]), float(main[1]))
