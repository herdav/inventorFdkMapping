"""
Das Vorschaubild eines Projekts.  Schritt 3 schreibt es nach
out/simulation/vorschau.png, sobald seine Seite verschwindet: zu einem anderen
Schritt oder zur Konfiguration, auf den Reiter Start (bevor die Startseite
auffrischt), beim Schliessen von Reiter oder Fenster.  Nie ohne gezeichnete
Ansicht, nie für ein fremdes Modell, nie beim Minimieren, nie in einen gelöschten
Projektordner.  Es hinterlässt keine Spur in project.json oder im Schrittstatus.
Misslingt das Schreiben, bleibt das alte Bild ganz.

Die Startseite zeigt es links in jeder Projektzeile, seitenrichtig und mittig in
einem Rahmen in der Randfarbe.  Ohne Bild bleibt der Rahmen leer.  Sie liest eine
geänderte Datei neu, eine unveränderte nicht.  Sie zeichnet in Pixeln des
Bildschirms und folgt einem Wechsel des Themes.  Ein Projekt mit Bild lässt sich
weiterhin löschen.

Wie test_gui auf der offscreen-Plattform von Qt.  Dort gibt es kein OpenGL, darum
steht ein einfarbiges Bild für SimulationPanel.preview.  Das echte Bild der
3D-Ansicht prüft test_preview_gl, nativ.  Die Wahl des Themes landet in einer
INI-Datei der Tests.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

from app.config import variants  # noqa: E402
from app.project import PREVIEW_SIZE, Project  # noqa: E402
from app.startpage import PREVIEW, THUMBNAIL, StartPage  # noqa: E402
from app.steps import StepContext  # noqa: E402
from app.steps.simulation import SimulationStep  # noqa: E402
from app.window import MainWindow  # noqa: E402
from common import theme  # noqa: E402
from ifcSimulation.gui.panel import SimulationPanel  # noqa: E402
from tests.test_contracts import build_ifc  # noqa: E402
from tests.qtapp import StubWorkspace, application  # noqa: E402
from tests.test_theme import discard_windows  # noqa: E402

DARK, LIGHT = theme.PALETTES["dark"], theme.PALETTES["light"]
MAGENTA, CYAN = "#ff00ff", "#00ffff"         # Farben, die sonst nirgends vorkommen
YES = QtWidgets.QMessageBox.StandardButton.Yes


def picture(width: int, height: int, colour: str = MAGENTA) -> QtGui.QImage:
    """Ein einfarbiges Bild, vormultipliziert wie das der 3D-Ansicht."""
    image = QtGui.QImage(width, height, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QtGui.QColor(colour))
    return image


def where(image: QtGui.QImage, colour: str, area: QtCore.QRect | None = None) -> QtCore.QRect:
    """Das Rechteck um alle Pixel einer Farbe, in Pixeln des Bilds, nur innerhalb von
    area; leer, wenn keines sie hat."""
    image = image.convertToFormat(QtGui.QImage.Format.Format_RGB32)
    rows = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine())
    bgr = rows[:, :image.width() * 4].reshape(image.height(), image.width(), 4)[:, :, :3]
    wanted = QtGui.QColor(colour)
    hit = np.all(bgr == (wanted.blue(), wanted.green(), wanted.red()), axis=2)
    if area is not None:
        inside = np.zeros_like(hit)
        inside[area.top():area.bottom() + 1, area.left():area.right() + 1] = True
        hit &= inside
    ys, xs = np.nonzero(hit)
    if not len(xs):
        return QtCore.QRect()
    return QtCore.QRect(int(xs.min()), int(ys.min()), int(xs.max() - xs.min()) + 1, int(ys.max() - ys.min()) + 1)


def model_project(root: Path, name: str = "Mini") -> Project:
    """Ein Projekt, das in Schritt 3 steht und dort das kleinste angereicherte IFC als
    eigenes Modell lädt."""
    source = root / f"{name}.ifc"
    build_ifc(source)
    project = Project.create(root / name, name, "schaltposten", ifc=source)
    project.enriched_ifc.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(source, project.enriched_ifc)
    project.current_step = "simulation"
    project.save()
    return project


def discard(widget: QtWidgets.QWidget) -> None:
    """Schliesst und löscht ein Fenster samt seinen Widgets."""
    widget.close()
    widget.deleteLater()
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)


class SavingThePreview(unittest.TestCase):
    """Wann Schritt 3 das Bild schreibt und wann nicht."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = application()

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.image = picture(*PREVIEW_SIZE)
        patcher = mock.patch.object(SimulationPanel, "preview", return_value=self.image)
        self.preview = patcher.start()
        self.addCleanup(patcher.stop)
        self.folder = model_project(self.root).folder
        self.path = Project.load(self.folder).preview_path

    def step_page(self) -> SimulationStep:
        """Die Seite von Schritt 3 für sich, als Fenster gezeigt, mit dem eigenen Modell."""
        project = Project.load(self.folder)
        page = SimulationStep(StepContext.build(project, variants.resolve_variant(project)))
        self.addCleanup(discard, page)
        page.enter()
        page.show()
        self.assertIsNotNone(page.panel.current, "the own model is shown")
        return page

    def test_every_way_of_leaving_step_three_writes_the_view(self) -> None:
        """Zu einem anderen Schritt, zur Konfiguration, auf den Reiter Start, beim
        Schliessen von Reiter oder Fenster: Jedes Mal liegt das Bild der Ansicht da,
        doppelt so gross wie auf der Startseite.  Beim Reiter Start entsteht es vor dem
        Auffrischen, so zeigt die Zeile es sofort.  Danach lässt sich das Projekt löschen."""
        window = MainWindow(StubWorkspace([self.folder]))
        self.addCleanup(discard, window)
        window.show()
        view = window.open_project(self.folder)
        self.assertEqual(view.current_step(), "simulation")
        self.assertIsNotNone(view.pages["simulation"].panel.current, "the own model is shown")
        self.assertFalse(self.path.exists(), "nothing while the page is visible")

        def written(why: str) -> None:
            self.assertTrue(self.path.exists(), why)
            self.path.unlink()
        view.show_step("mapping")
        self.preview.assert_called_with(*PREVIEW_SIZE)
        saved = QtGui.QImage(str(self.path))
        self.assertEqual(((saved.width(), saved.height()), saved.pixelColor(10, 10).name()),
                         (PREVIEW_SIZE, MAGENTA))
        written("another step")
        view.show_step("simulation")
        view.show_config()
        written("the configuration page")
        view.show_step("simulation")
        window.tabs.setCurrentIndex(0)
        shown = window.start.list.item(0).data(PREVIEW)
        self.assertEqual(shown.pixelColor(0, 0).name(), MAGENTA, "the start page shows it at once")
        written("the start tab")
        window.tabs.setCurrentIndex(1)
        self.assertTrue(window.close_view(view))
        self.assertIsNotNone(window.start.list.item(0).data(PREVIEW), "the start page shows it")
        written("closing the tab")
        window.open_project(self.folder)
        window.close()
        self.assertTrue(self.path.exists(), "closing the window")
        with mock.patch.object(QtWidgets.QMessageBox, "warning", return_value=YES):
            self.assertTrue(window.delete_project(self.folder))
        self.assertFalse(self.folder.exists(), "a project with its preview can be deleted")

    def test_no_preview_without_a_drawn_view_for_a_foreign_model_or_when_minimised(self) -> None:
        page = self.step_page()
        self.preview.return_value = QtGui.QImage()          # die Ansicht war noch nie zu sehen
        with self.assertNoLogs("app.steps.simulation"):
            page.hide()
        self.assertFalse(self.path.exists(), "a null image is skipped, quietly")
        self.preview.return_value = self.image
        page.show()
        page.showMinimized()
        self.app.processEvents()
        self.assertFalse(self.path.exists(), "minimising does not count")
        page.showNormal()
        self.app.processEvents()
        other = self.root / "fremd.ifc"
        build_ifc(other)
        with mock.patch.object(QtWidgets.QFileDialog, "getOpenFileName", return_value=(str(other), "")):
            page.open_ifc()                                 # «IFC öffnen …»
        self.assertEqual(page.panel.source_path, other)
        page.hide()
        self.assertFalse(self.path.exists(), "a model from elsewhere is not the project's")
        page.show()
        page.from_step_button.click()                       # wieder das eigene
        page.hide()
        self.assertTrue(self.path.exists(), "the own model again")
        page.show()
        shutil.rmtree(self.folder)                          # von Hand gelöscht, während es offen ist
        page.hide()
        self.assertFalse(self.folder.exists(), "a project that is gone is not made again")

    def test_a_save_leaves_project_json_and_the_steps_alone(self) -> None:
        """Das Bild zählt für keinen Schritt.  project.json bleibt Byte für Byte gleich,
        samt Zeitstempel der Datei.  Status, Fingerabdruck und Änderungszeit des Projekts
        bleiben.  Ein erledigter Schritt 3 bleibt erledigt."""
        page = self.step_page()
        project = page.project
        project.check_report_path.parent.mkdir(parents=True, exist_ok=True)
        project.check_report_path.write_text("# ok", encoding="utf-8")
        project.complete_step("simulation", "geprüft")
        project.save()
        before = (project.file.read_bytes(), project.file.stat().st_mtime_ns)
        steps, modified = {s: st.as_json() for s, st in project.steps.items()}, project.modified
        self.assertTrue(page.save_preview())
        self.path.unlink()
        page.hide()
        self.assertTrue(self.path.exists())
        self.assertEqual((project.file.read_bytes(), project.file.stat().st_mtime_ns), before)
        self.assertEqual({s: st.as_json() for s, st in project.steps.items()}, steps)
        self.assertEqual(project.modified, modified)
        self.assertEqual(Project.load(project.folder).status_of("simulation"), "done")
        start = StartPage(StubWorkspace([self.folder]))
        self.addCleanup(discard, start)
        start.refresh()
        self.assertIn("3 erledigt", start.list.item(0).text())

    def test_a_failed_write_keeps_the_old_preview_and_only_logs(self) -> None:
        """Lässt sich das Bild nicht ersetzen (eine gesperrte Datei), bleibt das alte
        ganz.  Keine halbe Datei liegt daneben.  Lässt sich der Ordner nicht anlegen,
        geht es ebenso still weiter."""
        page = self.step_page()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        picture(8, 8, CYAN).save(str(self.path))
        old = self.path.read_bytes()
        with mock.patch.object(QtCore.QSaveFile, "commit", return_value=False), \
                self.assertLogs("app.steps.simulation", "WARNING"):
            self.assertFalse(page.save_preview())
        self.assertEqual(self.path.read_bytes(), old)
        self.assertEqual([p.name for p in self.path.parent.iterdir()], ["vorschau.png"])
        shutil.rmtree(self.path.parent)
        self.path.parent.write_text("kein Ordner", encoding="utf-8")
        with self.assertLogs("app.steps.simulation", "WARNING"):
            page.hide()
        self.assertFalse(page.isVisible(), "the page went all the same")


