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

    def test_mapping_panel_shows_the_model(self) -> None:
        """The Modell tab of step 2: the IFC as types and occurrences, what
        plant.yaml names that the model lacks, filter and selection."""
        from fdkMapping.gui.panel import MappingPanel
        found = [v for v in find_variants() if v.id == "schaltposten"]
        if not found:
            self.skipTest("no schaltposten variant on disk")
        panel = MappingPanel()
        panel.configure(self.ifc, found[0].file("mapping", "table"),
                        Path(__file__).resolve().parent / "fixtures" / "plant.yaml", None)
        tree = panel.model_tree
        self.assertTrue(tree.refresh())
        inv = tree.inventory
        self.assertEqual({o.designation for o in inv.occurrences},
                         {"SPL_1", "S_1", "MA_1", "FD_A", "FS_A", "ST_AB", "FD_B"})
        self.assertTrue(all(g.status == "ok" for g in inv.groups), "already classified")
        self.assertIn("S_2", [name for name, _ in inv.missing],
                      "the fixture plant names switches the mini model lacks")
        self.assertEqual(tree.tree.topLevelItemCount(), len(inv.groups) + 1)
        gid = panel.model_tree.inventory.occurrences[0].gid
        self.assertTrue(tree.select_gid(gid))
        self.assertIn(gid, tree.detail.text())
        tree.filter.setText("FD_")
        visible = [tree.tree.topLevelItem(i).text(0)
                   for i in range(tree.tree.topLevelItemCount())
                   if not tree.tree.topLevelItem(i).isHidden()]
        self.assertTrue(visible and all("IfcCableSegment" in t or "plant.yaml" in t for t in visible), visible)
        tree.filter.setText("")
        tree.only_issues.setChecked(True)
        visible = [tree.tree.topLevelItem(i).text(0)
                   for i in range(tree.tree.topLevelItemCount())
                   if not tree.tree.topLevelItem(i).isHidden()]
        self.assertEqual(len(visible), 1, "only the missing names need attention")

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
        self.assertEqual(list(panel.switches.rows), [switch],
                         "one toggle; the separator without a knife has none")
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
        page = StartPage(StubWorkspace([self.project.folder]))
        page.refresh()
        self.assertEqual(page.list.count(), 1)
        self.assertIn("Vorgabe Schaltposten", page.list.item(0).text())
        page.list.setCurrentRow(0)
        self.assertTrue(page.forget_button.isEnabled(), "outside projects/: can be forgotten")
        self.assertTrue(page.delete_button.isEnabled())
        page.resize(1200, 700)
        image = page.flow.grab()
        self.assertFalse(image.isNull())
        self.assertGreater(image.width(), 100)

    def test_a_project_can_be_deleted_from_the_start_page(self) -> None:
        """Forgetting only applies to projects from elsewhere (projects/ is
        scanned every time); deleting removes the folder after one question
        and takes it off the list."""
        from unittest import mock
        from app.project import PROJECTS_DIR
        from app.window import MainWindow
        from app.workspace import Workspace
        self.assertTrue(Workspace.is_scanned(PROJECTS_DIR / "irgendwas"))
        folder = Path(tempfile.mkdtemp()) / "Wegwerf"
        Project.create(folder, "Wegwerf", "schaltposten")
        self.assertFalse(Workspace.is_scanned(folder))
        stub = StubWorkspace([folder])
        window = MainWindow(stub)
        window.start.list.setCurrentRow(0)
        cancel = QtWidgets.QMessageBox.StandardButton.Cancel
        yes = QtWidgets.QMessageBox.StandardButton.Yes
        with mock.patch.object(QtWidgets.QMessageBox, "warning", return_value=cancel):
            self.assertFalse(window.delete_project(folder))
        self.assertTrue(folder.exists(), "cancelled, nothing happened")
        with mock.patch.object(QtWidgets.QMessageBox, "warning", return_value=yes):
            self.assertTrue(window.delete_project(folder))
        self.assertFalse(folder.exists())
        self.assertEqual(stub.folders, [])
        self.assertEqual(window.start.list.count(), 0)


class StubWorkspace:
    """A workspace without QSettings: the folders it is given, nothing else."""

    def __init__(self, folders):
        self.folders = list(folders)

    def known_projects(self):
        return list(self.folders)

    def forget(self, folder):
        self.folders = [f for f in self.folders if f != folder]

    def remember(self, folder):
        self.folders = [folder] + [f for f in self.folders if f != folder]

    @staticmethod
    def is_scanned(folder):
        return False

    @staticmethod
    def geometry():
        return None

    def set_geometry(self, value):
        pass


if __name__ == "__main__":
    unittest.main()
