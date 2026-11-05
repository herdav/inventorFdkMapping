"""
Die Dialoge der Simulation: die Regeln einer IDS, bevor etwas geprüft wird,
der Bericht danach und das Speichern der Ansicht als Bild.  Was aus der IDS
kommt, zeigen beide mit den Entities, wie IFC sie schreibt (ids.ifc_spelling:
IfcActuator statt IFCACTUATOR); Werte wie PredefinedType und Pattern bleiben.
Eine Entity in den Regeln ist ein Link auf ihre Seite bei buildingSMART.
"""

from __future__ import annotations

import html
import re
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from common.theme import COLOURS, notifier, set_tone, tint
from common.widgets import InfoMark, ScrollDialog, chip, chips_row, heading, muted, open_path
from ifcSimulation.ids import FALLBACK_SCHEMA, Ids, IdsResult, describe_facet, ifc_spelling

CARDINALITY = {"required": "required", "prohibited": "prohibited", "optional": "optional"}


def documentation(entity: str, schema: str | None) -> str | None:
    """Die Seite der Entity in der Dokumentation von buildingSMART, im Schema der
    IDS (ohne eines IFC4X3_ADD2, wie in ifc_spelling); None für einen Namen, den
    das Programm nicht wie IFC schreiben konnte, oder ein anderes Schema."""
    if not re.fullmatch(r"Ifc[A-Z][A-Za-z0-9]*", entity):
        return None
    version = (schema or FALLBACK_SCHEMA).upper()
    if version.startswith("IFC4X3"):
        return f"https://standards.buildingsmart.org/IFC/RELEASE/IFC4_3/HTML/lexical/{entity}.htm"
    if version.startswith("IFC4"):
        return f"https://standards.buildingsmart.org/IFC/RELEASE/IFC4/ADD2_TC1/HTML/link/{entity.lower()}.htm"
    return None


def word(text: str) -> QtWidgets.QLabel:
    """Ein gedämpftes Wort zwischen Chips; anders als muted() bricht es nicht um."""
    label = QtWidgets.QLabel(text)
    label.setObjectName("muted")
    return label
MARK = {"pass": "✓", "fail": "✗", "untested": "?"}
MARK_TONE = {"pass": "step", "fail": "error", "untested": "warn"}
CARDINALITY_TONE = {"required": "step", "prohibited": "error"}      # optional ist gedämpft
RULE = QtCore.Qt.ItemDataRole.UserRole + 1                            # die Nummer einer Regel im Bericht


