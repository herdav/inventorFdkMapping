"""
model.json im Contract ifcSimulation-model/1, wie fdkMapping sie schreibt.
Geometrie kommt keine mit; ein Fenster zeigt dann den Graphen ohne 3D-Ansicht.

Dieselbe Datei, neben dem angereicherten IFC abgelegt, liefert auch die
Schalterstellungen: Das IFC hat keinen Platz dafür, model.json hat
defaultState, und beide teilen die GlobalIds.
"""

from __future__ import annotations

import json
from pathlib import Path

from ifcSimulation.model import Loaded, Node

SCHEMA = "ifcSimulation-model/1"
REQUIRED = ("elements", "ports", "connections", "feeds", "groups")
SIDECAR = "model.json"


def load_model_json(path: Path) -> Loaded:
    """Liest eine model.json; fehlende Pflichtfelder oder ein anderes Schema sind ein Fehler."""
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    missing = [k for k in REQUIRED if k not in data]
    if missing:
        raise ValueError(f"{path.name}: es fehlen die Felder {', '.join(missing)}")
    if data.get("schema") not in (None, SCHEMA):
        raise ValueError(f"{path.name} nennt das Schema {data.get('schema')}, erwartet {SCHEMA}")
    warnings = []
    if not data.get("groups") or not any(g.get("kind") == "sector" for g in data["groups"]):
        warnings.append("Keine Sektoren im Modell, ohne originPort bleibt es eine Farbtabelle")
    if not data.get("feeds"):
        warnings.append("Keine Einspeisung, die Anlage bleibt spannungsfrei")
    data.setdefault("defaultState", {})
    data.setdefault("model", {"name": path.stem})
    for g in data.get("groups") or []:                  # eine ältere Datei: ein einzelner originPort
        if g.get("kind") == "sector" and not g.get("originPorts"):
            g["originPorts"] = [g["originPort"]] if g.get("originPort") else []
    return Loaded(model=data, geometry={}, entities=None, warnings=warnings,
                  source=str(path), structure=structure_from_model(data))


def adopt_default_state(loaded: Loaded, ifc_path: Path) -> list[str]:
    """Übernimmt defaultState aus der model.json neben dem IFC, wenn es eine gibt
    und sie dasselbe Modell beschreibt.  Gibt die Namen der Schalter zurück, die
    offen starten; eine leere Liste, wenn nichts übernommen wurde."""
    sidecar = Path(ifc_path).parent / SIDECAR
    if not sidecar.exists():
        return []
    try:
        data = json.loads(sidecar.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    own = Path(ifc_path).name.replace("_fdk", "")
    theirs = str((data.get("model") or {}).get("sourceFile") or "").replace("_fdk", "")
    if theirs and theirs != own:
        return []
    known = {e["gid"] for e in loaded.model["elements"]}
    adopted = {gid: pos for gid, pos in (data.get("defaultState") or {}).items() if gid in known}
    if not adopted:
        return []
    loaded.model["defaultState"] = adopted
    return [e["name"] for e in loaded.model["elements"] if e["gid"] in adopted]


def structure_from_model(model: dict) -> list[Node]:
    """Ein Baum für ein Modell ohne IFC: die Anlage, ihre Elemente nach
    Objekttyp und die Gruppen mit ihren Mitgliedern."""
    name = str((model.get("model") or {}).get("name") or "Modell")
    by_type: dict[str, list[dict]] = {}
    for e in model.get("elements", []):
        by_type.setdefault(str(e.get("type") or e.get("class") or "?"), []).append(e)
    type_nodes = [Node(None, type_name, f"{len(items)} Bauteile", "group",
                       [Node(e["gid"], e["name"], e.get("class") or "", "element") for e in items])
                  for type_name, items in sorted(by_type.items())]
    roots = [Node(None, name, "aus model.json", "spatial", type_nodes)]
    groups = model.get("groups") or []
    if groups:
        by_gid = {e["gid"]: e for e in model.get("elements", [])}
        nodes = []
        for g in groups:
            parts = [Node(gid, by_gid[gid]["name"], by_gid[gid].get("class") or "", "element")
                     for gid in (g.get("members") or []) if gid in by_gid]
            nodes.append(Node(g.get("gid"), g.get("name") or g.get("kind") or "?",
                              g.get("class") or g.get("kind") or "", "system", parts))
        roots.append(Node(None, "Systeme", f"{len(nodes)} Gruppen", "group", nodes))
    return roots
