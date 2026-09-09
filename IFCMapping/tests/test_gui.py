"""
Smoke tests of the user interface on Qt's offscreen platform: the three
panels build, a model loads into step 3 and reacts to a switch, the
configuration page edits a copy, the start page lists a project and
paints its flow diagram.  No window is shown; QT_QPA_PLATFORM=offscreen
is set here before the application exists, so these tests run wherever
the others run.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtGui, QtWidgets  # noqa: E402

from app.config import variants  # noqa: E402
from app.project import Project  # noqa: E402
from common.variant import find_variants  # noqa: E402
from fdkMapping.config import load_mapping  # noqa: E402
from railbim.simulate import DEAD, LIVE  # noqa: E402
from tests.test_contracts import build_ifc  # noqa: E402


def application() -> QtWidgets.QApplication:
    app = QtWidgets.QApplication.instance()
    if app is None:
        fmt = QtGui.QSurfaceFormat()
        fmt.setVersion(3, 3)
        fmt.setProfile(QtGui.QSurfaceFormat.OpenGLContextProfile.CoreProfile)
        QtGui.QSurfaceFormat.setDefaultFormat(fmt)
        app = QtWidgets.QApplication([])
        from common.theme import apply_dark_theme
        apply_dark_theme(app)
    return app


class Panels(unittest.TestCase):

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = application()
        cls.tmp = tempfile.TemporaryDirectory()
        cls.ifc = Path(cls.tmp.name) / "mini_fdk.ifc"
        build_ifc(cls.ifc)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def test_schema_and_mapping_panels_build(self) -> None:
        from dxfSchema.gui.panel import SchemaPanel
        from fdkMapping.gui.panel import MappingPanel
        schema = SchemaPanel()
        self.assertIsNone(schema.schema)
        mapping = MappingPanel()
        self.assertTrue(mapping.missing(), "nothing configured, so something is missing")

    def test_simulation_panel_loads_switches_and_remembers(self) -> None:
        from railbim.gui.panel import SimulationPanel
        panel = SimulationPanel()
        self.assertTrue(panel.load_ifc(self.ifc))
        self.assertEqual([lens.id for lens in panel.lenses], ["schaltzustand", "objekttyp"])
        switch = panel.index.by_name["S_1"]["gid"]
        self.assertEqual(list(panel.switches.rows), [switch], "one toggle, the insulator has none")
        sector = panel.index.sectors[0]["gid"]
        self.assertEqual(panel.sim.sector_state[sector], LIVE)
        panel.toggle(switch, False)
        self.assertEqual(panel.sim.sector_state[sector], DEAD)
        scenario = panel.scenario()
        self.assertEqual(scenario["state"][switch], "open")
        panel.reset_state()
        self.assertEqual(panel.sim.sector_state[sector], LIVE)
        self.assertTrue(panel.apply_scenario(scenario))
        self.assertEqual(panel.sim.sector_state[sector], DEAD)
        panel.select(switch)
        self.assertEqual(panel.selected, switch)
        self.assertIn("S_1", panel.inspector.label.text())
        panel.set_lens("objekttyp")
        self.assertTrue(panel.palette_chooser.isVisibleTo(panel))
        self.assertEqual(panel.palette_id, "okabe-ito", "the colour-safe palette is the default")
        panel.set_palette("kontrast")
        self.assertEqual(panel.scenario()["palette"], "kontrast")
        self.assertEqual(panel.palette_chooser.combo.currentData(), "kontrast")
        panel.set_lens("schaltzustand")
        self.assertFalse(panel.palette_chooser.isVisibleTo(panel))
        panel.tree.filter.setText("fd_")
        visible = [gid for gid, items in panel.tree._items.items() if not items[0].isHidden()]
        self.assertEqual({panel.index.elements[g]["name"] for g in visible if g in panel.index.elements},
                         {"FD_A", "FD_B"})
        panel.tree.filter.setText("")
        self.assertTrue(all(not items[0].isHidden() for items in panel.tree._items.values()))
        self.assertFalse(panel.can_check, "no IDS yet")
        variant = next((v for v in find_variants() if v.id == "schaltposten"), None)
        if variant is not None:
            panel.set_ids(variant.file("simulation", "ids"))
            self.assertTrue(panel.can_check)
            result = panel.run_check()
            self.assertIsNotNone(result)
            self.assertEqual(result.total, len(panel.ids.specs))


class Pages(unittest.TestCase):

    def setUp(self) -> None:
        self.app = application()
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Project.create(Path(self.tmp.name) / "p", "Test", "schaltposten")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_project_view_and_configuration_page(self) -> None:
        from app.projectview import ProjectView
        view = ProjectView(self.project, variants.resolve_variant(self.project))
        self.assertEqual(view.current_step(), "schema")
        view.show_config()
        self.assertEqual(view.current_step(), "config")
        page = view.config_page
        self.assertTrue(page.table.read_only, "the default is locked")
        variants.adopt(self.project)
        view.on_config_changed()
        self.assertFalse(page.table.read_only)
        changed: list[int] = []
        page.changed.connect(lambda: changed.append(1))
        page.table.add_row()
        last = page.table.table.rowCount() - 1
        for column, value in ((0, "Neu"), (1, "OBJ_X"), (3, "IfcColumn")):
            page.table.table.item(last, column).setText(value)
        self.assertTrue(page.table.save())
        self.assertEqual(changed, [1])
        self.assertIn("Neu", load_mapping(self.project.load_variant().file("mapping", "table")))
        self.assertTrue(page.can_leave())
        view.show_step("mapping")
        self.assertEqual(view.current_step(), "mapping")
        self.assertIn("config", str(view.pages["mapping"].mapping_row.field.text()))

    def test_start_page_lists_projects_and_paints_the_flow(self) -> None:
        from app.startpage import StartPage

        class Stub:
            def __init__(self, folders):
                self.folders = folders

            def known_projects(self):
                return self.folders

            def forget(self, folder):
                self.folders = [f for f in self.folders if f != folder]

        page = StartPage(Stub([self.project.folder]))
        page.refresh()
        self.assertEqual(page.list.count(), 1)
        self.assertIn("Vorgabe Schaltposten", page.list.item(0).text())
        page.resize(1200, 700)
        image = page.flow.grab()
        self.assertFalse(image.isNull())
        self.assertGreater(image.width(), 100)


if __name__ == "__main__":
    unittest.main()
