"""
Das Aussehen jenseits der Farben: Alles ist eckig, rund bleiben nur die
Schrittnummern, die Chips, die Kippschalter, die Punkte und die Radioknöpfe;
die Knöpfe eines Umschalters stossen eckig aneinander.  Kein Text steht nur in
Grossbuchstaben: Überschriften behalten ihre Schreibweise, und eine Entity aus
der IDS erscheint, wie IFC sie schreibt (IfcActuator), während die IDS selbst
und die Prüfung bei IFCACTUATOR bleiben.  Das gilt auch für den ViewCube, den
Umschalter der Projektion und das Achsenkreuz über der 3D-Ansicht.  Auch Qt
selbst schreibt deutsch, in Schweizer Schreibweise (Ja, Abbrechen,
Schliessen, Kopieren).  Die Tests selbst gehören nicht in die App.  Die Ecken
der Fenster unter Windows prüft test_theme (WindowFrames).

Wie test_gui auf der offscreen-Plattform von Qt.
"""

from __future__ import annotations

import math
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

from common import theme, translation  # noqa: E402
from common.stylesheet import stylesheet  # noqa: E402
from common.variant import find_variants  # noqa: E402
from ifcSimulation import ids  # noqa: E402
from tests.test_contracts import build_ifc  # noqa: E402
from tests.qtapp import StubWorkspace, application  # noqa: E402

ROUND = {"QLabel#stepnumber", "QLabel#chip"}       # was im Stylesheet rund bleibt
RADIUS = re.compile(r"border(?:-(?:top|bottom)-(?:left|right))?-radius\s*:\s*(\d+)")
SHOUTED = re.compile(r"\bIFC[A-Z]{3,}\b")           # eine Entity, wie die IDS sie schreibt


def variant_ids() -> Path | None:
    """Die IDS der Variante schaltposten, oder None, wenn sie nicht auf der Platte liegt."""
    variant = next((v for v in find_variants() if v.id == "schaltposten"), None)
    return variant.file("simulation", "ids") if variant is not None else None


def headings(widget: QtWidgets.QWidget) -> list[str]:
    """Die Texte aller Zwischenüberschriften in einem Widget."""
    return [label.text() for label in widget.findChildren(QtWidgets.QLabel, "heading")]


def rounded_selectors(sheet: str) -> set[str]:
    """Die Selektoren jeder Regel des Stylesheets, die eine Ecke rundet."""
    found: set[str] = set()
    for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", sheet):
        if any(int(value) > 0 for value in RADIUS.findall(body)):
            found.update(s.strip() for s in selectors.split(","))
    return found


