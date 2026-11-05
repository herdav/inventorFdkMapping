"""
Die Navigation der 3D-Ansicht: Kamera, ViewCube (orthogonal und
perspektivisch), die Lage von Würfel und Achsenkreuz, seine Pfeile
und die Namen daran mit ihrem Gleiten als reine Rechnung (gui/camera.py,
gui/viewcube.py, gui/navigation.py) und, wo es OpenGL gibt, die
Ansicht selbst mit Würfel, seinem Menü der Projektion, Bild der Ansicht und
Vorschaubild.  Die Sammlung läuft auf der offscreen-Plattform von Qt, dort gibt
es kein OpenGL, und die Tests der Ansicht werden übersprungen; für sich allein
laufen sie mit einem unsichtbaren Fenster:

    python -m unittest ifcSimulation.tests.test_viewcube      (aus ifcMapping/)
"""

from __future__ import annotations

import math
import os
import subprocess
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ifcSimulation.gui.camera import (align_yaw, angles, basis, clip_planes, depth_range,  # noqa: E402
                                      eye, fit, half_height, main_direction,
                                      projection_matrix, shortest, view_matrix, wrap)
from ifcSimulation.gui.navigation import (APART, AXIS, CUBE_BOX, GAP, HEAD, MARGIN,  # noqa: E402
                                          NEAR, TRIAD_BOX, Navigation, TriadGlide, arrow,
                                          triad_labels)
from ifcSimulation.gui.viewcube import EYE, CubeView, fitting_scale, name_of, regions, view_of  # noqa: E402
from ifcSimulation.model import Mesh  # noqa: E402

DEG = math.radians
YAWS = (-math.pi, -2.0, -math.pi / 2, -0.3, 0.0, 0.7, math.pi / 2, 2.5, math.pi)
PITCHES = (-math.pi / 2, -1.0, -0.2, 0.0, 0.5, 1.2, math.pi / 2)
PAIRS = (("x", "y"), ("x", "z"), ("y", "z"))


def project(matrix: np.ndarray, point) -> np.ndarray:
    """Ein Weltpunkt in normierten Gerätekoordinaten."""
    p = matrix @ np.append(np.asarray(point, dtype=float), 1.0)
    return p[:3] / p[3]


def rectangle(length: float, width: float, angle: float, n: int = 40) -> np.ndarray:
    """Die Punkte eines gedrehten Rechtecks in der Ebene, Rand und Inneres."""
    a, b = np.meshgrid(np.linspace(-length / 2, length / 2, n), np.linspace(-width / 2, width / 2, n))
    c, s = math.cos(angle), math.sin(angle)
    return np.column_stack([a.ravel() * c - b.ravel() * s, a.ravel() * s + b.ravel() * c])


class CameraMath(unittest.TestCase):

    def test_the_basis_is_orthonormal_and_right_handed_at_every_pitch(self) -> None:
        for yaw in YAWS:
            for pitch in PITCHES:
                right, up, back = basis(yaw, pitch)
                for v in (right, up, back):
                    self.assertAlmostEqual(float(np.linalg.norm(v)), 1.0)
                self.assertAlmostEqual(float(right @ up), 0.0)
                self.assertAlmostEqual(float(up @ back), 0.0)
                np.testing.assert_allclose(np.cross(right, up), back, atol=1e-12)

    def test_top_and_bottom_views_keep_their_basis(self) -> None:
        """Senkrecht von oben oder unten bleiben rechts und oben bestimmt und waagrecht;
        mit der Welt-Z-Achse als oben (lookAt) wäre rechts dort null."""
        target = np.array([3.0, -2.0, 1.0])
        for pitch in (math.pi / 2, -math.pi / 2):
            for yaw in YAWS:
                right, up, back = basis(yaw, pitch)
                self.assertAlmostEqual(abs(float(back[2])), 1.0)
                self.assertAlmostEqual(float(right[2]), 0.0)
                self.assertAlmostEqual(float(up[2]), 0.0)
                view = view_matrix(target, 5.0, yaw, pitch)
                np.testing.assert_allclose(view[:3, :3] @ view[:3, :3].T, np.identity(3), atol=1e-12)
                np.testing.assert_allclose(view @ np.append(eye(target, 5.0, yaw, pitch), 1), [0, 0, 0, 1],
                                           atol=1e-9)
                np.testing.assert_allclose(view @ np.append(target, 1), [0, 0, -5, 1], atol=1e-9)

    def test_the_side_views_look_like_revit(self) -> None:
        """Vorne blickt von -Y her mit +X nach rechts, Rechts von +X her mit +Y nach rechts."""
        right, up, back = basis(DEG(-90), 0.0)
        np.testing.assert_allclose(back, [0, -1, 0], atol=1e-12)
        np.testing.assert_allclose(right, [1, 0, 0], atol=1e-12)
        np.testing.assert_allclose(up, [0, 0, 1], atol=1e-12)
        right, _, back = basis(0.0, 0.0)
        np.testing.assert_allclose(back, [1, 0, 0], atol=1e-12)
        np.testing.assert_allclose(right, [0, 1, 0], atol=1e-12)

    def test_angles_and_wrapping(self) -> None:
        for yaw in (-2.0, -0.3, 0.0, 0.7, 2.5):
            for pitch in (-1.0, 0.0, 1.2):
                got = angles(basis(yaw, pitch)[2])
                self.assertAlmostEqual(got[0], yaw)
                self.assertAlmostEqual(got[1], pitch)
        self.assertEqual(angles((0, 0, 1), yaw=0.4), (0.4, math.pi / 2), "straight up keeps the yaw")
        self.assertAlmostEqual(wrap(3 * math.pi / 2), -math.pi / 2)
        self.assertAlmostEqual(wrap(-math.pi), math.pi)
        self.assertAlmostEqual(shortest(DEG(170), DEG(-170)), DEG(190), msg="the short way round")
        self.assertAlmostEqual(shortest(DEG(10), DEG(350)), DEG(-10))

    def test_ortho_and_persp_agree_in_the_target_plane(self) -> None:
        """Das Bild in der Ebene des Ziels ist in beiden Projektionen gleich gross,
        2 · Abstand · tan(22.5°) hoch; so springt beim Umschalten nichts."""
        target = np.array([1.0, 2.0, 3.0])
        for distance in (0.5, 4.0, 40.0):
            for yaw, pitch in ((DEG(-55), DEG(28)), (0.3, math.pi / 2), (2.0, -math.pi / 2)):
                right, up, _ = basis(yaw, pitch)
                view = view_matrix(target, distance, yaw, pitch)
                persp = projection_matrix(1.6, distance, False, distance * 0.1, distance * 10) @ view
                ortho = projection_matrix(1.6, distance, True, -distance, distance * 10) @ view
                h = half_height(distance)
                self.assertAlmostEqual(h, distance * math.tan(DEG(22.5)))
                for x, y in ((0, 0), (0.5, 0.25), (-1.2, -0.9), (1.6, 1.0)):
                    point = target + x * h * right + y * h * up
                    np.testing.assert_allclose(project(persp, point)[:2], (x / 1.6, y), atol=1e-9)
                    np.testing.assert_allclose(project(ortho, point)[:2], (x / 1.6, y), atol=1e-9)

    def test_nothing_clips_even_from_close_up(self) -> None:
        """Steht das Auge mitten im Modell, liegt orthogonal die Nahebene hinter ihm,
        perspektivisch knapp davor; in beiden Fällen bleibt alles vor der Fernebene."""
        lo, hi = np.array([-5.0, -1.0, 0.0]), np.array([11.0, 9.0, 8.0])
        target = np.array([0.0, 2.0, 1.0])
        for distance in (0.2, 3.0, 60.0):
            for yaw, pitch in ((DEG(-55), DEG(28)), (0.0, math.pi / 2), (1.0, -math.pi / 2)):
                nearest, farthest = depth_range(lo, hi, target, distance, yaw, pitch)
                near, far = clip_planes(nearest, farthest, distance, True)
                self.assertLess(near, nearest)
                self.assertGreater(far, farthest)
                matrix = projection_matrix(1.0, distance, True, near, far) @ view_matrix(
                    target, distance, yaw, pitch)
                for corner in ((x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])):
                    self.assertLessEqual(abs(project(matrix, corner)[2]), 1.0)
                near, far = clip_planes(nearest, farthest, distance, False)
                self.assertGreater(near, 0.0)
                self.assertLessEqual(near, max(nearest, distance * 0.01))
                self.assertGreater(far, farthest)

    def test_fit_puts_every_point_in_the_middle_of_the_picture(self) -> None:
        """Alle Punkte im Bild und in seiner Mitte: In der Richtung, die den Abstand
        bestimmt, reichen sie auf beiden Seiten bis auf den Rand von 4 % (0.92 in
        normierten Koordinaten), in der anderen bleibt auf beiden Seiten gleich viel
        frei; auch perspektivisch, wo die nahe Seite grösser erscheint."""
        points = np.random.default_rng(7).uniform((-5, -1, 0), (11, 9, 8), size=(500, 3))
        for ortho in (False, True):
            for yaw, pitch in ((DEG(-55), DEG(28)), (DEG(-90), math.pi / 2), (2.0, -0.4), (0.0, 0.0)):
                for aspect in (0.5, 1.6):
                    case = f"ortho={ortho} yaw={yaw:.2f} pitch={pitch:.2f} aspect={aspect}"
                    target, distance = fit(points, yaw, pitch, aspect, ortho)
                    nearest, farthest = depth_range(points.min(0), points.max(0), target, distance, yaw, pitch)
                    near, far = clip_planes(nearest, farthest, distance, ortho)
                    matrix = projection_matrix(aspect, distance, ortho, near, far) @ view_matrix(
                        target, distance, yaw, pitch)
                    ndc = np.array([project(matrix, p) for p in points])
                    low, high = ndc[:, :2].min(axis=0), ndc[:, :2].max(axis=0)
                    np.testing.assert_allclose(low + high, 0.0, atol=1e-9, err_msg=f"centred, {case}")
                    self.assertAlmostEqual(float(high.max()), 0.92, places=9, msg=f"tight, {case}")
                    self.assertLessEqual(np.abs(ndc[:, 2]).max(), 1.0)


