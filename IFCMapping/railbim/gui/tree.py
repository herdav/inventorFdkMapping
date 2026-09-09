"""
StructureTree: the IFC as it decomposes, project down to the ports, with a
filter line above.  Selecting a row selects the element in the rest of the
panel (a port stands for the element it belongs to), a double click frames
it in the 3D view.  The rows carry the lens colour as a small square.
"""

from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from common.theme import COLOURS
from railbim.model import Node

GID, KIND = QtCore.Qt.ItemDataRole.UserRole, QtCore.Qt.ItemDataRole.UserRole + 1
EXPANDED = ("spatial", "assembly", "group", "system")
QUIET = ("port", "spatial", "group")           # drawn muted


class StructureTree(QtWidgets.QWidget):

    selected = QtCore.Signal(str)              # gid of the clicked row (element or port)
    framed = QtCore.Signal(str)                # double click

    def __init__(self) -> None:
        super().__init__()
        column = QtWidgets.QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)
        self.filter = QtWidgets.QLineEdit()
        self.filter.setPlaceholderText("Filtern nach Bezeichnung oder Klasse …")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self._apply_filter)
        column.addWidget(self.filter)
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setHeaderLabels(["Bezeichnung", "Klasse"])
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setIconSize(QtCore.QSize(10, 10))
        header = self.tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.Interactive)
        self.tree.setColumnWidth(1, 150)
        self.tree.itemSelectionChanged.connect(self._on_selection)
        self.tree.itemDoubleClicked.connect(self._on_double_click)
        column.addWidget(self.tree, 1)
        self._items: dict[str, list[QtWidgets.QTreeWidgetItem]] = {}
        self._icons: dict[str, QtGui.QIcon] = {}
        self._quiet = False

    # ── content ────────────────────────────────────────────────────────────

    def set_structure(self, roots: list[Node]) -> None:
        self._quiet = True
        self.tree.clear()
        self._items.clear()
        for root in roots:
            self._add(None, root)
        self._quiet = False

    def _add(self, parent: QtWidgets.QTreeWidgetItem | None, node: Node) -> None:
        item = QtWidgets.QTreeWidgetItem([node.name, node.label])
        item.setData(0, GID, node.gid)
        item.setData(0, KIND, node.kind)
        item.setToolTip(0, f"{node.label}\n{node.gid}" if node.gid else node.label)
        item.setForeground(1, QtGui.QColor(COLOURS["muted"]))
        if node.kind in QUIET:
            item.setForeground(0, QtGui.QColor(COLOURS["muted"]))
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
        """A coloured square in front of every element, from the lens."""
        for gid, items in self._items.items():
            entry = colours.get(gid)
            if entry is None:
                continue
            icon = self._icon(entry[0], entry[1])
            for item in items:
                item.setIcon(0, icon)

    def _icon(self, colour: str, opacity: float) -> QtGui.QIcon:
        key = f"{colour}/{opacity:.2f}"
        if key not in self._icons:
            pixmap = QtGui.QPixmap(10, 10)
            pixmap.fill(QtCore.Qt.GlobalColor.transparent)
            painter = QtGui.QPainter(pixmap)
            c = QtGui.QColor(colour)
            c.setAlphaF(max(0.35, min(1.0, opacity)))
            painter.setBrush(c)
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.drawRoundedRect(0, 0, 10, 10, 2, 2)
            painter.end()
            self._icons[key] = QtGui.QIcon(pixmap)
        return self._icons[key]

    # ── selection ──────────────────────────────────────────────────────────

    def select_gid(self, gid: str | None) -> None:
        """Selects the first row with this gid without emitting selected()."""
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

    # ── filter ─────────────────────────────────────────────────────────────

    def _apply_filter(self, text: str) -> None:
        needle = text.strip().lower()

        def visit(item: QtWidgets.QTreeWidgetItem) -> bool:
            shown = any(visit(item.child(i)) for i in range(item.childCount()))
            if not needle or needle in item.text(0).lower() or needle in item.text(1).lower():
                shown = True
            item.setHidden(not shown)
            return shown

        for i in range(self.tree.topLevelItemCount()):
            visit(self.tree.topLevelItem(i))
        if needle:
            self.tree.expandAll()
