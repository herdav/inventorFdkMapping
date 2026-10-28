"""
GraphView: ein Portgraph als Adjazenzliste und Adjazenzmatrix, der Bauteile
oder der Ports, pro Netz, mit oder ohne Speiserichtung.  Die Pakete geben ihm
ihre Kanten (set_edges) und einen Satz dazu, woher sie kommen; sonst weiss er
nichts über sie.  Schritt 1 zeigt den Graphen, den er aus der Zeichnung
herleitet, Schritt 2 den in der model.json.
"""

from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from common.graph import LEVELS, NETWORK_WORDS, SINGULAR, Adjacency, Edge, adjacency_of, networks_of
from common.theme import COLOURS
from common.widgets import ToggleSwitch

ALL_NETWORKS = "*"
READING = {
    False: ("Lesart ungerichtet: jede Verbindung gilt in beide Richtungen. Die Liste nennt je Knoten, "
            "mit wie vielen und mit welchen anderen Knoten er direkt verbunden ist (in der "
            "Graphentheorie der Grad). In der Matrix steht 1, wo Zeile und Spalte verbunden sind; "
            "sie ist symmetrisch."),
    True: ("Lesart in Speiserichtung: eine Verbindung zeigt von der speisenden zur gespeisten Seite, "
           "so wie sie geschrieben ist (der erste Port speist den zweiten). Die Liste nennt je Knoten, "
           "was er speist und wovon er gespeist wird. In der Matrix steht 1, wo die Zeile die Spalte "
           "speist."),
}
DIRECTED_TIP = ("Aus: jede Verbindung gilt in beide Richtungen, es zählt nur, wer mit wem verbunden ist.\n"
                "An: nur von der speisenden zur gespeisten Seite, so wie die Verbindung geschrieben ist.")


class RotatedHeader(QtWidgets.QHeaderView):
    """Ein Spaltenkopf, dessen Beschriftungen von unten nach oben laufen, damit eine
    Spalte der Matrix so schmal bleibt wie eine 0 oder 1 und trotzdem ihren Namen trägt."""

    PAD = 8

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(QtCore.Qt.Orientation.Horizontal, parent)
        self.setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Interactive)
        self.setDefaultSectionSize(26)
        self.setSectionsClickable(False)

    def _label(self, section: int) -> str:
        """Die Beschriftung einer Spalte aus dem Modell der Tabelle."""
        model = self.model()
        if model is None:
            return ""
        return str(model.headerData(section, QtCore.Qt.Orientation.Horizontal,
                                    QtCore.Qt.ItemDataRole.DisplayRole) or "")

    def sizeHint(self) -> QtCore.QSize:                          # noqa: N802
        """So hoch, dass die längste gedrehte Beschriftung Platz hat."""
        hint = super().sizeHint()
        model = self.model()
        count = model.columnCount() if model is not None else 0
        metrics = self.fontMetrics()
        longest = max((metrics.horizontalAdvance(self._label(i)) for i in range(count)), default=0)
        hint.setHeight(max(hint.height(), longest + 2 * self.PAD))
        return hint

    def paintSection(self, painter: QtGui.QPainter, rect: QtCore.QRect, section: int) -> None:   # noqa: N802
        """Zeichnet eine Spaltenbeschriftung um 90 Grad gedreht."""
        if not rect.isValid():
            return
        painter.save()
        painter.fillRect(rect, QtGui.QColor(COLOURS["raised"]))
        painter.setPen(QtGui.QColor(COLOURS["border"]))
        painter.drawLine(rect.topRight(), rect.bottomRight())
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        metrics = self.fontMetrics()
        painter.setPen(QtGui.QColor(COLOURS["muted"]))
        painter.translate(rect.center().x() + (metrics.ascent() - metrics.descent()) / 2,
                          rect.bottom() - self.PAD)
        painter.rotate(-90)
        painter.drawText(0, 0, self._label(section))
        painter.restore()


