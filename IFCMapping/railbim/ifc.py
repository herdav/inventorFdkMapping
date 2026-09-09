"""
The IFC reader: turns the enriched IFC into the same structure fdkMapping
writes as model.json, plus the meshes that belong to it, a flat view of
every entity for the IDS check, and the structure tree.

Where every field comes from:

    elements     IfcElement and IfcSpatialZone, without assemblies and
                 feature elements.  The assembly is the plant, not a part of
                 it; its designation becomes the model name.
    gid          GlobalId, and nothing else
    name         Pset SBB-CFF-FFS_LO.Bezeichnung, else the IFC Name
    type / fdk   Pset SBB-CFF-FFS.ObjectTypeName / .ObjectTypeID
    switchable   IfcSwitchingDevice
    ports        IfcRelNests, element -> IfcDistributionPort
    connections  IfcRelConnectsPorts
    feeds        every ELECTRICAL port that no IfcRelConnectsPorts touches and
                 that is a SOURCE (all of them when none is).
                 The feed-in is not an object; a port that hangs on nothing
                 inside the model is fed from outside it.
    groups       IfcSystem, sorted by what its IfcRelAssignsToProduct points
                 at: a port -> Sektor (that port is the originPort), an
                 element -> Schalterantriebssystem (that element is `drives`)
    serves       IfcRelServicesBuildings, system -> IfcSpatialZone
    colour       Pset OBJ_FS_86_SPEZ."Darstellungsfarbe Sektor"
    structure    IfcRelAggregates, IfcRelContainedInSpatialStructure and
                 IfcRelNests from the IfcProject down, plus the systems

Not in the IFC, and therefore not invented here: switch positions.  Every
switch starts closed; railbim.modeljson.adopt_default_state takes them
from a model.json next to the file when there is one.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from railbim.conventions import Conventions
from railbim.model import Loaded, Mesh, Node

try:
    import ifcopenshell
except ImportError as exc:                           # pragma: no cover
    raise SystemExit("ifcopenshell fehlt.  Installieren mit:  pip install ifcopenshell") from exc


def read_ifc(path: Path, conv: Conventions | None = None,
             with_geometry: bool = True, progress=None) -> Loaded:
    """progress(text) is called a few times with a German status line."""
    conv = conv or Conventions()
    path = Path(path)
    say = progress or (lambda _: None)
    say(f"{path.name} wird gelesen")
    f = ifcopenshell.open(str(path))
    warnings: list[str] = []
    psets = read_psets(f)

    def prop(entity, pset: str, name: str):
        return psets.get(entity.id(), {}).get(pset, {}).get(name)

    def designation(entity) -> str | None:
        return prop(entity, conv.pset_designation, conv.designation_key)

    # ── elements ──
    assemblies = {e.id() for e in f.by_type("IfcElementAssembly")}
    features = {e.id() for e in f.by_type("IfcFeatureElement")}
    candidates = list(f.by_type("IfcElement")) + list(f.by_type("IfcSpatialZone"))
    elements: list[dict] = []
    element_of: dict[int, dict] = {}          # express id -> element dict
    seen: set[int] = set()
    for e in candidates:
        eid = e.id()
        if eid in seen or eid in assemblies or eid in features:
            continue
        seen.add(eid)
        gid = e.GlobalId
        if not gid:
            continue
        cls = e.is_a()
        predefined = getattr(e, "PredefinedType", None)
        el = {
            "gid": gid,
            "name": designation(e) or e.Name or f"{cls} {eid}",
            "type": prop(e, conv.pset_catalogue, "ObjectTypeName") or cls,
            "fdk": prop(e, conv.pset_catalogue, "ObjectTypeID"),
            "class": cls,
            "predefined": None if predefined in (None, "NOTDEFINED") else str(predefined),
            "switchable": e.is_a("IfcSwitchingDevice"),
        }
        elements.append(el)
        element_of[eid] = el
    if not elements:
        raise ValueError("keine Bauteile im IFC gefunden")

    # ── ports, hanging under their element by IfcRelNests ──
    ports: list[dict] = []
    port_of: dict[int, dict] = {}             # express id -> port dict
    taken_ids: set[str] = set()
    for rel in f.by_type("IfcRelNests"):
        owner = element_of.get(rel.RelatingObject.id()) if rel.RelatingObject else None
        if owner is None:
            continue
        for p in rel.RelatedObjects or []:
            if not p.is_a("IfcDistributionPort") or not p.GlobalId:
                continue
            pid = f"{owner['name']}.{p.Name or p.GlobalId[:6]}"
            if pid in taken_ids:
                pid = p.GlobalId
            taken_ids.add(pid)
            port = {
                "id": pid, "gid": p.GlobalId, "name": pid,
                "el": owner["gid"],
                "flow": str(p.FlowDirection) if p.FlowDirection else None,
                "systemType": str(p.SystemType) if getattr(p, "SystemType", None) else None,
            }
            ports.append(port)
            port_of[p.id()] = port
    blind = [p for p in ports if not p["systemType"]]
    if blind:
        warnings.append(f"{len(blind)} Port(s) ohne SystemType, als Leistungsnetz gelesen: "
                        + ", ".join(p["name"] for p in blind))

    # ── connections, and from their absence the feed-in ──
    connections: list[dict] = []
    wired: set[str] = set()
    for rel in f.by_type("IfcRelConnectsPorts"):
        a = port_of.get(rel.RelatingPort.id()) if rel.RelatingPort else None
        b = port_of.get(rel.RelatedPort.id()) if rel.RelatedPort else None
        if a is None or b is None:
            continue
        wired.add(a["id"])
        wired.add(b["id"])
        sa, sb = a["systemType"], b["systemType"]
        if sa and sb and sa != sb:
            warnings.append(f"{a['name']} und {b['name']} sind verbunden, führen aber "
                            f"verschiedene Netze ({sa} / {sb})")
        connections.append({"a": a["id"], "b": b["id"], "systemType": sa or sb or conv.power})
    # The feed-in is a power port nothing connects to and that is marked
    # SOURCE; an outgoing line ends in an unconnected SINK.  A model without
    # any SOURCE falls back to every unconnected power port.
    loose = [p for p in ports
             if (p["systemType"] or conv.power) == conv.power and p["id"] not in wired]
    feeds = [p["id"] for p in loose if p.get("flow") == "SOURCE"] or [p["id"] for p in loose]
    if not feeds:
        warnings.append("Kein offener Leistungsport, ohne Einspeisung bleibt die Anlage spannungsfrei")

    # ── systems: sectors and switch drives, told apart by what they point at ──
    origin: dict[int, int] = {}               # system express id -> product express id
    for rel in f.by_type("IfcRelAssignsToProduct"):
        if not rel.RelatingProduct:
            continue
        for obj in rel.RelatedObjects or []:
            origin[obj.id()] = rel.RelatingProduct.id()
    members: dict[int, list[int]] = defaultdict(list)
    for rel in f.by_type("IfcRelAssignsToGroup"):
        if rel.RelatingGroup:
            members[rel.RelatingGroup.id()] += [o.id() for o in rel.RelatedObjects or []]
    serves: dict[int, list[int]] = defaultdict(list)
    for rel in f.by_type("IfcRelServicesBuildings"):
        if rel.RelatingSystem:
            serves[rel.RelatingSystem.id()] += [b.id() for b in rel.RelatedBuildings or []]

    groups: list[dict] = []
    systems = list(f.by_type("IfcSystem"))
    for sys_ in systems:
        sid = sys_.id()
        label = designation(sys_) or sys_.Name or f"System {sid}"
        gids = [element_of[i]["gid"] for i in members.get(sid, []) if i in element_of]
        target = origin.get(sid)
        common = {"gid": sys_.GlobalId, "name": label, "class": sys_.is_a(),
                  "fdk": prop(sys_, conv.pset_catalogue, "ObjectTypeID")}
        if target in port_of:
            groups.append({**common, "kind": "sector",
                           "colour": prop(sys_, conv.colour_pset, conv.colour_key),
                           "originPort": port_of[target]["id"],
                           "members": gids,
                           "serves": [element_of[i]["gid"] for i in serves.get(sid, [])
                                      if i in element_of]})
        elif target in element_of:
            groups.append({**common, "kind": "drive", "colour": None,
                           "drives": element_of[target]["gid"], "members": gids})
        else:
            warnings.append(f"„{label}“ hat kein IfcRelAssignsToProduct, also weder "
                            f"Sektor noch Antrieb, übersprungen")
    if not any(g["kind"] == "sector" for g in groups):
        warnings.append("Keine Sektoren im Modell, ohne originPort bleibt es eine Farbtabelle")

    # ── the flat view for the IDS check ──
    checked = (list(element_of.keys()) + [s.id() for s in systems] + list(assemblies)
               + list(port_of.keys()))
    entities = []
    for eid in checked:
        entity = f.by_id(eid)
        record = entity_record(entity, psets, designation)
        if record is None:
            continue
        if eid in port_of:
            record["name"] = port_of[eid]["name"]
        entities.append(record)

    # ── the structure tree ──
    structure = read_structure(f, element_of, port_of, assemblies, systems, members, designation)

    # ── geometry ──
    geometry: dict[str, Mesh] = {}
    if with_geometry:
        say("Geometrie wird aufbereitet")
        geometry = read_geometry(f, element_of)
        without = [el["name"] for el in elements if el["gid"] not in geometry]
        if without:
            warnings.append("Ohne Geometrie: " + ", ".join(without))

    model = {
        "schema": "railbim-model/1",
        "model": {"id": None, "name": plant_name(f, assemblies, designation) or path.stem,
                  "units": "m", "geometry": "ifc", "sourceFile": path.name,
                  "source": "Aus dem IFC gelesen (ifcopenshell)"},
        "elements": elements, "ports": ports, "connections": connections,
        "feeds": feeds, "defaultState": {}, "groups": groups,
    }
    return Loaded(model=model, geometry=geometry, entities=entities,
                  warnings=warnings, source=str(path), structure=structure)


# ── helpers ──────────────────────────────────────────────────────────────

def read_psets(f) -> dict[int, dict[str, dict[str, str]]]:
    """product express id -> {pset name -> {property name -> value}}"""
    out: dict[int, dict[str, dict[str, str]]] = defaultdict(dict)
    for rel in f.by_type("IfcRelDefinesByProperties"):
        pset = rel.RelatingPropertyDefinition
        if pset is None or not pset.is_a("IfcPropertySet"):
            continue
        props = {}
        for p in pset.HasProperties or []:
            if p.is_a("IfcPropertySingleValue") and p.NominalValue is not None:
                props[p.Name] = str(p.NominalValue.wrappedValue)
        for obj in rel.RelatedObjects or []:
            out[obj.id()][pset.Name] = props
    return out


def entity_record(entity, psets, designation) -> dict | None:
    """One object as an IDS check sees it: IFC class, plain attributes and
    every property set as written.  No interpretation, no defaults."""
    gid = getattr(entity, "GlobalId", None)
    if not gid:
        return None
    cls = entity.is_a()
    attributes = {}
    for key in ("GlobalId", "Name", "Description", "ObjectType", "Tag",
                "LongName", "PredefinedType", "FlowDirection", "SystemType"):
        value = getattr(entity, key, None) if hasattr(entity, key) else None
        if value not in (None, ""):
            attributes[key] = str(value)
    predefined = attributes.get("PredefinedType")
    return {
        "gid": gid,
        "name": designation(entity) or entity.Name or f"{cls} {entity.id()}",
        "class": cls,
        "predefined": predefined,
        "attributes": attributes,
        "psets": {k: dict(v) for k, v in psets.get(entity.id(), {}).items()},
    }


def plant_name(f, assemblies: set[int], designation) -> str | None:
    """The name in the header: the assembly, else the project, else the file."""
    for eid in assemblies:
        entity = f.by_id(eid)
        name = designation(entity) or entity.Name
        if name:
            return name
    projects = f.by_type("IfcProject")
    if projects:
        return projects[0].LongName or projects[0].Name
    return None


def read_structure(f, element_of: dict[int, dict], port_of: dict[int, dict],
                   assemblies: set[int], systems: list, members: dict[int, list[int]],
                   designation) -> list[Node]:
    """The tree as the IFC decomposes: the project, its sites, buildings and
    storeys, what each contains or aggregates, the ports under their
    element.  An element that is both contained in a storey and aggregated
    into an assembly is shown once, under the assembly.  The systems follow
    as a second root, orphans as a third."""
    children: dict[int, list[int]] = defaultdict(list)
    for rel in f.by_type("IfcRelAggregates"):
        if rel.RelatingObject:
            children[rel.RelatingObject.id()] += [o.id() for o in rel.RelatedObjects or []]
    for rel in f.by_type("IfcRelContainedInSpatialStructure"):
        if rel.RelatingStructure:
            children[rel.RelatingStructure.id()] += [o.id() for o in rel.RelatedElements or []]
    for rel in f.by_type("IfcRelNests"):
        if rel.RelatingObject:
            children[rel.RelatingObject.id()] += [o.id() for o in rel.RelatedObjects or []]
    placed: set[int] = set()

    def node(eid: int) -> Node | None:
        if eid in placed:
            return None
        entity = f.by_id(eid)
        gid = getattr(entity, "GlobalId", None)
        if not gid:
            return None
        placed.add(eid)
        cls = entity.is_a()
        if eid in element_of:
            n = Node(gid, element_of[eid]["name"], cls, "element")
        elif eid in port_of:
            n = Node(gid, port_of[eid]["name"], cls, "port")
        elif eid in assemblies:
            n = Node(gid, designation(entity) or entity.Name or cls, cls, "assembly")
        elif entity.is_a("IfcSpatialStructureElement") or entity.is_a("IfcProject"):
            n = Node(gid, entity.LongName or entity.Name or cls, cls, "spatial")
        else:
            n = Node(gid, entity.Name or cls, cls, "other")
        # assemblies first, so their parts land under them and not next to them
        kids = sorted(children.get(eid, []), key=lambda i: (0 if i in assemblies else 1, i))
        for cid in kids:
            child = node(cid)
            if child is not None:
                n.children.append(child)
        return n

    roots = [r for r in (node(p.id()) for p in f.by_type("IfcProject")) if r is not None]
    orphans = [n for n in (node(eid) for eid in element_of if eid not in placed) if n is not None]
    if orphans:
        roots.append(Node(None, "Ohne Zuordnung", "nicht in der räumlichen Struktur",
                          "group", orphans))
    system_nodes = []
    for sys_ in systems:
        parts = [Node(element_of[i]["gid"], element_of[i]["name"], element_of[i]["class"], "element")
                 for i in members.get(sys_.id(), []) if i in element_of]
        label = designation(sys_) or sys_.Name or sys_.is_a()
        system_nodes.append(Node(sys_.GlobalId, label, sys_.is_a(), "system", parts))
    if system_nodes:
        roots.append(Node(None, "Systeme", f"{len(system_nodes)} IfcSystem", "group", system_nodes))
    return roots


def read_geometry(f, element_of: dict[int, dict]) -> dict[str, Mesh]:
    """Triangles per element, in metres and Z-up, with one flat normal per
    vertex.  Elements without a body are skipped."""
    import numpy as np
    import ifcopenshell.geom as geom

    settings = geom.settings()
    settings.set("use-world-coords", True)
    out: dict[str, Mesh] = {}
    for eid, el in element_of.items():
        entity = f.by_id(eid)
        if not getattr(entity, "Representation", None):
            continue
        try:
            shape = geom.create_shape(settings, entity)
        except Exception:                            # noqa: BLE001
            continue
        verts = np.asarray(shape.geometry.verts, dtype=np.float32).reshape(-1, 3)
        faces = np.asarray(shape.geometry.faces, dtype=np.int64).reshape(-1, 3)
        if not len(faces):
            continue
        tri = verts[faces]                                   # (n, 3, 3)
        normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        length = np.linalg.norm(normal, axis=1, keepdims=True)
        length[length == 0] = 1.0
        normal = (normal / length).astype(np.float32)
        positions = tri.reshape(-1, 3)
        normals = np.repeat(normal, 3, axis=0)
        out[el["gid"]] = Mesh(positions=positions, normals=normals)
    return out
