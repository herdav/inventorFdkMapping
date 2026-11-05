"""
Die Hilfe (app/help): welche Dokumente sie zeigt und in welcher Reihenfolge,
ihre Kapitel, die Anker der Überschriften wie bei GitHub, dass jeder Link in
den Dokumenten ein Ziel hat (eine Datei, ein Anker eine Überschrift darin) und
dass sie nur verwenden, was die Hilfe wie GitHub zeigt, die Ziele von F1 (auch
in den Fenstern einer Seite) und das Menü «Hilfe», HTML und Stylesheet der
Seiten, die Suchleiste, und dass die App ohne QtWebEngine und markdown-it
startet.  Diese Tests brauchen kein Fenster und laufen in der Sammlung mit; die
Tests der Dokumente schützen jede spätere Änderung an ihnen.

Das Fenster selbst (Baum, Links, Verlauf, Suche, Theme, F1, daneben die
3D-Ansicht, Knöpfe ohne «…», das Mausrad) braucht QtWebEngine und damit die
native Plattform; auf der offscreen-Plattform der Sammlung wird es
übersprungen, ohne QtWebEngine zu laden.  Für sich allein läuft es mit
unsichtbaren Fenstern:

    python -m unittest tests.test_help      (aus ifcMapping/)
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

from PySide6 import QtCore, QtGui, QtWidgets

from app.help import docs
from app.help.docs import (CONTEXTS, DOCUMENTS, START, chapters, headings, read, references,
                           slug, target)
from app.help.render import STYLE_ID, body, page
from app.help.style import PAGE, WHOLE, css
from common import theme
from common.variant import ROOT
from tests.qtapp import StubWorkspace, application

GITHUB = "ARCHITECTURE.md#7-python-schnittstellen-die-die-app-verwendet"


def links(text: str) -> list[str]:
    """Das Ziel jedes Links und Bilds in einem Markdown-Text."""
    return [str(token.attrGet(attribute)) for token, attribute in references(docs.markdown().parse(text))]


def unshown(text: str) -> list[str]:
    """Was GitHub in einem Markdown-Text darstellt, die Hilfe aber als rohen Text
    zeigte: HTML (<kbd>, <br>, <details>), eine nackte Adresse, eine Aufgabe
    («- [ ]»), eine Fussnote («[^1]»), ein Hinweiskasten («> [!NOTE]»)."""
    from markdown_it import MarkdownIt
    parser = MarkdownIt("commonmark", {"html": True}).enable(["table", "strikethrough"])
    found = []
    for token in parser.parse(text):
        if token.type == "html_block":
            found.append(token.content.strip())
        if token.type == "inline" and re.match(r"\[[ xX]\] |\[!\w+\]", token.content):
            found.append(token.content)
        inside_link = 0
        for child in token.children or ():
            inside_link += {"link_open": 1, "link_close": -1}.get(child.type, 0)
            if child.type == "html_inline" or (child.type == "text" and not inside_link
                                               and re.search(r"https?://|www\.|\[\^", child.content)):
                found.append(child.content)
    return found


class Documents(unittest.TestCase):

    def test_the_documents_in_their_order(self) -> None:
        self.assertEqual([(d.label, d.path) for d in DOCUMENTS], [
            ("ifcMapping", "README.md"),
            ("Überblick", "OVERVIEW.md"),
            ("Schritt 1: Schema aus DXF", "dxfSchema/README.md"),
            ("Schritt 2: FDK-Mapping", "fdkMapping/README.md"),
            ("Schritt 3: Simulation und Prüfung", "ifcSimulation/README.md"),
            ("Varianten", "variants/README.md"),
            ("Architektur und Schnittstellen", "ARCHITECTURE.md")])
        for document in DOCUMENTS:
            self.assertTrue((ROOT / document.path).is_file(), document.path)

    def test_the_chapters_are_the_headings_of_each_file(self) -> None:
        """## und ### ausserhalb von Codeblöcken, der Reihe nach, Code als Text."""
        for document in DOCUMENTS:
            expected, fenced = [], False
            for line in read(document.path).splitlines():
                if line.startswith("```"):
                    fenced = not fenced
                match = re.match(r"(#{2,3}) +(.+?)(?: +#+)? *$", line)
                if match and not fenced:
                    expected.append((len(match[1]), match[2].replace("`", "")))
            found = [(h.level, h.title) for h in chapters(document.path)]
            self.assertEqual(found, expected, document.path)
            self.assertTrue(found, document.path)
            for _, title in found:
                self.assertNotRegex(title, r"[`*\[\]]", "no Markdown in a label")

    def test_the_documents_use_only_what_the_help_shows(self) -> None:
        """Die Hilfe zeigt CommonMark mit Tabellen und Durchstreichen wie GitHub; was
        GitHub darüber hinaus darstellt, stünde dort roh, darum kommt es in den
        Dokumenten nicht vor.  Code und Links dürfen Adressen nennen."""
        for document in DOCUMENTS:
            self.assertEqual(unshown(read(document.path)), [], document.path)
        self.assertEqual(unshown("`https://example.org` [x](https://example.org) <https://example.org>"), [])
        for sample in ("<kbd>F1</kbd>", "H<sub>2</sub>O", "<details>\n<summary>x</summary>\n</details>",
                       "siehe https://example.org", "- [ ] offen", "Text[^1]", "> [!NOTE]\n> x"):
            self.assertTrue(unshown(sample), sample)


class Anchors(unittest.TestCase):

    def test_anchors_are_the_ones_github_gives(self) -> None:
        self.assertEqual(slug("7. Python-Schnittstellen, die die App verwendet"),
                         "7-python-schnittstellen-die-die-app-verwendet")
        self.assertEqual(slug("Arbeitsstände"), "arbeitsstände")
        self.assertEqual(slug("snake_case und Bindestrich-Wort"), "snake_case-und-bindestrich-wort")
        architecture = headings(read("ARCHITECTURE.md"))
        third = next(h for h in architecture if h.title.startswith("3."))
        self.assertEqual(third.title, "3. Vertrag A: plant.yaml (dxfSchema → fdkMapping)")
        self.assertEqual(third.anchor, "3-vertrag-a-plantyaml-dxfschema--fdkmapping")
        top = headings(read("README.md"))[0]
        self.assertEqual((top.level, top.anchor),
                         (1, "ifcmapping--vom-einlinienschema-zum-simulierbaren-ifc-modell"))
        self.assertEqual(headings("## Vertrag `x.y` *neu*")[0], docs.Heading(2, "Vertrag x.y neu", "vertrag-xy-neu"))

    def test_a_repeated_heading_counts_up(self) -> None:
        text = "# Aufbau\n## Aufbau\n### Aufbau\n## Aufbau-1\n## Aufbau\n"
        self.assertEqual([h.anchor for h in headings(text)],
                         ["aufbau", "aufbau-1", "aufbau-2", "aufbau-1-1", "aufbau-3"])