def paint_navigation(ortho: bool = False, lit: tuple | None = None):
    """Würfel, Umschalter und Achsenkreuz in der Anfangsstellung der 3D-Ansicht,
    gemalt wie von Viewer3D, auf durchsichtigem Grund von 400 x 300 Pixeln; dazu
    die Navigation, die sie gemalt hat (ohne OpenGL)."""
    from ifcSimulation.gui.navigation import Navigation
    nav = Navigation(400, 300, math.radians(-55.0), math.radians(28.0), ortho)
    image = QtGui.QImage(400, 300, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(0)
    painter = QtGui.QPainter(image)
    painter.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing
                           | QtGui.QPainter.RenderHint.TextAntialiasing)
    try:
        nav.paint(painter, QtGui.QFont(), lit)
    finally:
        painter.end()
    return nav, image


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

    def test_a_segmented_switch_is_joined_and_square(self) -> None:
        """Die Knöpfe eines Umschalters stossen aneinander, getrennt von einer Fuge
        von einem Pixel; der gewählte ist ringsum umrandet, bis in die Ecken, und
        unter der Maus ebenso.  Gesperrt bleibt nur der gewählte umrandet, gedämpft."""
        from common.widgets import SegmentedSwitch
        switch = SegmentedSwitch([("a", "Probelauf"), ("b", "Schreiben"), ("c", "Drittens")], "b")
        switch.show()
        first, chosen, last = (switch.buttons[key].geometry() for key in "abc")
        self.assertEqual((first.left(), chosen.left(), last.left()),
                         (1, first.right() + 2, chosen.right() + 2), "one pixel between, nothing more")
        self.assertEqual(switch.width(), last.right() + 2)

        def rings(image: QtGui.QImage, rect: QtCore.QRect) -> set[str]:
            corners = [(rect.left() - 1, rect.top() - 1), (rect.right() + 1, rect.top() - 1),
                       (rect.left() - 1, rect.bottom() + 1), (rect.right() + 1, rect.bottom() + 1)]
            return {image.pixelColor(x, y).name() for x, y in corners}
        colours = theme.COLOURS
        image = switch.grab().toImage()
        self.assertEqual(rings(image, chosen), {colours["accent"]})
        self.assertEqual(rings(image, first) - {colours["accent"]}, {colours["border"]},
                         "the outer corners in the border colour")
        switch.buttons["c"].setAttribute(QtCore.Qt.WidgetAttribute.WA_UnderMouse, True)
        self.assertEqual(rings(switch.grab().toImage(), last), {colours["accent"]}, "under the mouse")
        switch.setEnabled(False)
        image = switch.grab().toImage()
        self.assertEqual(rings(image, chosen), {colours["muted"]})
        self.assertEqual(rings(image, last) - {colours["muted"]}, {colours["border"]})
        switch.close()

    def test_tree_swatches_are_square(self) -> None:
        from ifcSimulation.gui.tree import StructureTree
        image = StructureTree()._icon("#d64541", 1.0).pixmap(10, 10).toImage()
        self.assertEqual(image.pixelColor(0, 0).alpha(), 255, "a filled corner")

    def test_the_view_cube_and_its_switch_are_square(self) -> None:
        """Über der 3D-Ansicht rundet nichts eine Ecke: Der Umschalter der Projektion
        ist ein Rechteck, auch mit dem Rand unter dem Mauszeiger, der Würfel ein Vieleck."""
        with mock.patch.object(QtGui.QPainter, "drawRoundedRect") as rounded, \
                mock.patch.object(QtGui.QPainter, "drawEllipse") as ellipse:
            nav, image = paint_navigation(lit=("toggle", None))
        self.assertEqual((rounded.call_count, ellipse.call_count), (0, 0))
        corner = nav.toggle.topLeft().toPoint()
        # Ein Strich von 1 Pixel deckt das Eckpixel nicht ganz; gerundet bliebe es leer
        self.assertGreater(image.pixelColor(corner).alpha(), 128, "a drawn corner, not a round one")
        self.assertEqual(image.pixelColor(corner.x() - 1, corner.y() - 1).alpha(), 0)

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


