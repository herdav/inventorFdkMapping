"""
The logic table: every combination of switch positions, one row each, with
what the simulation makes of it for every sector.  A row chosen here is
set in the panel; when a switch moves in the panel, the table follows, so
the marked row is always the state on screen.  A 1 stands out: a live
sector on a light shade of its colour, a closed switch bold on a lighter
ground.

LogicTable is the widget; the panel puts it below the 3D view or into a
LogicTableWindow of its own and moves it between the two on request.
"""

from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from common.theme import COLOURS
from common.widgets import blend, heading, muted
from ifcSimulation.graph import default_state
from ifcSimulation.lenses import GREY
from ifcSimulation.model import Index, natural_key
from ifcSimulation.simulate import LIVE, combinations, row_of, simulate

DEFAULT_MARK = "Grundstellung"
Role = QtCore.Qt.ItemDataRole
SHADE = 0.45               # how far a live sector's colour is lightened towards white
CLOSED_GROUND = blend(COLOURS["surface"], COLOURS["text"], 0.16)


class LogicTableModel(QtCore.QAbstractTableModel):
    """One row per combination.  Columns: the mark of the default
    positions, one per switching device (1 closed, 0 open), one per sector
    (1 live, 0 dead)."""

    def __init__(self) -> None:
        super().__init__()
        self.devices: list[dict] = []
        self.sectors: list[dict] = []
        self.live: list[tuple[bool, ...]] = []        # per row, per sector
        self.default_row = -1
        self._bold = QtGui.QFont()
        self._bold.setBold(True)

    def build(self, index: Index | None) -> str | None:
        """The rows of a model.  Returns why there are none, or None."""
        self.beginResetModel()
        self.devices, self.sectors, self.live, self.default_row = [], [], [], -1
        problem = None
        if index is not None:
            try:
                devices, states = combinations(index)
            except ValueError as exc:
                problem = str(exc)
            else:
                self.devices = devices
                self.sectors = sorted(index.sectors, key=lambda s: natural_key(s["name"]))
                for state in states:
                    sim = simulate(index, state)
                    self.live.append(tuple(sim.sector_state.get(s["gid"]) == LIVE
                                           for s in self.sectors))
                self.default_row = row_of(devices, default_state(index.model))
        self.endResetModel()
        return problem

    def closed(self, row: int, device: int) -> bool:
        return bool((row >> (len(self.devices) - 1 - device)) & 1)

    def state(self, row: int) -> dict[str, str]:
        """The positions of one row, every switching device named."""
        return {d["gid"]: "closed" if self.closed(row, i) else "open"
                for i, d in enumerate(self.devices)}

    def column_kind(self, column: int) -> tuple[str, int]:
        """("mark", 0), ("device", i) or ("sector", i)."""
        if column == 0:
            return "mark", 0
        if column <= len(self.devices):
            return "device", column - 1
        return "sector", column - 1 - len(self.devices)

    def sector_ground(self, i: int) -> QtGui.QColor:
        """The light shade of a sector's colour a live cell sits on."""
        return blend(self.sectors[i].get("colour") or GREY, "#ffffff", SHADE)

    # ── the Qt model ───────────────────────────────────────────────────────

    def rowCount(self, parent=QtCore.QModelIndex()) -> int:             # noqa: N802
        return 0 if parent.isValid() else len(self.live)

    def columnCount(self, parent=QtCore.QModelIndex()) -> int:          # noqa: N802
        if parent.isValid() or not self.live:
            return 0
        return 1 + len(self.devices) + len(self.sectors)

    def data(self, index: QtCore.QModelIndex, role: int = Role.DisplayRole):
        if not index.isValid():
            return None
        kind, i = self.column_kind(index.column())
        row = index.row()
        if kind == "mark":
            if role == Role.DisplayRole:
                return DEFAULT_MARK if row == self.default_row else ""
            if role == Role.ForegroundRole:
                return QtGui.QColor(COLOURS["muted"])
            return None
        on = self.closed(row, i) if kind == "device" else self.live[row][i]
        if role == Role.DisplayRole:
            return "1" if on else "0"
        if role == Role.TextAlignmentRole:
            return int(QtCore.Qt.AlignmentFlag.AlignCenter)
        if role == Role.ForegroundRole:
            if not on:
                return QtGui.QColor(COLOURS["muted"])
            return QtGui.QColor(COLOURS["window"] if kind == "sector" else COLOURS["text"])
        if role == Role.BackgroundRole and on:
            return self.sector_ground(i) if kind == "sector" else CLOSED_GROUND
        if role == Role.FontRole and on:
            return self._bold
        return None

    def headerData(self, section: int, orientation, role: int = Role.DisplayRole):   # noqa: N802
        if orientation == QtCore.Qt.Orientation.Vertical:
            return str(section + 1) if role == Role.DisplayRole else None
        kind, i = self.column_kind(section)
        if kind == "mark":
            return None
        item = self.devices[i] if kind == "device" else self.sectors[i]
        if role == Role.DisplayRole:
            return item["name"]
        if role == Role.ToolTipRole:
            return (f"{item['name']}: 1 geschlossen, 0 offen" if kind == "device"
                    else f"{item['name']}: 1 unter Spannung, 0 spannungsfrei")
        return None


