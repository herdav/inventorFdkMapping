"""
SimulationPanel: the switching simulation and the IDS check in one widget.
Left the views (lenses), the
switches, the sectors and the check; in the middle the 3D view, and below
it the logic table when it is docked; right the structure of the IFC and
the inspector.  The logic table can also live in a window of its own, and
the report of the check always does; both stay open beside the panel.

It knows files only through load_ifc(), load_json() and set_ids(); the
standalone window and the IFCMapping app put their own file rows around it
and decide where a scenario or a report is written and how the IDS is
opened.  What it tells them:

    status(text, level)        one line for a status bar
    model_loaded(Loaded)       a model was read
    checked(IdsResult)         the check ran
    scenario_changed()         a switch moved or the lens changed
    selection_changed(gid)     the selected element, "" for none
    ids_requested()            the user wants to open the IDS
"""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from common.theme import COLOURS
from common.widgets import heading
from ifcSimulation.conventions import Conventions
from ifcSimulation.graph import default_state
from ifcSimulation.gui.controls import CheckCard, LensBar, PaletteChooser, SectorList, SwitchList
from ifcSimulation.gui.dialogs import IdsReportDialog, IdsRulesDialog
from ifcSimulation.gui.inspector import Inspector
from ifcSimulation.gui.logictable import LogicTable, LogicTableWindow
from ifcSimulation.gui.tree import StructureTree
from ifcSimulation.gui.viewer import Viewer3D
from ifcSimulation.ids import Ids, IdsResult, parse_ids, run_ids
from ifcSimulation.ifc import read_ifc
from ifcSimulation.lenses import DEFAULT_PALETTE, PALETTES, Context, build_lenses, palette, state_colour
from ifcSimulation.model import Index, Loaded
from ifcSimulation.modeljson import adopt_default_state, load_model_json
from ifcSimulation.simulate import Simulation, simulate