class NormalCase(unittest.TestCase):
    """Überschriften behalten ihre Schreibweise; was sie als Überschrift zeigt,
    ist das Stylesheet, nicht Grossbuchstaben."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = application()

    def test_heading_keeps_the_case(self) -> None:
        from common.widgets import heading
        label = heading("Arbeitsstände")
        self.assertEqual((label.text(), label.objectName()), ("Arbeitsstände", "heading"))
        rule = re.search(r"QLabel#heading\s*\{([^}]*)\}", self.app.styleSheet()).group(1)
        self.assertIn("font-weight: 600", rule)
        self.assertNotIn("letter-spacing", rule)

    def test_pages_and_panels_write_headings_in_normal_case(self) -> None:
        from app.projectview import ProjectView
        from app.config import variants
        from app.project import Project
        from app.startpage import StartPage
        from ifcSimulation.gui.panel import SimulationPanel
        with tempfile.TemporaryDirectory() as folder:
            project = Project.create(Path(folder) / "p", "Test", "schaltposten")
            view = ProjectView(project, variants.resolve_variant(project))
            texts = headings(view) + headings(StartPage(StubWorkspace([]))) + headings(SimulationPanel())
        for word in ("Projekt", "Schritte", "Arbeitsstände", "Projekte", "Ansicht", "Schaltgeräte",
                     "Sektoren", "Prüfung", "Struktur", "Auswahl"):
            self.assertIn(word, texts)
        self.assertEqual([t for t in texts if t == t.upper()], [])

    def test_the_flow_diagram_names_its_rows_in_normal_case(self) -> None:
        from app.flow import ROW_NAMES
        from app.startpage import StartPage
        page = StartPage(StubWorkspace([]))
        page.resize(1200, 700)
        with mock.patch.object(QtGui.QPainter, "drawText") as draw:
            page.flow.grab()
        drawn = {c.args[-1] for c in draw.call_args_list if c.args and isinstance(c.args[-1], str)}
        self.assertTrue(set(ROW_NAMES) <= drawn, drawn)
        self.assertFalse({name.upper() for name in ROW_NAMES} & drawn)
        detail = page.flow.open_detail("step:mapping")
        self.assertEqual(detail.kind.text(), "Schritt")
        detail.close()

    def test_the_view_cube_names_its_faces_in_normal_case(self) -> None:
        """Die Flächen heissen Oben, Vorne, Rechts und so fort, der Umschalter zeigt
        Persp oder Ortho, das Achsenkreuz x, y und z.  Die Namen der Flächen sind
        Umrisse: Unter der schrägen Abbildung auf eine Fläche setzte drawText die
        Buchstaben ungleichmässig."""
        from ifcSimulation.gui.viewcube import FACES
        self.assertEqual(set(FACES), {"Oben", "Unten", "Vorne", "Hinten", "Links", "Rechts"})
        written, outlined = [], []

        def draw_text(painter, *args) -> None:
            written.append((args[-1], painter.transform().isIdentity()))

        def add_text(_path, *args) -> None:
            outlined.append(args[-1])
        with mock.patch.object(QtGui.QPainter, "drawText", draw_text), \
                mock.patch.object(QtGui.QPainterPath, "addText", add_text):
            paint_navigation(ortho=False)
            paint_navigation(ortho=True)
        drawn = {text for text, _ in written} | set(outlined)
        self.assertTrue({"Oben", "Vorne", "Rechts", "Persp", "Ortho", "x", "y", "z"} <= drawn, drawn)
        self.assertEqual({text for text in drawn if text == text.upper()}, set())
        self.assertTrue({"Oben", "Vorne", "Rechts"} <= set(outlined), outlined)
        self.assertEqual([text for text, plain in written if not plain], [], "no drawText on a face")

    def test_the_triad_names_stand_over_the_axes(self) -> None:
        """Das Achsenkreuz zeichnet zuerst die drei Achsen als Pfeile, die hinterste
        zuerst, je ein Strich und eine Spitze in der Farbe der Achse, dann ihre Namen
        in derselben Folge; so verdeckt keine Achse einen Namen.  Die Mitte der Tinte
        jedes Namens liegt, wo Navigation.triad_labels ihn hinsetzt, nicht die Mitte
        seiner Zeile: Sonst stünde er zwei bis drei Pixel zu tief."""
        from ifcSimulation.gui.navigation import AXES
        drawn: list[tuple[str, QtCore.QPointF | None]] = []
        colours = {colour: name for name, _, colour in AXES}
        real_polygon = QtGui.QPainter.drawPolygon

        def draw_line(_painter, *_args) -> None:
            drawn.append(("line", None))

        def draw_polygon(painter, polygon, *args) -> None:
            name = colours.get(painter.brush().color().name())
            if name is not None and len(polygon) == 3:
                drawn.append(("head", None))
            real_polygon(painter, polygon, *args)

        def draw_text(painter, *args) -> None:
            if args[-1] in ("x", "y", "z"):
                ink = QtGui.QFontMetricsF(painter.font()).tightBoundingRect(args[-1])
                drawn.append((args[-1], args[0] + ink.center()))
        with mock.patch.object(QtGui.QPainter, "drawLine", draw_line), \
                mock.patch.object(QtGui.QPainter, "drawPolygon", draw_polygon), \
                mock.patch.object(QtGui.QPainter, "drawText", draw_text):
            nav, _ = paint_navigation()
        # Von rechts vorne oben her liegt y am weitesten hinten, x am weitesten vorne
        self.assertEqual([kind for kind, _ in drawn], ["line", "head"] * 3 + ["y", "z", "x"])
        spots = nav.triad_labels()
        for name, centre in drawn[6:]:
            self.assertAlmostEqual(centre.x(), spots[name].x(), places=6)
            self.assertAlmostEqual(centre.y(), spots[name].y(), places=6)

    def test_the_inspector_groups_in_normal_case(self) -> None:
        from ifcSimulation.gui.panel import SimulationPanel
        with tempfile.TemporaryDirectory() as folder:
            ifc = Path(folder) / "mini_fdk.ifc"
            build_ifc(ifc)
            panel = SimulationPanel()
            self.assertTrue(panel.load_ifc(ifc))
        panel.select(panel.index.by_name["S_1"]["gid"])
        html = panel.inspector.label.text()
        self.assertIn("Aus dem IFC", html)
        self.assertIn("Aus Simulation und Bedienung", html)
        self.assertNotIn("AUS DEM IFC", html)
        self.assertIn("IfcSwitchingDevice", html)


def button_texts(widget: QtWidgets.QWidget) -> list[str]:
    """Die Texte aller Knöpfe in einem Widget, es selbst eingeschlossen."""
    buttons = widget.findChildren(QtWidgets.QAbstractButton)
    if isinstance(widget, QtWidgets.QAbstractButton):
        buttons.append(widget)
    return [button.text() for button in buttons]


class NoEllipsisOnButtons(unittest.TestCase):
    """Kein Knopf endet auf «…» oder «...»: nicht auf der Startseite, nicht in der
    Projektansicht mit allen drei Schritten und der Seite Konfiguration, nicht in den
    drei eigenständigen Fenstern, in der Suchleiste der Hilfe und in den Dialogen,
    auch nicht, wo ein Knopf seinen Text erst später bekommt (Kopie der IDS, Andocken
    der Logiktabelle, Schritt 2 auf «Schreiben»).  Das Fenster der Hilfe braucht
    QtWebEngine, es prüft test_help.  Ein Eintrag im Menü, der einen Dialog öffnet,
    behält «…», wie unter Windows üblich."""

    ELLIPSIS = ("…", "...")

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = application()

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.seen: dict[str, list[str]] = {}
        self.made: list[QtWidgets.QWidget] = []
        self.addCleanup(self.discard)

    def walk(self, where: str, widget: QtWidgets.QWidget) -> None:
        """Merkt sich die Texte aller Knöpfe eines Widgets unter where."""
        self.seen[where] = button_texts(widget)
        if widget.parentWidget() is None:
            self.made.append(widget)

    def discard(self) -> None:
        """Schliesst und löscht, was der Test gebaut hat, samt den Dialogen darin."""
        for widget in self.made:
            widget.hide()
            widget.deleteLater()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)

    def test_no_button_ends_in_an_ellipsis(self) -> None:
        from app.config import variants
        from app.dialogs import CleanupSnapshotsDialog, NewProjectDialog, PublishVariantDialog, SnapshotNameDialog
        from app.help.findbar import FindBar
        from app.history import list_snapshots, take_snapshot
        from app.project import Project
        from app.projectview import ProjectView
        from app.startpage import StartPage
        from app.window import MainWindow
        from dxfSchema.gui import window as schema_window
        from fdkMapping.gui import window as mapping_window
        from ifcSimulation.gui import window as simulation_window
        from ifcSimulation.gui.dialogs import IdsReportDialog, IdsRulesDialog
        from ifcSimulation.gui.logictable import LogicTable, LogicTableWindow
        project = Project.create(Path(self.tmp.name) / "p", "Test", "schaltposten")
        take_snapshot(project, "von Hand")

        start = StartPage(StubWorkspace([project.folder]))
        start.refresh()
        self.walk("start page", start)
        self.walk("flow detail", start.flow.open_detail("step:mapping"))
        window = MainWindow(StubWorkspace([]))
        self.walk("main window", window)
        view = ProjectView(project, variants.resolve_variant(project))
        simulation = view.pages["simulation"]
        ifc = Path(self.tmp.name) / "mini_fdk.ifc"
        build_ifc(ifc)
        self.assertTrue(simulation.panel.load_ifc(ifc), "with a model, step 3 lists its switches")
        self.walk("project view with steps and configuration", view)
        mapping = view.pages["mapping"].panel
        mapping.set_dry_run(False)
        self.walk("step 2 on Schreiben", mapping)
        simulation.edit_ids()
        self.walk("IDS of step 3", simulation.ids_editor)

        with mock.patch.object(schema_window, "newest_dxf", return_value=None), \
                mock.patch.object(schema_window, "newest_ifc", return_value=None), \
                mock.patch.object(mapping_window, "newest", return_value=None), \
                mock.patch.object(simulation_window, "newest_model", return_value=None):
            self.walk("dxfSchema window", schema_window.MainWindow())
            self.walk("fdkMapping window", mapping_window.MainWindow())
            standalone = simulation_window.MainWindow()
        self.walk("ifcSimulation window", standalone)
        if standalone.ids_field.text():
            standalone._edit_ids()
            self.walk("IDS of the ifcSimulation window", standalone.ids_editor)

        found = [v for v in find_variants() if v.id == "schaltposten"]
        self.walk("new project", NewProjectDialog(None, found))
        self.walk("publish", PublishVariantDialog(None, "Test"))
        self.walk("snapshot name", SnapshotNameDialog(None))
        self.walk("cleanup", CleanupSnapshotsDialog(None, list_snapshots(project)))
        captured: list[QtWidgets.QDialog] = []

        def reject(dialog) -> int:
            captured.append(dialog)
            return int(QtWidgets.QDialog.DialogCode.Rejected)
        with mock.patch.object(QtWidgets.QDialog, "exec", reject):
            self.assertIs(schema_window.ask_template(None, Path(self.tmp.name), Path(self.tmp.name) / "plant.yaml",
                                                     False), False)
        self.walk("plant.yaml export", captured[0])
        path = variant_ids()
        if path is not None:
            parsed = ids.parse_ids(path.read_text(encoding="utf-8"), path.stem)
            self.walk("IDS rules", IdsRulesDialog(None, parsed, lambda: None, lambda: None))
        result = ids.IdsResult(title="IDS", description=None, entities=1, total=1, failed=0, specs=[])
        self.walk("IDS report", IdsReportDialog(None, result, "mini", None, "IFC4X3_ADD2"))
        table = LogicTable()
        for docked in (False, True):
            table.set_docked(docked)
            self.walk(f"logic table docked={docked}", table)
        holder = LogicTableWindow()
        holder.hold(table)
        self.walk("logic table window", holder)
        self.walk("find bar of the help", FindBar())

        texts = [text for found in self.seen.values() for text in found]
        self.assertGreater(len(texts), 80, "the walk reached the buttons")
        self.assertTrue({"Neues Projekt", "Ordner öffnen", "Projekt löschen", "IFC öffnen", "model.json öffnen",
                         "Wählen", "Neu", "Bearbeiten", "Sichern", "Bereinigen", "Als neue Vorgabe ablegen",
                         "Regeln anzeigen", "Logiktabelle", "plant.yaml exportieren", "Prüfbericht speichern",
                         "Ansicht als Bild", "Ins Projekt kopieren und bearbeiten", "Probelauf", "Schreiben",
                         "Probelauf starten", "Ausführen und schreiben", "Weiter", "Zurück"} <= set(texts))
        if path is not None:
            self.assertIn("Kopie speichern", self.seen["IDS of the ifcSimulation window"])
        dotted = {where: [t for t in found if t.rstrip().endswith(self.ELLIPSIS)] for where, found in self.seen.items()}
        self.assertEqual({where: found for where, found in dotted.items() if found}, {})
        entries = [action.text() for action in window.menuBar().actions()[0].menu().actions()]
        self.assertIn("&Neues Projekt …", entries, "a menu entry that opens a dialog keeps it")
        self.assertIn("Projekt &öffnen …", entries)


class EntitySpelling(unittest.TestCase):
    """ids.ifc_spelling: die eine Stelle, die eine Entity der IDS für die Anzeige
    so schreibt, wie IFC sie schreibt."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = application()

    def test_known_unknown_and_already_spelled_names(self) -> None:
        spell = ids.ifc_spelling
        self.assertEqual(spell("IFCACTUATOR"), "IfcActuator")
        self.assertEqual(spell("IFCBUILDINGELEMENTPROXY"), "IfcBuildingElementProxy")
        self.assertEqual(spell("IFCBOOLEAN"), "IfcBoolean", "a type of the schema, too")
        self.assertEqual(spell("IFCNOSUCHENTITY"), "IFCNOSUCHENTITY", "unknown stays")
        self.assertEqual(spell("IfcActuator"), "IfcActuator", "already as IFC writes it")
        for kept in ("IFC4X3_ADD2", "OBJ_FS_[0-9]+", "SWITCHDISCONNECTOR", "IFC-Klasse, IFC4.3", "", "GUID"):
            self.assertEqual(spell(kept), kept)
        self.assertEqual(spell("Entity ist IfcBuildingElementProxy, erwartet „IFCACTUATOR“"),
                         "Entity ist IfcBuildingElementProxy, erwartet „IfcActuator“")

    def test_the_schema_named_comes_first(self) -> None:
        spell = ids.ifc_spelling
        self.assertEqual(spell("IFCELECTRICDISTRIBUTIONPOINT", "IFC2X3"), "IfcElectricDistributionPoint")
        self.assertEqual(spell("IFCELECTRICDISTRIBUTIONPOINT"), "IFCELECTRICDISTRIBUTIONPOINT",
                         "not in IFC4X3_ADD2")
        self.assertEqual(spell("IFCSPATIALZONE", "IFC2X3"), "IfcSpatialZone", "then IFC4X3_ADD2")
        self.assertEqual(spell("IFCACTUATOR", "IFC9"), "IfcActuator", "an unknown schema falls back")

    def test_without_ifcopenshell_the_text_stays(self) -> None:
        ids._spelled.cache_clear()
        try:
            with mock.patch.dict(sys.modules, {"ifcopenshell": None}):
                self.assertEqual(ids.ifc_spelling("IFCACTUATOR"), "IFCACTUATOR")
        finally:
            ids._spelled.cache_clear()

    def test_the_rules_dialog_shows_ifc_spelling_and_the_ids_keeps_capitals(self) -> None:
        from ifcSimulation.gui.dialogs import IdsRulesDialog
        path = variant_ids()
        if path is None:
            self.skipTest("no schaltposten variant on disk")
        text = path.read_text(encoding="utf-8")
        parsed = ids.parse_ids(text, path.stem)
        self.assertEqual(parsed.schema, "IFC4X3_ADD2")
        dialog = IdsRulesDialog(None, parsed, None)
        chips = {label.text() for label in dialog.findChildren(QtWidgets.QLabel, "chip")}
        self.assertTrue({"IfcActuator", "IfcSwitchingDevice", "IfcBuildingElementProxy"} <= chips)
        self.assertTrue({"SWITCHDISCONNECTOR", "OBJ_FS_[0-9]+", "required"} <= chips,
                        "PredefinedType values, Pattern and cardinality stay")
        self.assertEqual({c for c in chips if SHOUTED.fullmatch(c)}, set())
        shown = " ".join(label.text() for label in dialog.findChildren(QtWidgets.QLabel))
        self.assertIn("IfcSpatialZone", shown, "the descriptions, too")
        self.assertEqual(SHOUTED.findall(shown), [])
        self.assertTrue({"Applicability", "Requirements"} <= set(headings(dialog)))
        first = parsed.specs[0].applicability[0].facet
        self.assertIn("IFCACTUATOR", first.name.values, "the IDS and the check keep capitals")
        self.assertEqual(path.read_text(encoding="utf-8"), text)
        dialog.close()

    def test_the_report_spells_the_reasons_and_the_result_keeps_them(self) -> None:
        from ifcSimulation.gui.dialogs import IdsReportDialog
        reason = "Entity ist IfcBuildingElementProxy, erwartet „IFCSWITCHINGDEVICE“"
        result = ids.IdsResult(
            title="IDS", description=None, entities=1, total=1, failed=1,
            specs=[ids.SpecResult(name="Leistungsschalter", description=None, instructions=None,
                                  status="fail", applicable=1, passed=0, note=None,
                                  failures=[{"gid": "g", "name": "S_1", "reason": reason}])])
        dialog = IdsReportDialog(None, result, "mini", None, "IFC4X3_ADD2")
        tree = dialog.findChild(QtWidgets.QTreeWidget)
        self.assertEqual(tree.topLevelItem(0).child(0).text(0),
                         "S_1: Entity ist IfcBuildingElementProxy, erwartet „IfcSwitchingDevice“")
        self.assertEqual(result.specs[0].failures[0]["reason"], reason)
        self.assertIn("IFCSWITCHINGDEVICE", ids.result_markdown(result, "mini"),
                      "pruefbericht.md and pruefung.json stay as the check wrote them")
        dialog.close()


