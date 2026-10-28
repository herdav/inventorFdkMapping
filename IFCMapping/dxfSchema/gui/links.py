"""
LinkPanel: vier Reiter, um zu setzen, was die Zeichnung offen lässt (Schalter,
Trenner, Sektoren, Anlage), und ein fünfter, der den daraus hergeleiteten
Portgraphen zeigt.  Jede bearbeitbare Zelle schreibt in ein Field des Schemas
und meldet die Änderung nach oben.
"""

from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from common.graphview import GraphView
from common.theme import COLOURS, OPEN_LEVELS, SOURCE_WORDS, STATUS_COLOURS, STATUS_WORDS
from dxfSchema.fields import Field
from dxfSchema.model import ROLE_BAY, ROLE_FEED, ROLE_OUT, SUPPLY_ROLES, Schema, Sector, role_word
from dxfSchema.status import open_counts, sector_status, separator_status, switch_status
from dxfSchema.wiring import edges_of

TAB_TITLES = ("Schalter", "Trenner", "Sektoren", "Anlage")
GRAPH_TITLE = "Graph"
GRAPH_BASIS = ("Grundlage sind die Verbindungen, die dieser Schritt aus der Zeichnung und den Setzungen "
               "ableitet und als connections in die plant.yaml schreibt; Original oder bearbeitet wie "
               "links gewählt. Auf der Ebene der Bauteile verbindet eine Kante zwei Bauteile, deren Ports "
               "verbunden sind. Der Weg durch ein Bauteil hindurch ist keine Verbindung, die Stellung "
               "der Schalter ändert den Graphen nicht, und die offene Leitung eines Abgangs erscheint nicht.")


