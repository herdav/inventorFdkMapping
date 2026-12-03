"""Liest die Seiten der App ohne Fenster aus: Schritt 1, Schritt 2, Konfiguration, Hilfe.

Die Panels der App laufen offscreen.  Was sie zeigen (Tabellen, Bäume, Berichte),
geht als JSON an die Web-Demo.  Farben stehen dort als Namen der Theme-Farben,
nicht als Hexwerte.  So folgt die Demo dem hellen und dem dunklen Theme.
"""
from __future__ import annotations

import re
import tempfile
from pathlib import Path
from unittest import mock

from PySide6 import QtCore, QtWidgets

from common import theme
from common.theme import COLOURS, LEVEL, TINT

APP = Path(__file__).resolve().parent.parent / "ifcMapping"
_app = None
_settings_dir = tempfile.TemporaryDirectory()


def application() -> QtWidgets.QApplication:
    """Eine QApplication im dunklen Theme; Einstellungen in einer INI-Datei, nie in der Registry."""
    global _app
    if _app is None:
        settings = QtCore.QSettings(str(Path(_settings_dir.name) / "s.ini"),
                                    QtCore.QSettings.Format.IniFormat)
        box = QtWidgets.QMessageBox
        for patch in (mock.patch.object(theme, "theme_settings", return_value=settings),
                      mock.patch.object(box, "question", return_value=box.StandardButton.No),
                      mock.patch.object(box, "information", return_value=box.StandardButton.Ok),
                      mock.patch.object(box, "warning", return_value=box.StandardButton.Ok),
                      mock.patch.object(QtWidgets.QDialog, "exec", return_value=0)):
            patch.start()
        _app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        theme.set_theme("dark")
    return _app


# ── Farben als Namen ──────────────────────────────────────────────────────────

def _hex_tokens() -> dict[str, str]:
    """Hexwert der dunklen Palette -> Name der Farbe.  Doppelte Werte: der erste Name gilt."""
    out: dict[str, str] = {}
    for name, value in COLOURS.items():
        out.setdefault(value.lower(), name)
    return out


def tokenise(html: str | None) -> str | None:
    """Ersetzt die Hexwerte der Palette in HTML durch var(--Name)."""
    if not html:
        return html
    tokens = _hex_tokens()

    def swap(match: re.Match) -> str:
        name = tokens.get(match.group(0).lower())
        return f"var(--{name})" if name else match.group(0)
    return re.sub(r"#[0-9a-fA-F]{6}\b", swap, html)


def tone_of(colour: str | None) -> str | None:
    """Der Name einer Farbe der Palette; sonst der Hexwert selbst."""
    if not colour:
        return None
    return _hex_tokens().get(colour.lower(), colour)


# ── Widgets auslesen ──────────────────────────────────────────────────────────

def _cell_widget(w: QtWidgets.QWidget | None) -> dict | None:
    """Ein Eingabefeld in einer Tabellenzelle als dict."""
    if w is None:
        return None
    if isinstance(w, QtWidgets.QLineEdit):
        return {"kind": "line", "text": w.text(), "placeholder": w.placeholderText(),
                "enabled": w.isEnabled(), "tone": w.property("tone"), "tip": w.toolTip()}
    if isinstance(w, QtWidgets.QComboBox):
        return {"kind": "combo", "text": w.currentText(),
                "items": [w.itemText(i) for i in range(w.count())],
                "enabled": w.isEnabled(), "tone": w.property("tone"), "tip": w.toolTip()}
    if isinstance(w, QtWidgets.QPushButton):
        return {"kind": "swatch", "text": w.text(), "edited": w.property("edited") == "true",
                "enabled": w.isEnabled(), "tip": w.toolTip()}
    return {"kind": "other", "text": ""}


def _tint(item, column: int | None = None) -> dict:
    """Farbe, Fettschrift und Tooltip eines Eintrags."""
    spec = item.data(TINT) if column is None else item.data(column, TINT)
    font = item.font() if column is None else item.font(column)
    tip = item.toolTip() if column is None else item.toolTip(column)
    out = {}
    if spec:
        fg, bg, alpha = spec
        if fg:
            out["fg"] = fg
        if bg:
            out["bg"] = bg
            out["alpha"] = alpha
    if font.bold():
        out["bold"] = True
    if tip:
        out["tip"] = tip
    return out