class EvenButtons(unittest.TestCase):
    """Knöpfe in einer Zeile stehen gleich hoch, auch wenn einer der Hauptknopf ist."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = application()

    def test_the_buttons_of_the_check_card_are_equally_high(self) -> None:
        """Auf der Karte Prüfung: «Prüfung starten» neben «IDS», danach «Bericht» neben
        «IDS» und «Erneut prüfen»; der blaue Knopf ist so hoch wie die anderen.  Ein
        Hauptknopf neben normalen Knöpfen ist es ebenso."""
        from ifcSimulation import ids
        from ifcSimulation.gui.controls import CheckCard
        path = variant_ids()
        if path is None:
            self.skipTest("the IDS of the variant is not on disk")
        parsed = ids.parse_ids(path.read_text(encoding="utf-8"), path.stem)
        result = ids.IdsResult(title="IDS", description=None, entities=1, total=2, failed=1, specs=[])
        card = CheckCard()
        for shown, names in ((None, ["Prüfung starten", "IDS"]), (result, ["Bericht", "IDS", "Erneut prüfen"])):
            card.render(parsed, shown, True, None)
            QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
            buttons = card.findChildren(QtWidgets.QPushButton)
            self.assertEqual([b.text() for b in buttons], names)
            self.assertEqual(buttons[0].objectName(), "run")
            heights = {b.text(): b.sizeHint().height() for b in buttons}
            self.assertEqual(len(set(heights.values())), 1, heights)
        run, plain = QtWidgets.QPushButton("Weiter"), QtWidgets.QPushButton("Zurück")
        run.setObjectName("run")
        self.assertEqual(run.sizeHint().height(), plain.sizeHint().height())


class QtSpeaksGerman(unittest.TestCase):
    """common.translation: Qt schreibt seine eigenen Texte deutsch, die
    Standardknöpfe und die Kontextmenüs der Textfelder, mit ss statt ß, und
    ebenso QtWebEngine, die Ansicht der Hilfe.  Was die Übersetzung nicht kennt,
    bleibt englisch; fehlen die Dateien, bleibt alles englisch, ohne Fehler.
    Jeder Test nimmt die Übersetzungen wieder heraus, damit die anderen Qt sehen,
    wie es ohne sie ist."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = application()

    def tearDown(self) -> None:
        for translator in translation._installed:
            self.app.removeTranslator(translator)
            translator.deleteLater()
        translation._installed.clear()

    @staticmethod
    def words(buttons) -> set[str]:
        """Die Texte von Knöpfen oder Menüeinträgen, ohne Kürzel und Tastenkombination."""
        return {b.text().replace("&", "").split("\t")[0] for b in buttons if b.text()}

    def catalogue(self, name: str) -> None:
        """Überspringt den Test, wenn Qt die Übersetzung name hier nicht mitbringt."""
        if not (Path(translation.translations_folder()) / f"{name}.qm").is_file():
            self.skipTest(f"Qt brings no {name}.qm here")

    def test_standard_buttons_and_menus_read_german(self) -> None:
        self.catalogue("qtbase_de")
        self.assertTrue(translation.install_translations(self.app))
        installed = len(translation._installed)
        self.assertTrue(translation.install_translations(self.app), "a second call is fine")
        self.assertEqual(len(translation._installed), installed, "and installs nothing twice")
        asked = QtWidgets.QMessageBox.StandardButton
        box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Question, "plant.yaml geändert",
                                    "Jetzt speichern?", asked.Yes | asked.No | asked.Cancel)
        self.assertEqual(self.words(box.buttons()), {"Ja", "Nein", "Abbrechen"})
        offered = QtWidgets.QDialogButtonBox.StandardButton
        row = QtWidgets.QDialogButtonBox(offered.Ok | offered.Save | offered.Discard | offered.Close)
        self.assertEqual(self.words(row.buttons()), {"OK", "Speichern", "Verwerfen", "Schliessen"},
                         "Swiss spelling, no sharp s")
        field = QtWidgets.QLineEdit("SBB-CFF-FFS_LO.Bezeichnung")
        menu = field.createStandardContextMenu()
        self.assertTrue({"Kopieren", "Einfügen", "Alles auswählen"} <= self.words(menu.actions()))
        self.assertEqual(QtCore.QCoreApplication.translate("NoSuchContext", "Stays as it is"),
                         "Stays as it is", "unknown to the translation: English, not empty")
        for widget in (box, row, field):
            widget.deleteLater()

    def test_the_web_view_of_the_help_reads_german_too(self) -> None:
        """Die Texte, die QtWebEngine selbst schreibt, hier über ihren Kontext
        nachgeschlagen: Die Sammlung lädt QtWebEngine nie."""
        for name in translation.CATALOGUES:
            self.catalogue(name)
        self.assertTrue(translation.install_translations(self.app))
        self.assertEqual(len(translation._installed), len(translation.CATALOGUES), "one translator per file")
        for source, german in (("Back", "Zurück"), ("Copy", "Kopieren"), ("Select all", "Alles auswählen")):
            self.assertEqual(QtCore.QCoreApplication.translate("RenderViewContextMenuQt", source), german)

    def test_without_the_file_qt_stays_english(self) -> None:
        with tempfile.TemporaryDirectory() as empty, \
                mock.patch.object(translation, "translations_folder", return_value=empty):
            self.assertFalse(translation.install_translations(self.app))
        self.assertEqual(translation._installed, [])
        asked = QtWidgets.QMessageBox.StandardButton
        box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Question, "Frage", "Text", asked.Yes)
        self.assertEqual(self.words(box.buttons()), {"Yes"})
        box.deleteLater()


