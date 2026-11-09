"""
Das Vorschaubild aus der echten 3D-Ansicht.  Eine Kopie von Testanlage-1 zeigt
Schritt 3 in einem unsichtbaren Fenster.  Dann verschwindet die Seite (zurück zu
Schritt 2).  out/simulation/vorschau.png zeigt danach das ganze Modell auf
durchsichtigem Grund, eng eingepasst, so wie die Ansicht stand.  Die Sammlung
läuft auf der offscreen-Plattform von Qt, dort gibt es kein OpenGL.  Dort und
ohne das Projekt auf der Platte werden die Tests übersprungen.  Für sich allein
laufen sie mit einem unsichtbaren Fenster:

    python -m unittest tests.test_preview_gl      (aus ifcMapping/)
"""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from app.config import variants
from app.project import PREVIEW_SIZE, PROJECTS_DIR, Project
from app.projectview import ProjectView
from tests.qtapp import application

EXAMPLE = PROJECTS_DIR / "Testanlage-1"


def alpha_of(image: QtGui.QImage) -> np.ndarray:
    """Die Deckkraft jedes Pixels eines Bilds, als Feld [y, x]."""
    image = image.convertToFormat(QtGui.QImage.Format.Format_ARGB32)
    rows = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine())
    return rows[:, :image.width() * 4].reshape(image.height(), image.width(), 4)[:, :, 3]


class RealPreview(unittest.TestCase):
    """Nur mit OpenGL und mit Testanlage-1 unter projects/."""

    @classmethod
    def setUpClass(cls) -> None:
        app = QtWidgets.QApplication.instance()
        platform = app.platformName() if app is not None else os.environ.get("QT_QPA_PLATFORM", "")
        if platform.startswith("offscreen") or platform.startswith("minimal"):
            raise unittest.SkipTest("no OpenGL on the offscreen platform")
        if not Project.is_project(EXAMPLE):
            raise unittest.SkipTest("Testanlage-1 is not on this disk")
        cls.app = application()

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name) / EXAMPLE.name
        shutil.copytree(EXAMPLE, folder, ignore=shutil.ignore_patterns("history", "vorschau.png"))
        project = Project.load(folder)
        self.view = ProjectView(project, variants.resolve_variant(project))
        self.addCleanup(self.discard)
        self.view.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.view.resize(1400, 900)
        self.view.show_step("simulation", force=True)
        self.view.show()
        self.view.grab()                       # legt den OpenGL-Kontext der 3D-Ansicht an und zeichnet
        self.page = self.view.pages["simulation"]
        if self.page.panel.viewer.gl is None:
            self.skipTest("no OpenGL context")

    def discard(self) -> None:
        """Schliesst die Ansicht, bevor ihr Ordner verschwindet."""
        self.view.close()
        self.view.deleteLater()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)

    def leave(self) -> QtGui.QImage:
        """Geht zurück zu Schritt 2 und gibt das Bild, das Schritt 3 dabei schrieb."""
        path = self.view.project.preview_path
        path.unlink(missing_ok=True)
        self.view.show_step("mapping")
        self.assertTrue(path.exists(), "leaving step 3 wrote the preview")
        return QtGui.QImage(str(path))

    def test_leaving_step_three_saves_the_whole_model_on_a_transparent_ground(self) -> None:
        self.assertIsNotNone(self.page.panel.current, "the project's own model is shown")
        image = self.leave()
        self.assertEqual((image.width(), image.height()), PREVIEW_SIZE)
        self.assertTrue(image.hasAlphaChannel())
        alpha = alpha_of(image)
        height, width = alpha.shape
        self.assertEqual([int(alpha[y, x]) for y, x in ((0, 0), (0, -1), (-1, 0), (-1, -1))], [0, 0, 0, 0],
                         "transparent corners")
        centre = alpha[height // 4:3 * height // 4, width // 4:3 * width // 4]
        self.assertGreater(np.count_nonzero(centre == 255), centre.size // 20, "the model in the middle")
        ys, xs = np.nonzero(alpha)
        spread = max((xs.max() - xs.min() + 1) / width, (ys.max() - ys.min() + 1) / height)
        self.assertGreater(spread, 0.85, "framed tight")
        self.assertGreaterEqual(min(xs.min(), ys.min(), width - 1 - xs.max(), height - 1 - ys.max()), 1,
                                "and in full: nothing touches the edge")

    def test_closing_the_window_in_step_three_saves_it_too(self) -> None:
        """Beim Schliessen des Fensters gilt der Kontext der 3D-Ansicht noch."""
        path = self.view.project.preview_path
        self.view.close()
        image = QtGui.QImage(str(path))
        self.assertEqual((image.width(), image.height()), PREVIEW_SIZE)
        alpha = alpha_of(image)
        self.assertEqual(int(alpha[0, 0]), 0)
        self.assertGreater(np.count_nonzero(alpha == 255), alpha.size // 50)

    def test_the_preview_shows_the_view_as_it_was_left(self) -> None:
        """Von oben und orthogonal, wie der Benutzer die Ansicht verliess: ein anderes
        Bild als die Anfangsansicht, ebenso auf durchsichtigem Grund."""
        first = self.leave()
        self.view.show_step("simulation")
        viewer = self.page.panel.viewer
        viewer.look_from((0, 0, 1), animate=False)
        viewer.set_projection(True)
        second = self.leave()
        self.assertNotEqual(first, second)
        self.assertEqual(int(alpha_of(second)[0, 0]), 0)


if __name__ == "__main__":
    unittest.main()
