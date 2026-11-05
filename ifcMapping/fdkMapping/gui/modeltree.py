"""
ModelTree: das Eingangs-IFC als Baum, vor jedem Mapping, für die Fehlersuche.
Typen mit ihren Vorkommen, jedes mit einem Status; die Namen, die plant.yaml
verwendet, das Modell aber nicht hat; ein Filter, ein Schalter, der nur zeigt,
was Aufmerksamkeit braucht, und ein Detailbereich für die gewählte Zeile.  Das
IFC wird pro Dateistand einmal gelesen und behalten; plant.yaml und
mapping.csv sind billig und werden bei jedem Auffrischen neu gelesen.  Die
Farben der Stufen kommen aus dem geltenden Theme, auch nach einem Wechsel.
"""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from common.theme import notifier, tint, tone_colour
from common.widgets import PAGE_MARGINS
from fdkMapping.config import load_mapping, load_plant
from fdkMapping.conventions import Conventions
from fdkMapping.ifc import open_ifc
from fdkMapping.inventory import ERROR, NOTE, OK, WARN, Inventory, inventory_of

LEVEL_TONE = {OK: "step", NOTE: "muted", WARN: "warn", ERROR: "error"}      # Stufe -> Farbe im Theme
LEVEL_WORD = {OK: "", NOTE: "Hinweis", WARN: "prüfen", ERROR: "Fehler"}
KIND, LEVEL, DETAIL = (QtCore.Qt.ItemDataRole.UserRole, QtCore.Qt.ItemDataRole.UserRole + 1,
                       QtCore.Qt.ItemDataRole.UserRole + 2)


def stamp(path: Path | None) -> tuple:
    """Pfad und Änderungszeit einer Datei, um zu merken, ob sie neu gelesen werden muss."""
    try:
        return (str(path), path.stat().st_mtime_ns) if path else (None, 0)
    except OSError:
        return (str(path), 0)