class MainDirection(unittest.TestCase):

    def test_footprints_along_the_axes_give_x_or_y(self) -> None:
        np.testing.assert_allclose(main_direction(rectangle(16, 9, 0.0)), [1, 0], atol=1e-9)
        np.testing.assert_allclose(main_direction(rectangle(16, 9, math.pi / 2)), [0, 1], atol=1e-9)

    def test_a_finely_meshed_part_does_not_turn_it(self) -> None:
        """Wie in Testanlage-1: Der Grundriss ist längs x 16 m lang und 9 m breit, aber
        ein fein vernetzter Trenner längs y trägt die meisten Eckpunkte.  Deren
        Hauptachse (PCA) zeigt fast nach y; die Hauptrichtung bleibt x."""
        plant = rectangle(16, 9, 0.0, n=8)
        separator = np.column_stack([np.full(4000, 3.0), np.linspace(-4.5, 4.5, 4000)])
        points = np.vstack([plant, separator])
        values, vectors = np.linalg.eigh(np.cov((points - points.mean(axis=0)).T))
        self.assertGreater(abs(vectors[1, 1]), 0.9, "the vertex PCA would say y")
        np.testing.assert_allclose(main_direction(points), [1, 0], atol=1e-9)

    def test_the_sign_points_to_positive_x_then_positive_y(self) -> None:
        for degrees in (0, 25, 70, 110, 160, 180, 200, 250, 290, 340):
            main = main_direction(rectangle(20, 5, DEG(degrees)))
            expected = np.array([math.cos(DEG(degrees)), math.sin(DEG(degrees))])
            if expected[0] < -1e-9:
                expected = -expected
            np.testing.assert_allclose(main, expected, atol=1e-6, err_msg=str(degrees))
        np.testing.assert_allclose(main_direction(rectangle(20, 5, DEG(270))), [0, 1], atol=1e-9)

    def test_a_nearly_square_footprint_falls_back_to_x(self) -> None:
        np.testing.assert_allclose(main_direction(rectangle(10, 9.5, DEG(30))), [1, 0])
        circle = np.column_stack([np.cos(np.linspace(0, 6.28, 200)), np.sin(np.linspace(0, 6.28, 200))])
        np.testing.assert_allclose(main_direction(circle), [1, 0])
        np.testing.assert_allclose(main_direction(np.zeros((1, 2))), [1, 0])

    def test_the_aligned_plan_runs_the_main_direction_left_to_right(self) -> None:
        """Nach dem Ausrichten zeigt die Hauptrichtung auf dem Bildschirm genau nach
        rechts, in der Draufsicht wie in der Untersicht; ein zweites Ausrichten
        ändert nichts."""
        for degrees in range(0, 360, 15):
            main = main_direction(rectangle(20, 5, DEG(degrees)))
            yaw = align_yaw(main)
            for pitch in (math.pi / 2, -math.pi / 2):
                right = basis(yaw, pitch)[0]
                self.assertAlmostEqual(float(right[:2] @ main), 1.0, msg=str(degrees))
            self.assertAlmostEqual(view_of((0, 0, 1), yaw, math.pi / 2, yaw)[0], yaw)
        self.assertAlmostEqual(align_yaw([1, 0]), DEG(-90), msg="along x: the plan as seen from Vorne")