def table_json(table: QtWidgets.QTableWidget) -> dict:
    """Kopf und Zellen einer Tabelle, mit Eingabefeldern."""
    headers = []
    for c in range(table.columnCount()):
        h = table.horizontalHeaderItem(c)
        headers.append(h.text() if h else "")
    rows = []
    for r in range(table.rowCount()):
        cells = []
        for c in range(table.columnCount()):
            item = table.item(r, c)
            cell = {"t": item.text() if item else ""}
            if item:
                cell.update(_tint(item))
            widget = _cell_widget(table.cellWidget(r, c))
            if widget:
                cell["w"] = widget
            cells.append(cell)
        rows.append(cells)
    widths = [table.columnWidth(c) for c in range(table.columnCount())]
    return {"headers": headers, "rows": rows, "widths": widths}


def log_json(log: QtWidgets.QPlainTextEdit) -> list[list[str]]:
    """Die Zeilen eines Berichtsbereichs als [Stufe, Text]."""
    out = []
    block = log.document().begin()
    while block.isValid():
        level = ""
        it = block.begin()
        while not it.atEnd():
            fmt = it.fragment().charFormat()
            if fmt.hasProperty(LEVEL):
                level = fmt.property(LEVEL)
                break
            it += 1
        out.append([level, block.text()])
        block = block.next()
    while out and not out[-1][1]:
        out.pop()
    return out


def tree_json(item: QtWidgets.QTreeWidgetItem, columns: int, detail_role=None) -> dict:
    """Ein Eintrag eines Baums mit Spalten, Farben, Detail und Kindern."""
    node = {"cols": [item.text(c) for c in range(columns)]}
    tints = {}
    for c in range(columns):
        t = _tint(item, c)
        if t:
            tints[str(c)] = t
    if tints:
        node["tint"] = tints
    if detail_role is not None:
        detail = item.data(0, detail_role)
        if callable(detail):
            detail = detail()
        if detail:
            node["detail"] = tokenise(detail)
    if item.childCount():
        node["children"] = [tree_json(item.child(i), columns, detail_role)
                            for i in range(item.childCount())]
    return node


# ── Schritt 1 ─────────────────────────────────────────────────────────────────

def _canvas(schema, org: bool) -> dict:
    """Was die Zeichenfläche zeichnet, als Daten.  Die Farben hängen an der
    Simulation; die rechnet die Seite selbst (schema.js)."""
    from common.theme import OPEN_LEVELS, STATUS_WORDS
    from dxfSchema.export.outputs import line_end
    from dxfSchema.gui.canvas import SchemaView
    from dxfSchema.model import CLOSED, ROLE_BAY, ROLE_FEED, SUPPLY_ROLES, role_word
    from dxfSchema.status import sector_status, separator_status, switch_status
    from dxfSchema.wiring import wiring

    conv = schema.conv
    w = wiring(schema, org)
    names = schema.busbar_names()
    sector_of_comp = schema.raw.get("sector_of_component", {})
    supply = {sw.comp_upper: sw for sw in schema.switches
              if schema.switch_role(sw, org) in SUPPLY_ROLES and sw.comp_upper is not None}
    bus_of_comp = {bus["comp"]: i for i, bus in enumerate(schema.busbars)}

    conductors = []
    for c in schema.raw["conductors"]:
        comp = c.get("comp")
        sec = schema.sector(sector_of_comp.get(comp))
        if sec is not None:
            kind, ref = "sector", sec.id
        elif comp in supply:
            kind, ref = "supply", supply[comp].id
        else:
            kind, ref = "bus", bus_of_comp.get(comp)
        conductors.append({"a": list(c["a"]), "b": list(c["b"]), "kind": kind, "ref": ref})

    sectors = []
    for sec in schema.sectors:
        level, text = sector_status(schema, sec)
        marker = None
        if not org:
            if level == "model":
                marker = ["≠ " + text, level]
            elif level in ("missing", "error"):
                marker = ["?  " + text, level]
            elif level == "edit":
                marker = ["✎ manuell", "edit"]
        sectors.append({"id": sec.id, "extent": sec.extent,
                        "colour": schema.sector_colour(sec, org),
                        "caption": schema.sector_caption(sec, org, gap="  "),
                        "longName": schema.sector_long_name(sec, org),
                        "marker": marker,
                        "ports": w.ports_of.get(conv.wire(schema.sector_key(sec, org)), []),
                        "tip": SchemaView._sector_tip(schema, sec, org)})

    switches = []
    for sw in schema.switches:
        x, y = sw.at
        level, text = switch_status(schema, sw)
        role = schema.switch_role(sw, org)
        sec = schema.switch_feeds(sw, org)
        bus = schema.busbar_of(sw)
        name = schema.switch_name(sw, org)
        entry = {"id": sw.id, "at": [x, y], "top": sw.upper[1] if sw.upper else y + 7.5,
                 "name": name, "role": role, "feed": role == ROLE_FEED,
                 "supplyRole": role in SUPPLY_ROLES, "bay": role == ROLE_BAY,
                 "sector": sec.id if sec else None, "level": level,
                 "busY": bus["a"][1] if bus else None, "bus": sw.busbar or 0,
                 "state": "closed" if sw.state == CLOSED else "open",
                 "out": f"{name}.{conv.port_switch_out}",
                 "word": None if (org or level == "ok") else STATUS_WORDS[level],
                 "wordBold": level in OPEN_LEVELS,
                 "tip": SchemaView._switch_tip(schema, sw, level, text, org)}
        if role in SUPPLY_ROLES:
            fx, fy, side = line_end(schema, sw)
            line_name = schema.line_name(sw, org)
            entry["lineEnd"] = [fx, fy, side]
            entry["lineLabel"] = (role_word(role) + (" (vermutet)" if level == "assumed" else "")
                                  + (f"  {line_name}" if line_name else ""))
            entry["lineAssumed"] = level == "assumed"
        switches.append(entry)

    separators = []
    for sep in schema.separators:
        level, text = separator_status(schema, sep)
        separators.append({
            "id": sep.id, "at": list(sep.at), "name": schema.separator_name(sep, org),
            "level": level, "open": level in OPEN_LEVELS,
            "word": None if (org or level == "ok") else
            STATUS_WORDS[level] + (" ?" if level in ("missing", "error") else ""),
            "tip": SchemaView._separator_tip(schema, sep, level, text, org)})

    return {
        "conductors": conductors,
        "busbars": [{"a": list(b["a"]), "b": list(b["b"]), "name": n}
                    for b, n in zip(schema.busbars, names)],
        "sectors": sectors, "switches": switches, "separators": separators,
        "wiring": {"edges": [[a, b] for _, pairs in w.groups for a, b, _ in pairs],
                   "portsOf": dict(w.ports_of), "insulating": sorted(w.insulating),
                   "switchable": dict(w.switchable), "feeds": [p for p, _ in w.feeds],
                   "busbars": names},
    }


