"""
Das Mausrad verstellt weder ein Auswahlfeld noch einen Reiter (common.wheel):
Über einem QComboBox, auch einem in einer Tabellenzelle, und über einer
Reiterleiste bleibt die Wahl, wie sie ist, und Qt bekommt das Ereignis als
nicht angenommen zurück, auch nach einem Wechsel des Themes.  Den Fokus gibt
das Rad keinem von ihnen (ihre Fokusregel ist nie WheelFocus), sonst stellte
die nächste Pfeiltaste das Auswahlfeld um.  Eine offene Auswahlliste rollt (nur
offscreen geprüft: unter Windows stünde sie auf dem Bildschirm), Tasten wählen
wie bisher.  Das gilt für jedes Auswahlfeld und jede Reiterleiste der App mit
Testanlage-1, des Dialogs für ein neues Projekt und der drei eigenständigen
Fenster, auch für je eines zur Probe in der Suchleiste der Hilfe, die selbst
keins hat (das Fenster der Hilfe prüft test_help), und auch die Umschalter
aus Knöpfen bleiben, wie sie stehen.

Ein Ereignis, das ein Test schickt, reicht Qt nie an das Elternwidget weiter
und verteilt dabei keinen Fokus; dass die Tabelle, die Seitenleiste oder die
Seite darum dann wirklich rollt und der Fokus bleibt, wo er war, zeigt nur ein
Ereignis von Windows selbst.  Die Tests in Native schicken WM_MOUSEWHEEL mit
PostMessageW an ein Fenster, das nie auf dem Bildschirm erscheint; der
Mauszeiger bleibt, wo er ist, und kein Dialog zeigt sich, auch wenn etwas
schiefgeht.  In der Sammlung auf der offscreen-Plattform werden sie
übersprungen; für sich allein laufen sie unter Windows:

    python -m unittest tests.test_wheel      (aus ifcMapping/, ohne QT_QPA_PLATFORM)

Darum stellt dieses Modul, anders als test_gui, die Plattform nicht selbst ein.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

from app.project import PROJECTS_DIR
from common import theme, wheel
from tests.qtapp import StubWorkspace, application

TESTANLAGE = PROJECTS_DIR / "Testanlage-1"


def turn(widget: QtWidgets.QWidget, notches: int = -1) -> bool:
    """Ein Dreh am Rad über der Mitte eines Widgets, wie ein Test ihn schicken kann
    (negativ: zum Benutzer hin); True, wenn das Widget ihn angenommen hat.  Was der
    Benutzer unter dem Zeiger hat, hat sich gezeigt und ist darum poliert."""
    widget.ensurePolished()
    centre = QtCore.QPointF(widget.rect().center())
    event = QtGui.QWheelEvent(centre, widget.mapToGlobal(centre), QtCore.QPoint(), QtCore.QPoint(0, 120 * notches),
                              QtCore.Qt.MouseButton.NoButton, QtCore.Qt.KeyboardModifier.NoModifier,
                              QtCore.Qt.ScrollPhase.NoScrollPhase, False)
    QtWidgets.QApplication.sendEvent(widget, event)
    return event.isAccepted()


def a_combo_box(count: int = 3) -> QtWidgets.QComboBox:
    """Ein Auswahlfeld mit count Einträgen, der erste gewählt."""
    combo = QtWidgets.QComboBox()
    combo.addItems([f"Eintrag {i + 1}" for i in range(count)])
    return combo


def quiet_dialogs() -> list:
    """Patcher, unter denen kein Dialog erscheint: Meldungen und Dialoge kehren
    sofort zurück (Nein, abgelehnt).  Unter Windows stünde einer sonst auf dem
    Bildschirm und wartete auf eine Antwort, etwa die Frage nach ungespeicherten
    Setzungen, wenn das Rad doch eine Rolle verstellt hätte."""
    no = QtWidgets.QMessageBox.StandardButton.No
    rejected = int(QtWidgets.QDialog.DialogCode.Rejected)
    return ([mock.patch.object(QtWidgets.QMessageBox, name, return_value=no)
             for name in ("question", "warning", "information", "critical")]
            + [mock.patch.object(cls, "exec", return_value=rejected)
               for cls in (QtWidgets.QDialog, QtWidgets.QMessageBox)])


class Guarded(unittest.TestCase):
    """Das Rad über einem Auswahlfeld oder einer Reiterleiste; mit gesendeten Ereignissen."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = application()

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.settings = QtCore.QSettings(str(Path(self.tmp.name) / "settings.ini"),
                                         QtCore.QSettings.Format.IniFormat)
        for patcher in [mock.patch.object(theme, "theme_settings", return_value=self.settings),
                        *quiet_dialogs()]:
            patcher.start()
            self.addCleanup(patcher.stop)
        theme.apply_theme(self.app, "dark")
        self.made: list[QtWidgets.QWidget] = []

    def tearDown(self) -> None:
        theme.set_theme("dark")
        for widget in self.made:
            widget.hide()
            widget.deleteLater()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
        self.settings.sync()             # erst schreiben, dann den Ordner löschen
        self.tmp.cleanup()

    def keep(self, widget: QtWidgets.QWidget) -> QtWidgets.QWidget:
        """Merkt sich ein Fenster, das der Test am Ende löscht."""
        self.made.append(widget)
        return widget

    def assert_passes_the_wheel_on(self, widget, where: str = "") -> None:
        """Ein Dreh weg, einer her, drei weg: nie angenommen, die Wahl bleibt.  Und
        das polierte Widget hat nicht die Fokusregel WheelFocus: Mit ihr gäbe Qt ihm
        bei einem Dreh von Windows den Fokus."""
        before = widget.currentIndex()
        for notches in (-1, 1, -3):
            self.assertFalse(turn(widget, notches), f"{where or widget}: the wheel goes on to the parent")
            self.assertEqual(widget.currentIndex(), before, f"{where or widget}: the choice stays")
        self.assertNotEqual(widget.focusPolicy(), QtCore.Qt.FocusPolicy.WheelFocus,
                            f"{where or widget}: the wheel gives it no focus")

    def page(self) -> tuple[QtWidgets.QWidget, QtWidgets.QComboBox, QtWidgets.QComboBox, QtWidgets.QTabWidget]:
        """Eine Seite mit einem Auswahlfeld, einer Tabelle mit einem in einer Zelle und Reitern."""
        page = self.keep(QtWidgets.QWidget())
        column = QtWidgets.QVBoxLayout(page)
        combo = a_combo_box()
        column.addWidget(combo)
        table = QtWidgets.QTableWidget(5, 2)
        cell = a_combo_box()
        table.setCellWidget(1, 0, cell)
        column.addWidget(table)
        tabs = QtWidgets.QTabWidget()
        for title in ("Schalter", "Trenner", "Sektoren"):
            tabs.addTab(QtWidgets.QWidget(), title)
        column.addWidget(tabs)
        return page, combo, cell, tabs

    def test_a_combo_box_a_cell_and_tabs_keep_their_choice(self) -> None:
        _, combo, cell, tabs = self.page()
        self.assert_passes_the_wheel_on(combo, "combo box")
        self.assert_passes_the_wheel_on(cell, "combo box in a table cell")
        self.assert_passes_the_wheel_on(tabs.tabBar(), "tab bar")
        self.assertEqual(tabs.currentIndex(), 0)

    def test_the_rule_holds_after_a_theme_switch(self) -> None:
        """Ein Wechsel poliert alles neu und legt keinen zweiten Stil an; was danach
        entsteht, gibt das Rad ebenso weiter."""
        style = wheel.app_style()
        _, combo, cell, tabs = self.page()
        for name in ("light", "dark", "light"):
            theme.set_theme(name)
            self.assertIs(wheel.app_style(), style, "one style, nothing stacked")
            self.assertEqual(self.app.style().metaObject().className(), "QStyleSheetStyle")
            for widget, where in ((combo, "combo box"), (cell, "cell"), (tabs.tabBar(), "tab bar")):
                self.assert_passes_the_wheel_on(widget, f"{where} after a switch to {name}")
            _, *made = self.page()
            for widget in made[:2] + [made[2].tabBar()]:
                self.assert_passes_the_wheel_on(widget, f"made after a switch to {name}")

    def test_an_open_list_still_scrolls(self) -> None:
        """Die offene Liste eines Auswahlfelds rollt mit dem Rad.  Nur offscreen:
        Unter Windows erschiene die Liste als eigenes Fenster auf dem Bildschirm."""
        if self.app.platformName() != "offscreen":
            self.skipTest("the open list would show on the screen")
        page, combo, _, _ = self.page()
        combo.addItems([f"mehr {i}" for i in range(40)])
        page.show()
        combo.showPopup()
        view = combo.view()
        bar = view.verticalScrollBar()
        self.assertGreater(bar.maximum(), 0, "more entries than the list shows")
        self.assertTrue(turn(view.viewport()), "the open list takes the wheel")
        self.assertGreater(bar.value(), 0, "and scrolls")
        combo.hidePopup()
        self.assertEqual(combo.currentIndex(), 0)

    def test_only_the_wheel_gives_no_focus(self) -> None:
        """Ein Auswahlfeld bekommt den Fokus mit einem Klick oder der Tabulatortaste
        wie bisher, nur nicht mit dem Rad; eine Fokusregel, die ein Widget selbst
        setzt, bleibt."""
        combo, own = self.keep(a_combo_box()), self.keep(a_combo_box())
        own.setFocusPolicy(QtCore.Qt.FocusPolicy.ClickFocus)
        for widget in (combo, own):
            widget.ensurePolished()
        self.assertEqual(combo.focusPolicy(), QtCore.Qt.FocusPolicy.StrongFocus)
        self.assertEqual(own.focusPolicy(), QtCore.Qt.FocusPolicy.ClickFocus)

    def test_keys_still_choose(self) -> None:
        """Pfeiltasten wählen im Auswahlfeld und auf den Reitern wie bisher."""
        _, combo, _, tabs = self.page()
        QTest.keyClick(combo, QtCore.Qt.Key.Key_Down)
        self.assertEqual(combo.currentIndex(), 1)
        QTest.keyClick(tabs.tabBar(), QtCore.Qt.Key.Key_Right)
        self.assertEqual(tabs.currentIndex(), 1)

    def test_every_combo_box_and_tab_bar_of_the_app(self) -> None:
        """Die App mit Testanlage-1 (einer Kopie) in allen drei Schritten und der
        Konfiguration, der Dialog für ein neues Projekt, die drei eigenständigen
        Fenster, der Dialog für den Export der plant.yaml und die Suchleiste der
        Hilfe; die hat selbst keins, darum bekommt sie je eines zur Probe.  Das
        Fenster der Hilfe braucht QtWebEngine, es prüft test_help."""
        from app.dialogs import NewProjectDialog
        from app.help.findbar import FindBar
        from app.window import MainWindow
        from common.variant import find_variants
        from dxfSchema.gui import window as schema_window
        from fdkMapping.gui import window as mapping_window
        from ifcSimulation.gui import window as simulation_window
        if not TESTANLAGE.exists():
            self.skipTest("no Testanlage-1 on disk")
        folder = Path(self.tmp.name) / "Testanlage-1"
        shutil.copytree(TESTANLAGE, folder)
        window = self.keep(MainWindow(StubWorkspace([])))
        view = window.open_project(folder)
        for step in ("schema", "mapping", "simulation"):
            view.show_step(step, force=True)
        view.pages["simulation"].panel.set_lens("objekttyp")
        view.show_config()
        dialog = self.keep(NewProjectDialog(None, find_variants()))
        with mock.patch.object(schema_window, "newest_dxf", return_value=None), \
                mock.patch.object(schema_window, "newest_ifc", return_value=None), \
                mock.patch.object(mapping_window, "newest", return_value=None), \
                mock.patch.object(simulation_window, "newest_model", return_value=None):
            standalone = [self.keep(schema_window.MainWindow()), self.keep(mapping_window.MainWindow()),
                          self.keep(simulation_window.MainWindow())]
        captured: list[QtWidgets.QDialog] = []

        def reject(shown) -> int:
            captured.append(self.keep(shown))
            return int(QtWidgets.QDialog.DialogCode.Rejected)
        with mock.patch.object(QtWidgets.QDialog, "exec", reject):
            schema_window.ask_template(None, folder / "config", folder / "config" / "plant.yaml", False)
        find_bar = self.keep(FindBar())
        probes = {"combo box in the find bar": a_combo_box(), "tab bar in the find bar": QtWidgets.QTabBar()}
        for title in ("Eins", "Zwei", "Drei"):
            probes["tab bar in the find bar"].addTab(title)
        for probe in probes.values():
            find_bar.layout().addWidget(probe)

        links = view.pages["schema"].panel.panel
        expected = {"project tabs": window.tabs.tabBar(),
                    "Rolle": links.switch_table.cellWidget(1, 2),
                    "speist Sektor": links.switch_table.cellWidget(1, 3),
                    "tabs of the links": links.tabBar(),
                    "level of the graph": links.graph.level,
                    "tabs of the graph": links.graph.tabs.tabBar(),
                    "tabs of step 2": view.pages["mapping"].panel.tabs.tabBar(),
                    "tabs of model.json": view.pages["mapping"].panel.model_json.tabs.tabBar(),
                    "side panel of step 3": view.pages["simulation"].panel.palette_chooser.combo,
                    "tabs of the configuration": view.config_page.tabs.tabBar(),
                    "variant of a new project": dialog.variant,
                    **probes}
        found = []
        for root in [window, dialog, *standalone, *captured, find_bar]:
            found += root.findChildren(QtWidgets.QComboBox) + root.findChildren(QtWidgets.QTabBar)
        for where, widget in expected.items():
            self.assertIsInstance(widget, wheel.GUARDED, where)
            self.assertTrue(any(w is widget for w in found), f"{where}: the walk reached it")
        self.assertGreater(len(found), 25)
        for widget in found:
            self.assert_passes_the_wheel_on(widget, f"{type(widget).__name__} in {widget.window().windowTitle()}")

    def test_switches_of_buttons_keep_their_choice(self) -> None:
        """Ein Umschalter aus Knöpfen bleibt ebenso, wie er steht: «Probelauf |
        Schreiben» in Schritt 2, «Schaltzustand | Objekttyp» in Schritt 3 und der
        Schalter «Hell | Dunkel» neben den Menüs.  Ihre Knöpfe nehmen das Rad nicht
        an, es geht an das, was darum liegt."""
        from app.project import Project
        from app.window import MainWindow
        project = Project.create(Path(self.tmp.name) / "p", "Test", "schaltposten")
        window = self.keep(MainWindow(StubWorkspace([])))
        view = window.open_project(project.folder)
        switches = {"dry run of step 2": view.pages["mapping"].panel.dry_run_switch,
                    "view of step 3": view.pages["simulation"].panel.lens_bar}
        for where, switch in switches.items():
            before = switch.current()
            self.assertEqual(len(switch.buttons), 2, where)
            for button in switch.buttons.values():
                for notches in (-1, 1, -3):
                    self.assertFalse(turn(button, notches), f"{where}: the wheel goes on to the parent")
                    self.assertEqual(switch.current(), before, f"{where}: the choice stays")
        toggle = window.theme_switch.toggle
        for widget in (toggle, window.theme_switch.light, window.theme_switch.dark):
            for notches in (-1, 1):
                self.assertFalse(turn(widget, notches), "theme switch: the wheel goes on to the parent")
        QTest.qWait(window.theme_switch.SETTLE + 50)
        self.assertTrue(toggle.isChecked())
        self.assertEqual(theme.current_theme(), "dark", "the theme stays")


