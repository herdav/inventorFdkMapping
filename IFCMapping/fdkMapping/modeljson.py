"""
model.json: der Portgraph im Contract von ifcSimulation
(«ifcSimulation-model/1»), dieselbe Struktur, die der IFC-Leser von
ifcSimulation aus dem angereicherten IFC herleitet.  Der Simulationsschritt
von ifcMapping liest sie, wie er das IFC liest.

    model         name, units, geometry ("ifc": die Netze kommen aus dem IFC)
    elements[]    gid, name, type, fdk, class, predefined, switchable,
                  insulating (ein Teil, das nie leitet: der Streckentrenner
                  ohne Messer), pos
    ports[]       id ("S_1.in"), gid, name, el (gid des Elements), flow, systemType
    connections[] a, b (Port-IDs), systemType
    feeds[]       Port-IDs, Wurzeln der Erreichbarkeit
    defaultState  gid eines Schaltgeräts -> "open"; was fehlt, ist geschlossen
    groups[]      Sektoren (kind "sector": originPorts, die Ports, an denen
                  der Sektor geschaltet wird, originPort der erste davon für
                  ältere Leser; members, serves, colour), Antriebssysteme
                  (kind "drive": drives, members) und die Wurzel (kind
                  "network": Mitglieder oberhalb der Sektoren, sectors)
"""

from __future__ import annotations

from pathlib import Path

from common.names import known_as
from fdkMapping.config import sources_of
from fdkMapping.conventions import Conventions

SCHEMA = "ifcSimulation-model/1"


def placement_offset(placement) -> list[float]:
    """Summiert die Kette der lokalen Platzierungen bis zur räumlichen Struktur."""
    offset = [0.0, 0.0, 0.0]
    while placement is not None and placement.is_a("IfcLocalPlacement"):
        location = placement.RelativePlacement.Location.Coordinates
        for i, value in enumerate(location):
            offset[i] += float(value)
        placement = placement.PlacementRelTo
    return offset


def location_of(element) -> list[float] | None:
    """
    Ungefähre Position eines Bauteils in Projektkoordinaten.  Revit lässt die
    Objektplatzierung hier im Ursprung und trägt die echten Koordinaten im
    Extrusionskörper, darum wird die Darstellung obendrauf addiert.
    """
    try:
        offset = placement_offset(element.ObjectPlacement)
    except Exception:                                # noqa: BLE001
        return None
    try:
        item = element.Representation.Representations[0].Items[0]
        location = item.Position.Location.Coordinates
        for i, value in enumerate(location):
            offset[i] += float(value)
    except Exception:                                # noqa: BLE001
        pass
    return [round(value, 1) for value in offset]


def default_positions(plant: dict, rows: dict, gid_of: dict, conv: Conventions) -> dict[str, str]:
    """defaultState aus plant.yaml: ein Schaltgerät, das offen startet, sonst
    nichts.  plant.yaml darf anderes nennen (eine ältere Datei nennt den
    Streckentrenner); das hat im Modell keine Stellung, run_checks sagt es."""
    out: dict[str, str] = {}
    for name, state in (plant.get("default_states") or {}).items():
        gid = gid_of.get(name)
        if gid is None or str(state).lower() != "open":
            continue
        if conv.is_true(rows.get(name, {}).get("switchable")):
            out[gid] = "open"
    return out


def members_of(f, system) -> list[str]:
    """GlobalIds, die per IfcRelAssignsToGroup in einem System gruppiert sind."""
    for relation in f.by_type("IfcRelAssignsToGroup"):
        if relation.RelatingGroup == system:
            return [o.GlobalId for o in relation.RelatedObjects]
    return []


def build_model_json(f, by_designation, rows, plant: dict, ports, port_system,
                     systems, perimeters, drives, source: str,
                     conv: Conventions, root=None) -> dict:
    """Baut die model.json aus dem angereicherten Modell: Elemente, Ports,
    Verbindungen, Einspeisungen, Grundstellung und Gruppen.
    """
    gid_of = {name: element.GlobalId for name, element in by_designation.items()}

    elements = []
    for name, element in by_designation.items():
        row = rows.get(name, {})
        elements.append({
            "gid": element.GlobalId,
            "name": name,
            "type": row.get("revit_type") or element.is_a(),
            "fdk": row.get("fdk_id") or None,
            "class": element.is_a(),
            "predefined": row.get("predefined_type") or None,
            "role": row.get("role") or None,
            "switchable": conv.is_true(row.get("switchable")),
            "insulating": row.get("fdk_id") == conv.fdk_separator,
            "pos": location_of(element),
        })

    def element_gid(name: str) -> str | None:
        """Die GlobalId zu einer Bezeichnung, auch über ein gezähltes Stück."""
        actual = known_as(name, gid_of)              # FD_Blau -> FD_Blau:1
        return gid_of.get(actual) if actual else None

    port_list = [{"id": key, "gid": port.GlobalId, "name": key,
                  "el": element_gid(key.split(".")[0]),
                  "flow": port.FlowDirection,
                  "systemType": port_system.get(key, conv.power)}
                 for key, port in ports.items()]

    connections = []
    for section, system in conv.network_map.items():
        for a, b in (plant.get(section) or []):
            connections.append({"a": a, "b": b, "systemType": system})

    default_state = default_positions(plant, rows, gid_of, conv)

    groups = []
    for key, system in systems.items():
        config = (plant.get("sectors") or {}).get(key) or {}
        perimeter = perimeters.get(key)
        sources = sources_of(config)
        groups.append({
            "gid": system.GlobalId,
            "name": config.get("long_name") or conv.long_name(key),
            "kind": "sector",
            "class": "IfcSystem",
            "fdk": conv.fdk_sector[0],
            "colour": config.get("colour"),
            "busbar": bool(config.get("busbar")),
            "originPorts": sources,
            "originPort": sources[0] if sources else None,
            "members": members_of(f, system),
            "serves": [perimeter.GlobalId] if perimeter is not None else [],
        })

    if root is not None:
        groups.append({
            "gid": root.GlobalId,
            "name": root.Name,
            "kind": "network",
            "class": root.is_a(),
            "fdk": None,
            "colour": None,
            "members": members_of(f, root),
            "sectors": [system.GlobalId for system in systems.values()],
        })

    for switch_name, system in drives.items():
        switch = by_designation.get(switch_name)
        groups.append({
            "gid": system.GlobalId,
            "name": system.Name,
            "kind": "drive",
            "class": "IfcSystem",
            "fdk": conv.fdk_drive[0],
            "colour": None,
            "drives": switch.GlobalId if switch is not None else None,
            "members": members_of(f, system),
        })

    return {
        "schema": SCHEMA,
        "model": {
            "id": Path(source).stem.lower().replace(" ", "-"),
            "name": (plant.get("plant") or {}).get("name", Path(source).stem),
            "units": "mm",
            "geometry": "ifc",
            "ifcSchema": f.schema,
            "sourceFile": Path(source).name,
            "source": "fdkMapping",
        },
        "elements": elements,
        "ports": port_list,
        "connections": connections,
        "feeds": plant.get("feeds") or [],
        "defaultState": default_state,
        "groups": groups,
    }