class StartPagePreviews(unittest.TestCase):
    """Wie die Startseite die Bilder zeigt."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = application()
        discard_windows(cls.app)          # ein Wechsel des Themes poliert sonst auch, was andere liegen liessen

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.settings = QtCore.QSettings(str(root / "settings.ini"), QtCore.QSettings.Format.IniFormat)
        patcher = mock.patch.object(theme, "theme_settings", return_value=self.settings)
        patcher.start()
        self.addCleanup(patcher.stop)
        theme.apply_theme(self.app, "dark")
        self.projects = [Project.create(root / key, name, "schaltposten")
                         for key, name in (("a", "Mit Bild"), ("b", "Quadratisch"), ("c", "Ohne Bild"))]
        self.write(self.projects[0], picture(*PREVIEW_SIZE))
        self.write(self.projects[1], picture(100, 100, CYAN))
        self.page = StartPage(StubWorkspace([p.folder for p in self.projects]))
        self.page.resize(1000, 1200)
        self.page.show()
        self.page.refresh()

    def tearDown(self) -> None:
        theme.set_theme("dark")
        discard(self.page)
        # Erst schreiben, dann den Ordner löschen: Sonst schriebe QSettings später und
        # legte ihn unter %TEMP% wieder an
        self.settings.sync()
        self.tmp.cleanup()

    @staticmethod
    def write(project: Project, image: QtGui.QImage) -> None:
        project.preview_path.parent.mkdir(parents=True, exist_ok=True)
        image.save(str(project.preview_path))

    def option(self, row: int) -> tuple[QtWidgets.QStyleOptionViewItem, QtCore.QModelIndex]:
        """Was die Liste dem Delegate für eine Zeile gibt."""
        listing = self.page.list
        item = listing.item(row)
        option = QtWidgets.QStyleOptionViewItem()
        listing.initViewItemOption(option)
        option.rect = listing.visualItemRect(item)
        index = listing.indexFromItem(item)
        self.page.delegate.initStyleOption(option, index)
        return option, index

    def frame(self, row: int) -> QtCore.QRect:
        """Wo der Rahmen einer Zeile steht, im Viewport der Liste."""
        return self.page.delegate.frame_rect(self.option(row)[0])

    def shot(self) -> QtGui.QImage:
        return self.page.list.viewport().grab().toImage()

    def test_a_preview_in_its_frame_and_an_empty_frame_without(self) -> None:
        """Ein Bild füllt den Rahmen, ein quadratisches steht seitenrichtig in der Mitte.
        Ohne Bild bleibt der Rahmen leer.  Die zwei Textzeilen stehen daneben."""
        self.assertEqual(THUMBNAIL * 2, QtCore.QSize(*PREVIEW_SIZE), "the file is twice the size shown")
        listing, image = self.page.list, self.shot()
        self.assertEqual([listing.item(r).data(PREVIEW) is not None for r in range(3)], [True, True, False])
        inner = THUMBNAIL.height()
        for row, colour, drawn in ((0, MAGENTA, THUMBNAIL), (1, CYAN, QtCore.QSize(inner, inner)),
                                   (2, None, None)):
            frame = self.frame(row)
            inside = frame.adjusted(1, 1, -1, -1)
            self.assertEqual(inside.size(), THUMBNAIL)
            self.assertTrue(listing.visualItemRect(listing.item(row)).contains(frame), row)
            for corner in (frame.topLeft(), frame.topRight(), frame.bottomLeft(), frame.bottomRight()):
                self.assertEqual(image.pixelColor(corner).name(), DARK["border"], (row, corner))
            if colour is None:
                self.assertEqual(where(image, DARK["canvas"], frame), inside, "an empty frame")
            else:
                offset = (THUMBNAIL.width() - drawn.width()) // 2
                self.assertEqual(where(image, colour, frame),
                                 QtCore.QRect(inside.topLeft() + QtCore.QPoint(offset, 0), drawn), row)
            self.assertEqual(len(listing.item(row).text().split("\n")), 2, "the two lines of text stay")

    def test_a_changed_file_is_read_again_and_an_unchanged_one_is_not(self) -> None:
        listing = self.page.list
        first = listing.item(0).data(PREVIEW)
        self.page.refresh()
        self.assertEqual(listing.item(0).data(PREVIEW).cacheKey(), first.cacheKey(), "the same file, kept")
        path = self.projects[0].preview_path
        stamp = path.stat().st_mtime_ns
        picture(*PREVIEW_SIZE, CYAN).save(str(path))
        # Die Uhr der Platte ist grob: Ein neues Bild bekommt hier sicher eine neue Zeit
        os.utime(path, ns=(stamp + 10 ** 9, stamp + 10 ** 9))
        self.page.refresh()
        again = listing.item(0).data(PREVIEW)
        self.assertNotEqual(again.cacheKey(), first.cacheKey())
        self.assertEqual(again.pixelColor(0, 0).name(), CYAN)
        self.assertEqual(where(self.shot(), CYAN, self.frame(0)), self.frame(0).adjusted(1, 1, -1, -1))
        path.unlink()
        self.page.refresh()
        self.assertIsNone(listing.item(0).data(PREVIEW), "gone: the frame is empty again")

    def test_frame_ground_and_rows_follow_the_theme(self) -> None:
        """Rahmen und Grund des Bilds holen ihre Farben beim Zeichnen.  Die Zeilen (eine
        gewöhnliche, eine abwechselnde) und ihr Text folgen dem Stylesheet."""
        listing = self.page.list
        empty = self.frame(2)
        plain, alternate = (listing.visualItemRect(listing.item(row)) for row in (2, 1))
        # Rahmen und Grund des leeren Bilds, dann zwischen Rahmen und Text der Grund der Zeilen
        points = (empty.topLeft(), empty.center(),
                  QtCore.QPoint(empty.right() + 3, plain.top() + 1),
                  QtCore.QPoint(empty.right() + 3, alternate.top() + 1))

        def seen() -> list[str]:
            image = self.shot()
            return [image.pixelColor(point).name() for point in points]
        self.assertEqual(seen(), [DARK["border"], DARK["canvas"], DARK["surface"], DARK["raised"]])
        theme.set_theme("light")
        self.assertEqual(seen(), [LIGHT["border"], LIGHT["canvas"], LIGHT["surface"], LIGHT["raised"]])
        self.assertEqual(listing.item(0).foreground().color().name(), LIGHT["text"])

    def test_the_picture_is_drawn_in_pixels_of_the_screen(self) -> None:
        """Bei doppelter Auflösung landet jedes Pixel der Datei auf einem des Bildschirms;
        bei 150 % wird das Bild einmal auf die Pixel des Bildschirms verkleinert."""
        option, index = self.option(0)
        option.rect = QtCore.QRect(QtCore.QPoint(0, 0), option.rect.size())
        canvas = QtGui.QImage(option.rect.size() * 2, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
        canvas.setDevicePixelRatio(2.0)
        canvas.fill(QtCore.Qt.GlobalColor.transparent)
        painter = QtGui.QPainter(canvas)
        self.page.delegate.paint(painter, option, index)
        painter.end()
        self.assertEqual(where(canvas, MAGENTA).size(), QtCore.QSize(*PREVIEW_SIZE))
        image = self.page.list.item(0).data(PREVIEW)
        pixmap = self.page.delegate._pixmap(image, THUMBNAIL, 1.5)
        self.assertEqual((pixmap.width(), pixmap.height(), pixmap.devicePixelRatio()), (192, 120, 1.5))
        self.assertIs(self.page.delegate._pixmap(image, THUMBNAIL, 1.5), pixmap, "scaled once")


if __name__ == "__main__":
    unittest.main()