class IdsRulesDialog(ScrollDialog):
    """Was die IDS verlangt, Regel für Regel, bevor etwas geprüft wird.  on_run
    startet die Prüfung, on_open öffnet die IDS selbst; beide dürfen None sein.
    focus ist die Nummer einer Regel (ab 0), die der Dialog hervorhebt und oben
    zeigt, wenn er aus dem Prüfbericht kommt."""

    def __init__(self, parent, ids: Ids, on_run, on_open=None, focus: int | None = None) -> None:
        super().__init__(parent, ifc_spelling(ids.title, ids.schema))
        self.schema = ids.schema              # für die Schreibweise der Entities
        # Die Beschreibung der IDS und die Lesart der Karten stehen hinter einem «i»
        description = ifc_spelling(ids.description or "", ids.schema)
        self.about = self.add_head_info(html.escape(description)) if description else None
        # Einmal gezeigt, danach weg, mitsamt der Verbindung zum Theme
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        meta = [("Version", ids.version), ("Datum", ids.date), ("Autor", ids.author),
                ("Zweck", ids.purpose), ("Meilenstein", ids.milestone),
                ("IFC", ", ".join(ids.ifc_versions) if ids.ifc_versions else None),
                ("Regeln", str(len(ids.specs)))]
        line = QtWidgets.QHBoxLayout()
        line.setSpacing(10)
        line.addWidget(word("   ".join(f"{k}: {v}" for k, v in meta if v)))
        self.reading = InfoMark()
        line.addWidget(self.reading, 0, QtCore.Qt.AlignmentFlag.AlignVCenter)
        line.addStretch(1)
        self.body_layout.addLayout(line)
        self.titles: list[tuple[QtWidgets.QLabel, int, str]] = []      # Label, Nummer, Name
        self.cards = [self._rule_card(i, spec) for i, spec in enumerate(ids.specs, 1)]
        for card in self.cards:
            self.body_layout.addWidget(card)
        self.focus = self.cards[focus] if focus is not None and 0 <= focus < len(self.cards) else None
        if self.focus is not None:
            self.focus.setProperty("active", True)
        self._render_texts()
        notifier.changed.connect(self._render_texts)
        self.finish_body()
        self.add_footer_button("Schliessen", self.reject)
        if on_open is not None:
            self.add_footer_button("IDS öffnen", lambda: (self.accept(), on_open()))
        if on_run is not None:
            self.add_footer_button("Prüfung starten", lambda: (self.accept(), on_run()), primary=True)

    def showEvent(self, event: QtGui.QShowEvent) -> None:          # noqa: N802
        super().showEvent(event)
        if self.focus is not None:
            QtCore.QTimer.singleShot(0, self.scroll_to_focus)

    def scroll_to_focus(self) -> None:
        """Rollt die hervorgehobene Regel an den oberen Rand."""
        if self.focus is not None:
            self.body.layout().activate()
            self.scroll.verticalScrollBar().setValue(self.focus.y())

    def _render_texts(self, _theme: str = "") -> None:
        """Die Lesart und die Titel der Regeln; ihre Farben stehen im HTML, darum
        nach einem Wechsel des Themes neu gesetzt."""
        self.reading.set_text(
            "Lesart: Applicability nennt die Objekte, auf die eine Regel zutrifft, Requirements, "
            "was an ihnen stimmen muss. Ein Kästchen ist ein erlaubter Wert, „eines von“ eine "
            "Auswahl, Pattern ein regulärer Ausdruck, „ist gesetzt“ verlangt nur, dass der Wert "
            f"da ist. <span style='color:{COLOURS['step']}'>required</span> muss so vorhanden sein, "
            f"<span style='color:{COLOURS['error']}'>prohibited</span> darf nicht vorhanden sein, "
            f"<span style='color:{COLOURS['muted']}'>optional</span> gilt, wenn der Wert da ist.")
        for label, number, name in self.titles:
            label.setText(f"<span style='color:{COLOURS['muted']}'>{number}</span>&nbsp;&nbsp;<b>{name}</b>")

    def _rule_card(self, number: int, spec) -> QtWidgets.QFrame:
        """Eine Karte pro Regel: Nummer, Name, Beschreibung, darunter Applicability und
        Requirements nebeneinander.
        """
        card = QtWidgets.QFrame()
        card.setObjectName("card")
        column = QtWidgets.QVBoxLayout(card)
        column.setContentsMargins(14, 12, 14, 12)
        column.setSpacing(6)
        title = QtWidgets.QLabel("")
        self.titles.append((title, number, ifc_spelling(spec.name, self.schema)))
        column.addWidget(title)
        if spec.description:
            column.addWidget(muted(ifc_spelling(spec.description, self.schema)))
        grid = QtWidgets.QGridLayout()
        grid.setHorizontalSpacing(20)
        top = QtCore.Qt.AlignmentFlag.AlignTop
        grid.addWidget(self._facet_column("Applicability", spec.applicability, False,
                                          self._occurrence(spec)), 0, 0, top)
        grid.addWidget(self._facet_column("Requirements", spec.requirements, True, None), 0, 1, top)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        column.addLayout(grid)
        if spec.instructions:
            column.addWidget(muted(ifc_spelling(spec.instructions, self.schema)))
        return card

    def _constraint_parts(self, facet, d: dict) -> list[QtWidgets.QWidget]:
        """Eine Zeile: ein Wort, das sagt, wie die Werte gelten, dann die Werte als
        Chips.  Nichts wird doppelt gesagt.  Die Entities einer Entity-Facet stehen,
        wie IFC sie schreibt; ein Pattern und jeder andere Wert bleiben, wie die IDS
        sie nennt."""
        if d["type"] == "broken":
            return [word(d["constraint"])]
        if d["type"] == "exists":
            return [word("ist gesetzt")]
        parts: list[QtWidgets.QWidget] = []
        lead = {"enum": "eines von", "pattern": "Pattern"}.get(d["type"])
        if lead:
            parts.append(word(lead))
        if d["values"]:
            pattern = d["type"] == "pattern"
            entities = facet.kind == "entity" and not pattern
            for value in d["values"]:
                shown = ifc_spelling(value, self.schema) if entities else value
                link = documentation(shown, self.schema) if entities else None
                parts.append(chip(shown, mono=pattern, link=link))
                if link:
                    parts[-1].setToolTip(f"{shown} in der Dokumentation von buildingSMART")
        else:
            parts.append(word(d["constraint"]))          # ein Bereich: «mindestens 3 und höchstens 10»
        if facet.kind == "entity" and facet.predefined_type is not None:
            parts.append(word("mit PredefinedType"))
            values = facet.predefined_type.values
            parts += [chip(v) for v in values] if values else [word(facet.predefined_type.wanted)]
        return parts

    @staticmethod
    def _occurrence(spec) -> str | None:
        """minOccurs / maxOccurs in Worten; None, wenn es keine Grenze gibt."""
        parts = []
        if spec.min_occurs > 0:
            parts.append(f"mindestens {spec.min_occurs}")
        if spec.max_occurs != "unbounded":
            parts.append(f"höchstens {spec.max_occurs}")
        return "Anzahl: " + ", ".join(parts) if parts else None

    def _facet_column(self, heading_text: str, entries, with_cardinality: bool,
                      note: str | None) -> QtWidgets.QWidget:
        """Eine Spalte mit Überschrift und einer Zeile pro Facet, bei Requirements mit
        cardinality.
        """
        box = QtWidgets.QWidget()
        column = QtWidgets.QVBoxLayout(box)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(4)
        column.addWidget(heading(heading_text))
        if not entries:
            column.addWidget(muted("alle Objekte"))
        for entry in entries:
            d = describe_facet(entry.facet)
            subject = QtWidgets.QLabel(d["subject"])
            subject.setStyleSheet("font-weight: 500;")
            if d["type"] == "broken":
                set_tone(subject, "warn")
            row = QtWidgets.QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.addWidget(subject, 1)
            if with_cardinality and entry.cardinality:
                row.addWidget(chip(CARDINALITY[entry.cardinality],
                                   CARDINALITY_TONE.get(entry.cardinality, "muted")))
            column.addLayout(row)
            column.addWidget(chips_row(self._constraint_parts(entry.facet, d)))
            if entry.instructions:
                column.addWidget(muted(ifc_spelling(entry.instructions, self.schema)))
        if note:
            column.addWidget(muted(note))
        return box


