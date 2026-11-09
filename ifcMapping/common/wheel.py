"""
wheel: das Mausrad verstellt weder ein Auswahlfeld noch einen Reiter.

Qt lässt ein QComboBox unter dem Mauszeiger mit jedem Dreh am Rad seine Auswahl
wechseln, ein QTabBar seinen Reiter.  Das geschieht auch, wenn der Benutzer nur
die Tabelle, Spalte oder Seite darum rollen wollte.  In der Tabelle «Verknüpfungen»
von Schritt 1 stellte so ein Dreh die Rolle eines Schalters um.  Hier geht das Rad
über einem Auswahlfeld oder einer Reiterleiste an das, was darum liegt.  Den Fokus
bekommen sie davon auch nicht.  Eine offene Auswahlliste rollt wie gewohnt; Klicks
und Tasten wählen wie gewohnt.

apply_theme setzt einmal app_style() als Stil der Anwendung: Fusion mit einem Haken
beim Polieren.  Qt poliert jedes Widget über den Stil, bevor es sich zeigt (das
Stylesheet reicht das an ihn weiter).  Dabei bekommt jedes Auswahlfeld und jede
Reiterleiste den Filter PassWheel.  Der gibt ein Radereignis als nicht angenommen
zurück.  Qt reicht es dann dem Elternwidget weiter.

Verworfen: Mit den Stilhinweisen SH_ComboBox_AllowWheelScrolling und
SH_TabBar_AllowWheelScrolling behielte eine Reiterleiste das Rad.  Ein Stil, der
Hinweise in Python beantwortet, liefe bei jeder Stilabfrage durch Python.  Ein Filter
auf der ganzen Anwendung liefe bei jedem Ereignis.  Der Haken kostet nur einen Aufruf
pro Polieren plus die Ereignisse der Auswahlfelder und Reiterleisten.

Liegt ein Widget mit Fokusregel WheelFocus unter dem Zeiger, gibt Qt ihm den Fokus
schon vor dem Radereignis.  Jedes QComboBox hat diese Regel von Haus aus.  Die
nächste Pfeiltaste stellte es dann um.  In einer Tabelle sprang die gewählte Zeile
mit.  Darum setzt der Haken beim Polieren WheelFocus auf StrongFocus herab.  Klick
und Tabulatortaste geben den Fokus wie gewohnt.  Eine Fokusregel, die ein Widget
selbst setzt, bleibt.
"""

from __future__ import annotations

import shiboken6
from PySide6 import QtCore, QtWidgets

GUARDED = (QtWidgets.QComboBox, QtWidgets.QTabBar)     # was das Rad weitergibt
WHEEL = QtCore.QEvent.Type.Wheel


class PassWheel(QtCore.QObject):
    """Der Filter an einem Auswahlfeld oder einer Reiterleiste: Das Rad geht weiter,
    alles andere kommt unverändert an."""

    def eventFilter(self, obj: QtCore.QObject, event: QtCore.QEvent) -> bool:   # noqa: N802
        if event.type() != WHEEL:
            return False
        event.ignore()          # nicht angenommen: Qt gibt es dem Elternwidget
        return True             # und das Widget selbst sieht es nicht


class WheelStyle(QtWidgets.QProxyStyle):
    """Fusion, nur legt er beim Polieren PassWheel an Auswahlfelder und Reiterleisten
    und nimmt ihnen die Fokusregel WheelFocus."""

    def __init__(self) -> None:
        super().__init__("Fusion")
        self.passer = PassWheel(self)

    def polish(self, target) -> None:          # ein Widget, die Anwendung oder eine Palette
        if isinstance(target, GUARDED):
            target.installEventFilter(self.passer)       # ein zweites Mal setzt ihn nicht doppelt
            if target.focusPolicy() == QtCore.Qt.FocusPolicy.WheelFocus:
                target.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus)    # nur das Rad fokussiert nicht
        super().polish(target)


_style: WheelStyle | None = None


def app_style() -> WheelStyle:
    """Der Stil für QApplication.setStyle, nur einmal angelegt.  Jeder Aufruf gibt
    denselben zurück, so stapelt sich nichts.  Das Modul hält ihn, damit Python ihn
    nicht wegräumt, solange Qt ihn braucht."""
    global _style
    if _style is None or not shiboken6.isValid(_style):
        _style = WheelStyle()
    return _style
