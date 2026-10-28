"""
The controls of the left column: the lens buttons, the switches as toggle
switches, the sectors with their feeders, and the check card.  Each one
renders from (index, state, sim) and reports what the user did through
signals; none of them changes the model itself.  Live is shown as a
filled dot in the colour the 3D view uses, dead as an outline.
"""

from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from common.theme import COLOURS
from common.widgets import ToggleSwitch, clear_layout, muted
from ifcSimulation.graph import is_open
from ifcSimulation.ids import Ids, IdsResult
from ifcSimulation.lenses import GREY, PALETTES, Context, Lens, state_colour, type_key
from ifcSimulation.model import Index, natural_key
from ifcSimulation.simulate import LIVE, Simulation, switches_feeding


class StateDot(QtWidgets.QWidget):
    """A small circle next to a name: filled in a colour when the thing is
    live, an outline when it is not."""

    def __init__(self, size: int = 10) -> None:
        super().__init__()
        self._size = size
        self.setFixedSize(size + 6, size + 6)
        self.colour = GREY
        self.live = False

    def set_state(self, colour: str | None, live: bool, tip: str = "") -> None:
        self.colour = colour or GREY
        self.live = live
        self.setToolTip(tip)
        self.update()

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:    # noqa: N802
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        rect = QtCore.QRectF(3, 3, self._size, self._size)
        if self.live:
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.setBrush(QtGui.QColor(self.colour))
        else:
            painter.setPen(QtGui.QPen(QtGui.QColor(COLOURS["dead"]), 1.5))
            painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
            rect = rect.adjusted(1, 1, -1, -1)
        painter.drawEllipse(rect)


class LensBar(QtWidgets.QWidget):
    """One checkable button per lens."""

    chosen = QtCore.Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.row = QtWidgets.QHBoxLayout(self)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(4)
        self.group = QtWidgets.QButtonGroup(self)
        self.buttons: dict[str, QtWidgets.QPushButton] = {}

    def set_lenses(self, lenses: list[Lens], current: str) -> None:
        clear_layout(self.row)
        for button in list(self.buttons.values()):
            self.group.removeButton(button)
        self.buttons = {}
        for lens in lenses:
            button = QtWidgets.QPushButton(lens.label)
            button.setObjectName("small")
            button.setCheckable(True)
            button.setChecked(lens.id == current)
            button.clicked.connect(lambda _=False, lid=lens.id: self.chosen.emit(lid))
            self.group.addButton(button)
            self.row.addWidget(button)
            self.buttons[lens.id] = button
        self.row.addStretch(1)

    def set_current(self, lens_id: str) -> None:
        button = self.buttons.get(lens_id)
        if button is not None:
            button.setChecked(True)


class LegendRow(QtWidgets.QWidget):
    """One object type in the legend: its dot, its name and count.  A click
    on it asks to show this type alone."""

    clicked = QtCore.Signal(str)

    def __init__(self, key: str, colour: str | None, text: str, chosen: bool, dimmed: bool) -> None:
        super().__init__()
        self.key = key
        self.chosen = chosen
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"{key}: ein Klick zeigt diesen Objekttyp im Modell in Farbe und alle "
                        f"anderen grau; ein zweiter Klick zeigt wieder alle")
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(3, 1, 3, 1)
        row.setSpacing(8)
        self.dot = StateDot()
        self.dot.set_state(colour, not dimmed)
        row.addWidget(self.dot)
        self.label = QtWidgets.QLabel(text)
        if chosen:
            font = self.label.font()
            font.setBold(True)
            self.label.setFont(font)
            self.setAttribute(QtCore.Qt.WidgetAttribute.WA_StyledBackground, True)
            self.setStyleSheet(f"LegendRow {{ background: {COLOURS['raised']}; border-radius: 4px; }}")
        elif dimmed:
            self.label.setObjectName("muted")
        row.addWidget(self.label, 1)

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:      # noqa: N802
        if event.button() == QtCore.Qt.MouseButton.LeftButton:
            self.clicked.emit(self.key)


