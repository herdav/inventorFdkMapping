"""
The two configuration files: mapping.csv (Revit type -> FDK object type ->
IFC class, technical and stable per variant) and plant.yaml (feed, wiring,
sectors, specific to one plant).
"""

from __future__ import annotations

import csv
from pathlib import Path

try:
    import yaml
except ImportError as exc:                           # pragma: no cover
    raise SystemExit("pyyaml fehlt.  Installieren mit:  pip install pyyaml") from exc

MAPPING_COLUMNS = ("revit_type", "fdk_id", "fdk_name", "ifc_class",
                   "ifc_type_class", "predefined_type", "role", "switchable", "note")


def load_mapping(path: Path) -> dict[str, dict]:
    with Path(path).open(encoding="utf-8") as handle:
        rows = csv.DictReader(handle, delimiter=";")
        return {row["revit_type"].strip(): row for row in rows}


def load_plant(path: Path) -> dict:
    with Path(path).open(encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}
