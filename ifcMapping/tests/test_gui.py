"""
Smoke-Tests der Oberfläche auf der offscreen-Plattform von Qt: Die drei Panels
lassen sich bauen, ein Modell lädt in Schritt 3 und reagiert auf einen
Schalter, die Seite Konfiguration bearbeitet eine Kopie, die Startseite listet
ein Projekt und zeichnet ihr Ablaufdiagramm, und kein Teil einer Seite geht als
eigenes Fenster auf.  Auf dem Bildschirm erscheint nichts;
QT_QPA_PLATFORM=offscreen wird hier gesetzt, bevor die Anwendung entsteht, so
laufen diese Tests überall, wo die anderen laufen.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

from app.config import variants  # noqa: E402
from app.project import Project  # noqa: E402
from common.variant import find_variants  # noqa: E402
from fdkMapping.config import load_mapping  # noqa: E402
from ifcSimulation.simulate import DEAD, LIVE  # noqa: E402
from tests.qtapp import StubWorkspace, application  # noqa: E402
from tests.test_contracts import build_ifc  # noqa: E402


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
        """Der Reiter Modell von Schritt 2: das IFC als Typen und Vorkommen, was
        plant.yaml nennt, das Modell aber nicht hat, Filter und Auswahl."""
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
        """Beide Panels entstehen leer; der Rahmen der Zeichnung in Schritt 1 heisst
        nur «Schema», ohne Bedienhinweis."""
        from PySide6 import QtWidgets
        from dxfSchema.gui.panel import SchemaPanel
        from fdkMapping.gui.panel import MappingPanel
        schema = SchemaPanel()
        self.assertIsNone(schema.schema)
        titles = [box.title() for box in schema.findChildren(QtWidgets.QGroupBox)]
        self.assertIn("Schema", titles)
        self.assertFalse([t for t in titles if t.startswith("Schema:")], titles)
        mapping = MappingPanel()
        self.assertTrue(mapping.missing(), "nothing configured, so something is missing")

    def test_pages_with_text_keep_off_the_frame_of_their_tab(self) -> None:
        """Die Seiten «Modell (IFC-Eingang)» und «model.json (Ergebnis)» in Schritt 2
        und die Graphen haben links und rechts den Rand eines Reitertexts, so steht
        ihr Hinweis unter dem Namen des Reiters und nicht am Rahmen."""
        from common.graphview import GraphView
        from common.widgets import PAGE_MARGINS
        from fdkMapping.gui.panel import MappingPanel
        mapping = MappingPanel()
        for page in (mapping.model_tree, mapping.model_json, GraphView()):
            margins = page.layout().contentsMargins()
            self.assertEqual((margins.left(), margins.top(), margins.right(), margins.bottom()),
                             PAGE_MARGINS, type(page).__name__)
        self.assertEqual(PAGE_MARGINS[0], 12, "the padding of a tab in the stylesheet")

    def test_step_two_starts_on_the_dry_run(self) -> None:
        """Ein neues MappingPanel steht auf «Probelauf»: Über dem Bericht liegt der
        Balken, der Knopf heisst «Probelauf starten».  Auf «Schreiben» ist der Balken
        weg und der Knopf heisst «Ausführen und schreiben».  start() ohne Wert läuft,
        wie der Umschalter steht, und sperrt ihn, bis der Lauf endet; ein
        ausdrücklicher Wert stellt ihn um.  Der Lauf selbst ist hier ein Stummel."""
        from unittest import mock
        from common.report import Report, silent_sink
        from common.widgets import SegmentedSwitch
        from fdkMapping.gui import panel as module
        from fdkMapping.pipeline import MappingResult
        found = [v for v in find_variants() if v.id == "schaltposten"]
        if not found:
            self.skipTest("no schaltposten variant on disk")
        panel = module.MappingPanel()
        switch = panel.dry_run_switch
        self.assertIsInstance(switch, SegmentedSwitch)
        self.assertEqual([b.text() for b in switch.buttons.values()], ["Probelauf", "Schreiben"])
        self.assertTrue(all(b.toolTip() for b in switch.buttons.values()))
        self.assertEqual(switch.current(), "dry_run")
        self.assertTrue(panel.dry_run)
        self.assertEqual((panel.run_button.text(), panel.run_button.objectName()), ("Probelauf starten", "run"))
        self.assertTrue(panel.dry_run_bar.isVisibleTo(panel))
        self.assertEqual(panel.dry_run_bar.text(), "Probelauf: Es wird nichts geschrieben.")
        self.assertIn("„Probelauf starten“", panel.log.placeholderText())
        switch.buttons["write"].click()
        self.assertFalse(panel.dry_run)
        self.assertEqual(panel.run_button.text(), "Ausführen und schreiben")
        self.assertFalse(panel.dry_run_bar.isVisibleTo(panel))
        self.assertIn("„Ausführen und schreiben“", panel.log.placeholderText())
        panel.set_dry_run(True)
        self.assertEqual((switch.current(), panel.run_button.text()), ("dry_run", "Probelauf starten"))
        self.assertTrue(panel.dry_run_bar.isVisibleTo(panel))

        panel.configure(self.ifc, found[0].file("mapping", "table"),
                        Path(__file__).resolve().parent / "fixtures" / "plant.yaml",
                        Path(self.tmp.name) / "out-stub")
        self.assertEqual(panel.missing(), [])
        result = MappingResult(report=Report(sink=silent_sink), dry_run=True)
        with mock.patch.object(module, "MappingWorker") as worker, mock.patch.object(module, "WorkerHandle"):
            panel.start()
            self.assertIs(worker.call_args.args[4], True, "the switch says Probelauf")
            self.assertFalse(switch.isEnabled(), "no switching during a run")
            self.assertFalse(panel.run_button.isEnabled())
            panel._on_finished(result)
            self.assertTrue(switch.isEnabled())
            switch.buttons["write"].click()
            panel.start()
            self.assertIs(worker.call_args.args[4], False, "the switch says Schreiben")
            panel._on_finished(result)
            panel.start(dry_run=True)
            self.assertIs(worker.call_args.args[4], True)
            self.assertTrue(panel.dry_run and panel.dry_run_bar.isVisibleTo(panel), "the switch follows")
            panel._on_finished(result)
        self.assertFalse((Path(self.tmp.name) / "out-stub").exists(), "the stub wrote nothing")

    def test_the_lens_switch_is_the_same_switch(self) -> None:
        """Die Linsen von Schritt 3 sind derselbe Umschalter wie «Probelauf |
        Schreiben»: ein Klick wählt eine andere Linse und meldet das einmal, derselbe
        Knopf noch einmal tut nichts, ein Szenario und set_lens stellen ihn still um."""
        from common.widgets import SegmentedSwitch
        from ifcSimulation.gui.panel import SimulationPanel
        panel = SimulationPanel()
        self.assertTrue(panel.load_ifc(self.ifc))
        bar = panel.lens_bar
        self.assertIsInstance(bar, SegmentedSwitch)
        self.assertEqual(list(bar.buttons), ["schaltzustand", "objekttyp"])
        self.assertTrue(all(b.toolTip() for b in bar.buttons.values()))
        self.assertEqual(bar.current(), "schaltzustand")
        changed: list[int] = []
        panel.scenario_changed.connect(lambda: changed.append(1))
        bar.buttons["objekttyp"].click()
        self.assertEqual((panel.lens_id, changed), ("objekttyp", [1]))
        self.assertTrue(panel.palette_chooser.isVisibleTo(panel))
        bar.buttons["objekttyp"].click()
        self.assertEqual(changed, [1], "the chosen lens again: nothing to tell")
        self.assertTrue(panel.apply_scenario(dict(panel.scenario(), lens="schaltzustand")))
        self.assertEqual((bar.current(), panel.lens_id, changed), ("schaltzustand", "schaltzustand", [1]))
        self.assertTrue(bar.buttons["schaltzustand"].isChecked())
        self.assertFalse(panel.palette_chooser.isVisibleTo(panel))
        panel.set_lens("objekttyp")
        self.assertEqual(bar.current(), "objekttyp")
        self.assertTrue(bar.buttons["objekttyp"].isChecked())
        bar.buttons["schaltzustand"].click()
        self.assertEqual(panel.lens_id, "schaltzustand", "the lens the switch shows is the one drawn")

    def test_simulation_panel_loads_switches_and_remembers(self) -> None:
        from ifcSimulation.gui.panel import SimulationPanel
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

    def test_logic_table_sets_the_panel_docks_and_stays_open(self) -> None:
        """Eine Zeile der Logiktabelle wird im Panel eingestellt, die Tabelle bleibt
        offen und folgt einem im Panel bewegten Schalter; sie dockt unter der
        3D-Ansicht an und geht zurück in ihr Fenster.  Eine Pause über einem Element
        in der 3D-Ansicht zeigt seine Bezeichnung und sonst nichts."""
        from PySide6 import QtCore
        from ifcSimulation.gui.panel import SimulationPanel
        from ifcSimulation.simulate import row_of
        panel = SimulationPanel()
        self.assertTrue(panel.load_ifc(self.ifc))
        panel.show_logic_table()
        table, window = panel.logic_table, panel.logic_window
        self.assertTrue(window.isVisible())
        self.assertEqual(table.model.rowCount(), 2 ** len(panel.index.switchable()))
        self.assertTrue(table.caption.isHidden(), "no summary line above a filled table")
        table.set_model(None, {})
        self.assertEqual(table.caption.text(), "Kein Modell geladen.")
        self.assertFalse(table.caption.isHidden(), "but a line when it stays empty")
        table.set_model(panel.index, panel.state)
        switch = panel.index.by_name["S_1"]["gid"]
        sector = panel.index.sectors[0]["gid"]
        table.select_row(0)
        self.assertEqual(panel.state[switch], "open")
        self.assertEqual(panel.sim.sector_state[sector], DEAD)
        self.assertTrue(window.isVisible(), "choosing a row keeps the window open")
        panel.toggle(switch, True)
        self.assertEqual(table.current_row(), row_of(table.model.devices, panel.state))
        self.assertEqual(panel.viewer.tip_for(switch), "S_1")
        role = QtCore.Qt.ItemDataRole
        model, row = table.model, table.current_row()
        device = model.index(row, 1)
        self.assertTrue(model.data(device, role.FontRole).bold(), "a closed switch is bold")
        self.assertIsNotNone(model.data(device, role.BackgroundRole), "on a lighter ground")
        live = next(i for i, on in enumerate(model.live[row]) if on)
        cell = model.index(row, 1 + len(model.devices) + live)
        self.assertEqual(model.data(cell, role.BackgroundRole), model.sector_ground(live),
                         "a live sector on a light shade of its colour")
        self.assertIsNone(model.data(model.index(0, 1), role.BackgroundRole), "an open switch stays plain")
        panel.dock_logic_table(True)
        self.assertFalse(window.isVisible())
        self.assertFalse(panel.dock_box.isHidden())
        self.assertIs(table.parentWidget(), panel.dock_box)
        self.assertEqual(table.dock_button.text(), "Als Fenster lösen")
        self.assertEqual(table.head.contentsMargins().left(), table.INSET, "docked: the head moves in")
        self.assertEqual(table.head.contentsMargins().right(), table.INSET)
        table.select_row(0)
        self.assertEqual(panel.state[switch], "open", "docked, a row still sets the panel")
        table.dock_toggled.emit()
        self.assertTrue(window.isVisible())
        self.assertTrue(panel.dock_box.isHidden())
        self.assertIs(table.parentWidget(), window)
        self.assertEqual(table.head.contentsMargins().left(), 0, "in its window the margins of the window do")
        window.close()
        self.assertFalse(panel.logic_table_shown)

    def test_a_double_click_in_the_3d_view_keeps_the_choice(self) -> None:
        """Ein Doppelklick in die 3D-Ansicht, wie Windows ihn liefert (drücken,
        loslassen, Doppelklick, loslassen), zeigt alles; gewählt hat nur der erste
        Klick.  Landet der zweite Druck auf dem Würfel, dreht er dort und wählt
        nichts.  Ohne OpenGL steht pick() für das Element unter dem Zeiger."""
        from unittest import mock
        from PySide6 import QtCore
        from ifcSimulation.gui.panel import SimulationPanel
        panel = SimulationPanel()
        self.assertTrue(panel.load_ifc(self.ifc))
        viewer = panel.viewer
        viewer.resize(480, 360)
        switch = panel.index.by_name["S_1"]["gid"]
        types, left = QtCore.QEvent.Type, QtCore.Qt.MouseButton.LeftButton

        def double_click(first: QtCore.QPointF, second: QtCore.QPointF) -> None:
            for kind, pos in ((types.MouseButtonPress, first), (types.MouseButtonRelease, first),
                              (types.MouseButtonDblClick, second), (types.MouseButtonRelease, second)):
                held = QtCore.Qt.MouseButton.NoButton if kind == types.MouseButtonRelease else left
                QtWidgets.QApplication.sendEvent(viewer, QtGui.QMouseEvent(
                    kind, pos, viewer.mapToGlobal(pos), left, held, QtCore.Qt.KeyboardModifier.NoModifier))

        from ifcSimulation.gui.navigation import CUBE_BOX
        cube = viewer.navigation().cube
        front = QtCore.QPointF(*cube.centre_of((0, -1, 0)))
        beside = QtCore.QPointF(cube.centre[0] - CUBE_BOX / 2 - 4, cube.centre[1])
        with mock.patch.object(viewer, "pick", return_value=switch) as pick, \
                mock.patch.object(viewer, "frame_all") as frame_all, \
                mock.patch.object(viewer, "look_from") as look_from:
            double_click(QtCore.QPointF(240, 180), QtCore.QPointF(240, 180))
            self.assertEqual((pick.call_count, frame_all.call_count), (1, 1))
            self.assertEqual(panel.selected, switch, "the first click chose, the release kept it")
            pick.return_value = None
            double_click(beside, front)
            self.assertEqual((pick.call_count, frame_all.call_count), (2, 1), "only the first click picks")
        look_from.assert_called_once_with((0, -1, 0))

    def test_an_object_type_can_be_shown_alone(self) -> None:
        """Ein Klick auf einen Typ in der Legende malt diesen Typ in seiner Farbe und
        jedes andere Teil grau; ein zweiter Klick zeigt wieder alle.  Unter der
        Legende steht kein Hinweis, das sagt der Tooltip einer Zeile."""
        from PySide6 import QtWidgets
        from ifcSimulation.gui.controls import LegendRow
        from ifcSimulation.gui.panel import SimulationPanel
        from ifcSimulation.lenses import type_key
        panel = SimulationPanel()
        self.assertTrue(panel.load_ifc(self.ifc))
        panel.set_lens("objekttyp")
        lens = next(l for l in panel.lenses if l.id == "objekttyp")
        switch = panel.index.by_name["S_1"]
        key = type_key(switch)
        other = next(e for e in panel.index.model["elements"] if type_key(e) and type_key(e) != key)
        rows = [r for r in panel.palette_chooser.findChildren(LegendRow)
                if r.key == key and not r.isHidden()]
        self.assertTrue(rows, "one clickable row per object type")
        self.assertIn("ein Klick zeigt diesen Objekttyp", rows[0].toolTip(), "the tooltip says what a click does")

        def lines() -> list[str]:
            legend = panel.palette_chooser.legend
            return [legend.itemAt(i).widget().text() for i in range(legend.count())
                    if isinstance(legend.itemAt(i).widget(), QtWidgets.QLabel)]
        self.assertEqual(lines(), [], "only the rows, no line of advice below them")
        rows[0].clicked.emit(key)
        self.assertEqual(lines(), [], "not with one type alone either")
        self.assertEqual(panel.focus_type, key)
        self.assertEqual(lens.paint(switch, panel.context)[0], panel.context.type_colour(key))
        self.assertEqual(lens.paint(other, panel.context)[0], panel.conv.colour_dead)
        panel.set_focus_type(key)
        self.assertIsNone(panel.focus_type, "a second click shows all")
        self.assertEqual(lens.paint(other, panel.context)[0], panel.context.type_colour(type_key(other)))

    def test_schema_panel_shows_its_graph(self) -> None:
        """Der Reiter Graph von Schritt 1: die aus der Zeichnung hergeleitete
        Verdrahtung als Adjazenzliste und -matrix; ein Netz, also nichts zu wählen."""
        from common.graph import adjacency_of
        from dxfSchema.gui.panel import SchemaPanel
        from dxfSchema.wiring import edges_of
        fixtures = Path(__file__).resolve().parent / "fixtures"
        panel = SchemaPanel()
        self.assertTrue(panel.load(fixtures / "testanlage.dxf", fixtures / "testanlage.edits.json"))
        graph = panel.panel.graph
        parts = adjacency_of(edges_of(panel.schema)["element"])
        self.assertEqual(graph.list.rowCount(), len(parts.nodes))
        self.assertIn("SS_1", graph.current.neighbours["S_2"])
        self.assertTrue(graph.network.isHidden(), "the drawing knows one network")
        self.assertEqual(graph.matrix.rowCount(), len(parts.nodes))

    def test_mapping_panel_shows_model_json_and_its_adjacency(self) -> None:
        """Der Reiter model.json von Schritt 2: die Datei roh, die Verdrahtung als
        Adjazenzliste und -matrix der Bauteile oder der Ports; die Spalten des
        Modellbaums lassen sich alle von Hand ziehen."""
        import shutil
        from common.widgets import ToggleSwitch
        from fdkMapping.adjacency import adjacency
        from fdkMapping.gui.panel import MappingPanel
        out = Path(self.tmp.name) / "out"
        out.mkdir(exist_ok=True)
        shutil.copy(Path(__file__).resolve().parent / "fixtures" / "model.json", out / "model.json")
        panel = MappingPanel()
        panel.configure(self.ifc, None, None, out)
        view = panel.model_json
        graph = view.graph
        self.assertEqual(view.path, out / "model.json")
        self.assertTrue(view.refresh())
        self.assertIn('"ifcSimulation-model/1"', view.raw.toPlainText())
        self.assertEqual(graph.network.currentData(), "ELECTRICAL", "the power network first")
        parts = adjacency(view.model, "element", "ELECTRICAL")
        self.assertEqual(graph.list.rowCount(), len(parts.nodes))
        self.assertEqual((graph.matrix.rowCount(), graph.matrix.columnCount()),
                         (len(parts.nodes), len(parts.nodes)))
        self.assertEqual(graph.matrix.horizontalHeaderItem(0).text(), parts.nodes[0],
                         "the columns carry the names, not numbers")
        self.assertEqual(graph.list.horizontalHeaderItem(1).text(), "Anzahl Nachbarn")
        self.assertIsInstance(graph.directed, ToggleSwitch)
        graph.directed.setChecked(True)
        self.assertEqual([graph.list.horizontalHeaderItem(i).text() for i in (1, 2)],
                         ["speist", "wird gespeist von"])
        graph.directed.setChecked(False)
        graph.level.setCurrentIndex(graph.level.findData("port"))
        self.assertEqual(graph.matrix.rowCount(), len(adjacency(view.model, "port", "ELECTRICAL").nodes))
        interactive = QtWidgets.QHeaderView.ResizeMode.Interactive
        header = panel.model_tree.tree.header()
        self.assertTrue(all(header.sectionResizeMode(i) == interactive for i in range(4)))

    def test_report_stays_open_and_the_ids_button_asks_the_host(self) -> None:
        from ifcSimulation.gui.panel import SimulationPanel
        panel = SimulationPanel()
        self.assertTrue(panel.load_ifc(self.ifc))
        asked: list[int] = []
        panel.ids_requested.connect(lambda: asked.append(1))
        panel.show_rules()
        self.assertEqual(asked, [1], "without an IDS the host is asked to open one")
        texts = [b.text() for b in panel.check_card.findChildren(QtWidgets.QPushButton)]
        self.assertIn("IDS", texts)
        self.assertNotIn("Regeln", texts)
        variant = next((v for v in find_variants() if v.id == "schaltposten"), None)
        if variant is None:
            self.skipTest("no schaltposten variant on disk")
        panel.set_ids(variant.file("simulation", "ids"))
        panel.run_check()
        panel.show_report()
        dialog = panel.report_dialog
        self.assertTrue(dialog.isVisible())
        switch = panel.index.by_name["S_1"]["gid"]
        dialog.choose(switch)
        self.assertEqual(panel.selected, switch)
        self.assertTrue(dialog.isVisible(), "choosing an object keeps the report open")
        dialog.close()

    def test_the_rules_keep_their_explanations_behind_an_i(self) -> None:
        """Die Beschreibung der IDS und die Lesart der Karten stehen nicht als Absätze
        über den Regeln, sondern hinter je einem «i»: das erste hinter dem Titel, das
        zweite am Ende der Zeile mit Version, Datum und Zahl der Regeln.  Ein Klick
        auf ein «i» zeigt seinen Text sofort."""
        import html
        from unittest import mock

        from PySide6.QtTest import QTest

        from common.widgets import InfoMark
        from ifcSimulation import ids
        from ifcSimulation.gui.dialogs import IdsRulesDialog
        variant = next((v for v in find_variants() if v.id == "schaltposten"), None)
        if variant is None:
            self.skipTest("no schaltposten variant on disk")
        path = variant.file("simulation", "ids")
        parsed = ids.parse_ids(path.read_text(encoding="utf-8"), path.stem)
        dialog = IdsRulesDialog(None, parsed, None)
        self.assertEqual(set(dialog.findChildren(InfoMark)), {dialog.about, dialog.reading})
        description = ids.ifc_spelling(parsed.description, parsed.schema)
        self.assertTrue(description)
        texts = [label.text() for label in dialog.findChildren(QtWidgets.QLabel)
                 if not isinstance(label, InfoMark)]
        self.assertFalse([t for t in texts if description[:40] in t or "Lesart" in t], "no paragraphs")
        self.assertIs(dialog.head_row.itemAt(1).widget(), dialog.about, "the first i follows the title")
        self.assertIn(html.escape(description), dialog.about.toolTip())
        line = dialog.reading.parentWidget().layout().itemAt(0).layout()
        self.assertRegex(line.itemAt(0).widget().text(), r"^Version: .*Regeln: \d+$")
        self.assertIs(line.itemAt(1).widget(), dialog.reading, "the second i ends the line of facts")
        self.assertIn("Lesart: Applicability", dialog.reading.toolTip())
        with mock.patch.object(QtWidgets.QToolTip, "showText") as shown:
            QTest.mouseClick(dialog.reading, QtCore.Qt.MouseButton.LeftButton)
        self.assertEqual(shown.call_args.args[1], dialog.reading.toolTip())
        dialog.close()

    def test_an_entity_in_the_rules_links_to_buildingsmart(self) -> None:
        """Jede Entity in den Regeln ist ein Link auf ihre Seite in der Dokumentation
        von buildingSMART, im Schema der IDS; Pattern, PredefinedType und cardinality
        bleiben einfache Chips."""
        from unittest import mock

        from PySide6.QtTest import QTest

        from common.widgets import LinkChip
        from ifcSimulation import ids
        from ifcSimulation.gui.dialogs import IdsRulesDialog, documentation
        variant = next((v for v in find_variants() if v.id == "schaltposten"), None)
        if variant is None:
            self.skipTest("no schaltposten variant on disk")
        path = variant.file("simulation", "ids")
        dialog = IdsRulesDialog(None, ids.parse_ids(path.read_text(encoding="utf-8"), path.stem), None)
        links = {label.text(): label for label in dialog.findChildren(LinkChip)}
        column = links["IfcColumn"]
        url = "https://standards.buildingsmart.org/IFC/RELEASE/IFC4_3/HTML/lexical/IfcColumn.htm"
        self.assertEqual(column.url, url)
        self.assertEqual(column.toolTip(), "IfcColumn in der Dokumentation von buildingSMART")
        self.assertEqual(column.cursor().shape(), QtCore.Qt.CursorShape.PointingHandCursor)
        self.assertTrue(all(name.startswith("Ifc") for name in links))
        plain = {label.text() for label in dialog.findChildren(QtWidgets.QLabel, "chip")
                 if not isinstance(label, LinkChip)}
        self.assertTrue({"SWITCHDISCONNECTOR", "OBJ_FS_[0-9]+", "required"} <= plain)
        with mock.patch.object(QtGui.QDesktopServices, "openUrl") as opened:
            QTest.mouseClick(column, QtCore.Qt.MouseButton.LeftButton)
        opened.assert_called_once_with(QtCore.QUrl(url))
        self.assertEqual(documentation("IfcColumn", "IFC4"),
                         "https://standards.buildingsmart.org/IFC/RELEASE/IFC4/ADD2_TC1/HTML/link/ifccolumn.htm")
        self.assertEqual(documentation("IfcColumn", None), url)
        self.assertIsNone(documentation("IFCCOLUMN", None), "a name not spelled like IFC")
        self.assertIsNone(documentation("IfcColumn", "IFC2X3"))
        dialog.close()

    def test_a_rule_of_the_report_shows_its_card_in_the_ids(self) -> None:
        """Jede Regel im Prüfbericht ist ein Link auf ihre Karte in den Regeln der
        IDS: Ein Klick öffnet die Regeln, die Karte ist hervorgehoben und steht oben.
        Gehört ein Ergebnis zu einer anderen IDS, führen die Regeln nirgends hin."""
        from unittest import mock

        from ifcSimulation.gui.dialogs import RULE, IdsRulesDialog
        from ifcSimulation.gui.panel import SimulationPanel
        from ifcSimulation.ids import IdsResult
        variant = next((v for v in find_variants() if v.id == "schaltposten"), None)
        if variant is None:
            self.skipTest("no schaltposten variant on disk")
        panel = SimulationPanel()
        self.assertTrue(panel.load_ifc(self.ifc))
        panel.set_ids(variant.file("simulation", "ids"))
        panel.run_check()
        panel.show_report()
        tree = panel.report_dialog.tree
        third = tree.topLevelItem(2)
        self.assertEqual(third.data(0, RULE), 2)
        self.assertEqual(third.toolTip(0), "Klick zeigt die Regel in der IDS")
        viewport = tree.viewport()
        spot = QtCore.QPointF(tree.visualItemRect(third).center())
        none = QtCore.Qt.MouseButton.NoButton
        QtWidgets.QApplication.sendEvent(viewport, QtGui.QMouseEvent(
            QtCore.QEvent.Type.MouseMove, spot, viewport.mapToGlobal(spot), none, none,
            QtCore.Qt.KeyboardModifier.NoModifier))
        self.assertEqual(viewport.cursor().shape(), QtCore.Qt.CursorShape.PointingHandCursor)
        shown: list[IdsRulesDialog] = []
        with mock.patch.object(IdsRulesDialog, "exec", lambda dialog: shown.append(dialog) or 0):
            tree.itemClicked.emit(third, 0)
        rules, = shown
        self.assertIs(rules.focus, rules.cards[2])
        self.assertTrue(rules.cards[2].property("active"))
        self.assertFalse(rules.cards[1].property("active"))
        rules.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
        rules.show()
        for _ in range(3):
            self.app.processEvents()
        self.assertGreater(rules.cards[2].y(), 0)
        self.assertEqual(rules.scroll.verticalScrollBar().value(), rules.cards[2].y(), "the card stands on top")
        rules.close()
        panel.report_dialog.close()
        panel.set_result(IdsResult(title="andere", description=None, entities=0, specs=panel.result.specs[:1]))
        panel.show_report()
        self.assertIsNone(panel.report_dialog.tree.topLevelItem(0).data(0, RULE), "another IDS: no link")
        panel.report_dialog.close()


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

    def test_the_status_of_step_two_follows_the_switch(self) -> None:
        """Wartet Schritt 2 auf einen Lauf, sagt die Statuszeile, was er tun wird, und
        folgt dem Umschalter «Probelauf | Schreiben»; nach einem Probelauf fällt der
        Hinweis «Auf „Schreiben“ umstellen» weg, sobald er auf Schreiben steht.  Was
        das Panel selbst meldet, bleibt stehen."""
        import shutil
        from app.projectview import ProjectView
        from common.report import Report, silent_sink
        from fdkMapping.pipeline import MappingResult
        ifc = Path(self.tmp.name) / "mini.ifc"
        build_ifc(ifc)
        self.project.set_input("ifc", ifc)
        self.project.plant_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(Path(__file__).resolve().parent / "fixtures" / "plant.yaml", self.project.plant_path)
        self.project.save()
        view = ProjectView(self.project, variants.resolve_variant(self.project))
        view.show_step("mapping", force=True)
        page = view.pages["mapping"]
        status, buttons = page.nav.status, page.panel.dry_run_switch.buttons
        self.assertEqual(status.text(), "Bereit für den Probelauf")
        buttons["write"].click()
        self.assertEqual(status.text(), "Bereit zum Schreiben")
        buttons["dry_run"].click()
        self.assertEqual(status.text(), "Bereit für den Probelauf")
        page.panel.status.emit("Läuft …", "muted")
        page.panel.finished.emit(MappingResult(report=Report(sink=silent_sink), dry_run=True))
        self.assertEqual(status.text(), "Ohne Befund durchgelaufen, Probelauf. Auf „Schreiben“ umstellen "
                                        "und erneut ausführen, um zu schreiben.")
        buttons["write"].click()
        self.assertEqual(status.text(), "Ohne Befund durchgelaufen, Probelauf. Erneut ausführen, um zu schreiben.")
        page.panel.status.emit("Abgebrochen", "error")
        buttons["dry_run"].click()
        self.assertEqual(status.text(), "Abgebrochen")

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

    def test_the_flow_diagram_explains_its_boxes(self) -> None:
        """Jedes Feld hat eine Beschreibung und jede Beschreibung ein Feld; das Feld
        unter dem Mauszeiger leuchtet auf, ein Klick öffnet ein Fenster, dessen Text
        dem nächsten Klick folgt.  Der Kopf hat keinen Untertitel."""
        from PySide6 import QtCore
        from app.flowtexts import DETAILS
        from app.startpage import StartPage
        from app.widgets import Header
        page = StartPage(StubWorkspace([]))
        page.resize(1200, 700)
        page.flow.grab()
        flow = page.flow
        boxes, _ = flow.layout_boxes()
        self.assertEqual({b.key for b in boxes}, set(DETAILS))
        texts = {b.key: b.text for b in boxes}
        self.assertEqual(texts["input:schema"], "Anlagenschema als DXF")
        self.assertEqual(texts["input:mapping"], "Modell als IFC4X3_ADD2")
        self.assertIn("<Name>_fdk.ifc", texts["handover:mapping"])
        leaving = [a for a in flow.layout_boxes()[1] if a.source == "step:mapping"]
        self.assertEqual(len(leaving), 2, "down to the result, on to the handover: lit on hover")
        step = next(b for b in boxes if b.key == "step:mapping")
        self.assertEqual(flow.hover_at(step.rect.center()), "step:mapping")
        self.assertEqual(flow.hovered, "step:mapping")
        self.assertIsNone(flow.hover_at(QtCore.QPointF(1, 1)))
        dialog = flow.open_detail("input:mapping")
        self.assertTrue(dialog.isVisible())
        self.assertEqual(dialog.title.text(), "Modell als IFC4X3_ADD2")
        self.assertIs(flow.open_detail("handover:schema"), dialog, "one window, the text follows")
        self.assertEqual(dialog.title.text(), "plant.yaml")
        dialog.close()
        self.assertFalse(page.findChild(Header).subtitle.isVisibleTo(page))

    def test_the_snapshot_cleanup_suggests_old_automatic_ones(self) -> None:
        from app.dialogs import CleanupSnapshotsDialog
        from app.history import cleanup_candidates, list_snapshots, take_snapshot
        for i in range(5):
            take_snapshot(self.project, f"auto {i}", automatic=True)
        take_snapshot(self.project, "von Hand")
        snapshots = list_snapshots(self.project)
        dialog = CleanupSnapshotsDialog(None, snapshots)
        self.assertEqual({s.folder for s in dialog.chosen()},
                         {s.folder for s in cleanup_candidates(snapshots)})
        self.assertEqual(len(dialog.chosen()), 2)
        self.assertTrue(dialog.delete_button.isEnabled())
        dialog.check_all(False)
        self.assertEqual(dialog.chosen(), [])
        self.assertFalse(dialog.delete_button.isEnabled())

    def test_a_project_can_be_deleted_from_the_start_page(self) -> None:
        """Vergessen gilt nur für Projekte von anderswo (projects/ wird jedes Mal
        durchsucht); Löschen entfernt den Ordner nach einer Rückfrage und nimmt ihn
        von der Liste, ein Projekt daneben bleibt."""
        from unittest import mock
        from app.project import PROJECTS_DIR
        from app.window import MainWindow
        from app.workspace import Workspace
        self.assertTrue(Workspace.is_scanned(PROJECTS_DIR / "irgendwas"))
        folder = Path(self.tmp.name) / "Wegwerf"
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
        self.assertTrue(self.project.folder.exists(), "only the chosen folder is gone")
        self.assertEqual(stub.folders, [])
        self.assertEqual(window.start.list.count(), 0)

    def test_step_three_takes_an_ids_of_its_own(self) -> None:
        """Schritt 3 prüft gegen die IDS der Variante, bis das Projekt eine eigene
        nimmt: Die Vorgabe öffnet schreibgeschützt, Kopieren setzt eine beschreibbare
        Kopie unter config/ids/ in Kraft, und zurück stellt die Vorgabe im Panel und
        im offenen Editor wieder her."""
        from app.projectview import ProjectView
        view = ProjectView(self.project, variants.resolve_variant(self.project))
        page = view.pages["simulation"]
        default = page.ctx.simulation.ids_path
        if default is None:
            self.skipTest("the variant names no IDS")
        self.assertEqual(page._ids_path(), default)
        self.assertFalse(page.default_ids_button.isVisibleTo(page))
        page.edit_ids()
        editor = page.ids_editor
        self.assertTrue(editor.isVisible())
        self.assertTrue(editor.editor.read_only, "the default of the variant is not written")
        editor.copy_requested.emit()
        copy = self.project.ids_in_force()
        self.assertEqual(copy.parent, self.project.ids_dir)
        self.assertEqual(editor.path, copy)
        self.assertFalse(editor.editor.read_only)
        self.assertIsNotNone(page.panel.ids)
        self.assertTrue(page.default_ids_button.isVisibleTo(page))
        self.assertEqual(Project.load(self.project.folder).ids, "config/ids/" + copy.name)
        page.use_default_ids()
        self.assertEqual(page._ids_path(), default)
        self.assertEqual(editor.path, default, "the open editor follows")
        self.assertTrue(editor.editor.read_only)
        editor.close()

    def test_the_report_file_opens_from_the_report(self) -> None:
        """pruefbericht.md öffnet sich im Prüfbericht, links von «Schliessen», nicht
        mehr aus der Leiste von Schritt 3; den Knopf gibt es nur, wenn die Datei da
        ist, und nur zum eigenen Modell, denn zu einem fremden wird keine geschrieben."""
        from unittest import mock

        from app.projectview import ProjectView
        from ifcSimulation.gui.dialogs import IdsReportDialog
        from ifcSimulation.ids import IdsResult
        view = ProjectView(self.project, variants.resolve_variant(self.project))
        page = view.pages["simulation"]
        texts = [b.text() for b in page.nav.findChildren(QtWidgets.QPushButton)]
        self.assertIn("Ansicht als Bild", texts)
        self.assertNotIn("Prüfbericht öffnen", texts)
        report = self.project.check_report_path
        self.assertEqual(page.panel.report_file(), report)
        page._foreign = True
        self.assertIsNone(page.panel.report_file())
        result = IdsResult(title="IDS", description=None, entities=0, specs=[])
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text("# Prüfbericht\n", encoding="utf-8")
        dialog = IdsReportDialog(None, result, "mini", None, None, report)
        buttons = dialog.findChildren(QtWidgets.QPushButton)
        self.assertEqual([b.text() for b in buttons], ["pruefbericht.md öffnen", "Schliessen"])
        self.assertEqual(buttons[0].toolTip(), str(report))
        with mock.patch("ifcSimulation.gui.dialogs.open_path") as opened:
            buttons[0].click()
        opened.assert_called_once_with(dialog, report)
        alone = IdsReportDialog(None, result, "mini", None)
        self.assertEqual([b.text() for b in alone.findChildren(QtWidgets.QPushButton)], ["Schliessen"])
        dialog.close()
        alone.close()

    def test_step_three_has_a_title_without_subtitle(self) -> None:
        """Über Schritt 3 steht nur der Titel; was ein Klick tut, zeigt die Seite selbst."""
        from app.projectview import ProjectView
        from app.widgets import Header
        view = ProjectView(self.project, variants.resolve_variant(self.project))
        header = view.pages["simulation"].findChildren(Header)[0]
        self.assertEqual(header.title.text(), "3  Simulation und Prüfung")
        self.assertEqual(header.subtitle.text(), "")
        self.assertTrue(header.subtitle.isHidden())

    def test_the_work_states_end_with_their_buttons(self) -> None:
        """Unter der Liste der Arbeitsstände stehen nur die beiden Knöpfe, keine
        Hinweiszeile; dass Zurückgehen vorher den jetzigen Stand sichert, sagt der
        Tooltip seines Knopfs."""
        from app.widgets import HistoryPanel
        panel = HistoryPanel()
        self.assertEqual([label.text() for label in panel.findChildren(QtWidgets.QLabel)], ["Arbeitsstände"])
        column = panel.layout()
        last = column.itemAt(column.count() - 1).layout()
        self.assertEqual([last.itemAt(i).widget() for i in range(last.count())],
                         [panel.restore_button, panel.delete_button])
        self.assertIn("vorher gesichert", panel.restore_button.toolTip())

    def test_the_configuration_page_repeats_nothing_on_the_default(self) -> None:
        """Läuft das Projekt auf der Vorgabe, sagen variant.yaml, mapping.csv und die
        IDS unter sich nichts, auch kein «schreibgeschützt» (die Karte oben sagt es und
        bietet «Im Projekt anpassen»), und die Seite endet mit den Reitern, ohne
        Statuszeile.  Die Karte oben sagt, woher die Konfiguration kommt, ohne die
        Beschreibung der Variante; die steht in ihrer variant.yaml.  Auf der eigenen
        Kopie meldet die Zeile wie bisher Datei und Änderung; die Projektdateien und
        die IDS von Schritt 3 sagen weiter, warum sie nur zum Lesen sind."""
        from app.projectview import ProjectView
        from app.steps.simulation import LOCKED_IDS
        from app.widgets import StatusLabel
        variant = variants.resolve_variant(self.project)
        view = ProjectView(self.project, variant)
        view.show_config()
        page = view.config_page
        first_line = variant.description.strip().splitlines()[0]
        self.assertTrue(first_line)
        self.assertTrue(page.source_text.text().startswith("Unverändert aus variants/"))
        self.assertNotIn(first_line, page.source_text.text(), "no description on the card")
        editors = (page.variant_editor, page.table, page.ids_editor)
        self.assertTrue(all(editor.read_only for editor in editors))
        self.assertEqual([(editor.state.text(), editor.state.toolTip()) for editor in editors], [("", "")] * 3)
        self.assertEqual(page.findChildren(StatusLabel), [])
        layout = page.layout()
        self.assertIs(layout.itemAt(layout.count() - 1).widget(), page.tabs, "nothing below the tabs")
        self.assertEqual(page.edits_view.state.text(), "Wird von den Schritten geschrieben, hier nur zum Lesen.")
        step = view.pages["simulation"]
        if step.ctx.simulation.ids_path is not None:
            step.edit_ids()
            self.assertEqual(step.ids_editor.editor.state.text(), LOCKED_IDS)
            step.ids_editor.close()
        variants.adopt(self.project)
        view.on_config_changed()
        self.assertTrue(page.source_text.text().startswith("Abgeleitet von der Vorgabe"))
        self.assertNotIn(first_line, page.source_text.text(), "no description on the own copy either")
        self.assertFalse(any(editor.read_only for editor in editors))
        self.assertEqual(page.variant_editor.state.text(), "variant.yaml")
        self.assertRegex(page.table.state.text(), r"^mapping\.csv, \d+ Typen$")
        page.variant_editor.editor.insertPlainText("#")
        self.assertEqual(page.variant_editor.state.text(), "Geändert, noch nicht gespeichert")
        page.variant_editor.reload()
        self.assertEqual(page.variant_editor.state.text(), "variant.yaml")

    def test_the_first_row_of_the_flow_is_the_configuration(self) -> None:
        """Die erste Zeile des Ablaufdiagramms heisst «Konfiguration»: Ihr Feld nennt
        zuerst die drei Dateien, dann, woher sie kommen.  Sein Fenster zeigt die Art
        «Konfiguration» und darunter die drei Dateien als Titel; kein Titel wiederholt
        die Art seines Felds.  «Vorgabe» bleibt der Name der unveränderten Variante.
        Die Spalte der Zeilennamen richtet sich nach dem längsten: Auch hinter
        «Konfiguration» bleibt LABEL_GAP bis zu den Feldern, in jeder Schrift; die
        der offscreen-Plattform ist breiter als Segoe UI."""
        from app import flow
        from app.flowtexts import KIND_WORDS
        from app.startpage import StartPage
        self.assertEqual(flow.ROW_NAMES, ("Konfiguration", "Eingabe", "Schritt", "Ergebnis"))
        page = StartPage(StubWorkspace([]))
        page.resize(1200, 700)
        boxes = page.flow.layout_boxes()[0]
        metrics = QtGui.QFontMetricsF(flow.label_font(page.flow.font()))
        left = min(b.rect.left() for b in boxes)
        for name in flow.ROW_NAMES:
            self.assertGreaterEqual(left - metrics.horizontalAdvance(name), flow.LABEL_GAP - 0.01, name)
        self.assertAlmostEqual(left - metrics.horizontalAdvance("Konfiguration"), flow.LABEL_GAP, delta=0.01)
        box = next(b for b in boxes if b.key == "variant")
        self.assertEqual(box.text, "variant.yaml, mapping.csv, IDS: Vorgabe der Variante oder eigene Kopie des Projekts")
        dialog = page.flow.open_detail("variant")
        self.assertEqual((dialog.kind.text(), dialog.title.text()), ("Konfiguration", "variant.yaml, mapping.csv, IDS"))
        self.assertIn("Die Vorgabe unter variants/ bleibt unverändert", dialog.text.text())
        dialog.close()
        for other in boxes:
            self.assertNotEqual(other.title, KIND_WORDS[other.kind], f"{other.key}: the title repeats the kind")


class WindowsShown(QtCore.QObject):
    """Merkt sich jedes Fenster, das die App zeigt, mit seiner Klasse und seinem Text;
    das zweite, spontane Show des Fenstersystems zählt nicht."""

    def __init__(self) -> None:
        super().__init__()
        self.shown: list[str] = []

    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:   # noqa: N802
        if (event.type() == QtCore.QEvent.Type.Show and not event.spontaneous()
                and watched.isWidgetType() and watched.isWindow()):
            text = watched.text() if isinstance(watched, (QtWidgets.QLabel, QtWidgets.QAbstractButton)) else ""
            self.shown.append(f"{watched.metaObject().className()} {text}".strip())
        return False


class NoStrayWindows(unittest.TestCase):
    """Kein Teil einer Seite geht als eigenes Fenster auf.  setVisible(True) an einem
    Widget, das noch in keinem Layout steckt, zeigte es kurz als Fenster auf dem
    Bildschirm (so ging es den Untertiteln der Seiten und den Knöpfen Zurück/Weiter)."""

    def test_opening_a_project_shows_no_other_window(self) -> None:
        from app.window import MainWindow
        app = application()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        project = Project.create(Path(tmp.name) / "p", "Test", "schaltposten")
        watch = WindowsShown()
        app.installEventFilter(watch)
        try:
            window = MainWindow(StubWorkspace([project.folder]))
            self.addCleanup(window.deleteLater)
            self.addCleanup(window.close)
            window.show()
            view = window.open_project(project.folder)
            for step in ("schema", "mapping", "simulation"):
                view.show_step(step, force=True)
            view.show_config()
            window.tabs.setCurrentIndex(0)
        finally:
            app.removeEventFilter(watch)
        # das Hauptfenster auch zweimal: Qt legt es neu an, wenn die 3D-Ansicht dazukommt
        self.assertEqual(set(watch.shown), {"MainWindow"})


if __name__ == "__main__":
    unittest.main()