class IdsReportDialog(ScrollDialog):
    """Das Ergebnis, Regel für Regel.  Ein Klick auf einen Namen wählt das Objekt
    im Fenster dahinter; der Bericht bleibt offen, das Panel zeigt ihn nicht-modal.
    schema ist das Schema der geprüften IDS, für die Schreibweise der Entities in
    den Gründen; das Ergebnis selbst behält, was die Prüfung schrieb.  report_file
    ist der Bericht als Datei (pruefbericht.md), den ein Knopf neben «Schliessen»
    öffnet; ohne Datei gibt es den Knopf nicht.  Mit on_rule(n) ist jede Regel ein
    Link: Ein Klick auf sie zeigt die n-te Regel der IDS (ab 0) mit allem, was sie
    verlangt."""

    def __init__(self, parent, result: IdsResult, model_name: str, on_select,
                 schema: str | None = None, report_file: Path | None = None,
                 on_rule=None) -> None:
        super().__init__(parent, "Prüfbericht",
                         f"{ifc_spelling(result.title, schema)}, geprüft an {model_name}")
        summary = [chip(f"{result.passed} erfüllt", "step")]
        if result.failed:
            summary.append(chip(f"{result.failed} verletzt", "error"))
        if result.untested:
            summary.append(chip(f"{result.untested} ungeprüft", "warn"))
        summary.append(chip(f"{result.total} Regeln, {result.entities} Objekte", "muted"))
        self.body_layout.addWidget(chips_row(summary))
        tree = self.tree = QtWidgets.QTreeWidget()
        tree.setHeaderLabels(["Regel", "Ergebnis"])
        tree.setColumnWidth(0, 560)
        tree.setRootIsDecorated(True)
        tree.setAlternatingRowColors(True)
        for number, spec in enumerate(result.specs):
            counts = "ungeprüft" if spec.status == "untested" else f"{spec.passed} von {spec.applicable}"
            item = QtWidgets.QTreeWidgetItem([f"{MARK[spec.status]}  {ifc_spelling(spec.name, schema)}",
                                              counts])
            tint(item, MARK_TONE[spec.status], column=0)
            if on_rule is not None:
                item.setData(0, RULE, number)
                item.setToolTip(0, "Klick zeigt die Regel in der IDS")
            if spec.note:
                note = QtWidgets.QTreeWidgetItem([ifc_spelling(spec.note, schema), ""])
                tint(note, "muted", column=0)
                item.addChild(note)
            for bad in spec.failures:
                child = QtWidgets.QTreeWidgetItem([f"{bad['name']}: {ifc_spelling(bad['reason'], schema)}", ""])
                child.setData(0, QtCore.Qt.ItemDataRole.UserRole, bad["gid"])
                tint(child, "text", column=0)
                item.addChild(child)
            tree.addTopLevelItem(item)
            item.setExpanded(spec.status != "pass")

        def clicked(item: QtWidgets.QTreeWidgetItem, _column: int) -> None:
            gid = item.data(0, QtCore.Qt.ItemDataRole.UserRole)
            if gid:
                self.choose(gid)
            elif item.data(0, RULE) is not None:
                self.open_rule(item.data(0, RULE))
        self.on_select = on_select
        self.on_rule = on_rule
        tree.itemClicked.connect(clicked)
        # Über einem Objekt oder einer Regel zeigt der Mauszeiger, dass ein Klick etwas tut
        tree.setMouseTracking(True)
        tree.viewport().installEventFilter(self)
        self.body_layout.addWidget(tree, 1)
        if report_file is not None:
            opener = self.add_footer_button(f"{report_file.name} öffnen", lambda: open_path(self, report_file))
            opener.setToolTip(str(report_file))
        self.add_footer_button("Schliessen", self.accept, primary=True)

    def choose(self, gid: str) -> None:
        """Wählt ein Objekt im Fenster dahinter; der Bericht bleibt offen."""
        if self.on_select is not None:
            self.on_select(gid)

    def open_rule(self, number: int) -> None:
        """Zeigt die Regel mit dieser Nummer (ab 0) in der IDS."""
        if self.on_rule is not None:
            self.on_rule(number)

    def eventFilter(self, watched, event) -> bool:                 # noqa: N802
        if watched is self.tree.viewport() and event.type() == QtCore.QEvent.Type.MouseMove:
            item = self.tree.itemAt(event.position().toPoint())
            live = item is not None and (bool(item.data(0, QtCore.Qt.ItemDataRole.UserRole))
                                         or item.data(0, RULE) is not None)
            if live:
                watched.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            else:
                watched.unsetCursor()
        return super().eventFilter(watched, event)


def save_image_dialog(parent, image: QtGui.QImage, suggested: Path) -> Path | None:
    """Fragt nach einem Dateinamen und speichert das Bild als PNG; None bei Abbruch."""
    path, _ = QtWidgets.QFileDialog.getSaveFileName(
        parent, "Ansicht speichern", str(suggested), "PNG-Bild (*.png)")
    if not path:
        return None
    image.save(path)
    return Path(path)
