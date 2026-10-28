"""
Die beiden Konfigurationsdateien: mapping.csv (Revit-Typ -> FDK-Objekttyp ->
IFC-Klasse, technisch und pro Variante stabil) und plant.yaml (Einspeisung,
Verdrahtung, Sektoren, eigen für eine Anlage).
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

from common.names import known_as

try:
    import yaml
except ImportError as exc:                           # pragma: no cover
    raise SystemExit("pyyaml fehlt.  Installieren mit:  pip install pyyaml") from exc

MAPPING_COLUMNS = ("revit_type", "fdk_id", "fdk_name", "ifc_class",
                   "ifc_type_class", "predefined_type", "role", "switchable", "note")


# ── wie die Namen aussehen können, die Inventor übergibt ─────────────────

def base_type(revit_type: str) -> str:
    """'Fahrdraht-2' -> 'Fahrdraht': Die gezählte Kopie eines Teils in Inventor
    wird im IFC zu einem eigenen Typ, ist aber derselbe Objekttyp."""
    match = re.fullmatch(r"(.+?)-\d+", revit_type or "")
    return match.group(1) if match else revit_type


def lookup_type(mapping: dict[str, dict], revit_type: str) -> tuple[dict | None, bool]:
    """Die Mapping-Zeile für einen Typnamen: genau, oder über seinen Grundnamen.
    Das Flag sagt, dass der Grundname nötig war."""
    row = mapping.get(revit_type)
    if row is not None:
        return row, False
    base = base_type(revit_type)
    if base != revit_type and base in mapping:
        return mapping[base], True
    return None, False


def split_counter(designation: str) -> tuple[str, int | None]:
    """'FD_A:2' -> ('FD_A', 2): Inventor zählt ein weiteres Vorkommen desselben
    Teils mit einem Doppelpunkt; 'FD_A' -> ('FD_A', None)."""
    match = re.fullmatch(r"(.+?):(\d+)", designation or "")
    if match:
        return match.group(1), int(match.group(2))
    return designation, None


def resolve_designation(by_designation: dict, name: str) -> tuple[object | None, str]:
    """Das Modellelement, für das ein Anlagenname steht: das mit dieser
    Bezeichnung, sonst sein erstes gezähltes Stück (FD_Blau -> FD_Blau:1), damit
    eine Anlage von der Familie sprechen darf, während das Modell nur Stücke hat.
    Gibt (Element oder None, die tatsächlich verwendete Bezeichnung) zurück."""
    actual = known_as(name, by_designation)
    if actual is None:
        return None, name
    return by_designation[actual], actual


def of_sector(name: str, key: str) -> bool:
    """True, wenn eine Bezeichnung zu Sektor <key> gehört: FD_A, und auch ein
    weiteres Stück FD_A_2 oder Inventors gezähltes Vorkommen FD_A:2."""
    if name.endswith(f"_{key}"):
        return True
    return re.fullmatch(rf"(.+_{re.escape(key)})[_:]\d+", name) is not None


def sources_of(config: dict | None) -> list[str]:
    """Die Einspeiseports eines Sektors aus seinem Eintrag in plant.yaml: `source`
    darf eine Port-ID oder eine Liste davon sein (ein Sektor, der von beiden
    Gerüsten gespeist wird), und eine ältere Datei sagt vielleicht `sources`.
    Leer, wenn nichts ihn speist."""
    config = config or {}
    raw = config.get("source")
    if raw in (None, ""):
        raw = config.get("sources")
    if raw in (None, ""):
        return []
    if isinstance(raw, (list, tuple)):
        return [str(p) for p in raw if p not in (None, "")]
    return [str(raw)]


def load_mapping(path: Path) -> dict[str, dict]:
    """Liest mapping.csv (Semikolon-getrennt) als dict Revit-Typ -> Zeile."""
    with Path(path).open(encoding="utf-8") as handle:
        rows = csv.DictReader(handle, delimiter=";")
        return {row["revit_type"].strip(): row for row in rows}


def load_plant(path: Path) -> dict:
    """Liest plant.yaml; eine leere Datei ergibt ein leeres dict."""
    with Path(path).open(encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}
