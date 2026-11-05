"""
Die Logiktabelle: jede Kombination von Schalterstellungen, eine Zeile pro
Kombination, mit dem, was die Simulation daraus für jeden Sektor macht.  Eine
hier gewählte Zeile wird im Panel eingestellt; bewegt sich ein Schalter im
Panel, folgt die Tabelle, so ist die markierte Zeile immer der Zustand am
Bildschirm.  Eine 1 fällt auf: ein Sektor unter Spannung auf einem hellen Ton
seiner Farbe, ein geschlossener Schalter fett auf einem abgehobenen Grund.

LogicTable ist das Widget; das Panel setzt es unter die 3D-Ansicht oder in ein
eigenes LogicTableWindow und verschiebt es auf Wunsch zwischen beiden.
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
SHADE = 0.45               # wie weit die Farbe eines Sektors unter Spannung Richtung Weiss aufgehellt wird


def closed_ground() -> QtGui.QColor:
    """Der Grund eines geschlossenen Schalters: die Fläche ein Stück zur Textfarbe
    hin, im dunklen Theme heller, im hellen dunkler."""
    return blend(COLOURS["surface"], COLOURS["text"], 0.16)


class LogicTableModel(QtCore.QAbstractTableModel):
    """Eine Zeile pro Kombination.  Spalten: die Marke der Grundstellung, eine pro
    Schaltgerät (1 geschlossen, 0 offen), eine pro Sektor (1 unter Spannung,
    0 spannungslos)."""

    def __init__(self) -> None:
        super().__init__()
        self.devices: list[dict] = []
        self.sectors: list[dict] = []
        self.live: list[tuple[bool, ...]] = []        # pro Zeile, pro Sektor
        self.default_row = -1
        self._bold = QtGui.QFont()
        self._bold.setBold(True)

    def build(self, index: Index | None) -> str | None:
        """Die Zeilen eines Modells.  Gibt zurück, warum es keine gibt, oder None."""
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
        """Ob das Gerät device in Zeile row geschlossen ist: das passende Bit der Zeilennummer."""
        return bool((row >> (len(self.devices) - 1 - device)) & 1)

    def state(self, row: int) -> dict[str, str]:
        """Die Stellungen einer Zeile, jedes Schaltgerät genannt."""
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
        """Der helle Ton der Sektorfarbe, auf dem eine Zelle unter Spannung liegt."""
        return blend(self.sectors[i].get("colour") or GREY, "#ffffff", SHADE)

    # ── das Qt-Modell ─────────────────────────────────────────────────────────

    def rowCount(self, parent=QtCore.QModelIndex()) -> int:             # noqa: N802
        return 0 if parent.isValid() else len(self.live)

    def columnCount(self, parent=QtCore.QModelIndex()) -> int:          # noqa: N802
        if parent.isValid() or not self.live:
            return 0
        return 1 + len(self.devices) + len(self.sectors)

    def data(self, index: QtCore.QModelIndex, role: int = Role.DisplayRole):
        """Inhalt und Aussehen einer Zelle: 1/0, zentriert, Farben und Fettdruck für eine 1."""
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
            return QtGui.QColor(COLOURS["ink"] if kind == "sector" else COLOURS["text"])
        if role == Role.BackgroundRole and on:
            return self.sector_ground(i) if kind == "sector" else closed_ground()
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
    """Die Tabelle mit Beschriftung und zwei Knöpfen: zwischen Hauptfenster und
    eigenem Fenster verschieben und wegräumen.  Angedockt steht sie bündig unter
    der 3D-Ansicht; ihre Kopfzeile rückt dann INSET nach innen, so stossen Titel
    und Knöpfe nicht an den Rand."""

    INSET = 10

    chosen = QtCore.Signal(dict)              # die Stellungen der gewählten Zeile
    dock_toggled = QtCore.Signal()            # ins Hauptfenster oder heraus
    close_requested = QtCore.Signal()

    def __init__(self) -> None:
        super().__init__()
        self.docked = False
        self._quiet = False
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        head = self.head = QtWidgets.QHBoxLayout()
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
        """Merkt sich, wo die Tabelle steht, beschriftet den Knopf passend und rückt
        angedockt die Kopfzeile ein."""
        self.docked = docked
        inset = self.INSET if docked else 0
        self.head.setContentsMargins(inset, 0, inset, 0)
        if docked:
            self.dock_button.setText("Als Fenster lösen")
            self.dock_button.setToolTip("Die Logiktabelle in ein eigenes Fenster nehmen")
        else:
            self.dock_button.setText("Im Hauptfenster anzeigen")
            self.dock_button.setToolTip("Die Logiktabelle unter der 3D-Ansicht einfügen")

    def set_model(self, index: Index | None, state: dict[str, str]) -> None:
        """Baut die Zeilen für ein Modell und markiert die Zeile von `state`."""
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            problem = self.model.build(index)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        # Eine Zeile über der Tabelle nur, wenn sie leer bleibt; sonst sagen die
        # Spaltenköpfe, was sie zeigt
        if problem:
            self.caption.setText(problem)
        elif index is None:
            self.caption.setText("Kein Modell geladen.")
        else:
            self.caption.setText("")
        self.caption.setVisible(bool(self.caption.text()))
        self.table.resizeColumnsToContents()
        self.set_state(state)

    def set_state(self, state: dict[str, str]) -> None:
        """Markiert die Zeile dieser Stellungen, ohne sie zurückzusenden.  Ist sie schon
        markiert, bleibt die Tabelle, wohin der Benutzer sie gerollt hat: Das Panel
        zeichnet auch neu, wenn sich nur Linse oder Theme ändern."""
        if not self.model.live:
            return
        row = row_of(self.model.devices, state)
        if row == self.current_row() and self.table.selectionModel().isRowSelected(row):
            return
        self._quiet = True
        try:
            self._select(row)
        finally:
            self._quiet = False

    def select_row(self, row: int) -> None:
        """Wählt eine Zeile so, wie es ein Klick tut."""
        self._select(row)

    def current_row(self) -> int:
        """Die gewählte Zeile; -1, wenn keine gewählt ist."""
        current = self.table.selectionModel().currentIndex()
        return current.row() if current.isValid() else -1

    def _select(self, row: int) -> None:
        index = self.model.index(row, 0)
        flags = (QtCore.QItemSelectionModel.SelectionFlag.ClearAndSelect
                 | QtCore.QItemSelectionModel.SelectionFlag.Rows)
        self.table.selectionModel().setCurrentIndex(index, flags)
        self.table.scrollTo(index)

    def _on_row(self, current: QtCore.QModelIndex, _previous: QtCore.QModelIndex) -> None:
        """Meldet die Stellungen einer vom Benutzer gewählten Zeile."""
        if self._quiet or not current.isValid():
            return
        self.chosen.emit(self.model.state(current.row()))


class LogicTableWindow(QtWidgets.QDialog):
    """Ein eigenes Fenster für die Logiktabelle, solange sie nicht angedockt ist."""

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Logiktabelle")
        self.setModal(False)
        self.resize(900, 640)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 12)

    def hold(self, table: LogicTable) -> None:
        """Nimmt die Tabelle in dieses Fenster auf."""
        if table.parentWidget() is not self:
            self.layout().addWidget(table)