class GraphView(QtWidgets.QWidget):
    """Der Reiter «Graph»: Wahl von Ebene, Netz und Richtung, darunter Liste und Matrix."""

    def __init__(self, basis: str = "") -> None:
        super().__init__()
        self.basis = basis                   # woher die Kanten kommen, unter den Tabellen
        self.edges: dict[str, list[Edge]] = {}
        self.current: Adjacency | None = None
        self._build()
        self.render()

    # ── Aufbau ────────────────────────────────────────────────────────────────

    def _build(self) -> None:
        """Bedienzeile, die Reiter Adjazenzliste und Adjazenzmatrix und der Hinweis darunter."""
        column = QtWidgets.QVBoxLayout(self)
        column.setContentsMargins(0, 6, 0, 0)
        column.setSpacing(6)
        controls = QtWidgets.QHBoxLayout()
        controls.setSpacing(8)
        controls.addWidget(QtWidgets.QLabel("Ebene"))
        self.level = QtWidgets.QComboBox()
        for key, word in LEVELS.items():
            self.level.addItem(word, key)
        self.level.currentIndexChanged.connect(lambda _: self.render())
        controls.addWidget(self.level)
        controls.addSpacing(8)
        self.network_label = QtWidgets.QLabel("Netz")
        controls.addWidget(self.network_label)
        self.network = QtWidgets.QComboBox()
        self.network.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.network.setMinimumWidth(210)
        self.network.currentIndexChanged.connect(lambda _: self.render())
        controls.addWidget(self.network)
        controls.addSpacing(8)
        self.directed = ToggleSwitch("Speiserichtung beachten (von → nach)")
        self.directed.setToolTip(DIRECTED_TIP)
        self.directed.toggled.connect(lambda _: self.render())
        controls.addWidget(self.directed)
        controls.addStretch(1)
        self.summary = QtWidgets.QLabel("")
        self.summary.setObjectName("muted")
        controls.addWidget(self.summary)
        column.addLayout(controls)

        self.tabs = QtWidgets.QTabWidget()
        self.list = QtWidgets.QTableWidget(0, 3)
        self.list.setAlternatingRowColors(True)
        self.list.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.list.verticalHeader().setVisible(False)
        header = self.list.horizontalHeader()
        header.setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(True)
        self.list.setColumnWidth(0, 200)
        self.list.setColumnWidth(1, 260)
        self.tabs.addTab(self.list, "Adjazenzliste")

        self.matrix = QtWidgets.QTableWidget()
        self.matrix.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.matrix.setHorizontalHeader(RotatedHeader(self.matrix))
        self.matrix.verticalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Interactive)
        self.matrix.verticalHeader().setDefaultSectionSize(22)
        self.tabs.addTab(self.matrix, "Adjazenzmatrix")
        column.addWidget(self.tabs, 1)

        self.note = QtWidgets.QLabel("")
        self.note.setObjectName("muted")
        self.note.setWordWrap(True)
        column.addWidget(self.note)

    # ── Inhalt ────────────────────────────────────────────────────────────────

    def set_edges(self, edges: dict[str, list[Edge]] | None) -> None:
        """Die Kanten pro Ebene ("element", "port"); None leert die Ansicht.  Die
        Netzwahl erscheint nur, wenn es mehr als ein Netz gibt."""
        self.edges = dict(edges or {})
        networks = networks_of([edge for level in self.edges.values() for edge in level])
        current = self.network.currentData()
        self.network.blockSignals(True)
        self.network.clear()
        for network in networks:
            self.network.addItem(f"{NETWORK_WORDS.get(network, network)} ({network})", network)
        if len(networks) > 1:
            self.network.addItem("alle Netze", ALL_NETWORKS)
        index = self.network.findData(current) if current is not None else -1
        self.network.setCurrentIndex(index if index >= 0 else 0)
        self.network.blockSignals(False)
        several = len(networks) > 1
        self.network.setVisible(several)
        self.network_label.setVisible(several)
        self.render()

    def render(self) -> None:
        """Baut Liste und Matrix für die gewählte Ebene, das Netz und die Richtung neu."""
        level = self.level.currentData()
        directed = self.directed.isChecked()
        self._headers(level, directed)
        self.list.setRowCount(0)
        self.matrix.clear()
        self.matrix.setRowCount(0)
        self.matrix.setColumnCount(0)
        edges = self.edges.get(level)
        if edges is None:
            self.current = None
            self.summary.setText("")
            return
        data = self.network.currentData()
        network = None if data in (None, ALL_NETWORKS) else data
        adj = adjacency_of(edges, network, directed)
        self.current = adj
        self.summary.setText(f"{len(adj.nodes)} {LEVELS[level]}, {adj.edge_count()} Kanten")
        self._fill_list(adj)
        self._fill_matrix(adj)

    def _headers(self, level: str, directed: bool) -> None:
        """Spaltenköpfe und Lesehinweis passend zu Ebene und Richtung."""
        what = SINGULAR.get(level, "Knoten")
        titles = ([what, "speist", "wird gespeist von"] if directed
                  else [what, "Anzahl Nachbarn", "verbunden mit"])
        tips = (["", "Die Knoten, die dieser speist", "Die Knoten, die diesen speisen"] if directed
                else ["", "Mit wie vielen anderen Knoten dieser direkt verbunden ist (der Grad)",
                      "Die Knoten, mit denen dieser direkt verbunden ist"])
        self.list.setHorizontalHeaderLabels(titles)
        for i, tip in enumerate(tips):
            self.list.horizontalHeaderItem(i).setToolTip(tip)
        self.note.setText(f"{READING[directed]}  {self.basis}".strip())

    def _fill_list(self, adj: Adjacency) -> None:
        """Füllt die Adjazenzliste: je Knoten Nachbarn oder, gerichtet, was er speist und wovon er gespeist wird."""
        incoming = adj.incoming()
        self.list.setRowCount(len(adj.nodes))
        for r, node in enumerate(adj.nodes):
            near = adj.neighbours[node]
            cells = ((node, ", ".join(near), ", ".join(incoming[node])) if adj.directed
                     else (node, str(len(near)), ", ".join(near)))
            for c, value in enumerate(cells):
                item = QtWidgets.QTableWidgetItem(value)
                if c == 1 and not adj.directed:
                    item.setTextAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
                self.list.setItem(r, c, item)

    def _fill_matrix(self, adj: Adjacency) -> None:
        """Füllt die Adjazenzmatrix; eine 1 ist farbig hinterlegt, die Diagonale grau."""
        n = len(adj.nodes)
        self.matrix.setRowCount(n)
        self.matrix.setColumnCount(n)
        self.matrix.setHorizontalHeaderLabels(adj.nodes)
        self.matrix.setVerticalHeaderLabels(adj.nodes)
        lit = QtGui.QColor(COLOURS["accent"])
        lit.setAlpha(110)
        diagonal = QtGui.QColor(COLOURS["raised"])
        muted = QtGui.QColor(COLOURS["muted"])
        relation = "speist" if adj.directed else "verbunden mit"
        for i, cells in enumerate(adj.matrix()):
            for j, value in enumerate(cells):
                item = QtWidgets.QTableWidgetItem("1" if value else "0")
                item.setTextAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
                item.setToolTip(f"{adj.nodes[i]} {relation} {adj.nodes[j]}: {'ja' if value else 'nein'}")
                if value:
                    item.setBackground(lit)
                else:
                    item.setForeground(muted)
                    if i == j:
                        item.setBackground(diagonal)
                self.matrix.setItem(i, j, item)
        self.matrix.updateGeometries()
