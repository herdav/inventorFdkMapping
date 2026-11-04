"""
Die beiden Themes und der Wechsel zur Laufzeit: Beide Paletten nennen dieselben
Farben, ein Wechsel schreibt in dieselben dicts, set_theme merkt sich die Wahl
und meldet sie, und was schon gezeichnet ist, folgt: Berichtszeilen, Labels mit
einer Stufe, getönte Einträge, die Zeichenfläche und die Texte von Schritt 1,
Balken und Umschalter des Probelaufs in Schritt 2, der Inspektor von Schritt 3,
die 3D-Ansicht mit ViewCube, Umschalter und Achsenkreuz, der Schalter des Themes.
Ein Wechsel färbt nur um: Die Logiktabelle bleibt, wohin sie gerollt ist.  Auf
dem weissen Grund bleibt sichtbar, was auf dem dunklen ohnehin auffällt: der
Menüeintrag unter der Maus, die Trennlinien, der Rand eines blassen
Farbquadrats; wo sich zwei Bildlaufleisten treffen, steht kein Kästchen.  Die
Wahl landet in einer INI-Datei der Tests, nie in den Einstellungen des
Benutzers, und ihr Ordner verschwindet mit dem Test.  Die Rahmen unter Windows
(Titelleiste nach Theme, eckige Ecken) werfen nie einen Fehler, auch ohne DWM,
unter Windows 10 oder ausserhalb von Windows.

Wie test_gui auf der offscreen-Plattform von Qt; jeder Test endet im dunklen Theme
und ohne offene Fenster, denn ein Wechsel poliert jedes Widget neu, auch die
liegengebliebenen früherer Tests.
"""

from __future__ import annotations

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

from common import theme, winframe  # noqa: E402
from tests.test_contracts import build_ifc  # noqa: E402
from tests.qtapp import StubWorkspace, application  # noqa: E402

DARK, LIGHT = theme.PALETTES["dark"], theme.PALETTES["light"]
FIXTURES = Path(__file__).resolve().parent / "fixtures"


def text_colour(widget: QtWidgets.QWidget) -> str:
    """Die Textfarbe, die das Stylesheet einem Widget gibt."""
    widget.ensurePolished()
    return widget.palette().color(widget.foregroundRole()).name()


def chosen(name: str, seconds: float = 2.0) -> bool:
    """Lässt die Ereignisse laufen, bis das Theme name gilt, höchstens seconds lang:
    Der Schalter des Themes wechselt erst, wenn sein Knopf geglitten ist."""
    end = time.perf_counter() + seconds
    while theme.current_theme() != name and time.perf_counter() < end:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.ProcessEventsFlag.AllEvents, 20)
    return theme.current_theme() == name


def discard_windows(app: QtWidgets.QApplication) -> None:
    """Löscht jedes Fenster, das noch da ist, samt seinen Widgets."""
    for widget in app.topLevelWidgets():
        widget.deleteLater()
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)