class PaletteChooser(QtWidgets.QWidget):
    """The colour palette of the object type lens, and a legend: one row
    per FDK object type in the model with its colour and count.  A click on
    a row shows that type alone.  Shown only while that lens is active."""

    chosen = QtCore.Signal(str)               # palette id
    focused = QtCore.Signal(str)              # object type key of the clicked row

    def __init__(self) -> None:
        super().__init__()
        column = QtWidgets.QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(4)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(muted("Farben"))
        self.combo = QtWidgets.QComboBox()
        for palette_id, (name, _) in PALETTES.items():
            self.combo.addItem(name, palette_id)
        self.combo.currentIndexChanged.connect(
            lambda _: self.chosen.emit(self.combo.currentData()))
        row.addWidget(self.combo, 1)
        column.addLayout(row)
        self.legend = QtWidgets.QVBoxLayout()
        self.legend.setSpacing(2)
        column.addLayout(self.legend)

    def set_current(self, palette_id: str) -> None:
        index = self.combo.findData(palette_id)
        if index >= 0 and index != self.combo.currentIndex():
            self.combo.blockSignals(True)
            self.combo.setCurrentIndex(index)
            self.combo.blockSignals(False)

    def render(self, index: Index | None, ctx: Context | None) -> None:
        clear_layout(self.legend)
        if index is None or ctx is None:
            return
        counts: dict[str, int] = {}
        names: dict[str, str] = {}
        for e in index.model.get("elements", []):
            key = type_key(e)
            if key:
                counts[key] = counts.get(key, 0) + 1
                names.setdefault(key, e.get("type") or key)
        focus = ctx.focus
        for fdk in ctx.types():
            row = LegendRow(fdk, ctx.type_colour(fdk), f"{names.get(fdk, fdk)}  ({counts.get(fdk, 0)})",
                            fdk == focus, bool(focus) and fdk != focus)
            row.clicked.connect(self.focused.emit)
            self.legend.addWidget(row)
        self.legend.addWidget(muted(
            f"Nur {names.get(focus, focus)} ist farbig, alles andere grau. Nochmals klicken zeigt alle."
            if focus else "Klick auf einen Objekttyp zeigt ihn im Modell allein in Farbe."))


class SwitchList(QtWidgets.QWidget):
    """The switching devices, one toggle switch each: on means closed.  The
    dot shows whether the device is under tension, in the colour of the
    sector it feeds."""

    toggled = QtCore.Signal(str, bool)         # gid, closed
    reset = QtCore.Signal()
    logic_table = QtCore.Signal()

    def __init__(self) -> None:
        super().__init__()
        self.column = QtWidgets.QVBoxLayout(self)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.column.setSpacing(2)
        self.rows: dict[str, tuple[ToggleSwitch, StateDot, QtWidgets.QLabel]] = {}
        self._order: list[str] = []

    def render(self, index: Index | None, state: dict, sim: Simulation | None,
               ctx: Context | None = None) -> None:
        devices = sorted(index.switchable(), key=lambda d: natural_key(d["name"])) if index else []
        order = [d["gid"] for d in devices]
        if order != self._order:
            self._rebuild(devices)
        for d in devices:
            switch, dot, word = self.rows[d["gid"]]
            closed = not is_open(state, d["gid"])
            switch.blockSignals(True)
            switch.setChecked(closed)
            switch.blockSignals(False)
            switch.setToolTip("geschlossen, Klick öffnet" if closed else "offen, Klick schliesst")
            live = sim is not None and sim.element_state.get(d["gid"]) == LIVE
            colour = state_colour(d, ctx)[0] if ctx is not None and live else None
            dot.set_state(colour, live, "unter Spannung" if live else "spannungsfrei")
            word.setText("geschlossen" if closed else "offen")

    def _rebuild(self, devices: list[dict]) -> None:
        clear_layout(self.column)
        self.rows = {}
        self._order = [d["gid"] for d in devices]
        if not devices:
            self.column.addWidget(muted("Keine Schaltgeräte."))
            return
        types = sorted({d.get("type") or "" for d in devices})
        for type_name in types:
            if len(types) > 1:
                self.column.addWidget(muted(type_name))
            for d in [x for x in devices if (x.get("type") or "") == type_name]:
                self._row(d)
        buttons = QtWidgets.QHBoxLayout()
        buttons.setSpacing(6)
        reset = QtWidgets.QPushButton("Grundstellung")
        reset.setObjectName("small")
        reset.setToolTip("Jedes Schaltgerät zurück in die Stellung, die das Modell vorgibt")
        reset.clicked.connect(self.reset.emit)
        buttons.addWidget(reset)
        table = QtWidgets.QPushButton("Logiktabelle …")
        table.setObjectName("small")
        table.setToolTip("Alle Kombinationen der Stellungen als Tabelle in einem eigenen Fenster; "
                         "eine Zeile wählen stellt sie hier ein")
        table.clicked.connect(self.logic_table.emit)
        buttons.addWidget(table)
        buttons.addStretch(1)
        self.column.addSpacing(4)
        self.column.addLayout(buttons)

    def _row(self, d: dict) -> None:
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(8)
        switch = ToggleSwitch(d["name"])
        switch.toggled.connect(lambda on, gid=d["gid"]: self.toggled.emit(gid, on))
        row.addWidget(switch, 1)
        dot = StateDot()
        row.addWidget(dot)
        word = QtWidgets.QLabel("")
        word.setObjectName("muted")
        word.setFixedWidth(78)
        row.addWidget(word)
        self.column.addLayout(row)
        self.rows[d["gid"]] = (switch, dot, word)