class ModelTree(QtWidgets.QWidget):
    """Der Reiter «Modell (IFC-Eingang)»: Inventar des Eingangs-IFC als Baum."""

    def __init__(self) -> None:
        super().__init__()
        self.ifc_path: Path | None = None
        self.mapping_path: Path | None = None
        self.plant_path: Path | None = None
        self.conv = Conventions()
        self.inventory: Inventory | None = None
        self._ifc: tuple[tuple, object] | None = None     # (Stempel, ifcopenshell-Datei)
        self._shown: tuple | None = None                  # Stempel, aus denen der Baum gebaut wurde
        self._problems: list[str] = []                    # was die Zusammenfassung zusätzlich nennt
        self._build()
        notifier.changed.connect(self._follow_theme)

    # ── Aufbau ────────────────────────────────────────────────────────────────

    def _build(self) -> None:
        """Hinweis, Filterzeile, Zusammenfassung, Baum und Detailbereich."""
        column = QtWidgets.QVBoxLayout(self)
        column.setContentsMargins(*PAGE_MARGINS)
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
        # Jede Spalte wird von Hand breiter oder schmaler gezogen; die letzte nimmt,
        # was übrig bleibt, und ein Baum, der breiter ist als der Bereich, scrollt seitwärts.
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

    # ── Quellen ───────────────────────────────────────────────────────────────

    def set_sources(self, ifc_path: Path | None, mapping_path: Path | None,
                    plant_path: Path | None, conv: Conventions | None = None) -> None:
        """Merkt sich, woraus gelesen wird; der Baum folgt, wenn er gezeigt oder
        aufgefrischt wird, so bleibt ein Seitenwechsel schnell."""
        self.ifc_path = Path(ifc_path) if ifc_path else None
        self.mapping_path = Path(mapping_path) if mapping_path else None
        self.plant_path = Path(plant_path) if plant_path else None
        self.conv = conv or self.conv
        if self.isVisible():
            self.refresh()

    def showEvent(self, event: QtGui.QShowEvent) -> None:      # noqa: N802
        """Frischt auf, wenn sich eine der Dateien seit dem letzten Zeigen geändert hat."""
        super().showEvent(event)
        if self._shown != self._stamps():
            QtCore.QTimer.singleShot(0, self.refresh)

    def _stamps(self) -> tuple:
        """Die Stempel der drei Quelldateien."""
        return (stamp(self.ifc_path), stamp(self.mapping_path), stamp(self.plant_path))

    def _file(self):
        """Das geöffnete IFC, neu gelesen nur, wenn sich die Datei geändert hat."""
        if self.ifc_path is None or not self.ifc_path.is_file():
            self._ifc = None
            return None
        key = stamp(self.ifc_path)
        if self._ifc is None or self._ifc[0] != key:
            self._ifc = (key, open_ifc(self.ifc_path))
        return self._ifc[1]

    def refresh(self) -> bool:
        """Liest alles, was sich geändert hat, und baut den Baum neu.  Gibt False
        zurück, wenn es kein lesbares Modell gibt."""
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
        """Vergisst das Inventar und zeigt einen leeren Baum."""
        self.inventory = None
        self._shown = None
        self._show_empty("Kein IFC-Modell gewählt.")

    # ── Füllen ────────────────────────────────────────────────────────────────

    def _show_empty(self, text: str) -> None:
        """Leert den Baum und zeigt stattdessen einen Hinweis."""
        self.tree.clear()
        self.summary.setText(text)
        self.detail.setText("")

    def _fill(self, problems: list[str]) -> None:
        """Baut den Baum: eine Zeile pro Typ mit seinen Vorkommen, zuletzt die
        fehlenden Namen aus plant.yaml.
        """
        inv = self.inventory
        self._problems = list(problems)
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
            item.setData(0, DETAIL, lambda g=group: self._type_detail(g))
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
                child.setData(0, DETAIL, lambda g=group, o=occ: self._occurrence_detail(g, o))
                child.setToolTip(0, occ.full_name)
                tint(child, "muted", column=1)
                tint(child, "muted", column=3)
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
        """Der Text der Statusspalte: Stufenwort und Hinweis."""
        word = LEVEL_WORD.get(level, "")
        return f"{word}: {text}" if word and text else (text or word)

    @staticmethod
    def _paint(item: QtWidgets.QTreeWidgetItem, level: str) -> None:
        """Färbt die Statusspalte nach Stufe, Warnungen und Fehler fett."""
        tint(item, LEVEL_TONE.get(level, "muted"), column=2)
        if level in (WARN, ERROR):
            font = item.font(2)
            font.setBold(True)
            item.setFont(2, font)

    def _summarise(self, problems: list[str]) -> None:
        """Die Zusammenfassungszeile über dem Baum."""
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
        """Ein Text in der Farbe einer Stufe, als HTML."""
        return f'<span style="color:{tone_colour(LEVEL_TONE[level])}">{text}</span>'

    # ── Details ───────────────────────────────────────────────────────────────

    def _type_detail(self, group) -> str:
        """Der Detailtext zu einer Typzeile: Export-Klasse und Mapping-Zeile."""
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
        """Der Detailtext zu einem Vorkommen: Name im Export, Klasse vorher und nachher."""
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
        """Zeigt den Detailtext der gewählten Zeile.  Typen und Vorkommnisse tragen
        dafür eine Funktion, die ihn baut, so hat er die Farben des geltenden Themes."""
        items = self.tree.selectedItems()
        detail = items[0].data(0, DETAIL) if items else None
        self.detail.setText(detail() if callable(detail) else detail or "")

    def _follow_theme(self, _theme: str) -> None:
        """Ein anderes Theme: Zusammenfassung und Detailtext neu, ihre Farben stehen
        im HTML; die Einträge des Baums färbt das Theme selbst um."""
        if self.inventory is not None:
            self._summarise(self._problems)
        self._on_selection()

    # ── Filter ────────────────────────────────────────────────────────────────

    def _apply_filter(self) -> None:
        """Zeigt nur Zeilen, die zum Filtertext (und allenfalls «nur Auffälligkeiten»)
        passen, mit ihren Vorfahren.
        """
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
        """Wählt die Zeile eines Elements, für einen Sprung von anderswo."""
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
