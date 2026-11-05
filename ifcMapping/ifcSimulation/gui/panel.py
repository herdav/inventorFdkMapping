"""
SimulationPanel: die Schaltsimulation und die IDS-Prüfung in einem Widget.
Links die Ansichten (Linsen), die Schalter, die Sektoren und die Prüfung; in
der Mitte die 3D-Ansicht, darunter die Logiktabelle, wenn sie angedockt ist;
rechts die Struktur des IFC und der Inspektor.  Die Logiktabelle kann auch in
einem eigenen Fenster stehen, der Prüfbericht tut das immer; beide bleiben
neben dem Panel offen.

Dateien kennt es nur über load_ifc(), load_json() und set_ids(); das
eigenständige Fenster und die ifcMapping-App legen ihre eigenen Dateizeilen
darum und entscheiden, wohin ein Szenario oder ein Bericht geschrieben und wie
die IDS geöffnet wird.  Was es ihnen meldet:

    status(text, level)        eine Zeile für eine Statusleiste
    model_loaded(Loaded)       ein Modell wurde gelesen
    checked(IdsResult)         die Prüfung lief
    scenario_changed()         ein Schalter hat sich bewegt oder die Linse gewechselt
    selection_changed(gid)     das gewählte Element, "" für keines
    ids_requested()            der Benutzer will die IDS öffnen
"""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from common.theme import notifier, set_tone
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
    """Das Panel von Schritt 3; Signale siehe Moduldokumentation."""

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
        # Vom Gastgeber gesetzt: () -> Path | None, der Bericht als Datei, den der
        # Prüfbericht öffnen kann; ohne (das eigenständige Fenster) gibt es den Knopf nicht
        self.report_file = None
        self._build()
        self.draw()
        notifier.changed.connect(self._follow_theme)

    # ── Aufbau ────────────────────────────────────────────────────────────────

    def _build(self) -> None:
        """Drei Spalten in einem Splitter: Bedienung, 3D-Ansicht, Struktur und Auswahl."""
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
        """Die linke Spalte: Ansicht, Schaltgeräte, Sektoren und Prüfung, scrollbar."""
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
        """Die 3D-Ansicht und darunter der Platz, an dem die Logiktabelle andockt."""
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
        self.hint.setStyleSheet("font-size: 12px;")
        set_tone(self.hint, "warn")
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
        """Die rechte Spalte: Strukturbaum oben, Inspektor unten."""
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

    # ── Konfiguration ─────────────────────────────────────────────────────────

    def set_conventions(self, conv: Conventions) -> None:
        """Übernimmt neue Konventionen und baut die Linsen danach neu."""
        self.conv = conv
        self.lenses = build_lenses(conv)
        if not any(lens.id == self.lens_id for lens in self.lenses):
            self.lens_id = self.lenses[0].id
        self.lens_bar.set_lenses(self.lenses, self.lens_id)
        self.draw()

    def set_ids(self, path: Path | None) -> None:
        """Lädt die IDS, gegen die geprüft wird; None heisst, keine Prüfung möglich."""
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

    # ── Laden ─────────────────────────────────────────────────────────────────

    def load_ifc(self, path: Path) -> bool:
        """Liest ein angereichertes IFC samt Geometrie; False, wenn das misslingt."""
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
        """Liest eine model.json (ohne Geometrie); False, wenn das misslingt."""
        path = Path(path)
        try:
            loaded = load_model_json(path)
        except Exception as exc:                          # noqa: BLE001
            self.status.emit(f"{path.name} konnte nicht gelesen werden: {exc}", "error")
            return False
        self._apply(loaded)
        return True

    def clear(self) -> None:
        """Vergisst das Modell und leert alle Ansichten."""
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
        """Zeigt ein gelesenes Modell in Grundstellung und meldet model_loaded."""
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

    # ── Szenario: Schalterstellungen und Linse ────────────────────────────────

    def scenario(self) -> dict:
        """Was ein Szenario speichert: Modellname, Stellungen, Linse und Palette."""
        return {"model": self.source_name, "state": dict(self.state), "lens": self.lens_id,
                "palette": self.palette_id}

    def apply_scenario(self, data: dict) -> bool:
        """Übernimmt Stellungen, Linse und Palette aus einem gespeicherten Szenario
        desselben Modells."""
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

    # ── Bedienung ─────────────────────────────────────────────────────────────

    def set_lens(self, lens_id: str) -> None:
        """Wechselt die Ansicht (Linse) und zeichnet neu; der Umschalter zeigt sie,
        auch wenn der Wechsel nicht von ihm kam."""
        self.lens_id = lens_id
        self.lens_bar.set_current(lens_id)
        self.draw()
        self.scenario_changed.emit()

    def set_palette(self, palette_id: str) -> None:
        """Wechselt die Farbpalette der Objekttyp-Linse."""
        if palette_id not in PALETTES:
            return
        self.palette_id = palette_id
        self.palette_chooser.set_current(palette_id)
        self.draw()
        self.scenario_changed.emit()

    def set_focus_type(self, key: str) -> None:
        """Zeigt einen Objekttyp in Farbe und alle anderen grau, in der Ansicht
        Objekttyp; derselbe Schlüssel noch einmal oder "" zeigt wieder alle."""
        self.focus_type = None if not key or key == self.focus_type else key
        self.draw()

    def select(self, gid: str | None) -> None:
        """Wählt ein Element (ein Port steht für sein Element) in Ansicht, Baum und Inspektor."""
        self.selected = self.index.resolve(gid) if self.index is not None else None
        self.viewer.highlight(self.selected)
        self.tree.select_gid(self.selected)
        self._render_selection()
        self.selection_changed.emit(self.selected or "")

    def frame(self, gid: str | None) -> None:
        """Rückt ein Element in der 3D-Ansicht ins Bild."""
        self.viewer.frame_element(self.index.resolve(gid) if self.index is not None else None)

    def toggle(self, gid: str, closed: bool) -> None:
        """Öffnet oder schliesst einen Schalter und rechnet neu."""
        self.state = dict(self.state)
        self.state[gid] = "closed" if closed else "open"
        self.draw()
        self.scenario_changed.emit()

    def reset_state(self) -> None:
        """Setzt alle Schalter zurück in die Grundstellung des Modells."""
        if self.current is None:
            return
        self.state = default_state(self.current.model)
        self.draw()
        self.scenario_changed.emit()

    def apply_state(self, state: dict) -> None:
        """Setzt die Stellungen, die ein Zustand nennt, eine Zeile der Logiktabelle;
        die übrigen Elemente behalten ihre."""
        if self.index is None:
            return
        self.state = dict(self.state)
        for gid, position in state.items():
            if gid in self.index.elements:
                self.state[gid] = position
        self.draw()
        self.scenario_changed.emit()

    # ── die Logiktabelle ──────────────────────────────────────────────────────

    def show_logic_table(self) -> None:
        """Jede Kombination von Stellungen, angedockt unter der 3D-Ansicht oder in
        einem eigenen Fenster, je nachdem, was zuletzt gewählt wurde."""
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
        """Setzt die Logiktabelle unter die 3D-Ansicht oder zurück in ein Fenster."""
        self.logic_docked = docked
        if self.logic_table is None:
            self.show_logic_table()
        else:
            self._place_logic_table()

    def hide_logic_table(self) -> None:
        """Räumt die Logiktabelle weg, angedockt oder im Fenster."""
        if self.logic_docked:
            self.dock_box.hide()
        elif self.logic_window is not None:
            self.logic_window.close()

    @property
    def logic_table_shown(self) -> bool:
        """True, solange die Logiktabelle sichtbar ist, angedockt oder im Fenster."""
        if self.logic_table is None:
            return False
        if self.logic_docked:
            return not self.dock_box.isHidden()
        return self.logic_window is not None and self.logic_window.isVisible()

    def _place_logic_table(self) -> None:
        """Setzt die Tabelle an ihren Platz: in den Dock-Bereich oder ins eigene Fenster."""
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
        """Ein anderes Modell oder keines: Eine sichtbare Tabelle wird dafür neu
        gebaut, eine weggeräumte verworfen und erst wieder gebaut, wenn man sie verlangt."""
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

    # ── Prüfen ────────────────────────────────────────────────────────────────

    @property
    def can_check(self) -> bool:
        """True, wenn IDS und IFC (mit Entities) geladen sind."""
        return (self.ids is not None and self.current is not None
                and self.current.entities is not None)

    def run_check(self) -> IdsResult | None:
        """Führt die IDS-Prüfung aus, zeigt das Ergebnis und meldet checked."""
        if not self.can_check:
            return None
        self.result = run_ids(self.ids, self.current.entities)
        self._render_check()
        self.status.emit(f"Prüfung: {self.check_summary()}",
                         "warn" if self.result.failed else "step")
        self.checked.emit(self.result)
        return self.result

    def set_result(self, result: IdsResult | None) -> None:
        """Zeigt ein Ergebnis aus einem früheren Lauf desselben Modells."""
        self.result = result
        self._render_check()

    def show_rules(self) -> None:
        """Die Regeln der IDS; von dort öffnet sich die IDS selbst.  Ohne lesbare IDS
        wird der Gastgeber gleich gebeten, sie zu öffnen."""
        if self.ids is None:
            self.ids_requested.emit()
            return
        self._show_rule(None)

    def _show_rule(self, focus: int | None) -> None:
        """Die Regeln der IDS, mit focus (ab 0) bei dieser Regel."""
        IdsRulesDialog(self, self.ids, self.run_check if self.can_check else None,
                       self.ids_requested.emit, focus).exec()

    def show_report(self) -> None:
        """Der Bericht in einem Fenster, das offen bleibt, während daraus Objekte
        gewählt werden.  Seine Regeln führen zu denen der IDS, solange es dieselben
        sind; ein Ergebnis aus einem früheren Lauf kann zu einer anderen IDS gehören."""
        if self.result is None or self.index is None:
            return
        self._close_report()
        path = self.report_file() if self.report_file is not None else None
        same = self.ids is not None and [s.name for s in self.ids.specs] == [s.name for s in self.result.specs]
        self.report_dialog = IdsReportDialog(self, self.result, self.index.name, self.select,
                                             self.ids.schema if self.ids is not None else None,
                                             path if path is not None and path.exists() else None,
                                             self._show_rule if same else None)
        self.report_dialog.setModal(False)
        self.report_dialog.show()
        self.report_dialog.raise_()

    def _close_report(self) -> None:
        """Schliesst einen offenen Prüfbericht."""
        if self.report_dialog is not None:
            self.report_dialog.close()
            self.report_dialog.deleteLater()
            self.report_dialog = None

    # ── Zeichnen ──────────────────────────────────────────────────────────────

    def draw(self) -> None:
        """Simuliert den aktuellen Zustand und bringt alle Ansichten auf diesen Stand."""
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

    def _follow_theme(self, _theme: str) -> None:
        """Ein anderes Theme: Was seine Farben beim Bauen bekommt (Legende, Prüfkarte,
        Inspektor), wird neu gebaut; die 3D-Ansicht zeichnet sich neu."""
        self.draw()

    def _render_selection(self) -> None:
        """Zeigt das gewählte Element im Inspektor, in der Farbe der aktuellen Linse."""
        if self.index is None or self.sim is None or not self.selected:
            self.inspector.clear()
            return
        el = self.index.elements.get(self.selected)
        colour = (state_colour(el, self.context)[0]
                  if el is not None and self.context is not None else None)
        self.inspector.show_element(self.index, self.state, self.sim, self.selected,
                                    self.current.structure if self.current else [], colour)

    def _render_check(self) -> None:
        """Zeichnet die Prüfkarte; ohne IFC (nur model.json) mit Hinweis."""
        problem = self.ids_problem
        if self.ids is not None and self.current is not None and self.current.entities is None:
            problem = "Für die Prüfung muss ein IFC geladen sein, kein model.json."
        self.check_card.render(self.ids, self.result, self.can_check, problem)

    # ── was die Umgebung wissen will ──────────────────────────────────────────

    @property
    def source_path(self) -> Path | None:
        """Die Datei des geladenen Modells, oder None."""
        return Path(self.current.source) if self.current and self.current.source else None

    @property
    def source_name(self) -> str:
        """Der Dateiname des geladenen Modells, "" ohne Modell."""
        return self.source_path.name if self.source_path else ""

    def summary(self) -> str:
        """Eine Zeile über das Modell: Bauteile, Sektoren, Schaltgeräte."""
        if self.index is None:
            return "kein Modell"
        return (f"{len(self.index.model['elements'])} Bauteile, "
                f"{len(self.index.sectors)} Sektoren, {len(self.index.switchable())} Schaltgeräte")

    def check_summary(self) -> str:
        """Eine Zeile über die Prüfung: Sektoren und IDS-Ergebnis."""
        if self.result is None or self.index is None:
            return "nicht geprüft"
        r = self.result
        return (f"{len(self.index.sectors)} Sektoren, IDS {r.passed} von {r.total} erfüllt"
                + (f", {r.failed} verletzt" if r.failed else "")
                + (f", {r.untested} ungeprüft" if r.untested else ""))

    def snapshot(self) -> QtGui.QImage:
        """Die 3D-Ansicht als Bild, so wie der Bildschirm sie zeigt, ohne Würfel,
        Umschalter und Achsenkreuz; deckend, auch wo durchscheinende Teile und das
        Raster liegen (siehe Viewer3D.snapshot)."""
        return self.viewer.snapshot()

    def preview(self, width: int, height: int) -> QtGui.QImage:
        """Ein Vorschaubild des ganzen Modells, width x height Pixel, auf
        durchsichtigem Grund; leer, solange die 3D-Ansicht kein OpenGL hat oder
        kein Modell zeigt (siehe Viewer3D.render_preview)."""
        return self.viewer.render_preview(width, height)
