"""
Das Aussehen, wie es nur die native Plattform zeigt: Die Wörter des Schalters
«Hell | Dunkel» stehen auf der Grundlinie der Menütitel «Projekt» und «Hilfe»,
bei 100 %, 175 % und 200 % und in beiden Themes, und ein Titel unter der Maus
bleibt, wo er steht.  Gemessen wird die Tinte gleicher Buchstaben (l in Hilfe,
Hell und Dunkel, k in Projekt und Dunkel) im Bild der Zeile, in Pixeln des
Geräts.  Ob zwei Texte auf dieselbe Pixelzeile runden, zeigt erst die Schrift
von Windows bei der jeweiligen Skalierung; der offscreen-Plattform fehlt sie,
und was dort steht, hängt davon ab, welche Schrift sie findet.  Eine
Skalierung, auf der der Bildschirm nicht steht, misst ein eigener Prozess, dem
QT_SCALE_FACTOR den Bildschirm dorthin stellt; das Fenster erscheint nie auf dem
Bildschirm.  In der Sammlung auf der offscreen-Plattform werden die Tests
übersprungen; für sich allein laufen sie unter Windows:

    python -m unittest tests.test_look_native      (aus ifcMapping/, ohne QT_QPA_PLATFORM)

Darum stellt dieses Modul, anders als test_look, die Plattform nicht selbst ein.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

from common import theme
from tests.qtapp import StubWorkspace, application

ROOT = Path(__file__).resolve().parents[1]
LETTERS = {"Projekt": "k", "Hilfe": "l", "Hell": "l", "Dunkel": "kl"}   # dieselben in Titeln und Wörtern


def ink_rows(image: QtGui.QImage, left: int, right: int, bottom: int) -> tuple[int, int]:
    """Die erste und die letzte Zeile über bottom, in der die Spalten left bis right
    Tinte tragen: mehr als die Hälfte des grössten Abstands zum Grund, dem
    häufigsten Farbton dort."""
    rows, columns = range(bottom), range(left, right + 1)
    ground = QtGui.QColor(Counter(image.pixel(x, y) for x in columns for y in rows).most_common(1)[0][0])

    def distance(x: int, y: int) -> int:
        colour = QtGui.QColor(image.pixel(x, y))
        return (abs(colour.red() - ground.red()) + abs(colour.green() - ground.green())
                + abs(colour.blue() - ground.blue()))
    profile = [max(distance(x, y) for x in columns) for y in rows]
    inked = [y for y in rows if profile[y] > max(profile) / 2]
    return inked[0], inked[-1]


def letters(row) -> dict[str, tuple[int, int]]:
    """Wo die Buchstaben aus LETTERS in der Zeile stehen, als {«Wort:Buchstabe»:
    (oberste, unterste Zeile)} in Pixeln des Geräts.  Ein Menütitel steht mittig
    in seinem Eintrag, ein Wort des Schalters links in seinem Label."""
    image = row.grab().toImage()
    ratio = image.devicePixelRatio()
    bottom = int((row.height() - 1) * ratio)        # ohne die Linie unter der Zeile
    bar = row.bar
    places = []
    for action in bar.actions():
        text = action.text().replace("&", "")
        item = bar.actionGeometry(action)
        width = QtGui.QFontMetricsF(bar.font()).horizontalAdvance(text)
        places.append((text, bar.mapTo(row, item.topLeft()).x() + (item.width() - width) / 2, bar.font()))
    for word in (row.theme.light, row.theme.dark):
        places.append((word.text(), word.mapTo(row, QtCore.QPoint(0, 0)).x(), word.font()))
    found = {}
    for text, left, font in places:
        metrics = QtGui.QFontMetricsF(font)
        for letter in LETTERS.get(text, ""):
            start = left + metrics.horizontalAdvance(text[:text.index(letter)])
            end = start + metrics.horizontalAdvance(letter)
            found[f"{text}:{letter}"] = ink_rows(image, int(start * ratio) + 1, int(end * ratio) - 1, bottom)
    return found


class MenuLine(unittest.TestCase):
    """Die Zeile der Menüs im Hauptfenster, das nie auf dem Bildschirm erscheint;
    nur unter Windows mit seiner Qt-Plattform."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = application()
        if sys.platform != "win32" or cls.app.platformName() != "windows":
            raise unittest.SkipTest("needs Windows and its Qt platform (run without QT_QPA_PLATFORM)")

    def setUp(self) -> None:
        from app.window import MainWindow
        tmp = tempfile.TemporaryDirectory()
        settings = QtCore.QSettings(str(Path(tmp.name) / "settings.ini"), QtCore.QSettings.Format.IniFormat)
        patcher = mock.patch.object(theme, "theme_settings", return_value=settings)
        patcher.start()
        self.window = MainWindow(StubWorkspace([]))
        self.window.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.window.resize(900, 300)
        self.window.show()
        QTest.qWait(50)

        def discard() -> None:
            theme.set_theme("dark")
            self.window.hide()                    # nicht close(): keine Rückfrage
            self.window.deleteLater()
            QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
            patcher.stop()
            settings.sync()                       # erst schreiben, dann den Ordner löschen
            tmp.cleanup()
        self.addCleanup(discard)

    def at(self, percent: int) -> None:
        """Misst bei percent: hier, wenn der Bildschirm dieses Prozesses so steht, sonst
        in einem eigenen Prozess, der denselben Test bei percent ausführt."""
        ratio = self.window.devicePixelRatioF()
        if round(ratio * 100) == percent:
            self.assert_on_one_line(f"{percent} %")
            return
        if "QT_SCALE_FACTOR" in os.environ:       # schon gesetzt, von diesem Test oder von aussen
            self.skipTest(f"the screen stands at {round(ratio * 100)} %, set from outside")
        env = {key: value for key, value in os.environ.items() if key != "QT_QPA_PLATFORM"}
        env["QT_SCALE_FACTOR"] = repr(percent / 100 / ratio)
        test = f"{__name__}.{type(self).__name__}.{self._testMethodName}"
        result = subprocess.run([sys.executable, "-m", "unittest", test], cwd=ROOT, env=env,
                                capture_output=True, text=True, encoding="utf-8", errors="replace",
                                timeout=120)
        self.assertEqual(result.returncode, 0, f"{percent} %:\n{result.stderr[-3000:]}")
        self.assertIn("Ran 1 test", result.stderr)
        self.assertNotIn("skipped", result.stderr, f"{percent} %: the process stood at another scale")

    def assert_on_one_line(self, where: str) -> None:
        """In beiden Themes steht jeder Buchstabe in Titeln und Wörtern auf denselben
        Pixelzeilen, und «Hilfe» unter der Maus bleibt, wo es stand."""
        row = self.window.menu_row
        for name in ("dark", "light"):
            theme.set_theme(name)
            QTest.qWait(50)
            seen = letters(row)
            self.assertEqual(len(seen), 5, seen)
            for letter in ("k", "l"):
                rows = {spot: place for spot, place in seen.items() if spot.endswith(letter)}
                self.assertEqual(len(set(rows.values())), 1, f"{where}, {name}: {rows}")
        bar = row.bar
        centre = QtCore.QPointF(bar.actionGeometry(bar.actions()[-1]).center())
        none = QtCore.Qt.MouseButton.NoButton
        QtWidgets.QApplication.sendEvent(bar, QtGui.QMouseEvent(
            QtCore.QEvent.Type.MouseMove, centre, bar.mapToGlobal(centre), none, none,
            QtCore.Qt.KeyboardModifier.NoModifier))
        QTest.qWait(50)
        self.assertEqual(letters(row)["Hilfe:l"], seen["Hilfe:l"], f"{where}: «Hilfe» under the mouse")

    def test_at_100_percent(self) -> None:
        self.at(100)

    def test_at_175_percent(self) -> None:
        """Der Bildschirm, an dem die App entsteht."""
        self.at(175)

    def test_at_200_percent(self) -> None:
        self.at(200)


if __name__ == "__main__":
    unittest.main()
