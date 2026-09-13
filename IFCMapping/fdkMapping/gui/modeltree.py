"""
ModelTree: the input IFC as a tree, before any mapping, for troubleshooting.
Types with their occurrences, each with a status; the names plant.yaml uses
that the model lacks; a filter, a switch to show only what needs attention,
and a detail pane for the selected row.  The IFC is read once per file
state and kept; plant.yaml and mapping.csv are cheap and read again on
every refresh.
"""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from common.theme import COLOURS
from fdkMapping.config import load_mapping, load_plant
from fdkMapping.conventions import Conventions
from fdkMapping.ifc import open_ifc
from fdkMapping.inventory import ERROR, NOTE, OK, WARN, Inventory, inventory_of

LEVEL_COLOUR = {OK: COLOURS["step"], NOTE: COLOURS["muted"], WARN: COLOURS["warn"],
                ERROR: COLOURS["error"]}
LEVEL_WORD = {OK: "", NOTE: "Hinweis", WARN: "prüfen", ERROR: "Fehler"}
KIND, LEVEL, DETAIL = (QtCore.Qt.ItemDataRole.UserRole, QtCore.Qt.ItemDataRole.UserRole + 1,
                       QtCore.Qt.ItemDataRole.UserRole + 2)


def stamp(path: Path | None) -> tuple:
    try:
        return (str(path), path.stat().st_mtime_ns) if path else (None, 0)
    except OSError:
        return (str(path), 0)