class Links(unittest.TestCase):

    def test_every_link_in_the_documents_has_a_target(self) -> None:
        """Ein Link zu einer Datei findet sie, einer zu einem Dokument mit Anker findet
        die Überschrift; eine Adresse im Netz wird nicht geprüft."""
        anchors = {d.path: {h.anchor for h in headings(read(d.path))} for d in DOCUMENTS}
        checked = 0
        for document in DOCUMENTS:
            for href in links(read(document.path)):
                goal = target(href, document.path)
                where = f"{document.path}: {href}"
                if goal.kind == "document":
                    self.assertTrue(not goal.anchor or goal.anchor in anchors[goal.path], where)
                    checked += 1
                elif goal.kind == "file":
                    self.assertTrue(Path(goal.path).exists(), where)
                    checked += 1
        self.assertGreaterEqual(checked, 11)
        # die Prüfung fällt auf, was fehlt
        self.assertFalse(Path(target("FEHLT.md", "README.md").path).exists())
        self.assertNotIn(target("ARCHITECTURE.md#gibt-es-nicht").anchor, anchors["ARCHITECTURE.md"])

    def test_targets_from_a_document_and_from_the_page(self) -> None:
        self.assertEqual(target("ARCHITECTURE.md", "README.md"), docs.Target("document", "ARCHITECTURE.md"))
        self.assertEqual(target("../README.md#aufbau", "dxfSchema/README.md"),
                         docs.Target("document", "README.md", "aufbau"))
        self.assertEqual(target("#arbeitsst%C3%A4nde", "README.md"),
                         docs.Target("document", "README.md", "arbeitsstände"))
        self.assertEqual(target(GITHUB), docs.Target("document", "ARCHITECTURE.md", GITHUB.split("#")[1]))
        clicked = (ROOT / "fdkMapping" / "README.md").as_uri() + "#modeljson"
        self.assertEqual(target(clicked, "README.md"), docs.Target("document", "fdkMapping/README.md", "modeljson"))
        self.assertEqual(target("https://example.org/a#b", "README.md").kind, "web")
        self.assertEqual(target("mailto:someone@example.org", "README.md").kind, "web")
        local = target("schaltposten/variant.yaml", "variants/README.md")
        self.assertEqual((local.kind, Path(local.path)), ("file", ROOT / "variants" / "schaltposten" / "variant.yaml"))

    def test_every_f1_target_is_a_document(self) -> None:
        from app.project import STEPS
        from app.projectview import CONFIG
        self.assertEqual(set(CONTEXTS), {START, CONFIG, *STEPS})
        self.assertEqual(CONTEXTS, {START: "README.md", "schema": "dxfSchema/README.md",
                                    "mapping": "fdkMapping/README.md", "simulation": "ifcSimulation/README.md",
                                    CONFIG: "variants/README.md"})
        for context, goal in CONTEXTS.items():
            place = target(goal)
            self.assertEqual(place.kind, "document", context)
            self.assertTrue(not place.anchor or place.anchor in {h.anchor for h in headings(read(place.path))})


class Pages(unittest.TestCase):

    def test_each_heading_has_its_id_tables_and_code_render(self) -> None:
        for document in DOCUMENTS:
            text = read(document.path)
            html = page(text, document.path, css(theme.PALETTES["dark"]))
            self.assertEqual(re.findall(r'<h[1-6] id="([^"]*)"', html), [h.anchor for h in headings(text)])
        html = body(read("ARCHITECTURE.md"), "ARCHITECTURE.md")
        self.assertIn('<h2 id="7-python-schnittstellen-die-die-app-verwendet">', html)
        self.assertIn("<table>", html)
        self.assertIn("<th>Paket</th>", html)
        self.assertIn("<td><code>common/</code></td>", html)
        self.assertIn("<pre><code>main.py", html)
        self.assertIn("<s>alt</s>", body("~~alt~~", "README.md"))

    def test_links_are_rewritten_for_one_base_and_html_stays_text(self) -> None:
        """Jede Seite hat ifcMapping/ als Basis; ein Anker im selben Dokument nennt es."""
        self.assertIn('href="dxfSchema/README.md"', body(read("README.md"), "README.md"))
        self.assertIn('href="variants/schaltposten/variant.yaml"', body(read("variants/README.md"), "variants/README.md"))
        self.assertIn('href="README.md#aufbau"', body("[x](#aufbau)", "README.md"))
        self.assertIn('href="README.md"', body("[x](../README.md)", "dxfSchema/README.md"))
        self.assertIn('href="https://example.org/a"', body("[x](https://example.org/a)", "README.md"))
        self.assertIn('src="variants/bild.png"', body("![Bild](bild.png)", "variants/README.md"))
        self.assertIn("&lt;script&gt;", body("<script>alert(1)</script>", "README.md"))
        self.assertNotIn("<script", page("<script>alert(1)</script>", "README.md", ""))

    def test_a_word_with_a_hyphen_in_code_stays_whole(self) -> None:
        """Code im Text bricht an den Leerzeichen um, nie nach einem Bindestrich:
        «--plant» und «SBB-CFF-FFS_LO.Bezeichnung» stehen je in einem Element, das
        das Stylesheet nicht umbrechen lässt; der Text selbst bleibt, wie er ist."""
        html = body("Mit `--plant plant.yaml`, `SBB-CFF-FFS_LO.Bezeichnung`, `common/` und `a <b>`.",
                    "README.md")
        self.assertIn(f'<code><span class="{WHOLE}">--plant</span> plant.yaml</code>', html)
        self.assertIn(f'<code><span class="{WHOLE}">SBB-CFF-FFS_LO.Bezeichnung</span></code>', html)
        self.assertIn("<code>common/</code>", html)
        self.assertIn("<code>a &lt;b&gt;</code>", html)
        self.assertIn("<pre><code>--plant\n</code></pre>", body("```\n--plant\n```", "README.md"), "blocks stay")
        for sheet in (css(palette) for palette in theme.PALETTES.values()):
            self.assertIn(f"code .{WHOLE} {{ white-space: nowrap; }}", sheet)

    def test_the_stylesheet_is_square_and_follows_the_theme(self) -> None:
        sheets = {name: css(palette) for name, palette in theme.PALETTES.items()}
        self.assertNotEqual(sheets["dark"], sheets["light"])
        for name, sheet in sheets.items():
            self.assertNotIn("radius", sheet)
            self.assertIn(f"background: {theme.PALETTES[name][PAGE]}", sheet)
            self.assertIn(f"color-scheme: {name}", sheet)
            for rule in ("font-size: 16px", "line-height: 1.5", '"Segoe UI"', "Consolas", "max-width: 980px",
                         "tr:nth-child(2n)", "border-left: .25em solid"):
                self.assertIn(rule, sheet)
            # der Fokus der Tastatur: ein eckiger Rahmen in der Akzentfarbe statt des runden von Chromium
            self.assertIn(f":focus-visible {{ outline: 2px solid {theme.PALETTES[name]['accent']}; "
                          f"outline-offset: 1px; }}", sheet)


