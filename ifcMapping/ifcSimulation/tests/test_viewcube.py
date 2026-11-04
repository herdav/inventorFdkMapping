"""
Die Navigation der 3D-Ansicht: Kamera, ViewCube und die Lage von Würfel,
Umschalter und Achsenkreuz als reine Rechnung (gui/camera.py, gui/viewcube.py,
gui/navigation.py) und, wo es OpenGL gibt, die Ansicht selbst mit Würfel,
Umschalter der Projektion, Bild der Ansicht und Vorschaubild.  Die Sammlung
läuft auf der offscreen-Plattform von Qt, dort gibt es kein OpenGL, und die
Tests der Ansicht werden übersprungen; für sich allein laufen sie mit einem
unsichtbaren Fenster:

    python -m unittest ifcSimulation.tests.test_viewcube      (aus ifcMapping/)
"""

from __future__ import annotations

import math
import os
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ifcSimulation.gui.camera import (align_yaw, angles, basis, clip_planes, depth_range,  # noqa: E402
                                      eye, fit, half_height, main_direction,
                                      projection_matrix, shortest, view_matrix, wrap)
from ifcSimulation.gui.navigation import CUBE_BOX, MARGIN, Navigation  # noqa: E402
from ifcSimulation.gui.viewcube import CubeView, name_of, regions, view_of  # noqa: E402
from ifcSimulation.model import Mesh  # noqa: E402

