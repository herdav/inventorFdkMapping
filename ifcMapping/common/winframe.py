"""
winframe — die Fensterrahmen unter Windows passend zum Theme: eine dunkle
oder eine helle Titelleiste und eckige Ecken, auch wo Windows 11 sie rundet.

Titelleiste, Rahmen und Ecken eines Fensters zeichnet der Desktop Window
Manager (DWM).  window_attributes() nennt, was jedes Fenster bei ihm gesetzt
bekommt; ein weiteres Attribut kommt dort dazu und gilt dann für jedes Fenster.
follow() setzt die Attribute an allen offenen Fenstern und legt einmal einen
Ereignisfilter auf die Anwendung, der sie an jedem Fenster setzt, das sich
zeigt, bevor es auf dem Bildschirm erscheint: Hauptfenster, Dialoge,
Meldungen, Menüs, die Liste eines Auswahlfelds, Tooltips.  Ausserhalb von
Windows, auf einer anderen Qt-Plattform (offscreen) oder ohne dwmapi tut nichts
hier etwas, und ein Fehler des DWM wird übergangen: Der Rahmen ist dann der,
den Windows gibt (Windows 10 kennt die Ecken nicht und lehnt nur dieses
Attribut ab).  Die Dateidialoge des Systems zeichnet Windows selbst.
"""

from __future__ import annotations

import ctypes
import sys
from functools import lru_cache

import shiboken6
from PySide6 import QtCore, QtWidgets

DWMWA_USE_IMMERSIVE_DARK_MODE = 20       # 1 dunkle Titelleiste, 0 helle
DWMWA_WINDOW_CORNER_PREFERENCE = 33      # wie Windows 11 die Ecken zeichnet
DWMWCP_DONOTROUND = 1                    # eckig
SHOW = QtCore.QEvent.Type.Show


def window_attributes(dark: bool) -> dict[int, int]:
    """Die DWM-Attribute jedes Fensters im Theme: Attribut -> Wert."""
    return {DWMWA_USE_IMMERSIVE_DARK_MODE: 1 if dark else 0,
            DWMWA_WINDOW_CORNER_PREFERENCE: DWMWCP_DONOTROUND}


@lru_cache(maxsize=None)
def _setter():
    """DwmSetWindowAttribute aus dwmapi.dll mit Argumenttypen, oder None ohne Windows."""
    if sys.platform != "win32":
        return None
    try:
        from ctypes import wintypes
        function = ctypes.WinDLL("dwmapi").DwmSetWindowAttribute
    except (AttributeError, ImportError, OSError):
        return None
    function.argtypes = (wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD)
    function.restype = ctypes.c_long                 # HRESULT, 0 heisst gesetzt
    return function


def supported(app: QtWidgets.QApplication) -> bool:
    """True, wenn sich Rahmen setzen lassen: Qt-Plattform «windows» und dwmapi vorhanden."""
    return app.platformName() == "windows" and _setter() is not None


def style_window(widget: QtWidgets.QWidget, dark: bool) -> bool:
    """Setzt die Attribute an einem Fenster; False, wenn eines nicht gesetzt wurde."""
    setter = _setter()
    if setter is None:
        return False
    try:
        hwnd = int(widget.winId())
        done = True
        for attribute, value in window_attributes(dark).items():
            data = ctypes.c_int(value)
            done = setter(hwnd, attribute, ctypes.byref(data), ctypes.sizeof(data)) == 0 and done
        return done
    except Exception:                                # noqa: BLE001  der Rahmen bleibt, wie er ist
        return False


class _ShowFilter(QtCore.QObject):
    """Setzt die Attribute an jedem Fenster, das sich zeigt; jedes Ereignis geht unverändert weiter."""

    def __init__(self, app: QtWidgets.QApplication, dark: bool) -> None:
        super().__init__(app)
        self.dark = dark

    def eventFilter(self, obj: QtCore.QObject, event: QtCore.QEvent) -> bool:   # noqa: N802
        # Jedes Ereignis der Anwendung kommt hier vorbei, darum zuerst der billigste Vergleich
        if event.type() == SHOW and obj.isWidgetType() and obj.isWindow():
            style_window(obj, self.dark)
        return False


_filter: _ShowFilter | None = None


def follow(app: QtWidgets.QApplication, dark: bool) -> None:
    """Rahmt jedes offene Fenster für das Theme und, über den Filter, jedes, das
    sich später zeigt."""
    global _filter
    if not supported(app):
        return
    if _filter is None or not shiboken6.isValid(_filter):
        _filter = _ShowFilter(app, dark)
        app.installEventFilter(_filter)
    _filter.dark = dark
    for widget in app.topLevelWidgets():
        if widget.isVisible():
            style_window(widget, dark)