def schema_page(project) -> dict | None:
    """Schritt 1: Verknüpfungen, Zeichnung und Bericht in beiden Ansichten."""
    from app.steps import DrawingConventions
    from dxfSchema.gui.panel import SchemaPanel, legend_text
    from dxfSchema.wiring import edges_of

    dxf = project.input_path("dxf")
    if dxf is None or not dxf.is_file():
        return None
    application()
    conv = DrawingConventions.from_variant(project.load_variant())
    panel = SchemaPanel()
    statuses = []
    panel.status.connect(lambda text, level: statuses.append([text, level]))
    if not panel.load(dxf, project.edits_path, project.input_path("ifc"), conv):
        return {"log": log_json(panel.log), "error": True}
    views = {}
    for key, radio in (("edit", panel.view_edit), ("org", panel.view_org)):
        radio.setChecked(True)
        QtWidgets.QApplication.processEvents()
        org = key == "org"
        links = panel.panel
        tabs = []
        for i in range(links.count()):
            page = links.widget(i)
            entry = {"title": links.tabText(i)}
            if isinstance(page, QtWidgets.QTableWidget):
                entry["table"] = table_json(page)
            elif i == 3:
                entry["plant"] = [
                    {"label": label, "text": edit.text(), "placeholder": edit.placeholderText(),
                     "enabled": edit.isEnabled(), "tone": edit.property("tone"),
                     "tip": edit.toolTip(), "badge": badge.text(), "badgeTone": badge.property("tone")}
                    for label, edit, badge in (("Anlage", links.plant_name, links.plant_name_src),
                                               ("Kilometrierung", links.plant_chainage,
                                                links.plant_chainage_src))]
            else:
                entry["graph"] = {k: [list(e) for e in v] for k, v in edges_of(panel.schema, org).items()}
                entry["basis"] = links.graph.basis
            tabs.append(entry)
        views[key] = {"tabs": tabs, "canvas": _canvas(panel.schema, org),
                      "openLabel": tokenise(panel.open_label.text())}
    return {"views": views, "log": log_json(panel.log), "status": statuses[-1] if statuses else None,
            "legend": tokenise(legend_text()),
            "files": {"dxf": _rel(project, dxf), "ifc": _rel(project, project.input_path("ifc"))}}