DEG = math.radians
YAWS = (-math.pi, -2.0, -math.pi / 2, -0.3, 0.0, 0.7, math.pi / 2, 2.5, math.pi)
PITCHES = (-math.pi / 2, -1.0, -0.2, 0.0, 0.5, 1.2, math.pi / 2)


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
        cube = CubeView(DEG(-90), 0.0, (100.0, 100.0), 30.0)
        self.assertEqual([f.name for f in cube.faces()], ["Vorne"])
        hits = {(100, 100): (0, -1, 0), (124, 100): (1, -1, 0), (76, 100): (-1, -1, 0),
                (100, 76): (0, -1, 1), (100, 124): (0, -1, -1), (124, 76): (1, -1, 1),
                (76, 124): (-1, -1, -1), (117, 100): (0, -1, 0), (131, 100): None, (100, 40): None}
        for (x, y), region in hits.items():
            self.assertEqual(cube.region_at(x, y), region, (x, y))

    def test_every_visible_region_is_hit_where_it_is_drawn(self) -> None:
        for yaw, pitch in ((DEG(-55), DEG(28)), (DEG(30), DEG(-60)), (DEG(-90), DEG(90)), (2.4, 0.9)):
            cube = CubeView(yaw, pitch, (200.0, 60.0), 30.0)
            seen = 0
            for region in regions():
                centre = cube.centre_of(region)
                quads = cube.quads(region)
                self.assertEqual(centre is None, not quads, name_of(region))
                if centre is not None:
                    seen += 1
                    self.assertEqual(cube.region_at(*centre), region, name_of(region))
            self.assertGreaterEqual(seen, 9)

    def test_labels_read_upright_from_their_own_view(self) -> None:
        """Aus ihrer eigenen Ansicht liest sich jede Fläche aufrecht und nicht
        gespiegelt: oben links liegt links von oben rechts und über unten links."""
        views = {"Vorne": (-90, 0), "Rechts": (0, 0), "Hinten": (90, 0), "Links": (180, 0),
                 "Oben": (-90, 90), "Unten": (-90, -90)}
        for name, (yaw, pitch) in views.items():
            cube = CubeView(DEG(yaw), DEG(pitch), (0.0, 0.0), 30.0)
            face = next(f for f in cube.faces() if f.name == name)
            top_left, top_right, _, bottom_left = face.corners
            self.assertAlmostEqual(face.facing, 1.0)
            self.assertLess(top_left[0], top_right[0] - 50, name)
            self.assertLess(top_left[1], bottom_left[1] - 50, name)

    def test_the_cube_fits_its_box_in_every_turn(self) -> None:
        for yaw in YAWS:
            for pitch in PITCHES:
                cube = CubeView(yaw, pitch, (0.0, 0.0), CUBE_BOX / (2 * math.sqrt(3)))
                self.assertLessEqual(cube.extent(), CUBE_BOX / 2 + 1e-9)

    def test_the_navigation_lies_where_it_is_hit(self) -> None:
        """Der Würfel oben rechts, der Umschalter mittig darunter, das Achsenkreuz unten
        links, je MARGIN vom Rand; daneben liegt die Szene."""
        from PySide6.QtCore import QPointF
        nav = Navigation(640, 480, DEG(-55), DEG(28))
        cx, cy = nav.cube.centre
        self.assertEqual((cx + CUBE_BOX / 2, cy - CUBE_BOX / 2), (640 - MARGIN, MARGIN))
        self.assertEqual(nav.item_at(QPointF(*nav.cube.centre_of((0, -1, 0)))), ("cube", (0, -1, 0)))
        self.assertEqual(nav.item_at(nav.toggle.center()), ("toggle", None))
        self.assertAlmostEqual(nav.toggle.center().x(), cx)
        self.assertGreater(nav.toggle.top(), cy + CUBE_BOX / 2)
        self.assertEqual(nav.item_at(nav.triad.center()), ("triad", None))
        self.assertEqual((nav.triad.left(), nav.triad.bottom()), (MARGIN, 480 - MARGIN))
        self.assertIsNone(nav.item_at(QPointF(320, 240)))
        self.assertIsNone(nav.item_at(QPointF(640 - MARGIN - 2, MARGIN + 2)), "the box corner is scene")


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
        self.viewer.close()
        self.viewer.deleteLater()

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

    def test_the_toggle_and_p_switch_the_projection(self) -> None:
        from PySide6 import QtCore
        from PySide6.QtTest import QTest
        from ifcSimulation.gui.navigation import TOGGLE_TIPS
        v = self.viewer
        toggle = v.navigation().toggle.center()
        self.assertEqual(v.tip_at(toggle), TOGGLE_TIPS[False])
        self.click((toggle.x(), toggle.y()))
        self.assertTrue(v.ortho)
        QTest.keyClick(v, QtCore.Qt.Key.Key_P)
        self.assertFalse(v.ortho)
        cube = QtCore.QPointF(*v.navigation().cube.centre)
        self.assertEqual(v.tip_at(cube), "", "no element names over the cube")
        self.assertEqual(self.picked, [])

    def test_the_colours_follow_the_theme_on_the_next_repaint(self) -> None:
        """Ein Wechsel des Themes schreibt neue Farben in COLOURS; die Ansicht holt sie
        beim nächsten Zeichnen, hier am Grund des Umschalters und über dem Raster."""
        from common import theme
        v = self.viewer
        corner = v.navigation().toggle.topLeft()
        dpr = v.devicePixelRatioF()
        x, y = round((corner.x() + 4) * dpr), round((corner.y() + 4) * dpr)
        try:
            for name in ("light", "dark"):
                theme.apply_theme(self.app, name)
                frame = v.grabFramebuffer()
                self.assertEqual(frame.pixelColor(x, y).name(), theme.PALETTES[name]["raised"], name)
                self.assertEqual(frame.pixelColor(2, 2).name(), theme.PALETTES[name]["canvas"], name)
        finally:
            theme.apply_theme(self.app, "dark")

    def test_the_snapshot_is_opaque_and_leaves_the_navigation_out(self) -> None:
        """«Ansicht als Bild» ist auch auf hellem Grund unter dem Raster und der
        durchscheinenden Platte deckend und zeigt weder Würfel noch Umschalter noch
        Achsenkreuz."""
        from common import theme
        v = self.viewer
        corner = v.navigation().toggle.topLeft()
        dpr = v.devicePixelRatioF()
        x, y = round((corner.x() + 4) * dpr), round((corner.y() + 4) * dpr)
        try:
            theme.apply_theme(self.app, "light")
            shot = v.snapshot()
            frame = v.grabFramebuffer()
        finally:
            theme.apply_theme(self.app, "dark")
        bits = np.frombuffer(shot.constBits(), dtype=np.uint8)
        pixels = bits.reshape(shot.height(), shot.bytesPerLine())[:, :shot.width() * 4]
        self.assertEqual(pixels.reshape(shot.height(), shot.width(), 4)[:, :, 3].min(), 255)
        raised = theme.PALETTES["light"]["raised"]
        self.assertEqual(frame.pixelColor(x, y).name(), raised, "the screen shows the switch")
        self.assertNotEqual(shot.pixelColor(x, y).name(), raised, "the picture does not")

    def test_dragging_turns_on_the_cube_only(self) -> None:
        v = self.viewer
        yaw, pitch = v.yaw, v.pitch
        self.drag(v.navigation().toggle.center().toTuple(), (60, 30))
        self.drag(v.navigation().triad.center().toTuple(), (60, -30))
        self.assertEqual((v.yaw, v.pitch, v.ortho), (yaw, pitch, False), "toggle and triad hold still")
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


if __name__ == "__main__":
    unittest.main()