class Startup(unittest.TestCase):

    def test_the_app_starts_without_qtwebengine_and_markdown_it(self) -> None:
        """Was main.py lädt, lädt weder QtWebEngine noch markdown-it noch die Teile der
        Hilfe ausser docs.py; das geschieht erst, wenn die Hilfe aufgeht."""
        script = ("import sys; import app.main; "
                  "print(sorted(m for m in sys.modules if m.startswith(('markdown_it', 'PySide6.QtWebEngine', "
                  "'app.help.window', 'app.help.view', 'app.help.render'))))")
        result = subprocess.run([sys.executable, "-c", script], cwd=ROOT, capture_output=True, text=True,
                                timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip().splitlines()[-1], "[]")


class HelpMenu(unittest.TestCase):
    """Das Menü «Hilfe» und das Ziel von F1 auf jeder Seite, ohne das Fenster."""

    @classmethod
    def setUpClass(cls) -> None:
        from app.project import Project
        from app.window import MainWindow
        cls.app = application()
        cls.tmp = tempfile.TemporaryDirectory()
        cls.project = Project.create(Path(cls.tmp.name) / "p", "Test", "schaltposten")
        cls.window = MainWindow(StubWorkspace([]))

    @classmethod
    def tearDownClass(cls) -> None:
        cls.window.close()
        cls.window.deleteLater()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
        cls.tmp.cleanup()

    def test_the_menu_has_the_help_and_about(self) -> None:
        """Das Menü Hilfe hat nur die Hilfe (F1) und «Über ifcMapping»; ARCHITECTURE.md
        steht im Baum der Hilfe wie die anderen Dokumente."""
        menu = next(a.menu() for a in self.window.menuBar().actions() if a.text() == "&Hilfe")
        actions = menu.actions()
        self.assertEqual([a.text() for a in actions], ["&Hilfe", "", "&Über ifcMapping"])
        self.assertTrue(actions[1].isSeparator())
        self.assertEqual(actions[0].shortcut(), QtGui.QKeySequence(QtCore.Qt.Key.Key_F1))
        opened = types.SimpleNamespace(show_help=mock.Mock())
        with mock.patch.dict(sys.modules, {"app.help.window": opened}):
            actions[0].trigger()
        self.assertEqual(opened.show_help.call_args_list, [mock.call("README.md", self.window)])

    def test_about_names_version_date_author_and_repository(self) -> None:
        """«Über ifcMapping» zeigt die Version, den Stand mit Autor und das Repository
        als Link, sonst nichts."""
        with mock.patch.object(QtWidgets.QMessageBox, "about") as about:
            self.window.about()
        parent, title, text = about.call_args.args
        self.assertIs(parent, self.window)
        self.assertEqual(title, "Über ifcMapping")
        self.assertEqual(text, "<b>ifcMapping 1.0.0</b><br>Stand 11.12.2026 · David Herren<br><br>"
                               "<a href=\"https://github.com/herdav/inventorFdkMapping\">github.com/herdav/inventorFdkMapping</a>")

    def test_f1_names_the_document_of_each_page(self) -> None:
        self.assertEqual(self.window.help_target(), "README.md")
        view = self.window.open_project(self.project.folder)
        for step, document in (("schema", "dxfSchema/README.md"), ("mapping", "fdkMapping/README.md"),
                               ("simulation", "ifcSimulation/README.md")):
            view.show_step(step, force=True)
            self.assertEqual(self.window.help_target(), document)
        view.show_config()
        self.assertEqual(self.window.help_target(), "variants/README.md")
        self.window.tabs.setCurrentIndex(0)
        self.assertEqual(self.window.help_target(), "README.md")

    def test_the_key_f1_works_wherever_the_focus_is(self) -> None:
        """Die Taste selbst, nicht nur die Aktion: F1 auf jedem Widget, das den Fokus
        nehmen kann, auf der Startseite, in jedem Schritt und auf der Seite Konfiguration.
        Die Taste gilt nur im aktiven Fenster; ohne Bildschirm wird eines nur auf der
        offscreen-Plattform aktiv, darum läuft der Test nur dort (in der Sammlung)."""
        from PySide6.QtTest import QTest
        if not self.app.platformName().startswith("offscreen"):
            self.skipTest("an active window without a screen needs the offscreen platform")
        self.window.show()
        self.window.activateWindow()
        QtWidgets.QApplication.processEvents()
        view = self.window.open_project(self.project.folder)          # zeigt den Reiter des Projekts
        pages = [(lambda s=step: view.show_step(s, force=True), view, document)
                 for step, document in (("schema", "dxfSchema/README.md"), ("mapping", "fdkMapping/README.md"),
                                        ("simulation", "ifcSimulation/README.md"))]
        pages += [(view.show_config, view, "variants/README.md"),
                  (lambda: self.window.tabs.setCurrentIndex(0), self.window.start, "README.md")]
        opened = types.SimpleNamespace(show_help=mock.Mock())
        with mock.patch.dict(sys.modules, {"app.help.window": opened}):
            for enter, shown, document in pages:
                enter()
                widgets = [w for w in shown.findChildren(QtWidgets.QWidget)
                           if w.isVisible() and w.isEnabled() and w.focusProxy() is None
                           and w.focusPolicy() != QtCore.Qt.FocusPolicy.NoFocus]
                self.assertTrue(widgets, document)
                for widget in widgets:
                    widget.setFocus()
                    opened.show_help.reset_mock()
                    QTest.keyClick(widget, QtCore.Qt.Key.Key_F1)
                    opened.show_help.assert_called_once_with(document, self.window)

    def test_f1_in_a_window_of_a_page_opens_the_document_of_that_page(self) -> None:
        """Die Fenster, die eine Seite öffnet (die IDS von Schritt 3, ein Dialog der
        Konfiguration), nehmen F1 wie das Hauptfenster, mit dem Dokument ihrer Seite,
        auch wenn das Hauptfenster inzwischen eine andere zeigt.  In einem Fenster,
        das zu keiner Seite gehört, wie der Hilfe selbst, gilt die Seite des
        Hauptfensters.  Wie oben nur offscreen, wo ein Fenster ohne Bildschirm aktiv wird."""
        from PySide6.QtTest import QTest
        if not self.app.platformName().startswith("offscreen"):
            self.skipTest("an active window without a screen needs the offscreen platform")
        self.window.show()
        self.addCleanup(self.window.activateWindow)         # zuletzt: wie vorher, auf der Startseite
        self.addCleanup(self.window.tabs.setCurrentIndex, 0)
        view = self.window.open_project(self.project.folder)
        view.show_step("simulation", force=True)
        page = view.pages["simulation"]
        if page.ctx.simulation.ids_path is None:
            self.skipTest("the variant names no IDS")
        page.edit_ids()
        editor = page.ids_editor
        self.addCleanup(editor.close)
        dialog = QtWidgets.QDialog(view.config_page)
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.close)
        alone = QtWidgets.QWidget()                     # ohne Eltern, wie das Fenster der Hilfe
        self.addCleanup(alone.deleteLater)
        self.addCleanup(alone.close)
        view.show_step("mapping", force=True)           # das Hauptfenster zeigt jetzt Schritt 2
        opened = types.SimpleNamespace(show_help=mock.Mock())
        with mock.patch.dict(sys.modules, {"app.help.window": opened}):
            for window, focus, expected in ((editor, editor.editor.editor, "ifcSimulation/README.md"),
                                            (dialog, dialog, "variants/README.md"),
                                            (alone, alone, "fdkMapping/README.md")):
                window.show()
                window.activateWindow()
                QtWidgets.QApplication.processEvents()
                self.assertIs(QtWidgets.QApplication.activeWindow(), window)
                opened.show_help.reset_mock()
                QTest.keyClick(focus, QtCore.Qt.Key.Key_F1)
                opened.show_help.assert_called_once_with(expected, self.window)