class CubeRegions(unittest.TestCase):
    """Der Würfel orthogonal und perspektivisch: Ein Klick trifft das Feld, das dort
    gezeichnet ist, die Schrift liest sich aufrecht, und er passt in jeder Lage in
    sein Quadrat."""

    def test_26_regions_turn_the_view_from_their_direction(self) -> None:
        found = regions()
        self.assertEqual(len(found), 26)
        self.assertEqual(sorted(sum(map(abs, r)) for r in found), [1] * 6 + [2] * 12 + [3] * 8)
        for region in found:
            yaw, pitch = view_of(region, 0.4, 0.1, -1.2)
            if region[0] == 0 and region[1] == 0:
                self.assertEqual((yaw, pitch), (0.4, math.copysign(math.pi / 2, region[2])), name_of(region))
            else:
                np.testing.assert_allclose(basis(yaw, pitch)[2], np.array(region) / np.linalg.norm(region),
                                           atol=1e-12, err_msg=name_of(region))
        expected = {(0, -1, 0): (-90, 0), (1, 0, 0): (0, 0), (0, 1, 0): (90, 0), (-1, 0, 0): (180, 0),
                    (1, -1, 0): (-45, 0), (-1, 1, 0): (135, 0), (0, -1, 1): (-90, 45), (1, 0, -1): (0, -45),
                    (1, -1, 1): (-45, 35.26), (-1, 1, -1): (135, -35.26)}
        for region, (yaw, pitch) in expected.items():
            got = view_of(region, 0.0, 0.0, 0.0)
            self.assertAlmostEqual(math.degrees(got[0]), yaw, places=6, msg=name_of(region))
            self.assertAlmostEqual(math.degrees(got[1]), pitch, places=2, msg=name_of(region))
        self.assertEqual(name_of((1, -1, 1)), "Rechts-Vorne-Oben")
        self.assertEqual(name_of((0, 0, -1)), "Unten")

    def test_top_first_keeps_the_yaw_then_levels_the_plant(self) -> None:
        level = math.pi / 2
        first = view_of((0, 0, 1), 0.4, 0.3, -1.2)
        self.assertEqual(first, (0.4, level), "the first click: plan view, no turn")
        second = view_of((0, 0, 1), *first, -1.2)
        self.assertEqual(second, (-1.2, level), "the second click: aligned")
        self.assertEqual(view_of((0, 0, 1), *second, -1.2), second, "a third changes nothing")
        self.assertEqual(view_of((0, 0, 1), 0.4, level - DEG(0.4), -1.2)[0], -1.2, "within half a degree")
        self.assertEqual(view_of((0, 0, 1), 0.4, level - DEG(0.6), -1.2)[0], 0.4)
        self.assertEqual(view_of((0, 0, -1), 0.4, 0.3, -1.2), (0.4, -level))
        self.assertEqual(view_of((0, 0, -1), 0.4, -level, -1.2), (-1.2, -level))
        self.assertEqual(view_of((0, 0, 1), 0.4, -level, -1.2), (0.4, level), "from below to above")

    def test_a_face_falls_into_nine_regions(self) -> None:
        """Von vorne zeigt sich nur Vorne; in der Perspektive steht die Fläche näher und
        erscheint 1 / (1 − 1/EYE) mal so gross."""
        for perspective in (False, True):
            cube = CubeView(DEG(-90), 0.0, (100.0, 100.0), 30.0, perspective)
            self.assertEqual([f.name for f in cube.faces()], ["Vorne"])
            half = 30.0 / (1.0 - 1.0 / EYE) if perspective else 30.0     # die halbe Fläche in Pixeln
            hits = {(0, 0): (0, -1, 0), (0.8, 0): (1, -1, 0), (-0.8, 0): (-1, -1, 0),
                    (0, -0.8): (0, -1, 1), (0, 0.8): (0, -1, -1), (0.8, -0.8): (1, -1, 1),
                    (-0.8, 0.8): (-1, -1, -1), (0.57, 0): (0, -1, 0), (1.03, 0): None, (0, -2): None}
            for (a, b), region in hits.items():
                self.assertEqual(cube.region_at(100 + a * half, 100 + b * half), region, (perspective, a, b))

    def test_every_visible_region_is_hit_where_it_is_drawn(self) -> None:
        for perspective in (False, True):
            for yaw, pitch in ((DEG(-55), DEG(28)), (DEG(30), DEG(-60)), (DEG(-90), DEG(90)), (2.4, 0.9)):
                cube = CubeView(yaw, pitch, (200.0, 60.0), 30.0, perspective)
                seen = 0
                for region in regions():
                    centre = cube.centre_of(region)
                    quads = cube.quads(region)
                    self.assertEqual(centre is None, not quads, name_of(region))
                    if centre is not None:
                        seen += 1
                        self.assertEqual(cube.region_at(*centre), region, (perspective, name_of(region)))
                        for quad in quads:                    # auch die Ecken jedes Felds, knapp innen
                            mx, my = sum(x for x, _ in quad) / 4, sum(y for _, y in quad) / 4
                            for x, y in quad:
                                inner = (x + (mx - x) * 0.05, y + (my - y) * 0.05)
                                self.assertEqual(cube.region_at(*inner), region, (perspective, name_of(region)))
                self.assertGreaterEqual(seen, 9)

    def test_labels_read_upright_from_their_own_view(self) -> None:
        """Aus ihrer eigenen Ansicht liest sich jede Fläche aufrecht und nicht
        gespiegelt: oben links liegt links von oben rechts und über unten links."""
        views = {"Vorne": (-90, 0), "Rechts": (0, 0), "Hinten": (90, 0), "Links": (180, 0),
                 "Oben": (-90, 90), "Unten": (-90, -90)}
        for perspective in (False, True):
            for name, (yaw, pitch) in views.items():
                cube = CubeView(DEG(yaw), DEG(pitch), (0.0, 0.0), 30.0, perspective)
                face = next(f for f in cube.faces() if f.name == name)
                top_left, top_right, _, bottom_left = face.corners
                self.assertAlmostEqual(face.facing, 1.0)
                self.assertLess(top_left[0], top_right[0] - 50, name)
                self.assertLess(top_left[1], bottom_left[1] - 50, name)

    def test_in_perspective_the_nearer_edges_are_longer(self) -> None:
        """Von Rechts-Vorne her liegt die gemeinsame Kante von Rechts und Vorne √2 näher
        am Auge als die beiden äusseren: perspektivisch ist sie EYE / (EYE − √2) mal so
        lang, orthogonal gleich lang.  Von schräg vorne oben wird die obere Fläche zum
        Auge hin ebenso breiter."""
        for perspective in (False, True):
            expected = EYE / (EYE - math.sqrt(2)) if perspective else 1.0
            cube = CubeView(DEG(-45), 0.0, (0.0, 0.0), 30.0, perspective)

            def edge(view: CubeView, a, b) -> float:
                return math.dist(view.to_screen(a), view.to_screen(b))
            near = edge(cube, (1, -1, 1), (1, -1, -1))
            for outer in (edge(cube, (1, 1, 1), (1, 1, -1)), edge(cube, (-1, -1, 1), (-1, -1, -1))):
                self.assertAlmostEqual(near / outer, expected, places=9)
            top = CubeView(DEG(-90), DEG(45), (0.0, 0.0), 30.0, perspective)
            front = edge(top, (-1, -1, 1), (1, -1, 1))
            back = edge(top, (-1, 1, 1), (1, 1, 1))
            self.assertAlmostEqual(front / back, expected, places=9)

    def test_the_cube_fits_its_box_in_every_turn(self) -> None:
        for perspective in (False, True):
            scale = fitting_scale(CUBE_BOX, perspective)
            worst = 0.0
            for yaw in range(-180, 181, 5):
                for pitch in range(-90, 91, 5):
                    cube = CubeView(DEG(yaw), DEG(pitch), (0.0, 0.0), scale, perspective)
                    worst = max(worst, cube.extent())
            self.assertLessEqual(worst, CUBE_BOX / 2 + 1e-9, perspective)
            self.assertGreater(worst, CUBE_BOX / 2 * 0.9, "and it is not much smaller")

    def test_the_navigation_lies_where_it_is_hit(self) -> None:
        """Der Würfel oben rechts, das Achsenkreuz unten links, je MARGIN vom Rand;
        daneben liegt die Szene, auch unter dem Würfel, wo früher der Umschalter der
        Projektion stand.  Der Würfel folgt der Projektion der Ansicht."""
        from PySide6.QtCore import QPointF
        for ortho in (False, True):
            nav = Navigation(640, 480, DEG(-55), DEG(28), ortho)
            self.assertEqual(nav.cube.near, 0.0 if ortho else 1.0 / EYE)
            cx, cy = nav.cube.centre
            self.assertEqual((cx + CUBE_BOX / 2, cy - CUBE_BOX / 2), (640 - MARGIN, MARGIN))
            self.assertEqual(nav.item_at(QPointF(*nav.cube.centre_of((0, -1, 0)))), ("cube", (0, -1, 0)))
            self.assertIsNone(nav.item_at(QPointF(cx, cy + CUBE_BOX / 2 + 15)), "no switch below")
            self.assertEqual(nav.item_at(nav.triad.center()), ("triad", None))
            self.assertEqual((nav.triad.left(), nav.triad.bottom()), (MARGIN, 480 - MARGIN))
            self.assertIsNone(nav.item_at(QPointF(320, 240)))
            self.assertIsNone(nav.item_at(QPointF(640 - MARGIN - 2, MARGIN + 2)), "the box corner is scene")


