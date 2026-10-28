"""
Bearbeitungen: was jemand von Hand gesetzt hat, als JSON neben der Zeichnung
gespeichert (oder wo der Aufrufer es sagt) und bei jedem Lesen wieder angewendet.
"""

from __future__ import annotations

import json
from pathlib import Path

from common.report import Report, silent_sink
from dxfSchema.model import ROLES, Schema

EDIT_FIELDS = {
    "plant": ("name", "chainage"),
    "sectors": ("label", "key", "colour"),
    "switches": ("name", "role", "feeds", "line"),
    "separators": ("name", "a", "b"),
}
# Felder, die eine ältere edits.json tragen kann und die nichts mehr bedeuten:
# Ein Trenner hat keine Stellung, er leitet nie.
OBSOLETE_FIELDS = {"separators": ("default_state",)}


def edits_path_for(dxf_path: Path) -> Path:
    """Die Bearbeitungen einer Zeichnung liegen daneben als <name>.edits.json."""
    return Path(dxf_path).with_suffix(".edits.json")


def collect_edits(schema: Schema) -> dict:
    """Sammelt alle von Hand gesetzten Felder des Schemas als dict für die JSON-Datei."""
    def fields(obj, names):
        """Die bearbeiteten Felder eines Objekts als dict Feldname -> Wert."""
        return {n: getattr(obj, n).edit for n in names if getattr(obj, n).edited}

    out = {"source": schema.source,
           "plant": fields(schema.plant, EDIT_FIELDS["plant"]),
           "sectors": {}, "switches": {}, "separators": {}}
    for sec in schema.sectors:
        if f := fields(sec, EDIT_FIELDS["sectors"]):
            out["sectors"][sec.id] = f
    for sw in schema.switches:
        if f := fields(sw, EDIT_FIELDS["switches"]):
            out["switches"][sw.id] = f
    for sep in schema.separators:
        if f := fields(sep, EDIT_FIELDS["separators"]):
            out["separators"][sep.id] = f
    return out


def apply_edits(schema: Schema, edits: dict, report: Report | None = None) -> int:
    """Wendet ein gespeichertes Bearbeitungs-dict an.  Gibt zurück, wie viele Felder
    gesetzt wurden; jeder Verweis auf etwas, das die Zeichnung nicht mehr hat,
    wird gemeldet und verworfen."""
    r = report or Report(sink=silent_sink)
    applied = 0

    def put(obj, names, values, what, obsolete=()):
        """Setzt die Felder eines Objekts; Unbekanntes und Veraltetes wird gemeldet und übergangen."""
        nonlocal applied
        for n, v in (values or {}).items():
            if n in obsolete:
                r.note(f"{what}: das Feld '{n}' gibt es nicht mehr, ein Streckentrenner "
                       f"hat keine Grundstellung; uebergangen")
                continue
            if n not in names:
                r.warn(f"{what}: unbekanntes Feld '{n}' in den Bearbeitungen, "
                       f"uebergangen")
                continue
            if n == "role" and v is not None and v not in ROLES:
                r.warn(f"{what}: Rolle '{v}' aus den Bearbeitungen ist unbekannt "
                       f"(bekannt: {', '.join(ROLES)}), uebergangen")
                continue
            if n in ("feeds", "a", "b") and v is not None and not schema.sector(v):
                r.warn(f"{what}: Sektor '{v}' aus den Bearbeitungen gibt es in "
                       f"der Zeichnung nicht mehr, Verknuepfung verworfen")
                continue
            getattr(obj, n).edit = v
            getattr(obj, n).edited = True
            applied += 1

    put(schema.plant, EDIT_FIELDS["plant"], edits.get("plant"), "Anlage")
    for kind, items in (("sectors", schema.sectors), ("switches", schema.switches),
                        ("separators", schema.separators)):
        by_id = {o.id: o for o in items}
        for oid, values in (edits.get(kind) or {}).items():
            if oid not in by_id:
                r.warn(f"Bearbeitungen nennen '{oid}', das gibt es in der "
                       f"Zeichnung nicht mehr, uebergangen")
                continue
            put(by_id[oid], EDIT_FIELDS[kind], values, oid, OBSOLETE_FIELDS.get(kind, ()))
    return applied


def replace_edits(schema: Schema, edits: dict | None) -> None:
    """Verwirft jede Bearbeitung und wendet die gegebenen an; der Rückgängig-Stapel braucht das."""
    clear_edits(schema)
    if edits:
        apply_edits(schema, edits)


def load_edits(path: Path) -> dict | None:
    """Liest die Bearbeitungen; None, wenn es die Datei nicht gibt."""
    path = Path(path)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def save_edits(schema: Schema, path: Path) -> Path:
    """Schreibt die Bearbeitungen des Schemas als JSON und gibt den Pfad zurück."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(collect_edits(schema), indent=2,
                               ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def clear_edits(schema: Schema) -> None:
    """Setzt jedes bearbeitbare Feld auf den Wert der Zeichnung zurück."""
    for kind, names in EDIT_FIELDS.items():
        objs = [schema.plant] if kind == "plant" else getattr(schema, kind)
        for obj in objs:
            for n in names:
                getattr(obj, n).reset()