class LogicTable(QtWidgets.QWidget):
    """The table with its caption and two buttons: move it between the
    main window and a window of its own, and put it away."""

    chosen = QtCore.Signal(dict)              # the positions of the chosen row
    dock_toggled = QtCore.Signal()            # into the main window, or out of it
    close_requested = QtCore.Signal()

    def __init__(self) -> None:
        super().__init__()
        self.docked = False
        self._quiet = False
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        head = QtWidgets.QHBoxLayout()
        head.setSpacing(6)
        head.addWidget(heading("Logiktabelle"))
        head.addStretch(1)
        self.dock_button = QtWidgets.QPushButton("")
        self.dock_button.setObjectName("small")
        self.dock_button.clicked.connect(self.dock_toggled.emit)
        head.addWidget(self.dock_button)
        close = QtWidgets.QPushButton("Schliessen")
        close.setObjectName("small")
        close.clicked.connect(self.close_requested.emit)
        head.addWidget(close)
        layout.addLayout(head)
        self.caption = muted("")
        layout.addWidget(self.caption)
        self.model = LogicTableModel()
        self.table = QtWidgets.QTableView()
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setDefaultSectionSize(22)
        self.table.selectionModel().currentRowChanged.connect(self._on_row)
        layout.addWidget(self.table, 1)
        self.set_docked(False)

    def set_docked(self, docked: bool) -> None:
        self.docked = docked
        if docked:
            self.dock_button.setText("Als Fenster lösen")
            self.dock_button.setToolTip("Die Logiktabelle in ein eigenes Fenster nehmen")
        else:
            self.dock_button.setText("Im Hauptfenster anzeigen")
            self.dock_button.setToolTip("Die Logiktabelle unter der 3D-Ansicht einfügen")

    def set_model(self, index: Index | None, state: dict[str, str]) -> None:
        """Builds the rows for a model and marks the row of `state`."""
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            problem = self.model.build(index)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        m = self.model
        if problem:
            self.caption.setText(problem)
        elif index is None:
            self.caption.setText("Kein Modell geladen.")
        else:
            self.caption.setText(
                f"{len(m.devices)} Schaltgeräte, {m.rowCount()} Kombinationen, "
                f"{len(m.sectors)} Sektoren.  Schaltgeräte: 1 geschlossen, 0 offen.  "
                f"Sektoren: 1 unter Spannung, 0 spannungsfrei.  Eine Zeile wählen stellt "
                f"ihre Stellungen ein.")
        self.table.resizeColumnsToContents()
        self.set_state(state)

    def set_state(self, state: dict[str, str]) -> None:
        """Marks the row of these positions without sending it back."""
        if not self.model.live:
            return
        self._quiet = True
        try:
            self._select(row_of(self.model.devices, state))
        finally:
            self._quiet = False

    def select_row(self, row: int) -> None:
        """Chooses a row the way a click does."""
        self._select(row)

    def current_row(self) -> int:
        current = self.table.selectionModel().currentIndex()
        return current.row() if current.isValid() else -1

    def _select(self, row: int) -> None:
        index = self.model.index(row, 0)
        flags = (QtCore.QItemSelectionModel.SelectionFlag.ClearAndSelect
                 | QtCore.QItemSelectionModel.SelectionFlag.Rows)
        self.table.selectionModel().setCurrentIndex(index, flags)
        self.table.scrollTo(index)

    def _on_row(self, current: QtCore.QModelIndex, _previous: QtCore.QModelIndex) -> None:
        if self._quiet or not current.isValid():
            return
        self.chosen.emit(self.model.state(current.row()))


class LogicTableWindow(QtWidgets.QDialog):
    """A window of its own for the logic table while it is not docked."""

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Logiktabelle")
        self.setModal(False)
        self.resize(900, 640)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 12)

    def hold(self, table: LogicTable) -> None:
        if table.parentWidget() is not self:
            self.layout().addWidget(table)
