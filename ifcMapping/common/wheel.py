"""
wheel — das Mausrad verstellt weder ein Auswahlfeld noch einen Reiter.

Qt lässt ein QComboBox unter dem Mauszeiger mit jedem Dreh am Rad seine
Auswahl wechseln und ein QTabBar seinen Reiter, auch wenn der Benutzer nur die
Tabelle, die Spalte oder die Seite darum rollen wollte; in der Tabelle
«Verknüpfungen» von Schritt 1 stellte so ein Dreh die Rolle eines Schalters
um.  Hier geht das Rad über einem Auswahlfeld oder einer Reiterleiste an das,
was darum liegt, als wären sie nicht da; auch den Fokus bekommen sie davon
nicht.  Eine offene Auswahlliste rollt wie bisher, Klicks und Tasten wählen wie
bisher.

apply_theme setzt einmal app_style() als Stil der Anwendung: Fusion mit einem
Haken beim Polieren.  Qt poliert jedes Widget über den Stil, bevor es sich
zeigt (das Stylesheet reicht das an ihn weiter), und dabei bekommt jedes
Auswahlfeld und jede Reiterleiste den Filter PassWheel.  Der gibt ein
Radereignis als nicht angenommen zurück, und Qt reicht es dem Elternwidget
weiter.  Die Stilhinweise SH_ComboBox_AllowWheelScrolling und
SH_TabBar_AllowWheelScrolling genügten nicht: Eine Reiterleiste behielte das
Rad, statt es weiterzugeben, und ein Stil, der Hinweise in Python beantwortet,
liefe bei jeder der vielen Stilabfragen durch Python, ein Filter auf der
ganzen Anwendung bei jedem Ereignis.  So kostet es einen Aufruf pro Polieren
und die Ereignisse der Auswahlfelder und Reiterleisten selbst.

Den Fokus gibt Qt schon vor dem Ereignis dem Widget unter dem Zeiger, wenn
seine Fokusregel WheelFocus ist, wie bei jedem QComboBox von Haus aus; die
nächste Pfeiltaste stellte es dann um, und in einer Tabelle sprang die gewählte
Zeile mit.  Darum setzt der Haken beim Polieren WheelFocus auf StrongFocus
herab.  Klick und Tabulatortaste geben den Fokus wie bisher, und eine
Fokusregel, die ein Widget selbst setzt, bleibt.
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
    """Der Stil für QApplication.setStyle, nur einmal angelegt: Jeder Aufruf gibt
    denselben zurück, so stapelt sich nichts, und das Modul hält ihn, damit Python
    ihn nicht wegräumt, solange Qt ihn braucht."""
    global _style
    if _style is None or not shiboken6.isValid(_style):
        _style = WheelStyle()
    return _style