class NoTestsInTheApp(unittest.TestCase):
    """Die Tests gehören in die Entwicklung: Die App hat kein Menü «Tests» und kein
    Testfenster mehr, die Sammlung läuft mit python -m unittest discover."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = application()

    def test_the_menu_bar_has_no_tests_menu(self) -> None:
        from app.window import MainWindow
        window = MainWindow(StubWorkspace([]))
        menus = [action.menu() for action in window.menuBar().actions()]
        self.assertEqual([menu.title() for menu in menus], ["&Projekt", "&Hilfe"])
        shortcuts = [action.shortcut().toString() for menu in menus for action in menu.actions()]
        self.assertNotIn("Ctrl+T", shortcuts)
        self.assertFalse(hasattr(window, "show_tests"))

    def test_nothing_imports_the_tests_window_or_the_runner(self) -> None:
        import importlib.util
        for name in ("app.testswindow", "tests.runner"):
            self.assertIsNone(importlib.util.find_spec(name), name)
        here = Path(__file__).resolve()
        for path in here.parents[1].rglob("*.py"):
            if path != here:
                text = path.read_text(encoding="utf-8")
                self.assertNotIn("testswindow", text, path)
                self.assertNotIn("tests.runner", text, path)


if __name__ == "__main__":
    unittest.main()