def offsets(yaw: float, pitch: float, memory: dict | None = None, flips: set | None = None) -> dict:
    """Die Namen am Achsenkreuz für Drehwinkel und Neigung in Grad."""
    return triad_labels(*basis(DEG(yaw), DEG(pitch)), memory, flips)


def closest(places: dict) -> float:
    """Der kleinste Abstand zweier Namen, in Pixeln."""
    return min(math.dist(places[a], places[b]) for a, b in PAIRS)


def eased(t: float) -> float:
    """Der Verlauf einer Drehung nach einem Klick auf den Würfel (InOutCubic)."""
    return 4 * t ** 3 if t < 0.5 else 1 - (2 - 2 * t) ** 3 / 2


def cube_turn(start: tuple[float, float], region, frames: int = 16) -> list[tuple[float, float]]:
    """Drehwinkel und Neigung in Grad, Bild für Bild, wie Viewer3D nach einem Klick
    auf ein Feld des Würfels dreht (in 250 ms bei 60 Bildern pro Sekunde)."""
    yaw1, pitch1 = view_of(region, DEG(start[0]), DEG(start[1]), DEG(-120))
    yaw1 = math.degrees(shortest(DEG(start[0]), yaw1))
    pitch1 = math.degrees(pitch1)
    return [(start[0] + (yaw1 - start[0]) * eased(i / frames), start[1] + (pitch1 - start[1]) * eased(i / frames))
            for i in range(frames + 1)]


def sweeps() -> dict[str, list[tuple[float, float]]]:
    """Langsame Drehungen, 0.5° pro Bild, auch genau durch die Richtung einer Achse:
    um die Hochachse in der Waagrechten und knapp daneben, auf und ab durch Vorne,
    Rechts, Hinten und Links bis in die Drauf- und Untersicht, und schräg."""
    paths = {f"yaw at pitch {p}": [(-180 + i * 0.5, p) for i in range(721)]
             for p in (-90, -35.26, -0.3, 0, 0.3, 35.26, 89.7, 90)}
    paths.update({f"pitch at yaw {y}": [(y, -90 + i * 0.5) for i in range(361)]
                  for y in (-180, -90, -45, 0, 0.3, 45, 90, 135)})
    paths["diagonal"] = [(-180 + i * 0.5, -90 + i * 0.25) for i in range(721)]
    return paths


def shown_along(path: list[tuple[float, float]], fps: int = 60) -> list[dict]:
    """Die Namen, wie Viewer3D sie Bild für Bild zeigt, mit Gedächtnis und Gleiten."""
    memory, glide, frames = {}, TriadGlide(), []
    for i, (yaw, pitch) in enumerate(path):
        flips: set = set()
        glide.update(offsets(yaw, pitch, memory, flips), flips, i / fps)
        frames.append(dict(glide.shown))
    return frames


def moved(a: dict, b: dict) -> float:
    """Wie weit der Name, der am weitesten wandert, von a nach b wandert, in Pixeln."""
    return max(math.dist(a[name], b[name]) for name in "xyz")


