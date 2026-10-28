"""
Modellabgleich: die Bezeichnungen, die das IFC tatsächlich trägt.

Jeder Name in plant.yaml muss ein Bauteil im Modell treffen, sonst findet
fdkMapping es nicht.  Die Bezeichnungen werden direkt aus dem IFC-Text gelesen
(ohne ifcopenshell) oder aus einer model.json.
"""

from __future__ import annotations

import difflib
import json
import re
from pathlib import Path

from common.names import known_as
from common.report import Report
from dxfSchema.model import Schema

# Produkt-Entities, deren Name '<Baugruppe>:<Bezeichnung>:<RevitId>' trägt.
IFC_NAME = re.compile(r"^#\d+\s*=\s*IFC[A-Z]+\('[^']*',#\d+,'([^']*)'", re.M)


def designation_of(full_name: str) -> str:
    """Dieselbe Regel wie fdkMapping.designation_of: der mittlere Teil des Namens."""
    parts = full_name.split(":")
    if len(parts) <= 2:
        return parts[-1]
    return ":".join(parts[1:-1])


def model_designations(path: Path) -> set[str]:
    """Liest die Bauteilbezeichnungen aus einem IFC (einfacher Textscan) oder aus
    einer model.json, die fdkMapping geschrieben hat."""
    path = Path(path)
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        return {e["name"] for e in data.get("elements", []) if e.get("name")}
    text = path.read_text(encoding="utf-8", errors="replace")
    names = [n.replace("\\X2\\", "") for n in IFC_NAME.findall(text)]
    # Vorkommen tragen '<Baugruppe>:<Bezeichnung>:<RevitId>'; eine Typ-Entity
    # hat zwei Teile, ein Projekt oder ein Property Set keinen.
    return {designation_of(n) for n in names if n.count(":") >= 2}


def newest_ifc(folder: Path) -> Path | None:
    """Das neueste IFC unter dem Ordner, oder None."""
    candidates = sorted(Path(folder).rglob("*.ifc"),
                        key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates[0] if candidates else None


def attach_model(schema: Schema, path: Path | None, r: Report | None = None) -> None:
    """Merkt sich die Bezeichnungen des Modells am Schema; None löst es wieder."""
    if path is None:
        schema.model = None
        return
    path = Path(path)
    designations = model_designations(path)
    schema.model = {"source": path.name, "designations": designations}
    if r is not None:
        r.step(f"Modellabgleich gegen {path.name}: {len(designations)} Bezeichnungen")


def model_mismatch(schema: Schema, name: str, taken: set[str] = frozenset()) -> str | None:
    """None, wenn das Modell den Namen kennt (oder ein gezähltes Stück davon, etwa
    FD_Blau:1 für FD_Blau), sonst ein kurzer deutscher Befund mit der
    nächstliegenden Bezeichnung derselben Art, die sonst niemand verwendet."""
    if not schema.model or known_as(name, schema.model["designations"]):
        return None
    pool = sorted(schema.model["designations"] - set(taken))
    prefix = name.split("_", 1)[0] + "_"
    same_kind = [x for x in pool if x.startswith(prefix)]
    close = difflib.get_close_matches(name, same_kind or pool, n=1, cutoff=0.5)
    hint = close[0] if close else (same_kind[0] if len(same_kind) == 1 else None)
    text = f"'{name}' gibt es im Modell nicht"
    if hint:
        text += f", das Modell kennt '{hint}'"
    return text


def names_in_use(schema: Schema, org_only: bool = False) -> set[str]:
    """Alle Namen, die das Schema im Modell erwartet: Schalter, Speiseleitungen,
    Trenner, Fahrdrähte.
    """
    out = {schema.switch_name(sw, org_only) for sw in schema.switches}
    out |= {schema.line_name(sw, org_only) for sw in schema.switches
            if schema.line_name(sw, org_only)}
    out |= {schema.separator_name(sep, org_only) for sep in schema.separators}
    out |= {schema.conv.wire(schema.sector_key(sec, org_only)) for sec in schema.sectors}
    return out
