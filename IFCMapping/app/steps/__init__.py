"""
Die drei Schrittseiten eines Projekts.  Jede ist ein QWidget, das einen
StepContext (Projekt, Variante, Konventionen) bekommt, einen Kopf, ihren
eigenen Inhalt und eine NavBar zeigt und über Signale mit der ProjectView
spricht:

    completed(summary)   der Schritt hat seine Arbeit auf den aktuellen Dateien beendet
    go(step)             zu einem anderen Schritt wechseln
    project_changed()    Eingaben oder Dateien des Projekts haben sich geändert,
                         speichern und die Seitenleiste auffrischen
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6 import QtCore, QtWidgets

from app.project import Project
from common.variant import Variant
from dxfSchema.conventions import Conventions as DrawingConventions
from fdkMapping.conventions import Conventions as MappingConventions
from ifcSimulation.conventions import Conventions as SimConventions


@dataclass
class StepContext:
    """Was alle Schrittseiten eines Projekts teilen: Projekt, Variante und die
    Konventionen der drei Pakete.
    """
    project: Project
    variant: Variant
    drawing: DrawingConventions
    mapping: MappingConventions
    simulation: SimConventions

    @classmethod
    def build(cls, project: Project, variant: Variant) -> "StepContext":
        """Baut den Kontext und leitet die Konventionen aus der Variante her."""
        ctx = cls(project, variant, DrawingConventions(), MappingConventions(), SimConventions())
        ctx.rebind(variant)
        return ctx

    def rebind(self, variant: Variant) -> None:
        """Die Konfiguration hat sich geändert (angepasst, gespeichert,
        zurückgenommen): Die Konventionen aller drei Schritte folgen.  Die Seiten
        erfahren es über ihr reload()."""
        self.variant = variant
        self.drawing = DrawingConventions.from_variant(variant)
        self.mapping = MappingConventions.from_variant(variant)
        self.simulation = SimConventions.from_variant(variant)


class StepPage(QtWidgets.QWidget):
    """Die Basis einer Schrittseite mit den Signalen completed, go und project_changed."""

    completed = QtCore.Signal(str)
    go = QtCore.Signal(str)
    project_changed = QtCore.Signal()

    step = ""

    def __init__(self, ctx: StepContext) -> None:
        super().__init__()
        self.ctx = ctx

    @property
    def project(self) -> Project:
        """Das Projekt dieser Seite."""
        return self.ctx.project

    def enter(self) -> None:
        """Wird aufgerufen, wann immer die Seite zur aktuellen wird."""

    def can_leave(self) -> bool:
        """False hält den Wechsel auf; die Seite fragt vorher nach ungespeicherter Arbeit."""
        return True

    def reload(self) -> None:
        """Die Projektdateien oder die Konfiguration haben sich darunter geändert
        (ein Stand wurde wiederhergestellt, die Variante angepasst).  Die Seite
        verwirft, was sie hält; das nächste enter() liest neu."""