class ModelTree(QtWidgets.QWidget):

    def __init__(self) -> None:
        super().__init__()
        self.ifc_path: Path | None = None
        self.mapping_path: Path | None = None
        self.plant_path: Path | None = None
        self.conv = Conventions()
        self.inventory: Inventory | None = None
        self._ifc: tuple[tuple, object] | None = None     # (stamp, ifcopenshell file)
        self._shown: tuple | None = None                  # stamps the tree was built from
        self._build()

    # ── layout ─────────────────────────────────────────────────────────────

    def _build(self) -> None:
        column = QtWidgets.QVBoxLayout(self)
        column.setContentsMargins(0, 6, 0, 0)
        column.setSpacing(6)
        intro = QtWidgets.QLabel(
            "Das IFC aus Revit, wie es vor dem Mapping ankommt: jeder Typ mit seiner Zeile in "
            "mapping.csv, jedes Vorkommnis mit Bezeichnung und GUID, abgeglichen mit plant.yaml. "
            "Was ein Lauf daraus macht, zeigt der Reiter „model.json (Ergebnis)“.")
        intro.setObjectName("muted")
        intro.setWordWrap(True)
        column.addWidget(intro)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(6)
        self.filter = QtWidgets.QLineEdit()
        self.filter.setPlaceholderText("Filtern nach Bezeichnung, Typ oder GUID …")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(lambda _: self._apply_filter())
        row.addWidget(self.filter, 1)
        self.only_issues = QtWidgets.QCheckBox("nur Auffälligkeiten")
        self.only_issues.setToolTip("Nur Typen und Vorkommnisse zeigen, die ein Hinweis, "
                                    "eine Warnung oder ein Fehler betrifft")
        self.only_issues.toggled.connect(lambda _: self._apply_filter())
        row.addWidget(self.only_issues)
        for text, handler, tip in (("Aufklappen", lambda: self.tree.expandAll(), "Alle Typen öffnen"),
                                   ("Zuklappen", lambda: self.tree.collapseAll(), "Alle Typen schliessen"),
                                   ("Neu lesen", self.refresh, "Modell, mapping.csv und plant.yaml erneut lesen")):
            button = QtWidgets.QPushButton(text)
            button.setObjectName("small")
            button.setToolTip(tip)
            button.clicked.connect(handler)
            row.addWidget(button)
        column.addLayout(row)

        self.summary = QtWidgets.QLabel("")
        self.summary.setObjectName("muted")
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(QtCore.Qt.TextFormat.RichText)
        column.addWidget(self.summary)

        self.tree = QtWidgets.QTreeWidget()
        self.tree.setHeaderLabels(["Bezeichnung", "Zuordnung", "Status", "GUID"])
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        # Every column is drawn wider or narrower by hand; the last one takes
        # what is left, and a tree wider than the pane scrolls sideways.
        header = self.tree.header()
        header.setStretchLastSection(True)
        header.setSectionsMovable(True)
        for i in range(4):
            header.setSectionResizeMode(i, QtWidgets.QHeaderView.ResizeMode.Interactive)
        self.tree.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        for i, width in enumerate((240, 320, 260, 200)):
            self.tree.setColumnWidth(i, width)
        self.tree.itemSelectionChanged.connect(self._on_selection)
        column.addWidget(self.tree, 1)

        self.detail = QtWidgets.QLabel("")
        self.detail.setObjectName("muted")
        self.detail.setWordWrap(True)
        self.detail.setTextFormat(QtCore.Qt.TextFormat.RichText)
        self.detail.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        column.addWidget(self.detail)

    # ── sources ────────────────────────────────────────────────────────────

    def set_sources(self, ifc_path: Path | None, mapping_path: Path | None,
                    plant_path: Path | None, conv: Conventions | None = None) -> None:
        """Remembers where to read from; the tree follows when it is shown
        or refreshed, so a page switch stays quick."""
        self.ifc_path = Path(ifc_path) if ifc_path else None
        self.mapping_path = Path(mapping_path) if mapping_path else None
        self.plant_path = Path(plant_path) if plant_path else None
        self.conv = conv or self.conv
        if self.isVisible():
            self.refresh()

    def showEvent(self, event: QtGui.QShowEvent) -> None:      # noqa: N802
        super().showEvent(event)
        if self._shown != self._stamps():
            QtCore.QTimer.singleShot(0, self.refresh)

    def _stamps(self) -> tuple:
        return (stamp(self.ifc_path), stamp(self.mapping_path), stamp(self.plant_path))

    def _file(self):
        """The opened IFC, read again only when the file changed."""
        if self.ifc_path is None or not self.ifc_path.is_file():
            self._ifc = None
            return None
        key = stamp(self.ifc_path)
        if self._ifc is None or self._ifc[0] != key:
            self._ifc = (key, open_ifc(self.ifc_path))
        return self._ifc[1]

    def refresh(self) -> bool:
        """Reads everything that changed and rebuilds the tree.  Returns
        False when there is no readable model."""
        self._shown = self._stamps()
        try:
            f = self._file()
        except Exception as exc:                          # noqa: BLE001
            self.inventory = None
            self._show_empty(f"Das Modell liess sich nicht lesen: {exc}")
            return False
        if f is None:
            self.inventory = None
            self._show_empty("Kein IFC-Modell gewählt." if self.ifc_path is None
                             else f"Nicht gefunden: {self.ifc_path}")
            return False
        mapping, plant = {}, {}
        problems = []
        if self.mapping_path is not None and self.mapping_path.is_file():
            try:
                mapping = load_mapping(self.mapping_path)
            except Exception as exc:                      # noqa: BLE001
                problems.append(f"mapping.csv nicht lesbar: {exc}")
        else:
            problems.append("ohne mapping.csv, keine Zuordnung der Typen")
        if self.plant_path is not None and self.plant_path.is_file():
            try:
                plant = load_plant(self.plant_path)
            except Exception as exc:                      # noqa: BLE001
                problems.append(f"plant.yaml nicht lesbar: {exc}")
        else:
            problems.append("ohne plant.yaml, kein Abgleich der Bezeichnungen")
        self.inventory = inventory_of(f, self.ifc_path.name, mapping, plant, self.conv)
        self._fill(problems)
        return True

    def clear(self) -> None:
        self.inventory = None
        self._shown = None
        self._show_empty("Kein IFC-Modell gewählt.")

    # ── filling ────────────────────────────────────────────────────────────

    def _show_empty(self, text: str) -> None:
        self.tree.clear()
        self.summary.setText(text)
        self.detail.setText("")

    def _fill(self, problems: list[str]) -> None:
        inv = self.inventory
        self.tree.clear()
        self.detail.setText("")
        if inv is None:
            return
        for group in inv.groups:
            item = QtWidgets.QTreeWidgetItem([
                f"{group.revit_type}  ({len(group.occurrences)})", group.target or "",
                self._status_text(group.status, group.text), ""])
            item.setData(0, KIND, "type")
            item.setData(0, LEVEL, group.status)
            item.setData(0, DETAIL, self._type_detail(group))
            self._paint(item, group.status)
            font = item.font(0)
            font.setBold(True)
            item.setFont(0, font)
            for occ in group.occurrences:
                child = QtWidgets.QTreeWidgetItem([
                    occ.designation or "(ohne Bezeichnung)",
                    ("plant.yaml: " + ", ".join(occ.wired)) if occ.wired else "nicht in plant.yaml",
                    self._status_text(occ.status, occ.text), occ.gid])
                child.setData(0, KIND, "occurrence")
                child.setData(0, LEVEL, occ.status)
                child.setData(0, DETAIL, self._occurrence_detail(group, occ))
                child.setToolTip(0, occ.full_name)
                child.setForeground(1, QtGui.QColor(COLOURS["muted"]))
                child.setForeground(3, QtGui.QColor(COLOURS["muted"]))
                self._paint(child, occ.status)
                item.addChild(child)
            self.tree.addTopLevelItem(item)
            item.setExpanded(group.status != OK or any(o.status != OK for o in group.occurrences))
        if inv.missing:
            item = QtWidgets.QTreeWidgetItem([
                f"plant.yaml nennt, das Modell hat nicht  ({len(inv.missing)})", "",
                self._status_text(ERROR, "fdkMapping findet diese Bauteile nicht"), ""])
            item.setData(0, KIND, "missing")
            item.setData(0, LEVEL, ERROR)
            item.setData(0, DETAIL, "Diese Bezeichnungen stehen in plant.yaml, aber kein Bauteil "
                                    "des Modells trägt sie. Entweder das Bauteil in Inventor so "
                                    "nennen oder plant.yaml (Schritt 1) berichtigen.")
            self._paint(item, ERROR)
            font = item.font(0)
            font.setBold(True)
            item.setFont(0, font)
            for name, sections in inv.missing:
                child = QtWidgets.QTreeWidgetItem([name, f"plant.yaml: {sections}",
                                                   self._status_text(ERROR, "fehlt im Modell"), ""])
                child.setData(0, KIND, "missing")
                child.setData(0, LEVEL, ERROR)
                child.setData(0, DETAIL, f"<b>{name}</b> steht in plant.yaml unter {sections}, "
                                         f"im Modell gibt es kein Bauteil mit dieser Bezeichnung.")
                self._paint(child, ERROR)
                item.addChild(child)
            self.tree.addTopLevelItem(item)
            item.setExpanded(True)
        self._summarise(problems)
        self._apply_filter()

    @staticmethod
    def _status_text(level: str, text: str) -> str:
        word = LEVEL_WORD.get(level, "")
        return f"{word}: {text}" if word and text else (text or word)

    @staticmethod
    def _paint(item: QtWidgets.QTreeWidgetItem, level: str) -> None:
        colour = QtGui.QColor(LEVEL_COLOUR.get(level, COLOURS["muted"]))
        item.setForeground(2, colour)
        if level in (WARN, ERROR):
            font = item.font(2)
            font.setBold(True)
            item.setFont(2, font)

    def _summarise(self, problems: list[str]) -> None:
        inv = self.inventory
        c = inv.counts()
        parts = [f"<b>{inv.source}</b>: {c['types']} Typen, {c['occurrences']} Vorkommnisse."]
        issues = []
        if c["unmapped"]:
            issues.append(self._span(WARN, f"{c['unmapped']} Typen nicht in mapping.csv"))
        if c["via_base"]:
            issues.append(self._span(NOTE, f"{c['via_base']} Typen über den Grundnamen"))
        if c["unnamed"]:
            issues.append(self._span(WARN, f"{c['unnamed']} Vorkommnisse ohne eigene Bezeichnung"))
        if c["duplicates"]:
            issues.append(self._span(ERROR, f"{c['duplicates']} Bezeichnungen mehrfach"))
        if c["pieces"]:
            issues.append(self._span(NOTE, f"{c['pieces']} weitere Vorkommnisse (FD_A:2)"))
        if c["missing"]:
            issues.append(self._span(ERROR, f"{c['missing']} Namen aus plant.yaml fehlen im Modell"))
        parts.append(", ".join(issues) + "." if issues
                     else self._span(OK, "Jeder Typ ist zugeordnet, jedes Vorkommnis bezeichnet, "
                                         "plant.yaml trifft das Modell."))
        for problem in problems:
            parts.append(self._span(WARN, problem))
        self.summary.setText(" ".join(parts))

    @staticmethod
    def _span(level: str, text: str) -> str:
        return f'<span style="color:{LEVEL_COLOUR[level]}">{text}</span>'

    # ── details ────────────────────────────────────────────────────────────

    def _type_detail(self, group) -> str:
        lines = [f"<b>{group.revit_type}</b>, {len(group.occurrences)} Vorkommnisse, "
                 f"im Export {group.ifc_class}"]
        if group.row:
            row = group.row
            lines.append(f"mapping.csv: {row.get('fdk_id')} {row.get('fdk_name')} → "
                         f"{row.get('ifc_class')}"
                         + (f"/{row.get('predefined_type')}" if row.get("predefined_type") else "")
                         + (f", Type entity {row.get('ifc_type_class')}" if row.get("ifc_type_class") else "")
                         + f", Rolle {row.get('role') or '–'}, schaltbar {row.get('switchable') or 'no'}")
        lines.append(self._span(group.status, group.text))
        return "<br>".join(lines)

    def _occurrence_detail(self, group, occ) -> str:
        lines = [f"<b>{occ.designation or '(ohne Bezeichnung)'}</b> &nbsp; GUID {occ.gid}",
                 f"Name im Export: {occ.full_name}",
                 f"Typ {group.revit_type}, jetzt {occ.ifc_class}"
                 + (f", wird {group.row.get('ifc_class')}" if group.row else ", bleibt Proxy")]
        lines.append("plant.yaml nennt es unter: " + ", ".join(occ.wired) if occ.wired
                     else "plant.yaml nennt es nicht (in Ordnung für Masten, Fundamente, "
                          "weitere Fahrdrahtstücke)")
        if occ.text:
            lines.append(self._span(occ.status, occ.text))
        return "<br>".join(lines)

    def _on_selection(self) -> None:
        items = self.tree.selectedItems()
        self.detail.setText(items[0].data(0, DETAIL) or "" if items else "")

    # ── filter ─────────────────────────────────────────────────────────────

    def _apply_filter(self) -> None:
        needle = self.filter.text().strip().lower()
        issues_only = self.only_issues.isChecked()

        def matches(item: QtWidgets.QTreeWidgetItem) -> bool:
            if issues_only and item.data(0, LEVEL) == OK:
                return False
            if not needle:
                return True
            return any(needle in item.text(i).lower() for i in range(4))

        def visit(item: QtWidgets.QTreeWidgetItem) -> bool:
            shown = False
            for i in range(item.childCount()):
                if visit(item.child(i)):
                    shown = True
            if matches(item):
                shown = True
            item.setHidden(not shown)
            return shown

        for i in range(self.tree.topLevelItemCount()):
            visit(self.tree.topLevelItem(i))
        if needle:
            self.tree.expandAll()

    def select_gid(self, gid: str) -> bool:
        """Selects the row of an element, for a jump from elsewhere."""
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            for j in range(top.childCount()):
                child = top.child(j)
                if child.text(3) == gid:
                    top.setExpanded(True)
                    self.tree.setCurrentItem(child)
                    self.tree.scrollToItem(child)
                    return True
        return False