class SectorList(QtWidgets.QWidget):
    """The sectors: a filled dot in the sector's colour when it is live, an
    outline when it is dead, and the switches that feed it."""

    def __init__(self) -> None:
        super().__init__()
        self.column = QtWidgets.QVBoxLayout(self)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.column.setSpacing(2)

    def render(self, index: Index | None, state: dict, sim: Simulation | None) -> None:
        clear_layout(self.column)
        if index is None or sim is None:
            self.column.addWidget(muted("Kein Modell geladen."))
            return
        if not index.sectors:
            self.column.addWidget(muted("Keine Sektoren."))
            return
        for s in sorted(index.sectors, key=lambda g: natural_key(g["name"])):
            on = sim.sector_state.get(s["gid"]) == LIVE
            feeders = sorted(index.element_name(g)
                             for g in switches_feeding(index, state, s["gid"]))
            row = QtWidgets.QHBoxLayout()
            row.setSpacing(8)
            dot = StateDot()
            dot.set_state(s.get("colour") or GREY, on,
                          "unter Spannung" if on else "spannungsfrei")
            row.addWidget(dot)
            text = s["name"] + (f", hängt an {', '.join(feeders)}" if on and feeders else
                                ", spannungsfrei" if not on else "")
            label = QtWidgets.QLabel(text)
            label.setWordWrap(True)
            if not on:
                label.setObjectName("muted")
            row.addWidget(label, 1)
            self.column.addLayout(row)


class CheckCard(QtWidgets.QFrame):
    """The IDS: its title, the result bar when there is one, the buttons."""

    run = QtCore.Signal()
    rules = QtCore.Signal()
    report = QtCore.Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("card")
        self.column = QtWidgets.QVBoxLayout(self)
        self.column.setContentsMargins(12, 10, 12, 10)
        self.column.setSpacing(6)

    def render(self, ids: Ids | None, result: IdsResult | None, can_run: bool,
               problem: str | None) -> None:
        clear_layout(self.column)
        if ids is None:
            self.column.addWidget(muted(problem or "Keine IDS geladen."))
            row = QtWidgets.QHBoxLayout()
            row.addWidget(self._ids_button())
            row.addStretch(1)
            self.column.addLayout(row)
            return
        title = QtWidgets.QLabel(ids.title)
        title.setStyleSheet("font-weight: 600;")
        title.setWordWrap(True)
        self.column.addWidget(title)
        self.column.addWidget(muted(f"{len(ids.specs)} Regeln"))
        if result is not None:
            bar = QtWidgets.QHBoxLayout()
            bar.setSpacing(1)
            for colour, n in ((COLOURS["step"], result.passed),
                              (COLOURS["error"], result.failed),
                              (COLOURS["warn"], result.untested)):
                if not n:
                    continue
                part = QtWidgets.QLabel("")
                part.setFixedHeight(6)
                part.setStyleSheet(f"background: {colour}; border-radius: 3px;")
                bar.addWidget(part, n)
            self.column.addLayout(bar)
            self.column.addWidget(QtWidgets.QLabel(
                f"{result.passed} von {result.total} Regeln erfüllt"
                + (f", {result.failed} verletzt" if result.failed else "")
                + (f", {result.untested} ungeprüft" if result.untested else "")))
        buttons = QtWidgets.QHBoxLayout()
        buttons.setSpacing(6)
        if result is None:
            run = QtWidgets.QPushButton("Prüfung starten")
            run.setObjectName("run")
            run.setEnabled(can_run)
            run.clicked.connect(self.run.emit)
            buttons.addWidget(run)
        else:
            report = QtWidgets.QPushButton("Bericht")
            report.setObjectName("run")
            report.clicked.connect(self.report.emit)
            buttons.addWidget(report)
        buttons.addWidget(self._ids_button())
        if result is not None:
            again = QtWidgets.QPushButton("Erneut prüfen")
            again.setObjectName("small")
            again.setEnabled(can_run)
            again.clicked.connect(self.run.emit)
            buttons.addWidget(again)
        buttons.addStretch(1)
        self.column.addLayout(buttons)
        if problem:
            self.column.addWidget(muted(problem))

    def _ids_button(self) -> QtWidgets.QPushButton:
        button = QtWidgets.QPushButton("IDS")
        button.setObjectName("small")
        button.setToolTip("Die Regeln der IDS ansehen; von dort die IDS öffnen und ändern")
        button.clicked.connect(self.rules.emit)
        return button
