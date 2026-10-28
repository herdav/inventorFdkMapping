"""
The three step pages of a project.  Each is a QWidget that gets a
StepContext (project, variant, conventions), shows a header, its own body
and a NavBar, and talks to the ProjectView through signals:

    completed(summary)   the step finished its work on the current files
    go(step)             navigate to another step
    project_changed()    inputs or files of the project changed, save and
                         refresh the sidebar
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
    project: Project
    variant: Variant
    drawing: DrawingConventions
    mapping: MappingConventions
    simulation: SimConventions

    @classmethod
    def build(cls, project: Project, variant: Variant) -> "StepContext":
        ctx = cls(project, variant, DrawingConventions(), MappingConventions(), SimConventions())
        ctx.rebind(variant)
        return ctx

    def rebind(self, variant: Variant) -> None:
        """The configuration changed (adapted, saved, taken back): the
        conventions of all three steps follow.  The pages are told through
        their reload()."""
        self.variant = variant
        self.drawing = DrawingConventions.from_variant(variant)
        self.mapping = MappingConventions.from_variant(variant)
        self.simulation = SimConventions.from_variant(variant)


class StepPage(QtWidgets.QWidget):

    completed = QtCore.Signal(str)
    go = QtCore.Signal(str)
    project_changed = QtCore.Signal()

    step = ""

    def __init__(self, ctx: StepContext) -> None:
        super().__init__()
        self.ctx = ctx

    @property
    def project(self) -> Project:
        return self.ctx.project

    def enter(self) -> None:
        """Called whenever the page becomes the current one."""

    def can_leave(self) -> bool:
        return True

    def reload(self) -> None:
        """The project files or the configuration changed underneath (a
        snapshot was restored, the variant was adapted).  The page drops
        what it holds; the next enter() reads again."""