class Native(unittest.TestCase):
    """Ein Dreh am Rad, wie Windows ihn schickt, über Testanlage-1 (einer Kopie) im
    Hauptfenster, das nie auf dem Bildschirm erscheint: Die Tabelle «Verknüpfungen»
    und die Seitenleiste von Schritt 3 rollen, die Auswahlfelder darin und die
    Reiter der Projekte bleiben, wie sie sind, und der Fokus bleibt, wo er war.
    Das Fenster ist nie aktiv, aber Qt merkt sich auch darin, welches Widget den
    Fokus bekäme (focusWidget); die gewählte Zeile der Tabelle folgte ihm erst im
    aktiven Fenster."""

    WM_MOUSEWHEEL = 0x020A

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = application()
        if sys.platform != "win32" or cls.app.platformName() != "windows":
            raise unittest.SkipTest("needs Windows and its Qt platform (run without QT_QPA_PLATFORM)")
        if not TESTANLAGE.exists():
            raise unittest.SkipTest("no Testanlage-1 on disk")
        import ctypes
        from ctypes import wintypes
        cls.user32 = ctypes.WinDLL("user32")
        cls.user32.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        cls.user32.PostMessageW.restype = wintypes.BOOL
        cls.user32.ClientToScreen.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.POINT))
        cls.user32.IsWindowVisible.argtypes = (wintypes.HWND,)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.settings = QtCore.QSettings(str(Path(cls.tmp.name) / "settings.ini"), QtCore.QSettings.Format.IniFormat)
        cls.patchers = [mock.patch.object(theme, "theme_settings", return_value=cls.settings), *quiet_dialogs()]
        cls.dialogs = [patcher.start() for patcher in cls.patchers][1:]
        folder = Path(cls.tmp.name) / "Testanlage-1"
        shutil.copytree(TESTANLAGE, folder)
        from app.window import MainWindow
        cls.window = MainWindow(StubWorkspace([]))
        cls.window.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
        cls.window.resize(1400, 760)
        cls.view = cls.window.open_project(folder)
        cls.window.show()
        cls.settle()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.window.hide()                # nicht close(): keine Rückfrage, was immer offen ist
        cls.window.deleteLater()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
        for patcher in cls.patchers:
            patcher.stop()
        cls.settings.sync()
        cls.tmp.cleanup()

    @classmethod
    def settle(cls) -> None:
        for _ in range(10):
            QTest.qWait(5)

    def setUp(self) -> None:
        for dialog in self.dialogs:
            dialog.reset_mock()
        self.window.tabs.setCurrentWidget(self.view)
        self.settle()

    def tearDown(self) -> None:
        self.assertEqual([d.call_args_list for d in self.dialogs if d.called], [], "no dialog wanted to show")

    def spin(self, widget: QtWidgets.QWidget, notches: int = -1) -> None:
        """Lässt Windows einen Dreh am Rad über die Mitte des Widgets melden: an das
        Fenster geschickt, mit der Stelle in Bildschirmpunkten; der Zeiger bleibt."""
        import ctypes
        from ctypes import wintypes
        self.assertTrue(widget.isVisible(), "the wheel goes where the widget shows")
        top = widget.window()
        hwnd = wintypes.HWND(int(top.winId()))
        self.assertFalse(self.user32.IsWindowVisible(hwnd), "nothing shows on the screen")
        ratio = top.windowHandle().devicePixelRatio()
        local = widget.mapTo(top, widget.rect().center())
        point = wintypes.POINT(round(local.x() * ratio), round(local.y() * ratio))
        self.user32.ClientToScreen(hwnd, ctypes.byref(point))
        wparam = ((120 * notches) & 0xFFFF) << 16
        lparam = ((point.y & 0xFFFF) << 16) | (point.x & 0xFFFF)
        self.assertTrue(self.user32.PostMessageW(hwnd, self.WM_MOUSEWHEEL, wparam, lparam))
        self.settle()

    def test_the_links_table_scrolls_under_the_role_and_sector_cells(self) -> None:
        self.view.show_step("schema", force=True)
        table = self.view.pages["schema"].panel.panel.switch_table
        self.view.pages["schema"].panel.panel.setCurrentWidget(table)
        table.setMaximumHeight(120)                       # zwei Zeilen im Bild, der Rest rollt
        self.settle()
        bar = table.verticalScrollBar()
        self.assertGreater(bar.maximum(), 0)
        for column in (2, 3):                             # Rolle, speist Sektor
            bar.setValue(0)
            table.setFocus()                              # in der Tabelle, in keiner Zelle
            self.settle()
            cell = table.cellWidget(1, column)
            self.assertTrue(cell.isEnabled())
            before = cell.currentText()
            self.spin(cell)
            # eine andere Wahl füllte die Tabelle neu, darum die Zelle neu holen
            self.assertEqual(table.cellWidget(1, column).currentText(), before, f"column {column}: the choice stays")
            self.assertGreater(bar.value(), 0, f"column {column}: the table scrolls")
            self.assertIs(self.window.focusWidget(), table, f"column {column}: the focus stays in the table")

    def test_the_side_panel_of_step_three_scrolls_under_its_colours(self) -> None:
        self.view.show_step("simulation", force=True)
        panel = self.view.pages["simulation"].panel
        panel.set_lens("objekttyp")
        self.settle()
        combo = panel.palette_chooser.combo
        area = combo.parentWidget()
        while not isinstance(area, QtWidgets.QScrollArea):
            area = area.parentWidget()
        bar = area.verticalScrollBar()
        self.assertGreater(bar.maximum(), 0, "the side panel is taller than the window")
        bar.setValue(0)
        area.setFocus()                                   # in der Seitenleiste, nicht im Auswahlfeld
        self.settle()
        before = combo.currentIndex()
        self.spin(combo)
        self.assertEqual(combo.currentIndex(), before)
        self.assertGreater(bar.value(), 0, "the side panel scrolls")
        self.assertIs(self.window.focusWidget(), area, "the focus stays in the side panel")

    def test_the_project_tabs_stay(self) -> None:
        """Über den Reitern der Projekte geht das Rad weiter an das Fenster darum,
        und der Reiter bleibt."""
        tabs = self.window.tabs
        tabs.setCurrentIndex(0)
        self.settle()
        arrived: list[QtCore.QObject] = []

        class Watch(QtCore.QObject):
            def eventFilter(self, obj, event) -> bool:        # noqa: N802
                if event.type() == QtCore.QEvent.Type.Wheel:
                    arrived.append(obj)
                return False
        watch = Watch()
        tabs.installEventFilter(watch)
        try:
            for notches in (-1, 1):
                self.spin(tabs.tabBar(), notches)
                self.assertEqual(tabs.currentIndex(), 0)
        finally:
            tabs.removeEventFilter(watch)
        self.assertEqual(arrived, [tabs, tabs], "the wheel went on to the tab widget")


if __name__ == "__main__":
    unittest.main()