class TriadLabels(unittest.TestCase):
    """Das Achsenkreuz: Pfeile für x, y und z, und jeder Name steht knapp hinter der
    Spitze seines Pfeils und geht mit ihm.  Zeigt eine Achse zum Auge oder von ihm
    weg, bleibt ihr Name auf der Seite, von der die Ansicht kam; zwei Namen, die
    sich zu nah kommen, rücken auseinander.  Wechselt ein Name die Seite, weil die
    Ansicht durch die Richtung seiner Achse dreht, gleitet er hinüber, statt zu
    springen."""

    MOVE = 6.5                    # so weit wandert ein Name von einem Bild zum nächsten höchstens

    def test_an_arrow_ends_in_its_tip(self) -> None:
        from PySide6.QtCore import QPointF
        base, head = arrow(QPointF(AXIS, 0.0))
        self.assertEqual([head[i].toTuple() for i in range(3)],
                         [(AXIS, 0.0), (AXIS - HEAD[0], HEAD[1]), (AXIS - HEAD[0], -HEAD[1])])
        self.assertEqual(base.toTuple(), (AXIS - HEAD[0], 0.0), "the line ends where the head begins")
        base, head = arrow(QPointF(0.0, -6.0))                 # kurz: eine halb so grosse Spitze
        self.assertEqual([head[i].toTuple() for i in range(3)], [(0.0, -6.0), (1.5, -3.0), (-1.5, -3.0)])
        self.assertIsNone(arrow(QPointF(0.0, 0.0)), "pointing at the eye: no arrow, only its name")

    def test_a_name_stands_just_beyond_the_tip_of_its_arrow(self) -> None:
        """GAP hinter der Spitze, in der Richtung der Achse, wo kein anderer Name nah
        ist und die Achse nicht fast zum Auge zeigt; das gilt in den meisten Ansichten.
        Kein Name verlässt das Quadrat des Achsenkreuzes."""
        views = beyond = 0
        for yaw in range(-180, 181, 3):
            for pitch in range(-90, 91, 3):
                right, up, _ = basis(DEG(yaw), DEG(pitch))
                got = offsets(yaw, pitch)
                for place in got.values():
                    self.assertLessEqual(max(abs(place[0]), abs(place[1])), TRIAD_BOX / 2, (yaw, pitch))
                ends = [(float(right[i]), -float(up[i])) for i in range(3)]
                if min(math.hypot(*end) * AXIS + GAP for end in ends) < NEAR:
                    continue
                raw = {name: (end[0] * (AXIS + GAP / math.hypot(*end)), end[1] * (AXIS + GAP / math.hypot(*end)))
                       for name, end in zip("xyz", ends)}
                views += 1
                if closest(raw) >= APART:
                    beyond += 1
                    for name in "xyz":
                        np.testing.assert_allclose(got[name], raw[name], atol=1e-9, err_msg=f"{name} {yaw}/{pitch}")
        self.assertGreater(beyond / views, 0.85)

    def test_a_name_keeps_the_side_it_came_from_where_its_axis_points_at_the_eye(self) -> None:
        """In der Ansicht Vorne zeigt y vom Auge weg.  Kommt die Ansicht von rechts oben,
        steht y rechts oben, NEAR von der Mitte, kommt sie von links unten, links
        unten; ohne Vorgeschichte gegenüber x und z, links unten.  In der Draufsicht
        nach einem Klick auf Oben steht z über der Mitte, auch wenn die Anlage danach
        waagrecht gedreht wird."""
        for start, side in (((-55, 28), (1, -1)), ((-125, -28), (-1, 1))):
            memory: dict = {}
            for yaw, pitch in cube_turn(start, (0, -1, 0)):
                place = offsets(yaw, pitch, memory)["y"]
            self.assertAlmostEqual(math.hypot(*place), NEAR, msg=start)
            self.assertEqual((math.copysign(1, place[0]), math.copysign(1, place[1])), side, start)
        free = offsets(-90, 0)["y"]
        self.assertAlmostEqual(free[0], -NEAR / math.sqrt(2))
        self.assertAlmostEqual(free[1], NEAR / math.sqrt(2))
        memory = {}
        for yaw, pitch in cube_turn((-55, 28), (0, 0, 1)) + cube_turn((-55, 90), (0, 0, 1))[1:]:
            place = offsets(yaw, pitch, memory)["z"]
            self.assertAlmostEqual(place[0], 0.0, places=6, msg=(yaw, pitch))
            self.assertLess(place[1], 0.0, (yaw, pitch))
        self.assertAlmostEqual(place[1], -NEAR)

    def test_names_stand_apart_in_every_view_of_the_cube(self) -> None:
        """In den 26 Ansichten des Würfels, nach der Drehung dorthin wie ohne
        Vorgeschichte, stehen die Namen mindestens APART auseinander, auch wo zwei
        Achsen genau übereinander liegen; dort stehen ihre Namen nebeneinander, gleich
        weit von der Mitte."""
        for region in regions():
            memory: dict = {}
            for yaw, pitch in cube_turn((-55, 28), region):
                turned = offsets(yaw, pitch, memory)
            alone = offsets(yaw, pitch)
            for places in (turned, alone):
                self.assertGreaterEqual(closest(places), APART - 1e-9, name_of(region))
        alone = offsets(-45, 0)                               # Rechts-Vorne: x und y fallen zusammen
        self.assertAlmostEqual(math.hypot(*alone["x"]), math.hypot(*alone["y"]))
        self.assertAlmostEqual(alone["x"][0], alone["y"][0])
        self.assertAlmostEqual(math.dist(alone["x"], alone["y"]), APART)

    def test_a_name_that_changes_sides_is_flagged(self) -> None:
        """Um die Hochachse durch Hinten: y zeigt dort zum Auge, sein Name wechselt die
        Seite und kommt einmal in flips; x und z nie.  Eine rasche Drehung langer
        Achsen meldet nichts."""
        memory, flagged = {}, []
        for i in range(81):
            flips: set = set()
            offsets(80 + i * 0.25, 0, memory, flips)
            flagged += [(name, 80 + i * 0.25) for name in flips]
        self.assertEqual([name for name, _ in flagged], ["y"], flagged)
        self.assertTrue(90 <= flagged[0][1] <= 90.5, flagged)
        memory, flips = {}, set()
        offsets(-55, 28, memory, flips)
        offsets(-25, 28, memory, flips)
        self.assertEqual(flips, set())

    def test_the_glide_follows_or_closes_in(self) -> None:
        """TriadGlide: Ein Name ohne Seitenwechsel steht sofort auf seinem Platz.  Einer
        aus flips rückt von dort, wo er war, Bild für Bild an, schon im Bild des
        Wechsels; nach einer halben Sekunde steht er, und update meldet, dass kein
        Bild mehr nötig ist."""
        glide = TriadGlide()
        self.assertFalse(glide.update({"x": (13.0, 0.0), "y": (0.0, 13.0)}, set(), 0.0))
        self.assertTrue(glide.update({"x": (-13.0, 0.0), "y": (0.0, 20.0)}, {"x"}, 0.016))
        self.assertEqual(glide.shown["y"], (0.0, 20.0))
        self.assertTrue(13.0 - self.MOVE <= glide.shown["x"][0] < 13.0, glide.shown)
        steps, now = [glide.shown["x"][0]], 0.016
        while glide.update({"x": (-13.0, 0.0), "y": (0.0, 20.0)}, set(), now + 1 / 60) and now < 1.0:
            now += 1 / 60
            steps.append(glide.shown["x"][0])
        self.assertEqual(glide.shown["x"], (-13.0, 0.0))
        self.assertLess(now, 0.5)
        self.assertTrue(all(a > b for a, b in zip(steps, steps[1:])), "it closes in steadily")
        self.assertLessEqual(max(a - b for a, b in zip([13.0] + steps, steps)), self.MOVE)

    def test_no_name_jumps_in_a_slow_turn(self) -> None:
        """Bild für Bild, wie Viewer3D zeigt, über die langsamen Drehungen aus sweeps:
        Kein Name wandert von einem Bild zum nächsten weiter als MOVE, auch dort, wo
        er die Seite wechselt.  Ohne das Gleiten spränge er dort 2 · NEAR."""
        for where, path in sweeps().items():
            frames = shown_along(path)
            worst = max(moved(a, b) for a, b in zip(frames, frames[1:]))
            self.assertLessEqual(worst, self.MOVE, where)
        path = sweeps()["yaw at pitch 0"]
        memory: dict = {}
        raw = [offsets(yaw, pitch, memory) for yaw, pitch in path]
        self.assertAlmostEqual(max(moved(a, b) for a, b in zip(raw, raw[1:])), 2 * NEAR, places=3)

    def test_the_turns_of_the_cube_end_where_they_should(self) -> None:
        """Nach jeder Drehung auf eines der 26 Felder, von verschiedenen Ansichten aus,
        stehen die gezeigten Namen nach einer halben Sekunde auf ihrem Platz."""
        for start in ((-55, 28), (0, 0), (-90, 90), (30, -90), (100, -30), (-45, 0), (-90, 0)):
            for region in regions():
                path = cube_turn(start, region)
                path += [path[-1]] * 30
                frames = shown_along(path)
                memory: dict = {}
                for yaw, pitch in path:
                    places = offsets(yaw, pitch, memory)
                for name in "xyz":
                    np.testing.assert_allclose(frames[-1][name], places[name], atol=1e-9,
                                               err_msg=f"{name}: {start} to {name_of(region)}")


