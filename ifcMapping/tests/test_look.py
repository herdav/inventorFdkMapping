"""
Das Aussehen jenseits der Farben: Alles ist eckig, rund bleiben nur die
Schrittnummern, die Chips, die Kippschalter, die Punkte und die Radioknöpfe.
Die Ecken der Fenster unter Windows prüft test_theme (WindowFrames).

Wie test_gui auf der offscreen-Plattform von Qt.
"""

from __future__ import annotations

import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtGui, QtWidgets  # noqa: E402

from common import theme  # noqa: E402
from common.stylesheet import stylesheet  # noqa: E402
from common.variant import find_variants  # noqa: E402
from tests.test_contracts import build_ifc  # noqa: E402
from tests.test_gui import StubWorkspace, application  # noqa: E402

ROUND = {"QLabel#stepnumber", "QLabel#chip"}       # was im Stylesheet rund bleibt
RADIUS = re.compile(r"border(?:-(?:top|bottom)-(?:left|right))?-radius\s*:\s*(\d+)")


def rounded_selectors(sheet: str) -> set[str]:
    """Die Selektoren jeder Regel des Stylesheets, die eine Ecke rundet."""
    found: set[str] = set()
    for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", sheet):
        if any(int(value) > 0 for value in RADIUS.findall(body)):
            found.update(s.strip() for s in selectors.split(","))
    return found


class SquareCorners(unittest.TestCase):

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = application()

    def test_only_step_numbers_and_chips_are_round(self) -> None:
        for name, palette in theme.PALETTES.items():
            sheet = stylesheet(palette, theme.tones())
            self.assertEqual(rounded_selectors(sheet), ROUND, name)
            self.assertIn("QScrollBar::handle", sheet, "Fusion would round the handle")

    def test_the_flow_diagram_draws_square_boxes(self) -> None:
        """Jedes Feld des Ablaufdiagramms ist ein Rechteck; nur die Nummern der
        drei Schritte sitzen in Kreisen."""
        from app.startpage import StartPage
        page = StartPage(StubWorkspace([]))
        page.resize(1200, 700)
        flow = page.flow
        flow.hover_at(flow.layout_boxes()[0][0].rect.center())      # auch der Rand unter dem Mauszeiger
        with mock.patch.object(QtGui.QPainter, "drawRoundedRect") as rounded, \
                mock.patch.object(QtGui.QPainter, "drawEllipse") as ellipse:
            flow.grab()
        self.assertEqual(rounded.call_count, 0)
        self.assertEqual(ellipse.call_count, 3, "the number badges stay circles")

    def test_tree_swatches_are_square(self) -> None:
        from ifcSimulation.gui.tree import StructureTree
        image = StructureTree()._icon("#d64541", 1.0).pixmap(10, 10).toImage()
        self.assertEqual(image.pixelColor(0, 0).alpha(), 255, "a filled corner")

    def test_step_three_sets_no_rounded_inline_style(self) -> None:
        """Die Legende der Objekttypen (gewählte Zeile) und der Ergebnisbalken der
        Prüfkarte setzen ihre Farbe selbst, aber keine Rundung."""
        from ifcSimulation.gui.panel import SimulationPanel
        variant = next((v for v in find_variants() if v.id == "schaltposten"), None)
        if variant is None:
            self.skipTest("no schaltposten variant on disk")
        with tempfile.TemporaryDirectory() as folder:
            ifc = Path(folder) / "mini_fdk.ifc"
            build_ifc(ifc)
            panel = SimulationPanel()
            self.assertTrue(panel.load_ifc(ifc))
        panel.set_ids(variant.file("simulation", "ids"))
        panel.run_check()
        panel.set_lens("objekttyp")
        panel.set_focus_type(next(iter(panel.context.types())))
        styled = [w for w in panel.findChildren(QtWidgets.QWidget) if w.styleSheet()]
        self.assertTrue(any("background" in w.styleSheet() for w in styled))
        self.assertEqual([w.styleSheet() for w in styled if "radius" in w.styleSheet()], [])


if __name__ == "__main__":
    unittest.main()