class SimulationPanel(QtWidgets.QWidget):

    status = QtCore.Signal(str, str)
    model_loaded = QtCore.Signal(object)
    checked = QtCore.Signal(object)
    scenario_changed = QtCore.Signal()
    selection_changed = QtCore.Signal(str)
    ids_requested = QtCore.Signal()

    def __init__(self, conv: Conventions | None = None) -> None:
        super().__init__()
        self.conv = conv or Conventions()
        self.lenses = build_lenses(self.conv)
        self.lens_id = self.lenses[0].id
        self.palette_id = DEFAULT_PALETTE
        self.focus_type: str | None = None
        self.current: Loaded | None = None
        self.index: Index | None = None
        self.state: dict[str, str] = {}
        self.sim: Simulation | None = None
        self.selected: str | None = None
        self.ids: Ids | None = None
        self.ids_problem: str | None = None
        self.result: IdsResult | None = None
        self.context: Context | None = None
        self.logic_table: LogicTable | None = None
        self.logic_window: LogicTableWindow | None = None
        self.logic_docked = False
        self.report_dialog: IdsReportDialog | None = None
        self._build()
        self.draw()

    # ── layout ─────────────────────────────────────────────────────────────

    def _build(self) -> None:
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.split = QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal)
        self.split.addWidget(self._left_column())
        self.split.addWidget(self._centre())
        self.split.addWidget(self._right_column())
        self.split.setStretchFactor(0, 0)
        self.split.setStretchFactor(1, 1)
        self.split.setStretchFactor(2, 0)
        self.split.setSizes([290, 720, 420])
        layout.addWidget(self.split, 1)

    def _left_column(self) -> QtWidgets.QWidget:
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(260)
        body = QtWidgets.QWidget()
        column = QtWidgets.QVBoxLayout(body)
        column.setContentsMargins(0, 0, 8, 0)
        column.setSpacing(16)

        column.addWidget(heading("Ansicht"))
        self.lens_bar = LensBar()
        self.lens_bar.set_lenses(self.lenses, self.lens_id)
        self.lens_bar.chosen.connect(self.set_lens)
        column.addWidget(self.lens_bar)
        self.palette_chooser = PaletteChooser()
        self.palette_chooser.set_current(self.palette_id)
        self.palette_chooser.chosen.connect(self.set_palette)
        self.palette_chooser.focused.connect(self.set_focus_type)
        self.palette_chooser.setVisible(False)
        column.addWidget(self.palette_chooser)

        column.addWidget(heading("Schaltgeräte"))
        self.switches = SwitchList()
        self.switches.toggled.connect(self.toggle)
        self.switches.reset.connect(self.reset_state)
        self.switches.logic_table.connect(self.show_logic_table)
        column.addWidget(self.switches)

        column.addWidget(heading("Sektoren"))
        self.sectors = SectorList()
        column.addWidget(self.sectors)

        column.addWidget(heading("Prüfung"))
        self.check_card = CheckCard()
        self.check_card.run.connect(self.run_check)
        self.check_card.rules.connect(self.show_rules)
        self.check_card.report.connect(self.show_report)
        column.addWidget(self.check_card)
        column.addStretch(1)
        scroll.setWidget(body)
        return scroll

    def _centre(self) -> QtWidgets.QWidget:
        """The 3D view, and below it the place the logic table docks into."""
        self.centre_split = QtWidgets.QSplitter(QtCore.Qt.Orientation.Vertical)
        box = QtWidgets.QWidget()
        column = QtWidgets.QVBoxLayout(box)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(4)
        self.viewer = Viewer3D()
        self.viewer.picked.connect(self.select)
        column.addWidget(self.viewer, 1)
        self.hint = QtWidgets.QLabel("")
        self.hint.setWordWrap(True)
        self.hint.setStyleSheet(f"color: {COLOURS['warn']}; font-size: 12px;")
        column.addWidget(self.hint)
        self.centre_split.addWidget(box)
        self.dock_box = QtWidgets.QWidget()
        self.dock_layout = QtWidgets.QVBoxLayout(self.dock_box)
        self.dock_layout.setContentsMargins(0, 8, 0, 0)
        self.dock_box.hide()
        self.centre_split.addWidget(self.dock_box)
        self.centre_split.setStretchFactor(0, 3)
        self.centre_split.setStretchFactor(1, 2)
        return self.centre_split

    def _right_column(self) -> QtWidgets.QWidget:
        split = QtWidgets.QSplitter(QtCore.Qt.Orientation.Vertical)
        split.setMinimumWidth(280)
        top = QtWidgets.QWidget()
        column = QtWidgets.QVBoxLayout(top)
        column.setContentsMargins(8, 0, 0, 0)
        column.setSpacing(8)
        column.addWidget(heading("Struktur"))
        self.tree = StructureTree()
        self.tree.selected.connect(self.select)
        self.tree.framed.connect(self.frame)
        column.addWidget(self.tree, 1)
        split.addWidget(top)
        bottom = QtWidgets.QWidget()
        column = QtWidgets.QVBoxLayout(bottom)
        column.setContentsMargins(8, 0, 0, 0)
        column.setSpacing(8)
        column.addWidget(heading("Auswahl"))
        self.inspector = Inspector()
        column.addWidget(self.inspector, 1)
        split.addWidget(bottom)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 1)
        split.setSizes([420, 360])
        return split

    # ── configuration ──────────────────────────────────────────────────────

    def set_conventions(self, conv: Conventions) -> None:
        self.conv = conv
        self.lenses = build_lenses(conv)
        if not any(lens.id == self.lens_id for lens in self.lenses):
            self.lens_id = self.lenses[0].id
        self.lens_bar.set_lenses(self.lenses, self.lens_id)
        self.draw()

    def set_ids(self, path: Path | None) -> None:
        """Loads the IDS to check against; None means no check possible."""
        self.ids = None
        self.ids_problem = None
        self.result = None
        self._close_report()
        if path is None:
            self.ids_problem = "Keine IDS gewählt."
        elif not Path(path).exists():
            self.ids_problem = f"{Path(path).name} gibt es nicht."
        else:
            try:
                self.ids = parse_ids(Path(path).read_text(encoding="utf-8"), Path(path).stem)
            except Exception as exc:                      # noqa: BLE001
                self.ids_problem = f"{Path(path).name} ist keine lesbare IDS: {exc}"
        self._render_check()

    # ── loading ────────────────────────────────────────────────────────────

    def load_ifc(self, path: Path) -> bool:
        path = Path(path)
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        self.status.emit(f"{path.name} wird gelesen …", "muted")
        QtWidgets.QApplication.processEvents()
        try:
            loaded = read_ifc(path, self.conv)
        except Exception as exc:                          # noqa: BLE001
            QtWidgets.QApplication.restoreOverrideCursor()
            self.status.emit(f"{path.name} konnte nicht gelesen werden: {exc}", "error")
            return False
        QtWidgets.QApplication.restoreOverrideCursor()
        opened = adopt_default_state(loaded, path)
        if opened:
            loaded.warnings.append("Grundstellung aus model.json: offen sind " + ", ".join(opened))
        self._apply(loaded)
        return True

    def load_json(self, path: Path) -> bool:
        path = Path(path)
        try:
            loaded = load_model_json(path)
        except Exception as exc:                          # noqa: BLE001
            self.status.emit(f"{path.name} konnte nicht gelesen werden: {exc}", "error")
            return False
        self._apply(loaded)
        return True

    def clear(self) -> None:
        self.current = None
        self.index = None
        self.state = {}
        self.sim = None
        self.selected = None
        self.result = None
        self.focus_type = None
        self._close_report()
        self._follow_logic_table()
        self.viewer.clear()
        self.tree.set_structure([])
        self.hint.setText("")
        self.draw()

    def _apply(self, loaded: Loaded) -> None:
        self.current = loaded
        self.index = Index(loaded.model)
        self.state = default_state(loaded.model)
        self.selected = None
        self.result = None
        self.focus_type = None
        self._close_report()
        self.viewer.set_geometry(loaded.geometry)
        self.viewer.set_names({e["gid"]: e["name"] for e in loaded.model.get("elements", [])})
        self.tree.set_structure(loaded.structure)
        warnings = list(loaded.warnings)
        if not loaded.geometry:
            warnings.append("Keine Geometrie, das Modell wird nur als Graph und Struktur gezeigt")
        self.hint.setText("\n".join(warnings))
        self._follow_logic_table()
        self.draw()
        self.status.emit(f"Geladen: {self.summary()}", "step")
        self.model_loaded.emit(loaded)

    # ── scenario: switch positions and lens ────────────────────────────────

    def scenario(self) -> dict:
        return {"model": self.source_name, "state": dict(self.state), "lens": self.lens_id,
                "palette": self.palette_id}

    def apply_scenario(self, data: dict) -> bool:
        """Takes positions, lens and palette from a saved scenario of the
        same model."""
        if self.index is None or not data or data.get("model") != self.source_name:
            return False
        for gid, position in (data.get("state") or {}).items():
            if gid in self.index.elements:
                self.state[gid] = position
        lens = data.get("lens")
        if lens and any(l.id == lens for l in self.lenses):
            self.lens_id = lens
            self.lens_bar.set_current(lens)
        chosen = data.get("palette")
        if chosen in PALETTES:
            self.palette_id = chosen
            self.palette_chooser.set_current(chosen)
        self.draw()
        return True

    # ── interaction ────────────────────────────────────────────────────────

    def set_lens(self, lens_id: str) -> None:
        self.lens_id = lens_id
        self.draw()
        self.scenario_changed.emit()

    def set_palette(self, palette_id: str) -> None:
        if palette_id not in PALETTES:
            return
        self.palette_id = palette_id
        self.palette_chooser.set_current(palette_id)
        self.draw()
        self.scenario_changed.emit()

    def set_focus_type(self, key: str) -> None:
        """Shows one object type in colour and every other one grey, in the
        object type view; the same key again, or "", shows all of them."""
        self.focus_type = None if not key or key == self.focus_type else key
        self.draw()

    def select(self, gid: str | None) -> None:
        self.selected = self.index.resolve(gid) if self.index is not None else None
        self.viewer.highlight(self.selected)
        self.tree.select_gid(self.selected)
        self._render_selection()
        self.selection_changed.emit(self.selected or "")

    def frame(self, gid: str | None) -> None:
        self.viewer.frame_element(self.index.resolve(gid) if self.index is not None else None)

    def toggle(self, gid: str, closed: bool) -> None:
        self.state = dict(self.state)
        self.state[gid] = "closed" if closed else "open"
        self.draw()
        self.scenario_changed.emit()

    def reset_state(self) -> None:
        if self.current is None:
            return
        self.state = default_state(self.current.model)
        self.draw()
        self.scenario_changed.emit()

    def apply_state(self, state: dict) -> None:
        """Sets the positions a state names, a row of the logic table; the
        other elements keep theirs."""
        if self.index is None:
            return
        self.state = dict(self.state)
        for gid, position in state.items():
            if gid in self.index.elements:
                self.state[gid] = position
        self.draw()
        self.scenario_changed.emit()

    # ── the logic table ────────────────────────────────────────────────────

    def show_logic_table(self) -> None:
        """Every combination of positions, docked below the 3D view or in a
        window of its own, whichever was chosen last."""
        if self.index is None:
            return
        if self.logic_table is None:
            self.logic_table = LogicTable()
            self.logic_table.chosen.connect(self.apply_state)
            self.logic_table.dock_toggled.connect(lambda: self.dock_logic_table(not self.logic_docked))
            self.logic_table.close_requested.connect(self.hide_logic_table)
            self.logic_table.set_model(self.index, self.state)
        self._place_logic_table()

    def dock_logic_table(self, docked: bool) -> None:
        """Puts the logic table below the 3D view, or back into a window."""
        self.logic_docked = docked
        if self.logic_table is None:
            self.show_logic_table()
        else:
            self._place_logic_table()

    def hide_logic_table(self) -> None:
        if self.logic_docked:
            self.dock_box.hide()
        elif self.logic_window is not None:
            self.logic_window.close()

    @property
    def logic_table_shown(self) -> bool:
        if self.logic_table is None:
            return False
        if self.logic_docked:
            return not self.dock_box.isHidden()
        return self.logic_window is not None and self.logic_window.isVisible()

    def _place_logic_table(self) -> None:
        table = self.logic_table
        table.set_docked(self.logic_docked)
        if self.logic_docked:
            if self.logic_window is not None:
                self.logic_window.hide()
            self.dock_layout.addWidget(table)
            table.show()
            if self.dock_box.isHidden():
                self.dock_box.show()
                total = sum(self.centre_split.sizes()) or 900
                self.centre_split.setSizes([int(total * 0.58), int(total * 0.42)])
            return
        self.dock_box.hide()
        if self.logic_window is None:
            self.logic_window = LogicTableWindow(self)
        self.logic_window.hold(table)
        table.show()
        self.logic_window.show()
        self.logic_window.raise_()
        self.logic_window.activateWindow()

    def _follow_logic_table(self) -> None:
        """Another model, or none: a table on screen is built anew for it,
        one put away is dropped and built when it is asked for again."""
        table = self.logic_table
        if table is None:
            return
        if self.logic_table_shown and self.index is not None:
            table.set_model(self.index, self.state)
            return
        self.dock_box.hide()
        table.hide()
        table.setParent(None)
        table.deleteLater()
        self.logic_table = None
        if self.logic_window is not None:
            self.logic_window.close()
            self.logic_window.deleteLater()
            self.logic_window = None

    # ── checking ───────────────────────────────────────────────────────────

    @property
    def can_check(self) -> bool:
        return (self.ids is not None and self.current is not None
                and self.current.entities is not None)

    def run_check(self) -> IdsResult | None:
        if not self.can_check:
            return None
        self.result = run_ids(self.ids, self.current.entities)
        self._render_check()
        self.status.emit(f"Prüfung: {self.check_summary()}",
                         "warn" if self.result.failed else "step")
        self.checked.emit(self.result)
        return self.result

    def set_result(self, result: IdsResult | None) -> None:
        """Shows a result from an earlier run of the same model."""
        self.result = result
        self._render_check()

    def show_rules(self) -> None:
        """The rules of the IDS; from there the IDS itself opens.  Without a
        readable IDS the host is asked to open it right away."""
        if self.ids is None:
            self.ids_requested.emit()
            return
        IdsRulesDialog(self, self.ids, self.run_check if self.can_check else None,
                       self.ids_requested.emit).exec()

    def show_report(self) -> None:
        """The report in a window that stays open while objects are chosen
        from it."""
        if self.result is None or self.index is None:
            return
        self._close_report()
        self.report_dialog = IdsReportDialog(self, self.result, self.index.name, self.select)
        self.report_dialog.setModal(False)
        self.report_dialog.show()
        self.report_dialog.raise_()

    def _close_report(self) -> None:
        if self.report_dialog is not None:
            self.report_dialog.close()
            self.report_dialog.deleteLater()
            self.report_dialog = None

    # ── drawing ────────────────────────────────────────────────────────────

    def draw(self) -> None:
        if self.index is None:
            self.switches.render(None, {}, None)
            self.sectors.render(None, {}, None)
            self.palette_chooser.render(None, None)
            self.palette_chooser.setVisible(False)
            self._render_check()
            self.inspector.clear("Kein Modell geladen.")
            return
        self.sim = simulate(self.index, self.state)
        ctx = Context(self.index, self.state, self.sim, self.conv, palette(self.palette_id),
                      focus=self.focus_type)
        self.context = ctx
        self.palette_chooser.setVisible(self.lens_id == "objekttyp")
        self.palette_chooser.render(self.index, ctx)
        lens = next(l for l in self.lenses if l.id == self.lens_id)
        colours = {e["gid"]: lens.paint(e, ctx) for e in self.index.model["elements"]}
        self.viewer.paint(colours)
        self.viewer.highlight(self.selected)
        self.tree.paint(colours)
        self.switches.render(self.index, self.state, self.sim, ctx)
        self.sectors.render(self.index, self.state, self.sim)
        if self.logic_table is not None:
            self.logic_table.set_state(self.state)
        self._render_check()
        self._render_selection()

    def _render_selection(self) -> None:
        if self.index is None or self.sim is None or not self.selected:
            self.inspector.clear()
            return
        el = self.index.elements.get(self.selected)
        colour = (state_colour(el, self.context)[0]
                  if el is not None and self.context is not None else None)
        self.inspector.show_element(self.index, self.state, self.sim, self.selected,
                                    self.current.structure if self.current else [], colour)

    def _render_check(self) -> None:
        problem = self.ids_problem
        if self.ids is not None and self.current is not None and self.current.entities is None:
            problem = "Für die Prüfung muss ein IFC geladen sein, kein model.json."
        self.check_card.render(self.ids, self.result, self.can_check, problem)

    # ── what the outside wants to know ─────────────────────────────────────

    @property
    def source_path(self) -> Path | None:
        return Path(self.current.source) if self.current and self.current.source else None

    @property
    def source_name(self) -> str:
        return self.source_path.name if self.source_path else ""

    def summary(self) -> str:
        if self.index is None:
            return "kein Modell"
        return (f"{len(self.index.model['elements'])} Bauteile, "
                f"{len(self.index.sectors)} Sektoren, {len(self.index.switchable())} Schaltgeräte")

    def check_summary(self) -> str:
        if self.result is None or self.index is None:
            return "nicht geprüft"
        r = self.result
        return (f"{len(self.index.sectors)} Sektoren, IDS {r.passed} von {r.total} erfüllt"
                + (f", {r.failed} verletzt" if r.failed else "")
                + (f", {r.untested} ungeprüft" if r.untested else ""))

    def snapshot(self) -> QtGui.QImage:
        return self.viewer.snapshot()