def block(lo, hi) -> Mesh:
    """Ein Quader als Mesh, zwölf Dreiecke."""
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    sides = (((0, 0, -1), ((x0, y0, z0), (x0, y1, z0), (x1, y1, z0), (x1, y0, z0))),
             ((0, 0, 1), ((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1))),
             ((0, -1, 0), ((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1))),
             ((0, 1, 0), ((x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0))),
             ((-1, 0, 0), ((x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0))),
             ((1, 0, 0), ((x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1))))
    positions, normals = [], []
    for normal, (a, b, c, d) in sides:
        positions += [a, b, c, a, c, d]
        normals += [normal] * 6
    return Mesh(np.array(positions, dtype=np.float32), np.array(normals, dtype=np.float32))


def plate(lo, hi, z) -> Mesh:
    """Eine waagrechte Platte aus zwei Dreiecken."""
    (x0, y0), (x1, y1) = lo, hi
    positions = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y0, z), (x1, y1, z), (x0, y1, z)]
    return Mesh(np.array(positions, dtype=np.float32), np.array([(0, 0, 1)] * 6, dtype=np.float32))


class ViewerNavigation(unittest.TestCase):
    """Die Ansicht selbst, unsichtbar gezeigt; nur mit OpenGL."""

    @classmethod
    def setUpClass(cls) -> None:
        from PySide6 import QtWidgets
        app = QtWidgets.QApplication.instance()
        platform = app.platformName() if app is not None else os.environ.get("QT_QPA_PLATFORM", "")
        if platform.startswith("offscreen") or platform.startswith("minimal"):
            raise unittest.SkipTest("no OpenGL on the offscreen platform")
        cls.app = app or QtWidgets.QApplication([])

    def setUp(self) -> None:
        from PySide6 import QtCore
        from ifcSimulation.gui.viewer import Viewer3D
        self.viewer = Viewer3D()
        self.viewer.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.viewer.resize(480, 360)
        self.viewer.show()
        self.viewer.grab()                                # legt den OpenGL-Kontext an
        if self.viewer.gl is None:
            self.viewer.close()
            self.skipTest("no OpenGL context")
        # Ein Block längs y, daneben eine durchscheinende Platte: Hauptrichtung y
        self.viewer.set_geometry({"block": block((-1, -6, 0), (1, 6, 2)),
                                  "plate": plate((2, -4), (5, 4), 0.5)})
        self.viewer.paint({"block": ("#d64541", 1.0), "plate": ("#4f9dd9", 0.3)})
        self.picked: list[str] = []
        self.viewer.picked.connect(self.picked.append)

    def tearDown(self) -> None:
        from PySide6 import QtCore
        # Jetzt löschen: Nach dem letzten Test läuft keine Ereignisschleife mehr, die
        # deleteLater ausführt, und eine Ansicht, die die Anwendung überlebt, bricht
        # den Prozess beim Ende ab (siehe NativeExit)
        self.viewer.close()
        self.viewer.deleteLater()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)

    def click(self, point) -> None:
        from PySide6 import QtCore
        from PySide6.QtTest import QTest
        QTest.mouseClick(self.viewer, QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier,
                         QtCore.QPoint(round(point[0]), round(point[1])))

    def drag(self, start, offset) -> None:
        """Drücken, mit gedrückter linker Taste ziehen, loslassen."""
        from PySide6 import QtCore, QtGui, QtWidgets
        from PySide6.QtTest import QTest
        left, none = QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier
        a = QtCore.QPoint(round(start[0]), round(start[1]))
        b = a + QtCore.QPoint(*offset)
        QTest.mousePress(self.viewer, left, none, a)
        for t in (0.25, 0.5, 1.0):
            pos = QtCore.QPointF(a) + (QtCore.QPointF(b) - QtCore.QPointF(a)) * t
            QtWidgets.QApplication.sendEvent(self.viewer, QtGui.QMouseEvent(
                QtCore.QEvent.Type.MouseMove, pos, self.viewer.mapToGlobal(pos), left, left, none))
        QTest.mouseRelease(self.viewer, left, none, b)

    def wait(self) -> None:
        from PySide6.QtTest import QTest
        from ifcSimulation.gui.viewer import TURN_MS
        QTest.qWait(TURN_MS * 2)

    def test_a_name_that_changes_sides_glides_over_in_the_view(self) -> None:
        """Dreht die Ansicht zwischen zwei Bildern durch Hinten, wo y zum Auge zeigt,
        steht der Name y im zweiten Bild noch nicht auf der anderen Seite; eine halbe
        Sekunde später steht er dort.  Die anderen Namen folgen sofort."""
        from PySide6.QtTest import QTest
        v = self.viewer
        v.yaw, v.pitch = DEG(89.5), 0.0
        v.grab()
        QTest.qWait(500)                                  # was vom Sprung hierher gleitet, steht
        v.grab()
        v.yaw = DEG(90.5)
        v.grab()
        places = v.navigation().triad_offsets()
        self.assertGreater(math.dist(v._glide.shown["y"], places["y"]), 2 * NEAR - self.MOVE_FIRST)
        for name in "xz":
            np.testing.assert_allclose(v._glide.shown[name], places[name], atol=1e-9)
        QTest.qWait(500)
        v.grab()
        np.testing.assert_allclose(v._glide.shown["y"], places["y"], atol=1e-9)

    MOVE_FIRST = 7.0              # so weit kommt ein gleitender Name im ersten Bild höchstens

    def test_the_preview_is_the_model_alone_on_a_transparent_ground(self) -> None:
        from PySide6 import QtGui
        v = self.viewer
        before = (v.yaw, v.pitch, v.distance, tuple(v.target), v.ortho)
        frame = v.grabFramebuffer()
        for ortho in (False, True):
            v.set_projection(ortho)
            image = v.render_preview(160, 100)
            self.assertEqual((image.width(), image.height()), (160, 100))
            self.assertEqual(image.format(), QtGui.QImage.Format.Format_ARGB32_Premultiplied)
            for x, y in ((0, 0), (159, 0), (0, 99), (159, 99)):
                self.assertEqual(image.pixelColor(x, y).alpha(), 0, (ortho, x, y))
            bits = np.frombuffer(image.constBits(), dtype=np.uint8)
            alpha = bits.reshape(100, image.bytesPerLine())[:, :160 * 4].reshape(100, 160, 4)[:, :, 3]
            self.assertEqual(alpha[25:75, 40:120].max(), 255, "the opaque block fills the middle")
            plate = np.count_nonzero((alpha > 64) & (alpha < 90))
            self.assertGreater(plate, 100, "the plate keeps its own opacity, 0.3")
        v.set_projection(before[4])
        self.assertEqual((v.yaw, v.pitch, v.distance, tuple(v.target), v.ortho), before, "camera unchanged")
        self.assertEqual(v.grabFramebuffer(), frame, "OpenGL draws the view as before")
        empty = type(v)()
        self.assertTrue(empty.render_preview(16, 16).isNull(), "no context, no image")
        empty.deleteLater()

    def test_two_clicks_on_top_give_the_plan_then_level_the_plant(self) -> None:
        v = self.viewer
        yaw = v.yaw
        self.click(v.navigation().cube.centre_of((0, 0, 1)))
        self.wait()
        self.assertAlmostEqual(v.pitch, math.pi / 2)
        self.assertAlmostEqual(v.yaw, yaw, msg="the first click does not turn")
        self.click(v.navigation().cube.centre_of((0, 0, 1)))
        self.wait()
        right = basis(v.yaw, v.pitch)[0]
        self.assertAlmostEqual(float(right @ (0, 1, 0)), 1.0, msg="the block runs left to right")
        self.click(v.navigation().cube.centre_of((1, -1, 1)))
        self.wait()
        self.assertAlmostEqual(math.degrees(v.yaw), -45.0)
        self.assertAlmostEqual(math.degrees(v.pitch), 35.26, places=2)
        self.assertEqual(self.picked, [], "the cube never picks")

    def test_a_double_click_on_top_levels_the_plant(self) -> None:
        """Ein Doppelklick auf Oben wie unter Windows: drücken, loslassen, Doppelklick,
        loslassen.  Der zweite Klick gilt Oben, auch wenn der Würfel unter dem
        Zeiger schon zur Draufsicht dreht."""
        from PySide6 import QtCore, QtGui, QtWidgets
        from PySide6.QtTest import QTest
        v = self.viewer
        left, none = QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier
        pos = QtCore.QPointF(*v.navigation().cube.centre_of((0, 0, 1)))
        types = QtCore.QEvent.Type
        for kind, pause in ((types.MouseButtonPress, 0), (types.MouseButtonRelease, 200),
                            (types.MouseButtonDblClick, 0), (types.MouseButtonRelease, 0)):
            held = left if kind != types.MouseButtonRelease else QtCore.Qt.MouseButton.NoButton
            QtWidgets.QApplication.sendEvent(v, QtGui.QMouseEvent(kind, pos, v.mapToGlobal(pos), left, held, none))
            QTest.qWait(pause)
        self.wait()
        self.assertAlmostEqual(v.pitch, math.pi / 2)
        self.assertAlmostEqual(float(basis(v.yaw, v.pitch)[0] @ (0, 1, 0)), 1.0, msg="levelled")
        self.assertEqual(self.picked, [])

    def test_a_double_click_in_the_scene_frames_all_and_picks_once(self) -> None:
        """Ein Doppelklick auf den Block wie unter Windows: Der erste Klick wählt ihn, der
        Doppelklick zeigt alles, und das Loslassen danach wählt im neuen Bild nichts."""
        from PySide6 import QtCore, QtGui, QtWidgets
        v = self.viewer
        v.distance *= 2.5                                 # weiter weg, als «alles zeigen» es stellt
        mask = v.id_map()["block"]
        row, column = np.argwhere(mask)[len(np.argwhere(mask)) // 2]
        dpr = v.devicePixelRatioF()
        pos = QtCore.QPointF((column + 0.5) / dpr, (row + 0.5) / dpr)
        left, none = QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier
        types = QtCore.QEvent.Type
        for kind in (types.MouseButtonPress, types.MouseButtonRelease, types.MouseButtonDblClick,
                     types.MouseButtonRelease):
            held = QtCore.Qt.MouseButton.NoButton if kind == types.MouseButtonRelease else left
            QtWidgets.QApplication.sendEvent(v, QtGui.QMouseEvent(kind, pos, v.mapToGlobal(pos), left, held, none))
        self.assertEqual(self.picked, ["block"])
        self.assertAlmostEqual(v.distance, v.radius * 2.4, msg="framed all")

    def right_click(self, point) -> None:
        from PySide6 import QtCore
        from PySide6.QtTest import QTest
        QTest.mouseClick(self.viewer, QtCore.Qt.MouseButton.RightButton, QtCore.Qt.KeyboardModifier.NoModifier,
                         QtCore.QPoint(round(point[0]), round(point[1])))

    def test_a_right_click_on_the_cube_and_p_switch_the_projection(self) -> None:
        """Ein Rechtsklick auf den Würfel bietet «Perspektivisch» und «Orthogonal» an,
        die geltende abgehakt; die Wahl stellt sie ein, der Würfel dreht dabei nicht.
        Die Taste P wechselt ebenso.  In der Szene bleibt die rechte Taste beim
        Verschieben und öffnet kein Menü.  Über dem Würfel sagt der Tooltip, was ein
        Rechtsklick tut, statt eine Bezeichnung zu nennen."""
        from unittest import mock

        from PySide6 import QtCore
        from PySide6.QtTest import QTest
        from ifcSimulation.gui.navigation import CUBE_TIP
        from ifcSimulation.gui.viewer import Viewer3D
        v = self.viewer
        cube = v.navigation().cube.centre_of((0, -1, 0))
        yaw, pitch = v.yaw, v.pitch
        offered: list[list[tuple[str, bool]]] = []

        def choose(text: str):
            def run(viewer, _at):
                menu = viewer.projection_menu()
                offered.append([(a.text(), a.isChecked()) for a in menu.actions()])
                next(a for a in menu.actions() if a.text() == text).trigger()
                menu.deleteLater()
            return run
        with mock.patch.object(Viewer3D, "show_projection_menu", choose("Orthogonal")):
            self.right_click(cube)
        self.assertTrue(v.ortho)
        with mock.patch.object(Viewer3D, "show_projection_menu", choose("Perspektivisch")):
            self.right_click(cube)
        self.assertFalse(v.ortho)
        self.assertEqual(offered, [[("Perspektivisch", True), ("Orthogonal", False)],
                                   [("Perspektivisch", False), ("Orthogonal", True)]])
        self.assertEqual((v.yaw, v.pitch), (yaw, pitch), "the right click does not turn the cube")
        QTest.keyClick(v, QtCore.Qt.Key.Key_P)
        self.assertTrue(v.ortho)
        QTest.keyClick(v, QtCore.Qt.Key.Key_P)
        self.assertFalse(v.ortho)
        with mock.patch.object(Viewer3D, "show_projection_menu") as menu:
            self.right_click((240, 180))
            self.right_click(v.navigation().triad.center().toTuple())
        menu.assert_not_called()
        self.assertEqual(v.tip_at(QtCore.QPointF(*cube)), CUBE_TIP)
        self.assertEqual(v.tip_at(v.navigation().triad.center()), "")
        self.assertEqual(self.picked, [])

    def face_pixel(self, frame, dpr: float):
        """Ein Pixel der Fläche, die am meisten zum Auge zeigt, nah an einer Ecke und
        weg von ihrem Namen, dazu die Farbe, in der der Würfel sie malt."""
        from common.theme import COLOURS
        from common.widgets import blend
        face = max(self.viewer.navigation().cube.faces(), key=lambda f: f.facing)
        (cx, cy), (kx, ky) = np.mean(face.corners, axis=0), face.corners[0]
        x, y = cx + 0.85 * (kx - cx), cy + 0.85 * (ky - cy)
        colour = blend(COLOURS["raised"], COLOURS["border"], 0.7 * (1.0 - face.facing)).name()
        return frame.pixelColor(round(x * dpr), round(y * dpr)).name(), colour, (round(x * dpr), round(y * dpr))

    def test_the_colours_follow_the_theme_on_the_next_repaint(self) -> None:
        """Ein Wechsel des Themes schreibt neue Farben in COLOURS; die Ansicht holt sie
        beim nächsten Zeichnen, hier an einer Fläche des Würfels und über dem Raster."""
        from common import theme
        v = self.viewer
        dpr = v.devicePixelRatioF()
        try:
            seen = set()
            for name in ("light", "dark"):
                theme.apply_theme(self.app, name)
                frame = v.grabFramebuffer()
                shown, painted, _ = self.face_pixel(frame, dpr)
                self.assertEqual(shown, painted, name)
                seen.add(shown)
                self.assertEqual(frame.pixelColor(2, 2).name(), theme.PALETTES[name]["canvas"], name)
            self.assertEqual(len(seen), 2, "the face changed its colour")
        finally:
            theme.apply_theme(self.app, "dark")

    def test_the_snapshot_is_opaque_and_leaves_the_navigation_out(self) -> None:
        """«Ansicht als Bild» ist auch auf hellem Grund unter dem Raster und der
        durchscheinenden Platte deckend und zeigt weder Würfel noch Achsenkreuz."""
        from common import theme
        v = self.viewer
        dpr = v.devicePixelRatioF()
        try:
            theme.apply_theme(self.app, "light")
            shot = v.snapshot()
            frame = v.grabFramebuffer()
            shown, painted, (x, y) = self.face_pixel(frame, dpr)
        finally:
            theme.apply_theme(self.app, "dark")
        bits = np.frombuffer(shot.constBits(), dtype=np.uint8)
        pixels = bits.reshape(shot.height(), shot.bytesPerLine())[:, :shot.width() * 4]
        self.assertEqual(pixels.reshape(shot.height(), shot.width(), 4)[:, :, 3].min(), 255)
        self.assertEqual(shown, painted, "the screen shows the cube")
        self.assertNotEqual(shot.pixelColor(x, y).name(), painted, "the picture does not")

    def test_dragging_turns_on_the_cube_only(self) -> None:
        v = self.viewer
        yaw, pitch = v.yaw, v.pitch
        self.drag(v.navigation().triad.center().toTuple(), (60, -30))
        self.assertEqual((v.yaw, v.pitch, v.ortho), (yaw, pitch, False), "the triad holds still")
        self.drag(v.navigation().cube.centre_of((0, -1, 0)), (-50, 0))
        self.assertAlmostEqual(v.yaw, yaw + 50 * 0.008, msg="the cube turns like the scene")
        self.assertEqual(self.picked, [])

    def test_picking_works_in_both_projections(self) -> None:
        from PySide6 import QtCore
        v = self.viewer
        for ortho in (False, True):
            v.set_projection(ortho)
            mask = v.id_map().get("block")
            self.assertTrue(mask is not None and mask.any(), ortho)
            row, column = np.argwhere(mask)[len(np.argwhere(mask)) // 2]
            dpr = v.devicePixelRatioF()
            self.assertEqual(v.pick(QtCore.QPointF((column + 0.5) / dpr, (row + 0.5) / dpr)), "block")


class NativeExit(unittest.TestCase):
    """Ein nativer Lauf endet mit Exit-Code 0.  Viewer3D malt Würfel, Umschalter und
    Achsenkreuz mit QPainter über OpenGL; die Paint-Engine dafür hält Qt pro Thread
    und räumt sie erst nach der Anwendung ab.  Lebt dann noch eine gezeichnete
    Ansicht und mit ihr ihr OpenGL-Kontext, legt das Abräumen ein unsichtbares
    Fenster an, und ohne Anwendung bricht Qt den Prozess mit qFatal ab («QPixmap:
    Must construct a QGuiApplication before a QPixmap», 0xC0000409), nachdem die
    Tests schon OK gemeldet haben.  Eine Ansicht, die Python gehört, löscht PySide
    vor der Anwendung; nach deleteLater() gehört sie Qt, und ohne Ereignisschleife
    danach wird sie nie gelöscht.  Darum löscht tearDown sie sofort.  Hier läuft
    ein Test der Ansicht in einem eigenen Prozess, nur nativ."""

    @classmethod
    def setUpClass(cls) -> None:
        from PySide6 import QtWidgets
        app = QtWidgets.QApplication.instance()
        platform = app.platformName() if app is not None else os.environ.get("QT_QPA_PLATFORM", "")
        if platform.startswith("offscreen") or platform.startswith("minimal"):
            raise unittest.SkipTest("the exit code of a native run needs the native platform")

    def test_a_native_run_ends_with_exit_code_zero(self) -> None:
        env = {key: value for key, value in os.environ.items() if key != "QT_QPA_PLATFORM"}
        env["QT_FORCE_STDERR_LOGGING"] = "1"             # die Meldung von qFatal auch ohne Konsole
        test = ("ifcSimulation.tests.test_viewcube.ViewerNavigation."
                "test_a_right_click_on_the_cube_and_p_switch_the_projection")
        result = subprocess.run([sys.executable, "-m", "unittest", test], cwd=Path(__file__).resolve().parents[2],
                                env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                timeout=120)
        code = result.returncode & 0xFFFFFFFF
        self.assertEqual(code, 0, f"exit code 0x{code:08X}\n{result.stderr[-2000:]}")
        self.assertIn("Ran 1 test", result.stderr)


if __name__ == "__main__":
    unittest.main()
