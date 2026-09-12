"""
The two configuration files: mapping.csv (Revit type -> FDK object type ->
IFC class, technical and stable per variant) and plant.yaml (feed, wiring,
sectors, specific to one plant).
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


# ── what the names Inventor hands over may look like ──────────────────────

def base_type(revit_type: str) -> str:
    """'Fahrdraht-2' -> 'Fahrdraht': the counted copy of a part in Inventor
    becomes a type of its own in the IFC, but it is the same object type."""
    match = re.fullmatch(r"(.+?)-\d+", revit_type or "")
    return match.group(1) if match else revit_type


def lookup_type(mapping: dict[str, dict], revit_type: str) -> tuple[dict | None, bool]:
    """The mapping row for a type name: exact, or through its base name.
    The flag says the base name was needed."""
    row = mapping.get(revit_type)
    if row is not None:
        return row, False
    base = base_type(revit_type)
    if base != revit_type and base in mapping:
        return mapping[base], True
    return None, False


def split_counter(designation: str) -> tuple[str, int | None]:
    """'FD_A:2' -> ('FD_A', 2): Inventor counts a further occurrence of the
    same part with a colon; 'FD_A' -> ('FD_A', None)."""
    match = re.fullmatch(r"(.+?):(\d+)", designation or "")
    if match:
        return match.group(1), int(match.group(2))
    return designation, None


def resolve_designation(by_designation: dict, name: str) -> tuple[object | None, str]:
    """The model element a plant name stands for: the one with that
    designation, else its first counted piece (FD_Blau -> FD_Blau:1), so a
    plant may speak of the family while the model has only pieces.  Returns
    (element or None, the designation actually used)."""
    actual = known_as(name, by_designation)
    if actual is None:
        return None, name
    return by_designation[actual], actual


def of_sector(name: str, key: str) -> bool:
    """True when a designation belongs to sector <key>: FD_A, and also a
    further piece FD_A_2 or Inventor's counted occurrence FD_A:2."""
    if name.endswith(f"_{key}"):
        return True
    return re.fullmatch(rf"(.+_{re.escape(key)})[_:]\d+", name) is not None


def sources_of(config: dict | None) -> list[str]:
    """The feed ports of a sector from its plant.yaml entry: `source` may be
    one port id or a list of them (a sector fed from both frames), and an
    older file may say `sources`.  Empty when nothing feeds it."""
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
    with Path(path).open(encoding="utf-8") as handle:
        rows = csv.DictReader(handle, delimiter=";")
        return {row["revit_type"].strip(): row for row in rows}


def load_plant(path: Path) -> dict:
    with Path(path).open(encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}