def contrast(a: QtGui.QColor, b: QtGui.QColor) -> float:
    """Das Kontrastverhältnis zweier Farben nach WCAG, von 1 bis 21."""
    def luminance(colour: QtGui.QColor) -> float:
        channels = [value / 255 for value in (colour.red(), colour.green(), colour.blue())]
        red, green, blue = (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
        return 0.2126 * red + 0.7152 * green + 0.0722 * blue
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def log_colours(log: QtWidgets.QPlainTextEdit) -> dict[str, str]:
    """Jede Zeile eines Berichtsbereichs mit ihrer Farbe, ohne Präfix."""
    out = {}
    block = log.document().begin()
    while block.isValid():
        fragments = block.begin()
        while not fragments.atEnd():
            fragment = fragments.fragment()
            if fragment.text().strip():
                out[fragment.text().strip(" .!x")] = fragment.charFormat().foreground().color().name()
            fragments += 1
        block = block.next()
    return out


class Themes(unittest.TestCase):

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = application()
        discard_windows(cls.app)

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.settings = QtCore.QSettings(str(Path(self.tmp.name) / "settings.ini"),
                                         QtCore.QSettings.Format.IniFormat)
        patcher = mock.patch.object(theme, "theme_settings", return_value=self.settings)
        patcher.start()
        self.addCleanup(patcher.stop)
        theme.apply_theme(self.app, "dark")

    def tearDown(self) -> None:
        theme.set_theme("dark")
        discard_windows(self.app)
        # Erst schreiben, dann den Ordner löschen: Sonst schriebe QSettings später und
        # legte ihn unter %TEMP% wieder an
        self.settings.sync()
        self.tmp.cleanup()

    def test_both_palettes_name_the_same_colours(self) -> None:
        self.assertEqual(theme.DEFAULT_THEME, "dark")
        self.assertEqual(set(theme.THEMES), set(theme.PALETTES))
        self.assertEqual(set(DARK), set(LIGHT))
        for name, palette in theme.PALETTES.items():
            for key, value in palette.items():
                self.assertTrue(QtGui.QColor(value).isValid(), f"{name}.{key} = {value}")
        self.assertTrue(set(theme.TEXT_TONES) <= set(DARK))
        self.assertTrue(set(theme.STATUS_TONES.values()) <= set(DARK))

    def test_a_switch_writes_into_the_same_dicts(self) -> None:
        from app.flow import COLOURS as imported_early
        colours, status = theme.COLOURS, theme.STATUS_COLOURS
        self.assertEqual(theme.apply_theme(self.app, "light"), "light")
        self.assertIs(theme.COLOURS, colours)
        self.assertIs(theme.STATUS_COLOURS, status)
        self.assertIs(imported_early, colours, "an import from before the switch sees the new colours")
        self.assertEqual(colours, LIGHT)
        self.assertEqual(status["missing"], LIGHT["missing"])
        self.assertEqual(status["edit"], LIGHT["accent"])
        self.assertEqual(theme.current_theme(), "light")
        roles = QtGui.QPalette.ColorRole
        self.assertEqual(self.app.palette().color(roles.Window).name(), LIGHT["window"])
        self.assertEqual(self.app.palette().color(roles.HighlightedText).name(), LIGHT["on_accent"])
        self.assertIn(LIGHT["accent"], self.app.styleSheet())
        with self.assertRaises(ValueError):
            theme.apply_theme(self.app, "pink")
        self.assertEqual(theme.current_theme(), "light")

    def test_set_theme_saves_the_choice_and_tells_once(self) -> None:
        heard: list[str] = []

        def hear(name: str) -> None:
            heard.append(name)
        theme.notifier.changed.connect(hear)
        try:
            theme.set_theme("light")
            theme.set_theme("light")                    # das geltende noch einmal: nichts
        finally:
            theme.notifier.changed.disconnect(hear)
        self.assertEqual(heard, ["light"])
        self.assertEqual(self.settings.value("theme"), "light")
        self.assertEqual(theme.saved_theme(), "light")
        theme.apply_theme(self.app, "dark")
        self.assertEqual(theme.apply_theme(self.app), "light", "None takes the saved choice")
        self.settings.setValue("theme", "purple")
        self.assertEqual(theme.saved_theme(), "dark", "an unknown value falls back to the default")

    def test_a_deleted_widget_leaves_no_connection(self) -> None:
        from dxfSchema.gui.canvas import SchemaView
        signal = QtCore.SIGNAL("changed(QString)")
        before = theme.notifier.receivers(signal)
        view = SchemaView()
        self.assertEqual(theme.notifier.receivers(signal), before + 1)
        view.deleteLater()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
        self.assertEqual(theme.notifier.receivers(signal), before, "the connection ends with the widget")
        theme.set_theme("light")

    def test_a_report_written_dark_turns_light(self) -> None:
        log = theme.make_log_pane()
        for level, text in (("step", "geschrieben"), ("note", "beachten"), ("warn", "prüfen"),
                            ("error", "kaputt"), ("info", "Zeile ohne Stufe")):
            theme.append_log(log, level, text)
        theme.append_log(log, "note", "")
        before = log.toPlainText()
        self.assertEqual(log_colours(log)["prüfen"], DARK["warn"])
        theme.set_theme("light")
        colours = log_colours(log)
        self.assertEqual(colours, {"geschrieben": LIGHT["step"], "beachten": LIGHT["note"],
                                   "prüfen": LIGHT["warn"], "kaputt": LIGHT["error"],
                                   "Zeile ohne Stufe": LIGHT["text"]})
        self.assertEqual(log.toPlainText(), before, "the text stays as it was")
        theme.append_log(log, "warn", "danach")
        self.assertEqual(log_colours(log)["danach"], LIGHT["warn"])

    def test_labels_cards_chips_and_items_follow(self) -> None:
        from app.startpage import StartPage
        from app.widgets import ConfigCard, StatusLabel, StepCard
        from common.widgets import chip
        from ifcSimulation.gui.logictable import closed_ground
        status = StatusLabel()
        status.set("Läuft", "warn")
        card = StepCard("mapping", 2)
        card.set_status("done", "erledigt")
        config = ConfigCard()
        config.set_text("eigene Konfiguration", own=True)
        label = chip("required", "step")
        item = QtWidgets.QListWidgetItem("Testanlage")
        theme.tint(item, "done")
        listing = QtWidgets.QListWidget()
        listing.addItem(item)
        divider = StartPage(StubWorkspace([])).findChild(QtWidgets.QFrame, "divider")
        self.assertIsNotNone(divider)
        window = QtGui.QPalette.ColorRole.Window
        self.assertEqual([text_colour(status), text_colour(card.status), text_colour(label)],
                         [DARK["warn"], DARK["step"], DARK["step"]])
        theme.set_theme("light")
        self.assertEqual(text_colour(status), LIGHT["warn"])
        self.assertEqual(text_colour(card.status), LIGHT["step"])
        self.assertEqual(text_colour(card.number), LIGHT["on_accent"], "the number on its circle")
        self.assertEqual(card.number.palette().color(window).name(), LIGHT["step"])
        self.assertEqual(text_colour(config.status), LIGHT["accent"])
        self.assertEqual(text_colour(label), LIGHT["step"])
        self.assertEqual(item.foreground().color().name(), LIGHT["step"])
        divider.ensurePolished()
        self.assertEqual(divider.palette().color(window).name(), LIGHT["border"])
        self.assertLess(closed_ground().lightness(), QtGui.QColor(LIGHT["surface"]).lightness(),
                        "a closed switch stands out from the white table")

    def test_step_two_shows_the_dry_run_in_the_colours_of_the_theme(self) -> None:
        """Der Balken des Probelaufs: links ein Streifen in der Warnfarbe, dahinter ein
        zarter gelber Grund, darauf Text in der normalen Schriftfarbe, gut lesbar.  Der
        Umschalter darüber: Rahmen und Fugen in der Randfarbe, um den gewählten Knopf
        die Akzentfarbe.  Ein Wechsel färbt beides um."""
        from fdkMapping.gui.panel import MappingPanel
        panel = MappingPanel()
        panel.resize(800, 400)
        panel.show()
        bar, switch = panel.dry_run_bar, panel.dry_run_switch
        chosen = switch.buttons["dry_run"].geometry()

        def seen() -> tuple[str, ...]:
            strip = bar.grab().toImage()
            middle = strip.height() // 2
            frame = switch.grab().toImage()
            return (strip.pixelColor(1, middle).name(), strip.pixelColor(strip.width() - 2, middle).name(),
                    text_colour(bar), frame.pixelColor(chosen.left() - 1, chosen.center().y()).name(),
                    frame.pixelColor(frame.width() - 1, chosen.center().y()).name())
        for name, palette in (("dark", DARK), ("light", LIGHT)):
            theme.set_theme(name)
            self.assertEqual(seen(), (palette["warn"], palette["warn_ground"], palette["text"],
                                      palette["accent"], palette["border"]), name)
            self.assertGreater(contrast(QtGui.QColor(palette["text"]), QtGui.QColor(palette["warn_ground"])), 7)
            self.assertGreater(contrast(QtGui.QColor(palette["warn"]), QtGui.QColor(palette["window"])), 3)

    def test_dividers_are_drawn_in_the_border_colour(self) -> None:
        """Die Trennlinien der Startseite und der Projektansicht sind Flächen in der
        Randfarbe; keine malt einen Rahmen in der Textfarbe darüber."""
        from app.config import variants
        from app.project import Project
        from app.projectview import ProjectView
        from app.startpage import StartPage
        theme.set_theme("light")
        with tempfile.TemporaryDirectory() as folder:
            project = Project.create(Path(folder) / "p", "Test", "schaltposten")
            view = ProjectView(project, variants.resolve_variant(project))
        for page in (StartPage(StubWorkspace([])), view):
            page.resize(900, 600)
            page.show()
            divider = page.findChild(QtWidgets.QFrame, "divider")
            image = divider.grab().toImage()
            seen = {image.pixelColor(x, y).name() for x in range(image.width()) for y in range(image.height())}
            self.assertEqual(seen, {LIGHT["border"]}, type(page).__name__)

    def test_the_menu_bar_marks_the_item_under_the_mouse(self) -> None:
        """Der Eintrag der Menüleiste unter der Maus hebt sich im hellen Theme so
        deutlich ab wie im dunklen."""
        from app.window import MainWindow
        window = MainWindow(StubWorkspace([]))
        window.show()
        bar = window.menuBar()
        item = bar.actionGeometry(bar.actions()[0])
        pos = QtCore.QPointF(item.center())
        none = QtCore.Qt.MouseButton.NoButton
        seen = {}
        for name in ("light", "dark"):
            theme.set_theme(name)
            QtWidgets.QApplication.sendEvent(bar, QtGui.QMouseEvent(
                QtCore.QEvent.Type.MouseMove, pos, bar.mapToGlobal(pos), none, none,
                QtCore.Qt.KeyboardModifier.NoModifier))
            marked = bar.grab().toImage().pixelColor(item.left() + 2, item.top() + 2)
            seen[name] = contrast(marked, QtGui.QColor(theme.COLOURS["window"]))
        self.assertGreater(seen["light"], 1.3, seen)
        self.assertGreater(seen["dark"], 1.3, seen)

    def test_the_corner_between_two_scroll_bars_has_no_frame(self) -> None:
        """Wo sich zwei Bildlaufleisten treffen, steht kein gerahmtes Kästchen, auch
        auf dem weissen Grund des hellen Themes nicht."""
        theme.set_theme("light")
        editor = QtWidgets.QPlainTextEdit("\n".join("lang " * 40 for _ in range(60)))
        editor.setLineWrapMode(QtWidgets.QPlainTextEdit.LineWrapMode.NoWrap)
        editor.resize(240, 160)
        editor.show()
        vertical, horizontal = editor.verticalScrollBar(), editor.horizontalScrollBar()
        self.assertTrue(vertical.isVisible() and horizontal.isVisible())
        image = editor.grab().toImage()
        corner = QtCore.QRect(vertical.mapTo(editor, QtCore.QPoint(0, 0)).x(),
                              horizontal.mapTo(editor, QtCore.QPoint(0, 0)).y(),
                              vertical.width(), horizontal.height())
        seen = {image.pixelColor(x, y).name() for x in range(corner.left(), corner.right() + 1)
                for y in range(corner.top(), corner.bottom() + 1)}
        self.assertEqual(seen, {LIGHT["canvas"]})

    def test_a_pale_tree_swatch_keeps_its_edge_on_white(self) -> None:
        """Ein blasses, durchscheinendes Farbquadrat im Strukturbaum (ein Teil ausserhalb
        der Sektoren) hat einen Rand, der sich vom weissen Grund so deutlich abhebt wie
        die Randfarbe des hellen Themes; die Farbe der Linse selbst bleibt."""
        from ifcSimulation.gui.tree import StructureTree
        image = QtGui.QImage(10, 10, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(QtGui.QColor(LIGHT["surface"]))
        painter = QtGui.QPainter(image)
        painter.drawPixmap(0, 0, StructureTree()._icon("#b9bcc0", 0.25).pixmap(10, 10))
        painter.end()
        white = QtGui.QColor(LIGHT["surface"])
        self.assertGreaterEqual(contrast(image.pixelColor(0, 5), white),
                                contrast(QtGui.QColor(LIGHT["border"]), white))
        self.assertLess(contrast(image.pixelColor(5, 5), white), 1.3, "inside it stays pale")

    def test_step_one_redraws_its_drawing_and_texts(self) -> None:
        from dxfSchema.gui.panel import SchemaPanel
        panel = SchemaPanel()
        self.assertTrue(panel.load(FIXTURES / "testanlage.dxf", FIXTURES / "testanlage.edits.json"))

        def label_colours() -> set[str]:
            return {item.brush().color().name() for item in panel.view.scene().items()
                    if isinstance(item, QtWidgets.QGraphicsSimpleTextItem)}
        self.assertIn(DARK["muted"], label_colours())
        theme.set_theme("light")
        self.assertEqual(panel.view.backgroundBrush().color().name(), LIGHT["canvas"])
        colours = label_colours()
        self.assertIn(LIGHT["muted"], colours)
        self.assertNotIn(DARK["muted"], colours)
        self.assertNotIn(DARK["text"], colours)
        self.assertIn(LIGHT["missing"], panel.legend.text())
        self.assertNotIn(DARK["missing"], panel.legend.text())
        self.assertNotIn(DARK["step"], panel.sim_label.text())
        matrix = panel.panel.graph.matrix
        lit = [matrix.item(r, c) for r in range(matrix.rowCount()) for c in range(matrix.columnCount())
               if matrix.item(r, c).text() == "1"]
        self.assertTrue(lit)
        fill = lit[0].background().color()
        self.assertEqual((fill.name(), fill.alpha()), (LIGHT["accent"], 110))

    def test_step_three_rebuilds_inspector_and_tree(self) -> None:
        from ifcSimulation.gui.panel import SimulationPanel
        with tempfile.TemporaryDirectory() as folder:
            ifc = Path(folder) / "mini_fdk.ifc"
            build_ifc(ifc)
            panel = SimulationPanel()
            self.assertTrue(panel.load_ifc(ifc))
        switch = panel.index.by_name["S_1"]["gid"]
        panel.select(switch)
        self.assertIn(DARK["muted"], panel.inspector.label.text())
        theme.set_theme("light")
        html = panel.inspector.label.text()
        self.assertIn(LIGHT["muted"], html)
        self.assertNotIn(DARK["muted"], html)
        item = panel.tree._items[switch][0]
        self.assertEqual(item.foreground(1).color().name(), LIGHT["muted"])
        self.assertEqual(text_colour(panel.hint), LIGHT["warn"])

    def test_a_switch_leaves_the_logic_table_where_it_is(self) -> None:
        """Ein Wechsel färbt nur um: Die Logiktabelle rollt nicht zur markierten Zeile
        zurück, wohin der Benutzer sie auch gerollt hat, eine andere Linse ebenso
        wenig; erst ein bewegter Schalter holt seine Zeile wieder ins Bild."""
        from ifcSimulation.gui.panel import SimulationPanel
        with tempfile.TemporaryDirectory() as folder:
            ifc = Path(folder) / "mini_fdk.ifc"
            build_ifc(ifc)
            panel = SimulationPanel()
            self.assertTrue(panel.load_ifc(ifc))
        panel.show_logic_table()
        table = panel.logic_table
        row = table.current_row()
        switch = panel.index.by_name["S_1"]["gid"]
        with mock.patch.object(table.table, "scrollTo") as scrolled:
            theme.set_theme("light")
            panel.set_lens("objekttyp")
            self.assertEqual((scrolled.call_count, table.current_row()), (0, row))
            panel.toggle(switch, panel.state.get(switch) == "open")          # umlegen
            self.assertGreater(scrolled.call_count, 0, "a moved switch brings its row into view")
        self.assertNotEqual(table.current_row(), row)

    def test_the_3d_view_and_its_navigation_follow(self) -> None:
        """Würfel, Umschalter und Achsenkreuz holen ihre Farben bei jedem Zeichnen aus
        COLOURS, so wie die Szene; ein Wechsel lässt die 3D-Ansicht neu zeichnen."""
        from ifcSimulation.gui.viewer import Viewer3D
        from tests.test_look import paint_navigation
        corner = (1, -1, 1)                       # Rechts-Vorne-Oben, dort steht keine Schrift
        nav, image = paint_navigation(lit=("cube", corner))
        points = [(nav.toggle.topLeft() + QtCore.QPointF(4, 4)).toPoint(),          # Grund des Umschalters
                  QtCore.QPoint(int(nav.toggle.left()), int(nav.toggle.center().y())),   # sein Rand
                  QtCore.QPointF(*nav.cube.centre_of(corner)).toPoint()]           # das Feld unter der Maus

        def seen(picture: QtGui.QImage) -> list[str]:
            return [picture.pixelColor(point).name() for point in points]
        self.assertEqual(seen(image), [DARK["raised"], DARK["border"], DARK["accent"]])
        viewer = Viewer3D()
        repainted: list[QtWidgets.QWidget] = []
        with mock.patch.object(Viewer3D, "update", lambda widget, *args: repainted.append(widget)):
            theme.set_theme("light")
        self.assertIn(viewer, repainted, "the 3D view paints itself anew")
        self.assertEqual(seen(paint_navigation(lit=("cube", corner))[1]),
                         [LIGHT["raised"], LIGHT["border"], LIGHT["accent"]])

    def test_the_switch_beside_the_menus_shows_and_switches_the_theme(self) -> None:
        """Die Menüleiste hat nur noch Projekt und Hilfe; knapp rechts davon, mittig in
        der Zeile, steht der Schalter: «Hell», ein Kippschalter, «Dunkel».  Eingeschaltet
        heisst Dunkel, das Wort des geltenden Themes steht in der Textfarbe, das andere
        gedämpft.  Ein Klick auf den Schalter oder ein Wort wechselt, sobald der Knopf
        geglitten ist, und merkt sich die Wahl; ein Wechsel von anderswo stellt den
        Schalter nur nach.  Grund und Linie unter der Zeile reichen in beiden Themes
        über die ganze Breite."""
        from PySide6.QtTest import QTest
        from app.widgets import MenuRow, ThemeSwitch
        from app.window import MainWindow
        window = MainWindow(StubWorkspace([]))
        window.resize(1200, 600)
        window.show()
        row, bar, switch = window.menuWidget(), window.menuBar(), window.theme_switch
        self.assertIsInstance(row, MenuRow)
        self.assertIsInstance(switch, ThemeSwitch)
        self.assertIs(bar.parentWidget(), row, "the menus sit in the row, no second menu bar")
        self.assertIs(window.menuBar(), bar)
        self.assertEqual([action.text() for action in bar.actions()], ["&Projekt", "&Hilfe"])
        last = bar.actionGeometry(bar.actions()[-1])
        gap = switch.geometry().left() - bar.mapTo(row, last.topRight()).x()
        self.assertTrue(4 <= gap <= 40, f"a little right of Hilfe, {gap} px")
        self.assertGreater(row.width() - switch.geometry().right(), 600, "not at the far right")
        self.assertLessEqual(abs(switch.geometry().center().y() - row.rect().center().y()), 1)
        self.assertEqual((switch.light.text(), switch.dark.text()), ("Hell", "Dunkel"))
        self.assertLess(switch.light.x(), switch.toggle.x())
        self.assertLess(switch.toggle.x(), switch.dark.x())
        toggle = switch.toggle
        self.assertEqual(toggle.toolTip(), "Zwischen hellem und dunklem Aussehen wechseln")
        self.assertTrue(toggle.isChecked(), "it starts in the current theme, dark")
        self.assertEqual((text_colour(switch.dark), text_colour(switch.light)), (DARK["text"], DARK["muted"]))
        toggle.click()
        self.assertTrue(chosen("light"))
        self.assertEqual(self.settings.value("theme"), "light")
        self.assertFalse(toggle.isChecked())
        self.assertEqual((text_colour(switch.light), text_colour(switch.dark)), (LIGHT["text"], LIGHT["muted"]))
        with mock.patch("app.widgets.set_theme", wraps=theme.set_theme) as choice:
            theme.set_theme("dark")                         # von anderswo gewechselt
            QTest.qWait(switch.SETTLE + 100)
        self.assertTrue(toggle.isChecked(), "the switch follows")
        self.assertEqual(text_colour(switch.dark), DARK["text"])
        self.assertEqual(choice.call_count, 0, "and does not choose again")
        left = QtCore.Qt.MouseButton.LeftButton
        QTest.mouseClick(switch.light, left)
        self.assertTrue(chosen("light"), "a click on «Hell»")
        QTest.mouseClick(switch.light, left)
        QTest.qWait(switch.SETTLE + 100)
        self.assertEqual(theme.current_theme(), "light", "a second one changes nothing")
        QTest.mouseClick(switch.dark, left)
        self.assertTrue(chosen("dark"), "a click on «Dunkel»")
        for name in ("light", "dark"):
            theme.set_theme(name)
            # Ein neues Stylesheet lässt QMenuBar sich auf die Breite der Zeile ziehen;
            # das Layout rückt das zurecht, bevor gezeichnet wird
            QtWidgets.QApplication.processEvents()
            self.assertLess(bar.width(), switch.x(), name)
            image = row.grab().toImage()
            far = image.width() - 4
            self.assertEqual(image.pixelColor(far, image.height() - 1).name(), theme.COLOURS["border"], name)
            self.assertEqual(image.pixelColor(far, 4).name(), theme.COLOURS["window"], name)

    def test_the_switch_answers_tab_and_space_and_the_menus_keep_alt(self) -> None:
        """Der Kippschalter liegt in der Tab-Folge des Fensters, die Leertaste schaltet
        um.  Die Menüs öffnen weiterhin mit Alt und ihrem Buchstaben, und die
        Pfeiltaste führt von einem offenen Menü zum nächsten."""
        from PySide6.QtTest import QTest
        from app.window import MainWindow
        window = MainWindow(StubWorkspace([]))
        window.show()
        window.activateWindow()
        self.assertTrue(QTest.qWaitForWindowActive(window, 1000))
        toggle = window.theme_switch.toggle
        self.assertTrue(toggle.focusPolicy() & QtCore.Qt.FocusPolicy.TabFocus)
        chain, widget = [], window.nextInFocusChain()
        while widget is not window and len(chain) < 1000:
            chain.append(widget)
            widget = widget.nextInFocusChain()
        self.assertIn(toggle, chain)
        QTest.keyClick(toggle, QtCore.Qt.Key.Key_Space)
        self.assertTrue(chosen("light"))
        QTest.keyClick(toggle, QtCore.Qt.Key.Key_Space)
        self.assertTrue(chosen("dark"))
        bar = window.menuBar()
        for action in bar.actions():
            key = getattr(QtCore.Qt.Key, "Key_" + action.text()[1].upper())
            QTest.keyClick(window, key, QtCore.Qt.KeyboardModifier.AltModifier)
            self.assertIs(bar.activeAction(), action, action.text())
            self.assertTrue(action.menu().isVisible(), action.text())
            QTest.keyClick(action.menu(), QtCore.Qt.Key.Key_Escape)
        project, help_menu = bar.actions()
        QTest.keyClick(window, QtCore.Qt.Key.Key_P, QtCore.Qt.KeyboardModifier.AltModifier)
        QTest.keyClick(project.menu(), QtCore.Qt.Key.Key_Right)
        self.assertIs(bar.activeAction(), help_menu)
        self.assertTrue(help_menu.menu().isVisible())
        QTest.keyClick(help_menu.menu(), QtCore.Qt.Key.Key_Escape)
        self.assertFalse(help_menu.menu().isVisible())

    def test_the_knob_slides_before_the_theme_changes(self) -> None:
        """Ein Wechsel poliert jedes Widget neu und hält die Ereignisschleife so lange
        an, mit offenen Projekten bis zu einer Sekunde.  Darum gleitet nach einem Klick
        zuerst der Knopf und das Theme folgt; zwei rasche Klicks wechseln gar nicht."""
        from PySide6.QtTest import QTest
        from app.widgets import ThemeSwitch
        switch = ThemeSwitch()
        switch.show()
        toggle = switch.toggle
        knobs: list[float] = []

        def choose(name: str) -> None:
            knobs.append(toggle._knob)
            theme.set_theme(name)
        with mock.patch("app.widgets.set_theme", side_effect=choose):
            toggle.click()
            self.assertEqual(theme.current_theme(), "dark", "not yet: the knob slides first")
            self.assertEqual(toggle._anim.state(), QtCore.QAbstractAnimation.State.Running)
            self.assertTrue(chosen("light"))
            self.assertEqual(knobs, [0.0], "the knob stood at «Hell» when the theme changed")
            toggle.click()
            toggle.click()                                  # gleich wieder zurück
            QTest.qWait(switch.SETTLE + 100)
        self.assertEqual(theme.current_theme(), "light")
        self.assertFalse(toggle.isChecked())

    def test_the_words_answer_a_left_click_as_the_toggle_does(self) -> None:
        """Die Wörter «Hell» und «Dunkel» wählen wie der Kippschalter daneben: mit der
        linken Taste, beim Loslassen über demselben Wort.  Die rechte und die mittlere
        Taste wählen nichts, wer vom Wort wegzieht, auch nicht; ein Doppelklick wählt
        einmal."""
        from PySide6.QtTest import QTest
        from app.widgets import ThemeSwitch
        switch = ThemeSwitch()
        switch.show()
        buttons = QtCore.Qt.MouseButton
        for button in (buttons.RightButton, buttons.MiddleButton):
            QTest.mouseClick(switch.light, button)
            QTest.mouseClick(switch.toggle, button)
        QTest.mousePress(switch.light, buttons.LeftButton)
        QTest.mouseRelease(switch.dark, buttons.LeftButton)          # auf das andere Wort gezogen
        QTest.mousePress(switch.light, buttons.LeftButton)
        QTest.mouseRelease(switch, buttons.LeftButton, pos=QtCore.QPoint(-4, 4))   # hinaus
        QTest.qWait(switch.SETTLE + 100)
        self.assertEqual(theme.current_theme(), "dark", "none of these chooses")
        self.assertTrue(switch.toggle.isChecked())
        # Ein Doppelklick kommt als Drücken, Loslassen, Doppelklick und Loslassen
        QTest.mouseClick(switch.light, buttons.LeftButton)
        QTest.mouseDClick(switch.light, buttons.LeftButton)
        QTest.mouseRelease(switch.light, buttons.LeftButton)
        self.assertTrue(chosen("light"), "a double click on «Hell»")
        QTest.qWait(switch.SETTLE + 100)
        self.assertEqual(theme.current_theme(), "light", "chooses once")
        self.assertFalse(switch.toggle.isChecked())


class WindowFrames(unittest.TestCase):
    """common.winframe ohne echtes Fenster und ohne DWM."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = application()

    def test_without_dwm_nothing_raises(self) -> None:
        widget = QtWidgets.QWidget()
        winframe._setter.cache_clear()
        try:
            with mock.patch.object(winframe.ctypes, "WinDLL", side_effect=OSError("no dwmapi"), create=True):
                self.assertIsNone(winframe._setter())
                self.assertFalse(winframe.supported(self.app))
                self.assertFalse(winframe.style_window(widget, True))
                winframe.follow(self.app, False)
        finally:
            winframe._setter.cache_clear()

        def failing(*_args):
            raise OSError("DWM is not running")
        with mock.patch.object(winframe, "_setter", return_value=failing):
            self.assertFalse(winframe.style_window(widget, False))
        with mock.patch.object(winframe, "_setter", return_value=lambda *_args: -2147467259):  # E_FAIL
            self.assertFalse(winframe.style_window(widget, False))

    def test_the_filter_frames_windows_as_they_show(self) -> None:
        dark_mode = winframe.DWMWA_USE_IMMERSIVE_DARK_MODE
        self.assertEqual(dark_mode, 20)
        self.assertEqual((winframe.window_attributes(True)[dark_mode],
                          winframe.window_attributes(False)[dark_mode]), (1, 0))
        calls: list[tuple[int, int]] = []

        def record(_hwnd, attribute, data, _size) -> int:
            calls.append((attribute, data._obj.value))
            return 0
        top = QtWidgets.QWidget()
        child = QtWidgets.QWidget(top)
        with mock.patch.object(winframe, "_setter", return_value=record):
            frame = winframe._ShowFilter(self.app, dark=True)
            self.assertFalse(frame.eventFilter(top, QtGui.QShowEvent()), "the event goes on")
            frame.eventFilter(child, QtGui.QShowEvent())                       # kein Fenster
            frame.eventFilter(top, QtCore.QEvent(QtCore.QEvent.Type.Resize))   # kein Show
            frame.dark = False
            frame.eventFilter(top, QtGui.QShowEvent())
            frame.deleteLater()
        self.assertEqual([value for attribute, value in calls if attribute == dark_mode], [1, 0])
        self.assertEqual(len(calls), 2 * len(winframe.window_attributes(True)),
                         "every attribute, once per window that shows, and only for windows")
        self.assertFalse(winframe.supported(self.app), "offscreen has no window frames")

    def test_windows_keep_square_corners(self) -> None:
        corners = winframe.DWMWA_WINDOW_CORNER_PREFERENCE
        self.assertEqual((corners, winframe.DWMWCP_DONOTROUND), (33, 1))
        for dark in (True, False):
            self.assertEqual(winframe.window_attributes(dark)[corners], 1, "in both themes")

    def test_windows_10_refuses_only_the_corners(self) -> None:
        """Windows 10 kennt das Attribut der Ecken nicht: Es lehnt nur dieses ab, die
        Titelleiste folgt trotzdem dem Theme, und nichts wirft."""
        calls: list[int] = []

        def windows_10(_hwnd, attribute, _data, _size) -> int:
            calls.append(attribute)
            return -2147024809 if attribute == winframe.DWMWA_WINDOW_CORNER_PREFERENCE else 0  # E_INVALIDARG
        with mock.patch.object(winframe, "_setter", return_value=windows_10):
            self.assertFalse(winframe.style_window(QtWidgets.QWidget(), True))
        self.assertEqual(sorted(calls), sorted(winframe.window_attributes(True)))

    def test_off_windows_nothing_happens(self) -> None:
        widget = QtWidgets.QWidget()
        winframe._setter.cache_clear()
        try:
            with mock.patch.object(winframe.sys, "platform", "linux"):
                self.assertIsNone(winframe._setter())
                self.assertFalse(winframe.style_window(widget, True))
                winframe.follow(self.app, True)
        finally:
            winframe._setter.cache_clear()


if __name__ == "__main__":
    unittest.main()
