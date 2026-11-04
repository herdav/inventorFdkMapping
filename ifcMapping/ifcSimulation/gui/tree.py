"""
StructureTree: das IFC, wie es zerfällt, vom Projekt bis zu den Ports, mit
einer Filterzeile darüber.  Eine gewählte Zeile wählt das Element im übrigen
Panel (ein Port steht für sein Element), ein Doppelklick rückt es in der
3D-Ansicht ins Bild.  Die Zeilen tragen die Farbe der Linse als kleines Quadrat.
"""

from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from common.theme import tint
from ifcSimulation.model import Node

GID, KIND = QtCore.Qt.ItemDataRole.UserRole, QtCore.Qt.ItemDataRole.UserRole + 1
EXPANDED = ("spatial", "assembly", "group", "system")
QUIET = ("port", "spatial", "group")           # gedämpft gezeichnet


class StructureTree(QtWidgets.QWidget):
    """Der Strukturbaum mit Filter; meldet selected(gid) und framed(gid)."""

    selected = QtCore.Signal(str)              # gid der angeklickten Zeile (Element oder Port)
    framed = QtCore.Signal(str)                # Doppelklick

    def __init__(self) -> None:
        super().__init__()
        column = QtWidgets.QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(6)
        self.filter = QtWidgets.QLineEdit()
        self.filter.setPlaceholderText("Filtern nach Bezeichnung oder Entity …")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self._apply_filter)
        row.addWidget(self.filter, 1)
        expand = QtWidgets.QPushButton("Aufklappen")
        expand.setObjectName("small")
        expand.setToolTip("Alle Äste öffnen")
        expand.clicked.connect(self.tree_expand_all)
        row.addWidget(expand)
        collapse = QtWidgets.QPushButton("Zuklappen")
        collapse.setObjectName("small")
        collapse.setToolTip("Alle Äste schliessen, die obersten bleiben offen")
        collapse.clicked.connect(self.tree_collapse_all)
        row.addWidget(collapse)
        column.addLayout(row)
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setHeaderLabels(["Bezeichnung", "Entity"])
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setIconSize(QtCore.QSize(10, 10))
        header = self.tree.header()
        header.setStretchLastSection(True)
        header.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.Interactive)
        header.setSectionsMovable(True)
        self.tree.setColumnWidth(0, 250)
        self.tree.itemSelectionChanged.connect(self._on_selection)
        self.tree.itemDoubleClicked.connect(self._on_double_click)
        column.addWidget(self.tree, 1)
        self._items: dict[str, list[QtWidgets.QTreeWidgetItem]] = {}
        self._icons: dict[str, QtGui.QIcon] = {}
        self._quiet = False

    # ── Inhalt ────────────────────────────────────────────────────────────────

    def set_structure(self, roots: list[Node]) -> None:
        """Füllt den Baum neu mit diesen Wurzeln, ohne Auswahlsignale."""
        self._quiet = True
        self.tree.clear()
        self._items.clear()
        for root in roots:
            self._add(None, root)
        self._quiet = False

    def _add(self, parent: QtWidgets.QTreeWidgetItem | None, node: Node) -> None:
        """Fügt einen Knoten mit allen Kindern unter parent ein."""
        item = QtWidgets.QTreeWidgetItem([node.name, node.label])
        item.setData(0, GID, node.gid)
        item.setData(0, KIND, node.kind)
        item.setToolTip(0, f"{node.label}\n{node.gid}" if node.gid else node.label)
        tint(item, "muted", column=1)
        if node.kind in QUIET:
            tint(item, "muted", column=0)
        if node.kind == "group":
            font = item.font(0)
            font.setBold(True)
            item.setFont(0, font)
        if parent is None:
            self.tree.addTopLevelItem(item)
        else:
            parent.addChild(item)
        if node.gid:
            self._items.setdefault(node.gid, []).append(item)
        for child in node.children:
            self._add(item, child)
        item.setExpanded(node.kind in EXPANDED)

    def paint(self, colours: dict[str, tuple[str, float]]) -> None:
        """Ein farbiges Quadrat vor jedem Element, aus der Linse."""
        for gid, items in self._items.items():
            entry = colours.get(gid)
            if entry is None:
                continue
            icon = self._icon(entry[0], entry[1])
            for item in items:
                item.setIcon(0, icon)

    def _icon(self, colour: str, opacity: float) -> QtGui.QIcon:
        """Das Quadrat für Farbe und Deckkraft, einmal gezeichnet und zwischengespeichert.
        Sein Rand ist eine Stufe dunkler und doppelt so deckend wie das Innere, so hebt
        sich auch eine blasse, durchscheinende Farbe noch vom hellen Grund ab."""
        key = f"{colour}/{opacity:.2f}"
        if key not in self._icons:
            alpha = max(0.35, min(1.0, opacity))
            rim, fill = QtGui.QColor(colour).darker(135), QtGui.QColor(colour)
            rim.setAlphaF(min(1.0, 2 * alpha))
            fill.setAlphaF(alpha)
            pixmap = QtGui.QPixmap(10, 10)
            pixmap.fill(QtCore.Qt.GlobalColor.transparent)
            painter = QtGui.QPainter(pixmap)
            painter.fillRect(0, 0, 10, 10, rim)
            painter.setCompositionMode(QtGui.QPainter.CompositionMode.CompositionMode_Source)
            painter.fillRect(1, 1, 8, 8, fill)          # ersetzt den Rand innen, statt ihn zu überdecken
            painter.end()
            self._icons[key] = QtGui.QIcon(pixmap)
        return self._icons[key]

    # ── Auswahl ───────────────────────────────────────────────────────────────

    def select_gid(self, gid: str | None) -> None:
        """Wählt die erste Zeile mit dieser gid, ohne selected() auszulösen."""
        self._quiet = True
        self.tree.clearSelection()
        items = self._items.get(gid or "", [])
        if items:
            item = items[0]
            parent = item.parent()
            while parent is not None:
                parent.setExpanded(True)
                parent = parent.parent()
            item.setSelected(True)
            self.tree.setCurrentItem(item)
            self.tree.scrollToItem(item)
        self._quiet = False

    def _on_selection(self) -> None:
        if self._quiet:
            return
        items = self.tree.selectedItems()
        gid = items[0].data(0, GID) if items else None
        self.selected.emit(gid or "")

    def _on_double_click(self, item: QtWidgets.QTreeWidgetItem, _column: int) -> None:
        gid = item.data(0, GID)
        if gid:
            self.framed.emit(gid)

    # ── Auf- und Zuklappen ────────────────────────────────────────────────────

    def tree_expand_all(self) -> None:
        self.tree.expandAll()

    def tree_collapse_all(self) -> None:
        """Alles zu ausser den Wurzeln, damit der Baum lesbar bleibt."""
        self.tree.collapseAll()
        for i in range(self.tree.topLevelItemCount()):
            self.tree.topLevelItem(i).setExpanded(True)

    # ── Filter ────────────────────────────────────────────────────────────────

    def _apply_filter(self, text: str) -> None:
        """Zeigt jede passende Zeile mit ihren Vorfahren; jede andere Zeile wird
        versteckt.  Jedes Kind wird besucht, ob ein früheres passte oder nicht, damit
        kein alter Versteckt-Zustand überlebt."""
        needle = text.strip().lower()

        def visit(item: QtWidgets.QTreeWidgetItem) -> bool:
            shown = False
            for i in range(item.childCount()):
                if visit(item.child(i)):
                    shown = True
            if not needle or needle in item.text(0).lower() or needle in item.text(1).lower():
                shown = True
            item.setHidden(not shown)
            return shown

        for i in range(self.tree.topLevelItemCount()):
            visit(self.tree.topLevelItem(i))
        if needle:
            self.tree.expandAll()