def _rel(project, path) -> str | None:
    """Ein Pfad relativ zum Projektordner, mit «/»."""
    if path is None:
        return None
    try:
        return f"{project.folder.name}/" + Path(path).resolve().relative_to(project.folder.resolve()).as_posix()
    except ValueError:
        return Path(path).name


# ── Schritt 2 ─────────────────────────────────────────────────────────────────

def mapping_page(project) -> dict | None:
    """Schritt 2: Bericht von Probelauf und Lauf, Modellbaum und Graph der model.json."""
    from app.steps import MappingConventions
    from common.report import Report
    from fdkMapping.adjacency import edges_of
    from fdkMapping.gui.modeltree import DETAIL, ModelTree
    from fdkMapping.pipeline import run_mapping
    import json

    ifc = project.input_path("ifc")
    variant = project.load_variant()
    mapping = variant.file("mapping", "table")
    if ifc is None or not ifc.is_file():
        return None
    application()
    conv = MappingConventions.from_variant(variant)
    runs = {}
    for key, dry in (("dry", True), ("write", False)):
        lines: list[list[str]] = []
        summary, level = "Abbruch", "error"
        with tempfile.TemporaryDirectory() as out:
            try:
                result = run_mapping(ifc, mapping, project.plant_path, Path(out), dry,
                                     Report(sink=lambda lv, text: lines.append([lv, text])), conv)
                r = result.report
                level = "error" if r.errors else "warn" if r.warnings else "step"
                summary = r.summary() + (" (Probelauf)" if dry else "")
            except Exception as exc:                       # noqa: BLE001
                lines.append(["error", f"Abbruch: {exc}"])
            # Der Lauf schrieb in einen Ordner unter %TEMP%; der Bericht nennt den Ausgabeordner des Projekts
            shown = f"{project.folder.name}/out/mapping"
            lines = [[lv, text.replace(str(Path(out)), shown).replace(Path(out).as_posix(), shown)]
                     for lv, text in lines]
        runs[key] = {"lines": lines, "summary": summary, "level": level}

    tree = ModelTree()
    tree.set_sources(ifc, mapping, project.plant_path, conv)
    tree.refresh()
    t = tree.tree
    columns = t.columnCount()
    model_tree = {"headers": [t.headerItem().text(c) for c in range(columns)],
                  "summary": tokenise(tree.summary.text()),
                  "items": [tree_json(t.topLevelItem(i), columns, DETAIL)
                            for i in range(t.topLevelItemCount())]}
    model_path = project.out_dir("mapping") / "model.json"
    graph = None
    if model_path.is_file():
        model = json.loads(model_path.read_text(encoding="utf-8"))
        graph = {k: [list(e) for e in v] for k, v in edges_of(model).items()}
    return {"runs": runs, "modelTree": model_tree, "graph": graph,
            "files": {"ifc": _rel(project, ifc), "plant": _rel(project, project.plant_path),
                      "mapping": f"variants/{variant.id}/{mapping.name}" if mapping else None,
                      "out": _rel(project, project.out_dir("mapping"))}}


def project_pages(folder: Path) -> dict:
    """Schritt 1 und 2 eines Projekts.  Die App liest dabei nur, sie schreibt nichts
    ins Projekt (Läufe gehen in einen Ordner unter %TEMP%)."""
    from app.project import Project
    project = Project.load(folder)
    return {"schema": schema_page(project), "mapping": mapping_page(project),
            "config": variant_files(project)}


# ── Konfiguration und Hilfe ───────────────────────────────────────────────────

def variant_files(project) -> dict:
    """Die Seite Konfiguration: Vorgabe oder eigene Kopie mit ihren Dateien."""
    variant = project.load_variant()
    files = variant.files()

    def text(key):
        p = files.get(key)
        return {"name": p.name, "text": p.read_text(encoding="utf-8", errors="replace")} \
            if p and p.is_file() else None
    return {"id": variant.id, "name": variant.name, "own": project.has_own_variant,
            "basedOn": variant.based_on, "variant": text("variant"),
            "mapping": text("mapping"), "ids": text("ids")}


def help_documents() -> list[dict]:
    """Die Dokumente der Hilfe mit Titel und HTML; dazu die Ziele von F1."""
    from app.help.docs import CONTEXTS, DOCUMENTS
    from app.help.render import body
    docs = []
    for d in DOCUMENTS:
        text = (APP / d.path).read_text(encoding="utf-8")
        docs.append({"path": d.path, "title": d.label, "html": body(text, d.path)})
    return {"documents": docs, "contexts": dict(CONTEXTS)}
