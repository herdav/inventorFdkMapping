"""
Das Aussehen, wie es nur die native Plattform zeigt: In der Zeile der Menüs
steht der Kippschalter des Themes mittig in der Höhe, und ein Menütitel unter
der Maus bleibt, wo er steht, bei 100 %, 175 % und 200 % und in beiden Themes.
Gemessen wird die Tinte im Bild der Zeile, in Pixeln des Geräts: beim Schalter
seine Spalten, bei einem Titel ein Buchstabe (k in Projekt, l in Hilfe).  Auf
welche Pixelzeile etwas rundet, zeigen erst die Schrift von Windows und die
jeweilige Skalierung; der offscreen-Plattform fehlt beides.  Eine Skalierung,
auf der der Bildschirm nicht steht, misst ein eigener Prozess, dem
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
LETTERS = {"Projekt": "k", "Hilfe": "l"}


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


def measure(row) -> dict[str, tuple[int, int]]:
    """Wo die Buchstaben aus LETTERS und der Kippschalter in der Zeile stehen, als
    {Name: (oberste, unterste Zeile)} in Pixeln des Geräts, ohne die Linie unter
    der Zeile.  Ein Menütitel steht mittig in seinem Eintrag."""
    image = row.grab().toImage()
    ratio = image.devicePixelRatio()
    bottom = int((row.height() - 1) * ratio)
    bar = row.bar
    found = {}
    for action in bar.actions():
        text = action.text().replace("&", "")
        item = bar.actionGeometry(action)
        metrics = QtGui.QFontMetricsF(bar.font())
        left = bar.mapTo(row, item.topLeft()).x() + (item.width() - metrics.horizontalAdvance(text)) / 2
        letter = LETTERS[text]
        start = left + metrics.horizontalAdvance(text[:text.index(letter)])
        end = start + metrics.horizontalAdvance(letter)
        found[f"{text}:{letter}"] = ink_rows(image, int(start * ratio) + 1, int(end * ratio) - 1, bottom)
    toggle = row.theme.toggle
    left = toggle.mapTo(row, QtCore.QPoint(0, 0)).x()
    found["toggle"] = ink_rows(image, int(left * ratio) + 2, int((left + toggle.width()) * ratio) - 3, bottom)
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
            self.assert_the_row(f"{percent} %")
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

    def assert_the_row(self, where: str) -> None:
        """In beiden Themes liegt die Mitte der Tinte des Kippschalters höchstens ein
        Pixel neben der Mitte der Zeile, und die Titel unter der Maus bleiben, wo sie
        standen."""
        row = self.window.menu_row
        bottom = round((row.height() - 1) * self.window.devicePixelRatioF())
        for name in ("dark", "light"):
            theme.set_theme(name)
            QTest.qWait(50)
            seen = measure(row)
            top, low = seen["toggle"]
            self.assertLessEqual(abs((top + low) - (bottom - 1)), 2, f"{where}, {name}: {seen['toggle']}")
        bar = row.bar
        none = QtCore.Qt.MouseButton.NoButton
        for action in bar.actions():
            centre = QtCore.QPointF(bar.actionGeometry(action).center())
            QtWidgets.QApplication.sendEvent(bar, QtGui.QMouseEvent(
                QtCore.QEvent.Type.MouseMove, centre, bar.mapToGlobal(centre), none, none,
                QtCore.Qt.KeyboardModifier.NoModifier))
            QTest.qWait(50)
            hovered = measure(row)
            for spot in seen:
                if spot != "toggle":
                    self.assertEqual(hovered[spot], seen[spot], f"{where}: {spot} with the mouse on {action.text()}")

    def test_at_100_percent(self) -> None:
        self.at(100)

    def test_at_175_percent(self) -> None:
        """Der Bildschirm, an dem die App entsteht."""
        self.at(175)

    def test_at_200_percent(self) -> None:
        self.at(200)


if __name__ == "__main__":
    unittest.main()