class LinkPanel(QtWidgets.QTabWidget):
    """Die Reiter der Verknüpfungen; meldet changed nach jeder Änderung."""

    changed = QtCore.Signal()

    def __init__(self) -> None:
        super().__init__()
        self.schema: Schema | None = None
        self.org_only = False
        self.switch_table = self._table(["Feld", "Schiene", "Rolle", "speist Sektor",
                                         "Speiseleitung", "Status"])
        self.separator_table = self._table(["Trenner", "Seite 1", "Seite 2", "Status"])
        self.sector_table = self._table(["Layer", "Schlüssel", "Bezeichnung", "Farbe", "gespeist von", "Status"])
        self.plant_widget = self._plant_form()
        self.addTab(self.switch_table, TAB_TITLES[0])
        self.addTab(self.separator_table, TAB_TITLES[1])
        self.addTab(self.sector_table, TAB_TITLES[2])
        self.addTab(self.plant_widget, TAB_TITLES[3])
        self.graph = GraphView(GRAPH_BASIS)
        self.addTab(self.graph, GRAPH_TITLE)
        self.setTabToolTip(4, "Der Graph, den dieser Schritt ableitet: Adjazenzliste und Adjazenzmatrix "
                              "der Bauteile oder Ports")

    @staticmethod
    def _table(headers: list[str]) -> QtWidgets.QTableWidget:
        """Eine leere Tabelle mit diesen Spaltenköpfen, zeilenweise wählbar."""
        table = QtWidgets.QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.verticalHeader().hide()
        table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        table.horizontalHeader().setStretchLastSection(True)
        table.horizontalHeader().setSectionResizeMode(
            QtWidgets.QHeaderView.ResizeMode.Interactive)
        table.setAlternatingRowColors(True)
        return table

    @staticmethod
    def _widths(table: QtWidgets.QTableWidget, widths: list[int]) -> None:
        """Setzt die Spaltenbreiten einer Tabelle."""
        for i, w in enumerate(widths):
            table.setColumnWidth(i, w)

    def _plant_form(self) -> QtWidgets.QWidget:
        """Das Formular des Reiters Anlage: Name und Kilometrierung."""
        box = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(box)
        form.setContentsMargins(12, 12, 12, 12)
        self.plant_name = QtWidgets.QLineEdit()
        self.plant_name_src = QtWidgets.QLabel()
        self.plant_chainage = QtWidgets.QLineEdit()
        self.plant_chainage_src = QtWidgets.QLabel()
        form.addRow("Anlage", self._with_badge(self.plant_name, self.plant_name_src))
        form.addRow("Kilometrierung", self._with_badge(self.plant_chainage, self.plant_chainage_src))
        self.plant_name.editingFinished.connect(
            lambda: self.schema and self._set_text(self.schema.plant.name, self.plant_name))
        self.plant_chainage.editingFinished.connect(
            lambda: self.schema and self._set_text(self.schema.plant.chainage, self.plant_chainage))
        hint = QtWidgets.QLabel(
            "Leer lassen heisst: was die Zeichnung sagt. Der Name kommt aus dem "
            "Text auf dem Schaltposten-Layer.")
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        form.addRow(hint)
        return box

    @staticmethod
    def _with_badge(widget, badge) -> QtWidgets.QWidget:
        """Ein Eingabefeld mit der Herkunftsangabe rechts daneben."""
        row = QtWidgets.QWidget()
        lay = QtWidgets.QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(widget, 1)
        lay.addWidget(badge)
        return row

    # ── Füllen ────────────────────────────────────────────────────────────────

    def load(self, schema: Schema | None, org_only: bool) -> None:
        """Füllt alle Reiter neu aus dem Schema; org_only zeigt die Zeichnung allein."""
        self.schema = schema
        self.org_only = org_only
        self._fill_switches()
        self._fill_separators()
        self._fill_sectors()
        self._fill_plant()
        self.graph.set_edges(edges_of(schema, org_only) if schema is not None else None)
        self._badge_tabs()

    def _badge_tabs(self) -> None:
        """Schreibt die Zahl der offenen Punkte in die Reitertitel."""
        if not self.schema:
            for i, title in enumerate(TAB_TITLES):
                self.setTabText(i, title)
            return
        for i, (title, n) in enumerate(zip(TAB_TITLES, open_counts(self.schema))):
            self.setTabText(i, f"{title} ({n} offen)" if n else title)
        self.setTabText(3, TAB_TITLES[3])

    def _status_item(self, level: str, text: str) -> QtWidgets.QTableWidgetItem:
        """Die Statuszelle in der Farbe ihrer Stufe, offene Punkte fett."""
        item = QtWidgets.QTableWidgetItem(("!  " if level in OPEN_LEVELS else "") + text)
        item.setForeground(QtGui.QColor(STATUS_COLOURS[level]))
        item.setToolTip(STATUS_WORDS[level] + "\n" + text)
        if level in OPEN_LEVELS:
            font = item.font()
            font.setBold(True)
            item.setFont(font)
        return item

    def _sector_choices(self) -> list[tuple[str, str | None]]:
        """Die Auswahl für eine Sektorspalte: «(kein Sektor)» und jeder Sektor."""
        choices: list[tuple[str, str | None]] = [("(kein Sektor)", None)]
        for sec in self.schema.sectors:
            choices.append((self.schema.sector_caption(sec, self.org_only), sec.id))
        return choices

    def _combo(self, choices, current, on_change, field: Field) -> QtWidgets.QComboBox:
        """Ein Auswahlfeld für ein Field, eingefärbt nach Herkunft."""
        combo = QtWidgets.QComboBox()
        for label, value in choices:
            combo.addItem(label, value)
        index = next((i for i, (_, v) in enumerate(choices) if v == current), 0)
        combo.setCurrentIndex(index)
        combo.setEnabled(not self.org_only)
        combo.setToolTip(self._field_tip(field))
        combo.currentIndexChanged.connect(lambda i: on_change(combo.itemData(i)))
        self._colour_by_source(combo, field)
        return combo

    def _line(self, text: str, placeholder: str, on_done, field: Field) -> QtWidgets.QLineEdit:
        """Ein Eingabefeld für ein Field; leer heisst, die Zeichnung gilt."""
        edit = QtWidgets.QLineEdit(text)
        edit.setPlaceholderText(placeholder)
        edit.setEnabled(not self.org_only)
        edit.setToolTip(self._field_tip(field))
        edit.editingFinished.connect(lambda: on_done(edit))
        self._colour_by_source(edit, field)
        return edit

    @staticmethod
    def _field_tip(field: Field) -> str:
        """Der Tooltip eines Field: was die Zeichnung sagt und was von Hand gesetzt ist."""
        tip = f"Zeichnung: {field.org if field.org is not None else 'nichts'}  ({field.note})"
        if field.edited:
            tip += f"\nmanuell: {field.edit}"
        return tip

    @staticmethod
    def _colour_by_source(widget, field: Field) -> None:
        """Färbt ein Eingabeelement nach Herkunft: von Hand, vermutet oder fehlend."""
        colour = {"edit": COLOURS["accent"], "assumed": COLOURS["warn"],
                  "missing": COLOURS["missing"]}.get(field.source)
        if colour:
            widget.setStyleSheet(f"border-color: {colour}; color: {colour};")

    def _set_text(self, field: Field, edit: QtWidgets.QLineEdit) -> None:
        """Übernimmt den Text eines Eingabefelds ins Field; leer setzt zurück."""
        value = edit.text().strip() or None
        before = (field.edited, field.edit)
        if value is None:
            field.reset()
        else:
            field.set(value)
        if (field.edited, field.edit) != before:
            self.changed.emit()

    def _set(self, field: Field, value) -> None:
        """Setzt ein Field und meldet changed, wenn sich etwas geändert hat."""
        before = (field.edited, field.edit)
        field.set(value)
        if (field.edited, field.edit) != before:
            self.changed.emit()

    def _fill_switches(self) -> None:
        """Die Tabelle der Schalter: Name, Sammelschiene, Rolle, Sektor, Speiseleitung, Status."""
        t = self.switch_table
        t.setRowCount(0)
        if not self.schema:
            return
        s = self.schema
        roles = [(role_word(ROLE_BAY) + " auf Sektor", ROLE_BAY),
                 (role_word(ROLE_FEED), ROLE_FEED),
                 (role_word(ROLE_OUT), ROLE_OUT), ("offen", None)]
        for row, sw in enumerate(s.switches):
            t.insertRow(row)
            level, text = switch_status(s, sw)
            t.setCellWidget(row, 0, self._line(
                sw.name.edit if sw.name.edited else "", sw.name.org or sw.id,
                lambda e, f=sw.name: self._set_text(f, e), sw.name))
            bus = QtWidgets.QTableWidgetItem(s.busbar_name(sw))
            bus.setForeground(QtGui.QColor(COLOURS["muted"]))
            bus.setToolTip("Die Sammelschiene, an der das Feld haengt; "
                           "die Nummer folgt der Reihenfolge von links")
            t.setItem(row, 1, bus)
            role = s.switch_role(sw, self.org_only)
            t.setCellWidget(row, 2, self._combo(
                roles, role, lambda v, f=sw.role: self._set(f, v), sw.role))
            feeds = self._combo(self._sector_choices(), sw.feeds.get(self.org_only),
                                lambda v, f=sw.feeds: self._set(f, v), sw.feeds)
            if role in SUPPLY_ROLES:
                feeds.setEnabled(False)
                feeds.setStyleSheet("")
            t.setCellWidget(row, 3, feeds)
            line = self._line(sw.line.edit if sw.line.edited else "",
                              sw.line.org or ("kein Bauteil" if role in SUPPLY_ROLES else ""),
                              lambda e, f=sw.line: self._set_text(f, e), sw.line)
            if role not in SUPPLY_ROLES:
                line.setEnabled(False)
                line.setStyleSheet("")
            t.setCellWidget(row, 4, line)
            t.setItem(row, 5, self._status_item(level, text))
            t.setRowHeight(row, 34)
        self._widths(t, [70, 56, 150, 170, 90])

    def _fill_separators(self) -> None:
        """Die Tabelle der Trenner: Name, beide Seiten, Status."""
        t = self.separator_table
        t.setRowCount(0)
        if not self.schema:
            return
        s = self.schema
        for row, sep in enumerate(s.separators):
            t.insertRow(row)
            level, text = separator_status(s, sep)
            t.setCellWidget(row, 0, self._line(
                sep.name.edit if sep.name.edited else "", s.separator_name(sep, True),
                lambda e, f=sep.name: self._set_text(f, e), sep.name))
            t.setCellWidget(row, 1, self._combo(
                self._sector_choices(), sep.a.get(self.org_only),
                lambda v, f=sep.a: self._set(f, v), sep.a))
            t.setCellWidget(row, 2, self._combo(
                self._sector_choices(), sep.b.get(self.org_only),
                lambda v, f=sep.b: self._set(f, v), sep.b))
            t.setItem(row, 3, self._status_item(level, text))
            t.setRowHeight(row, 34)
        self._widths(t, [80, 150, 150])

    def _fill_sectors(self) -> None:
        """Die Tabelle der Sektoren: Layer, Schlüssel, Bezeichnung, Farbe, Einspeiser, Status."""
        t = self.sector_table
        t.setRowCount(0)
        if not self.schema:
            return
        s = self.schema
        for row, sec in enumerate(s.sectors):
            t.insertRow(row)
            level, text = sector_status(s, sec)
            layer = QtWidgets.QTableWidgetItem(sec.layer)
            layer.setToolTip(f"ACI {sec.aci}, {sec.segments} Leiter, "
                             f"x {sec.extent['xmin']:.2f} … {sec.extent['xmax']:.2f}")
            t.setItem(row, 0, layer)
            t.setCellWidget(row, 1, self._line(
                sec.key.edit if sec.key.edited else "", sec.key.org or "",
                lambda e, f=sec.key: self._set_text(f, e), sec.key))
            t.setCellWidget(row, 2, self._line(
                sec.label.edit if sec.label.edited else "", sec.label.org or "",
                lambda e, f=sec.label: self._set_text(f, e), sec.label))
            t.setCellWidget(row, 3, self._colour_button(sec))
            feeders = ", ".join(s.switch_name(x, self.org_only) for x in s.fed_by(sec, self.org_only))
            t.setItem(row, 4, QtWidgets.QTableWidgetItem(feeders or "offen"))
            t.setItem(row, 5, self._status_item(level, text))
            t.setRowHeight(row, 34)
        self._widths(t, [120, 70, 110, 84, 90])

    def _colour_button(self, sec: Sector) -> QtWidgets.QPushButton:
        """Ein Knopf in der Sektorfarbe, der einen Farbdialog öffnet."""
        colour = self.schema.sector_colour(sec, self.org_only)
        button = QtWidgets.QPushButton(colour)
        button.setObjectName("small")
        button.setEnabled(not self.org_only)
        button.setToolTip(self._field_tip(sec.colour))
        border = COLOURS["accent"] if sec.colour.edited else COLOURS["border"]
        button.setStyleSheet(f"QPushButton {{ background: {colour}; color: #ffffff; "
                             f"border: 2px solid {border}; padding: 3px 10px; }}")

        def pick() -> None:
            """Fragt nach einer neuen Farbe und setzt sie."""
            chosen = QtWidgets.QColorDialog.getColor(
                QtGui.QColor(colour), self, f"Farbe für {self.schema.sector_long_name(sec)}")
            if chosen.isValid():
                self._set(sec.colour, chosen.name())
        button.clicked.connect(pick)
        return button

    def _fill_plant(self) -> None:
        """Füllt das Formular der Anlage mit Wert, Platzhalter und Herkunft."""
        if not self.schema:
            for w in (self.plant_name, self.plant_chainage):
                w.clear()
                w.setEnabled(False)
            return
        p = self.schema.plant
        for edit, badge, field in ((self.plant_name, self.plant_name_src, p.name),
                                   (self.plant_chainage, self.plant_chainage_src, p.chainage)):
            edit.blockSignals(True)
            edit.setText(field.edit if field.edited else "")
            edit.setPlaceholderText(field.org or "nichts")
            edit.setEnabled(not self.org_only)
            edit.setToolTip(self._field_tip(field))
            edit.setStyleSheet("")
            self._colour_by_source(edit, field)
            edit.blockSignals(False)
            badge.setText(SOURCE_WORDS[field.source])
            badge.setStyleSheet(f"color: {STATUS_COLOURS.get(field.source, COLOURS['muted'])};")

    # ── Auswahl aus der Zeichenfläche ─────────────────────────────────────────

    def select(self, kind: str, ident: str) -> None:
        """Wechselt auf den passenden Reiter und wählt die Zeile des Elements."""
        if not self.schema:
            return
        table, items, index = {
            "switch": (self.switch_table, self.schema.switches, 0),
            "separator": (self.separator_table, self.schema.separators, 1),
            "sector": (self.sector_table, self.schema.sectors, 2),
        }[kind]
        for row, obj in enumerate(items):
            if obj.id == ident:
                self.setCurrentIndex(index)
                table.selectRow(row)
                return