class FindBarAlone(unittest.TestCase):
    """Die Suchleiste für sich; sie braucht kein QtWebEngine und läuft in der Sammlung
    mit.  Die Zahl der Treffer neben dem Suchfeld ist gedämpft, «Nicht gefunden» in
    der Farbe der Warnung (eine Stufe, die das Stylesheet setzt, so folgt sie dem
    Theme); F3 öffnet die geschlossene Leiste, bevor es sucht."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = application()

    def test_not_found_reads_as_a_warning(self) -> None:
        from app.help.findbar import FindBar
        bar = FindBar()
        self.addCleanup(bar.deleteLater)

        def shown() -> tuple[str, str]:
            bar.count.ensurePolished()
            return bar.count.text(), bar.count.palette().color(bar.count.foregroundRole()).name()
        bar.field.setText("Sektor")
        bar.show_result(2, 12)
        self.assertEqual(shown(), ("2 von 12", theme.COLOURS["muted"]))
        bar.show_result(0, 0)
        self.assertEqual(shown(), ("Nicht gefunden", theme.COLOURS["warn"]))
        bar.reset()
        self.assertEqual(shown(), ("", theme.COLOURS["muted"]))

    def test_f3_opens_the_closed_bar_before_it_searches(self) -> None:
        """F3 und Umschalt+F3 (find_next, find_previous) suchen nie hinter der
        geschlossenen Leiste, denn deren Markierungen nähme kein Esc mehr weg: Sie
        geht zuerst auf.  Offen suchen sie nur weiter."""
        from app.help.findbar import FindBar
        bar = FindBar()
        self.addCleanup(bar.deleteLater)
        self.addCleanup(bar.close_bar)
        bar.field.setText("Sektor")
        searched: list[tuple[str, bool, bool]] = []
        bar.search.connect(lambda text, backward: searched.append((text, backward, bar.isVisible())))
        bar.find_next()
        self.assertEqual(searched, [("Sektor", False, True)])
        bar.close_bar()
        bar.find_previous()
        bar.find_previous()
        self.assertEqual(searched[1:], [("Sektor", True, True), ("Sektor", True, True)])


# ── Das Fenster, nur nativ ────────────────────────────────────────────────────

def until(predicate, timeout: float = 10.0) -> bool:
    """Lässt die Ereignisse laufen, bis predicate() wahr ist, höchstens timeout Sekunden."""
    end = time.perf_counter() + timeout
    while not predicate() and time.perf_counter() < end:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.ProcessEventsFlag.AllEvents, 20)
    return bool(predicate())


def settle(seconds: float = 0.3) -> None:
    """Lässt die Ereignisse eine Weile laufen, wo kein Signal das Ende meldet."""
    until(lambda: False, seconds)


def rgb(colour: str) -> str:
    """Eine Farbe, wie getComputedStyle sie meldet."""
    c = QtGui.QColor(colour)
    return f"rgb({c.red()}, {c.green()}, {c.blue()})"


class HelpWindowTests(unittest.TestCase):
    """Das Fenster, unsichtbar gezeigt; nur mit QtWebEngine auf der nativen Plattform."""

    @classmethod
    def setUpClass(cls) -> None:
        app = QtWidgets.QApplication.instance()
        platform = app.platformName() if app is not None else os.environ.get("QT_QPA_PLATFORM", "")
        if platform.startswith(("offscreen", "minimal")):
            raise unittest.SkipTest("QtWebEngine needs the native platform")
        cls.app = application()
        cls.tmp = tempfile.TemporaryDirectory()
        settings = QtCore.QSettings(str(Path(cls.tmp.name) / "settings.ini"), QtCore.QSettings.Format.IniFormat)
        cls.patcher = mock.patch.object(theme, "theme_settings", return_value=settings)
        cls.patcher.start()
        from app.help.window import help_window
        cls.window = help_window()
        cls.window.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)

    @classmethod
    def tearDownClass(cls) -> None:
        from app.help.window import discard
        theme.set_theme("dark")
        discard()
        cls.patcher.stop()
        cls.tmp.cleanup()

    def go(self, action) -> None:
        """Führt action aus und wartet, bis die Seite am Ziel steht."""
        done = []

        def arrived() -> None:
            done.append(1)
        self.window.view.ready.connect(arrived)
        try:
            action()
            self.assertTrue(until(lambda: done), "the page did not get ready")
        finally:
            self.window.view.ready.disconnect(arrived)

    def show(self, goal: str) -> None:
        """Geht zu goal, auch wenn das Fenster schon dort steht (show_help bliebe dann stehen)."""
        place = target(goal)
        self.window.show()
        self.go(lambda: self.window.open(place.path, place.anchor))

    def js(self, script: str):
        """Der Wert eines Ausdrucks in der Seite."""
        result = []
        self.window.view.page().runJavaScript(script, 0, result.append)
        until(lambda: result, 5.0)
        return result[0] if result else None

    def scrolled(self) -> float:
        """Wie weit die Seite gerollt ist; scroll_position() hinkt einem Sprung etwas nach."""
        return self.js("window.scrollY")

    def at_rest(self) -> None:
        """Wartet, bis die Seite still steht: Chromium rollt einen Treffer der Suche
        erst einen Moment nach der Zahl in den Blick."""
        positions = [self.scrolled()]

        def resting() -> bool:
            settle(0.15)
            positions.append(self.scrolled())
            return positions[-1] == positions[-2]
        self.assertTrue(until(resting, 5.0))

    def top_of(self, anchor: str) -> float:
        """Wo die Überschrift mit diesem Anker im Fenster der Seite steht, in CSS-Pixeln."""
        return self.js(f"document.getElementById('{anchor}').getBoundingClientRect().top")

    def click(self, item: QtWidgets.QTreeWidgetItem) -> None:
        tree = self.window.tree
        tree.scrollToItem(item)
        from PySide6.QtTest import QTest
        self.go(lambda: QTest.mouseClick(tree.viewport(), QtCore.Qt.MouseButton.LeftButton,
                                         QtCore.Qt.KeyboardModifier.NoModifier,
                                         tree.visualItemRect(item).center()))

    def test_the_tree_holds_documents_and_chapters(self) -> None:
        self.show("README.md")
        self.assertEqual(self.window.windowTitle(), "ifcMapping: Hilfe")
        self.assertFalse(self.window.testAttribute(QtCore.Qt.WidgetAttribute.WA_QuitOnClose))
        tree = self.window.tree
        self.assertEqual([tree.topLevelItem(i).text(0) for i in range(tree.topLevelItemCount())],
                         [d.label for d in DOCUMENTS])
        architecture = tree.topLevelItem(6)
        self.assertEqual([architecture.child(i).text(0) for i in range(architecture.childCount())],
                         [h.title for h in chapters("ARCHITECTURE.md") if h.level == 2])
        seven = self.window.items[tuple(GITHUB.split("#"))]
        self.assertEqual([seven.child(i).text(0) for i in range(seven.childCount())],
                         ["common", "dxfSchema", "fdkMapping", "ifcSimulation", "Wie die App sie verbindet"])
        self.assertIs(tree.currentItem(), tree.topLevelItem(0))

    def test_a_click_in_the_tree_opens_a_document_or_jumps_to_a_chapter(self) -> None:
        self.show("README.md")
        self.click(self.window.items[("ARCHITECTURE.md", "")])
        self.assertEqual(self.window.current().document, "ARCHITECTURE.md")
        self.assertEqual(self.js("document.querySelector('h1').id"), "ifcmapping--architektur-und-schnittstellen")
        item = self.window.items[tuple(GITHUB.split("#"))]
        self.click(item)
        anchor = GITHUB.split("#")[1]
        self.assertTrue(until(lambda: 0 <= self.top_of(anchor) < 40), self.top_of(anchor))
        self.assertIs(self.window.tree.currentItem(), item)
        self.click(self.window.items[("ARCHITECTURE.md", "")])
        self.assertEqual(self.scrolled(), 0, "a document shows from the top")

    def test_links_open_here_and_the_history_goes_back(self) -> None:
        self.show("README.md")
        self.go(lambda: self.js("document.querySelector('a[href=\"ARCHITECTURE.md\"]').click()"))
        self.assertEqual(self.window.current().document, "ARCHITECTURE.md")
        self.assertEqual(self.js("document.querySelector('h1').id"), "ifcmapping--architektur-und-schnittstellen",
                         "ready comes with the new page, not with the click")
        self.assertIs(self.window.tree.currentItem(), self.window.items[("ARCHITECTURE.md", "")])
        self.assertTrue(self.window.items[("ARCHITECTURE.md", "")].isExpanded())
        self.assertFalse(self.window.items[("README.md", "")].isExpanded(), "only the document shown opens")
        self.assertEqual(self.window.back_action.shortcut(), QtGui.QKeySequence("Alt+Left"))
        self.assertEqual(self.window.forward_action.shortcut(), QtGui.QKeySequence("Alt+Right"))
        self.go(self.window.back_action.trigger)
        self.assertEqual(self.window.current().document, "README.md")
        self.assertIs(self.window.tree.currentItem(), self.window.items[("README.md", "")])
        self.go(self.window.forward_action.trigger)
        self.assertEqual(self.window.current().document, "ARCHITECTURE.md")
        # die Maustasten Zurück und Vor, über der Seite und über dem Baum
        for button, widget, document in ((QtCore.Qt.MouseButton.BackButton, self.window.view.focusProxy(), "README.md"),
                                         (QtCore.Qt.MouseButton.ForwardButton, self.window.tree.viewport(),
                                          "ARCHITECTURE.md")):
            pos = QtCore.QPointF(40, 40)
            event = QtGui.QMouseEvent(QtCore.QEvent.Type.MouseButtonPress, pos, widget.mapToGlobal(pos),
                                      button, button, QtCore.Qt.KeyboardModifier.NoModifier)
            self.go(lambda: QtWidgets.QApplication.sendEvent(widget, event))
            self.assertEqual(self.window.current().document, document)

    def test_an_anchor_jumps_inside_the_page_without_loading_it(self) -> None:
        self.show("ARCHITECTURE.md")
        loads = []
        self.window.view.loadFinished.connect(loads.append)
        anchor = "3-vertrag-a-plantyaml-dxfschema--fdkmapping"
        self.go(lambda: self.js(f"document.body.insertAdjacentHTML('afterbegin', '<a id=\"probe\" "
                                f"href=\"ARCHITECTURE.md#{anchor}\">x</a>'); document.getElementById('probe').click()"))
        self.assertEqual((self.window.current().document, self.window.current().anchor), ("ARCHITECTURE.md", anchor))
        self.assertTrue(until(lambda: 0 <= self.top_of(anchor) < 40))
        self.assertIs(self.window.tree.currentItem(), self.window.items[("ARCHITECTURE.md", anchor)])
        # der Klick selbst meldet loadFinished(False): die Seite lädt den Link nicht
        self.assertNotIn(True, loads, "the page stays, it only scrolls")
        self.window.view.loadFinished.disconnect(loads.append)
        self.show(GITHUB)
        self.assertIs(self.window.tree.currentItem(), self.window.items[tuple(GITHUB.split("#"))])

    def test_web_addresses_and_other_files_leave_the_window(self) -> None:
        self.show("variants/README.md")
        with mock.patch("app.help.window.open_path") as opened:
            self.js("document.querySelector('a[href=\"variants/schaltposten/variant.yaml\"]').click()")
            self.assertTrue(until(lambda: opened.called))
        self.assertEqual(Path(opened.call_args[0][1]), ROOT / "variants" / "schaltposten" / "variant.yaml")
        with mock.patch.object(QtGui.QDesktopServices, "openUrl") as browser:
            self.window.follow(QtCore.QUrl("https://example.org/seite"))
        browser.assert_called_once_with(QtCore.QUrl("https://example.org/seite"))
        self.assertEqual(self.window.current().document, "variants/README.md")

    def test_find_counts_and_steps_through_the_hits(self) -> None:
        from PySide6.QtTest import QTest
        self.show("ARCHITECTURE.md")
        bar = self.window.find_bar
        find = next(a for a in self.window.actions() if a.text() == "Suchen")
        self.assertEqual(find.shortcut(), QtGui.QKeySequence(QtGui.QKeySequence.StandardKey.Find))
        find.trigger()
        self.assertTrue(bar.isVisible())
        bar.field.setText("Sektor")
        self.assertTrue(until(lambda: re.fullmatch(r"1 von \d+", bar.count.text())), bar.count.text())
        total = int(bar.count.text().split()[-1])
        self.assertGreater(total, 3)
        QTest.keyClick(bar.field, QtCore.Qt.Key.Key_Return)
        self.assertTrue(until(lambda: bar.count.text() == f"2 von {total}"), bar.count.text())
        find.trigger()                               # noch einmal Strg+F: nur der Fokus, kein Sprung
        settle()
        self.assertEqual(bar.count.text(), f"2 von {total}")
        QTest.keyClick(bar.field, QtCore.Qt.Key.Key_Return, QtCore.Qt.KeyboardModifier.ShiftModifier)
        self.assertTrue(until(lambda: bar.count.text() == f"1 von {total}"), bar.count.text())
        bar.previous_button.click()
        self.assertTrue(until(lambda: bar.count.text() == f"{total} von {total}"), bar.count.text())
        # ein Kapitel im Baum: Die Seite bleibt dort, statt zum nächsten Treffer zu springen
        self.at_rest()
        anchor = "8-schrittstatus-in-der-app"
        self.click(self.window.items[("ARCHITECTURE.md", anchor)])
        settle()
        self.assertTrue(0 <= self.top_of(anchor) < 40, self.top_of(anchor))
        # ein anderes Dokument: Die Zahl gilt nicht mehr, Enter sucht darin
        self.show("README.md")
        self.assertEqual(bar.count.text(), "")
        QTest.keyClick(bar.field, QtCore.Qt.Key.Key_Return)
        self.assertTrue(until(lambda: re.fullmatch(r"1 von \d+", bar.count.text())), bar.count.text())
        bar.field.setText("xyzzy")
        self.assertTrue(until(lambda: bar.count.text() == "Nicht gefunden"))
        self.assertEqual(bar.count.property("tone"), "warn")
        escape = next(s for s in bar.findChildren(QtGui.QShortcut)
                      if s.key() == QtGui.QKeySequence(QtCore.Qt.Key.Key_Escape))
        with mock.patch.object(self.window.view, "find", wraps=self.window.view.find) as finding:
            escape.activated.emit()
        self.assertFalse(bar.isVisible())
        finding.assert_called_once_with("")

    def test_f3_after_esc_opens_the_search_again(self) -> None:
        """F3 und Umschalt+F3 bei geschlossener Suche öffnen sie und springen weiter;
        die Treffer, die die Seite dann markiert, nimmt Esc wieder weg."""
        self.show("README.md")
        bar = self.window.find_bar
        action = {a.text(): a for a in self.window.actions()}
        escape = next(s for s in bar.findChildren(QtGui.QShortcut)
                      if s.key() == QtGui.QKeySequence(QtCore.Qt.Key.Key_Escape))
        self.assertEqual(action["Weitersuchen"].shortcut(), QtGui.QKeySequence(QtGui.QKeySequence.StandardKey.FindNext))
        reported: list[int] = []

        def counted(_active: int, total: int) -> None:
            reported.append(total)
        self.window.view.found.connect(counted)
        self.addCleanup(self.window.view.found.disconnect, counted)
        action["Suchen"].trigger()
        bar.field.setText("Sektor")
        self.assertTrue(until(lambda: re.fullmatch(r"1 von \d+", bar.count.text())), bar.count.text())
        for name in ("Weitersuchen", "Rückwärts suchen"):
            escape.activated.emit()
            self.assertFalse(bar.isVisible())
            reported.clear()
            action[name].trigger()
            self.assertTrue(bar.isVisible(), f"{name} opens the search")
            self.assertTrue(until(lambda: reported and reported[-1] > 3), name)
            with mock.patch.object(self.window.view, "find", wraps=self.window.view.find) as finding:
                escape.activated.emit()
            finding.assert_called_once_with("")
        self.assertFalse(bar.isVisible())

    def test_a_link_clicked_with_ctrl_shift_or_the_middle_button_is_followed(self) -> None:
        """Für diese Klicks verlangt Chromium ein neues Fenster; die Hilfe folgt dem Link
        wie einem einfachen Klick: ein Dokument hier, eine Adresse im Netz im Browser."""
        from PySide6.QtTest import QTest
        button, modifier = QtCore.Qt.MouseButton, QtCore.Qt.KeyboardModifier

        def centre(selector: str) -> QtCore.QPoint:
            box = json.loads(self.js(f"(() => {{ const b = document.querySelector('{selector}')"
                                     ".getBoundingClientRect(); return JSON.stringify([b.left + b.width / 2,"
                                     " b.top + b.height / 2]); })()"))
            return QtCore.QPoint(int(box[0]), int(box[1]))
        for pressed, held in ((button.MiddleButton, modifier.NoModifier), (button.LeftButton, modifier.ControlModifier),
                              (button.LeftButton, modifier.ShiftModifier)):
            self.show("OVERVIEW.md")
            self.js("window.scrollTo(0, 0)")
            where = centre('a[href="README.md"]')
            self.go(lambda: QTest.mouseClick(self.window.view.focusProxy(), pressed, held, where))
            self.assertEqual(self.window.current().document, "README.md", (pressed, held))
        self.show("OVERVIEW.md")
        self.js("window.scrollTo(0, 0); document.body.insertAdjacentHTML('afterbegin',"
                " '<a id=\"web\" href=\"https://example.org/seite\">Web</a>')")
        with mock.patch.object(QtGui.QDesktopServices, "openUrl") as browser:
            QTest.mouseClick(self.window.view.focusProxy(), button.MiddleButton, modifier.NoModifier, centre("#web"))
            self.assertTrue(until(lambda: browser.called))
        browser.assert_called_once_with(QtCore.QUrl("https://example.org/seite"))
        self.assertEqual(self.window.current().document, "OVERVIEW.md")

    def test_a_link_reached_by_keyboard_gets_a_square_ring(self) -> None:
        """Der Fokus der Tastatur (:focus-visible): ein eckiger Rahmen in der Akzentfarbe
        statt des runden, orangen von Chromium, so wie die Seite die Regel liest, in
        beiden Themes.  Ohne Fokus des Fensters, den ein unsichtbares nicht bekommt,
        lässt sich nur die Regel prüfen, nicht der gezeichnete Rahmen."""
        self.show("OVERVIEW.md")
        rule = (f"Array.from(document.getElementById('{STYLE_ID}').sheet.cssRules)"
                ".filter(r => r.selectorText === ':focus-visible')"
                ".map(r => [r.style.outlineStyle, r.style.outlineWidth, r.style.outlineColor,"
                " r.style.outlineOffset].join(' ')).join('|')")
        for name in ("light", "dark"):
            theme.set_theme(name)
            accent = rgb(theme.PALETTES[name]["accent"])
            self.assertTrue(until(lambda: self.js(rule) == f"solid 2px {accent} 1px", 3.0), (name, self.js(rule)))

    def test_a_minimised_window_comes_back_as_it_was(self) -> None:
        """F1 holt die minimierte Hilfe zurück, wie die Taskleiste es täte: maximiert,
        wenn sie es war, sonst in ihrer Grösse."""
        from app.help.window import show_help

        def normal() -> None:
            self.window.showNormal()
            self.window.resize(1100, 800)
        self.addCleanup(normal)
        self.show("README.md")
        self.window.showMaximized()
        self.window.showMinimized()
        self.go(lambda: show_help("OVERVIEW.md"))
        self.assertTrue(self.window.isMaximized())
        self.assertFalse(self.window.isMinimized())
        normal()
        self.window.showMinimized()
        show_help("OVERVIEW.md")
        self.assertFalse(self.window.isMinimized() or self.window.isMaximized())
        self.assertEqual(self.window.size(), QtCore.QSize(1100, 800))

    def test_no_word_of_code_breaks_after_a_hyphen(self) -> None:
        """In keinem Dokument fällt ein Wort mit Bindestrich im Code des Texts auf zwei
        Zeilen («--» und «plant»), und keine Seite rollt dafür zur Seite."""
        words = 0
        for document in DOCUMENTS:
            self.show(document.path)
            found = json.loads(self.js(
                f"(() => {{ const w = Array.from(document.querySelectorAll('code .{WHOLE}'));"
                " return JSON.stringify([w.length, w.filter(e => new Set(Array.from(e.getClientRects())"
                ".map(r => Math.round(r.top))).size > 1).map(e => e.textContent),"
                " document.documentElement.scrollWidth <= window.innerWidth]); })()"))
            words += found[0]
            self.assertEqual(found[1:], [[], True], document.path)
        self.assertGreater(words, 50)

    def test_a_theme_switch_keeps_document_and_place(self) -> None:
        self.show("ARCHITECTURE.md#5-vertrag-c-das-angereicherte-ifc-fdkmapping--ifcsimulation")
        before = self.scrolled()
        self.assertGreater(before, 100)
        loads = []
        self.window.view.loadFinished.connect(loads.append)
        self.addCleanup(self.window.view.loadFinished.disconnect, loads.append)
        for name in ("light", "dark"):
            theme.set_theme(name)
            ground = theme.PALETTES[name][PAGE]
            self.assertTrue(until(lambda: self.js("getComputedStyle(document.body).backgroundColor") == rgb(ground)))
            self.assertEqual(self.window.view.page().backgroundColor(), QtGui.QColor(ground))
            self.assertEqual(self.window.current().document, "ARCHITECTURE.md")
            self.assertAlmostEqual(self.scrolled(), before, delta=2)
        self.assertNotIn(True, loads, "the page is restyled, not loaded again")

    def test_a_theme_switch_while_a_page_loads_reaches_it(self) -> None:
        """Die Seite im Laden ist mit dem alten Stylesheet gebaut; sie bekommt das neue."""
        self.show("README.md")
        self.go(lambda: (self.window.open("OVERVIEW.md"), theme.set_theme("light")))
        light = rgb(theme.PALETTES["light"][PAGE])
        self.assertTrue(until(lambda: self.js("getComputedStyle(document.body).backgroundColor") == light))
        theme.set_theme("dark")
        dark = rgb(theme.PALETTES["dark"][PAGE])
        self.assertTrue(until(lambda: self.js("getComputedStyle(document.body).backgroundColor") == dark))

    def test_f1_opens_the_document_of_each_page(self) -> None:
        from app.project import Project
        from app.window import MainWindow
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        main = MainWindow(StubWorkspace([]))
        self.addCleanup(main.deleteLater)
        self.addCleanup(main.close)
        view = main.open_project(Project.create(Path(tmp.name) / "p", "Test", "schaltposten").folder)
        pages = [(lambda s=step: view.show_step(s, force=True), document)
                 for step, document in (("schema", "dxfSchema/README.md"), ("mapping", "fdkMapping/README.md"),
                                        ("simulation", "ifcSimulation/README.md"))]
        pages += [(view.show_config, "variants/README.md"), (lambda: main.tabs.setCurrentIndex(0), "README.md")]
        for enter, document in pages:
            enter()
            self.go(main.help_action.trigger)
            self.assertEqual(self.window.current().document, document)
            self.assertTrue(self.window.isVisible())
        # F1 noch einmal auf derselben Seite: Das Fenster bleibt, wo es war
        self.go(lambda: self.window.view.scroll_to("", 600))
        self.assertGreater(self.scrolled(), 500)
        main.help_action.trigger()
        settle()
        self.assertGreater(self.scrolled(), 500)

    def test_the_help_and_the_3d_view_share_the_process(self) -> None:
        """Die 3D-Ansicht (OpenGL) zeichnet, auch wenn die Hilfe offen ist, und die Hilfe neben ihr."""
        from ifcSimulation.gui.viewer import Viewer3D
        from ifcSimulation.tests.test_viewcube import block
        viewer = Viewer3D()
        self.addCleanup(viewer.deleteLater)
        self.addCleanup(viewer.close)
        viewer.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
        viewer.resize(320, 240)
        viewer.show()
        viewer.grab()
        if viewer.gl is None:
            self.skipTest("no OpenGL context")
        viewer.set_geometry({"block": block((-1, -1, 0), (1, 1, 1))})
        viewer.paint({"block": ("#d64541", 1.0)})
        self.show("ifcSimulation/README.md")
        image = viewer.grab().toImage()
        red = [QtGui.QColor(image.pixel(x, y)) for x in range(0, image.width(), 9) for y in range(0, image.height(), 9)]
        self.assertTrue(any(c.red() > c.blue() + 60 for c in red), "the block is drawn")

        def drawn() -> bool:
            page = self.window.view.grab().toImage()
            return len({page.pixel(x, y) for x in range(0, page.width(), 11) for y in range(0, 200, 11)}) > 2
        self.assertTrue(until(drawn), "the page is drawn")

    def test_no_button_ends_in_an_ellipsis(self) -> None:
        """Wie in test_look für die übrigen Fenster: Kein Knopf der Hilfe endet auf
        «…» oder «...», auch nicht in der offenen Suchleiste."""
        self.show("README.md")
        self.window.find_bar.open()
        self.addCleanup(self.window.find_bar.close_bar)
        texts = [button.text() for button in self.window.findChildren(QtWidgets.QAbstractButton)]
        self.assertTrue({"Weiter", "Zurück"} <= set(texts), texts)
        self.assertEqual([text for text in texts if text.rstrip().endswith(("…", "..."))], [])

    def test_the_wheel_changes_no_choice(self) -> None:
        """Wie in test_wheel für die übrigen Fenster: Ein Auswahlfeld oder eine
        Reiterleiste der Hilfe gibt das Mausrad weiter (common.wheel).  Die Hilfe hat
        selbst keins; je eines zur Probe in der offenen Suchleiste zeigt, dass der
        Stil der Anwendung das Fenster mit QtWebEngine und die Leiste erreicht, und
        die Schleife prüft auch jedes, das die Hilfe später bekommt.  Über dem Baum
        rollt das Rad, das gewählte Kapitel bleibt."""
        from common import wheel
        from tests.test_wheel import Guarded, a_combo_box, turn
        self.show("README.md")
        find_bar = self.window.find_bar
        find_bar.open()
        self.addCleanup(find_bar.close_bar)
        tabs = QtWidgets.QTabBar()
        for title in ("Eins", "Zwei", "Drei"):
            tabs.addTab(title)
        probes = [a_combo_box(), tabs]
        for probe in probes:
            find_bar.layout().addWidget(probe)
            self.addCleanup(probe.setParent, None)    # danach gehört es Python und geht mit dem Test
        guarded = [w for w in self.window.findChildren(QtWidgets.QWidget) if isinstance(w, wheel.GUARDED)]
        for probe in probes:
            self.assertTrue(any(w is probe for w in guarded), f"{type(probe).__name__}: the walk reaches it")
        for widget in guarded:
            Guarded.assert_passes_the_wheel_on(self, widget, f"{type(widget).__name__} in the help")
        self.addCleanup(self.window.resize, self.window.size())
        self.window.resize(1100, 120)                 # mehr Kapitel, als der Baum zeigt
        settle()
        tree, chosen = self.window.tree, self.window.tree.currentItem()
        bar = tree.verticalScrollBar()
        self.assertGreater(bar.maximum(), 0)
        bar.setValue(0)
        self.assertTrue(turn(tree.viewport()), "the tree takes the wheel")
        self.assertGreater(bar.value(), 0, "and scrolls")
        self.assertIs(tree.currentItem(), chosen, "the chapter stays")


if __name__ == "__main__":
    unittest.main()
