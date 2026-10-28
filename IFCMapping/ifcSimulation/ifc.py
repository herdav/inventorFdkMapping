"""
Der IFC-Leser: macht aus dem angereicherten IFC dieselbe Struktur, die
fdkMapping als model.json schreibt, dazu die zugehörigen Netze (Meshes), eine
flache Sicht jeder Entity für die IDS-Prüfung und den Strukturbaum.

Woher jedes Feld kommt:

    elements     IfcElement und IfcSpatialZone, ohne Baugruppen und
                 Feature-Elemente.  Die Baugruppe ist die Anlage, nicht ein
                 Teil davon; ihre Bezeichnung wird zum Modellnamen.
    gid          GlobalId, und nichts anderes
    name         Pset SBB-CFF-FFS_LO.Bezeichnung, sonst der IFC-Name
    type / fdk   Pset SBB-CFF-FFS.ObjectTypeName / .ObjectTypeID
    insulating   PredefinedType INSULATOR, oder ein Schaltgerät, dessen
                 Pset OBJ_FS_27_LO."Trennmesser eingebaut" FALSE ist: Der
                 Streckentrenner ohne Messer leitet nie
    switchable   IfcSwitchingDevice, das nicht isoliert
    ports        IfcRelNests, Element -> IfcDistributionPort
    connections  IfcRelConnectsPorts
    feeds        die ELECTRICAL-Ports, die kein IfcRelConnectsPorts berührt,
                 in dieser Rangfolge: die einer Speiseleitung (ObjectTypeID
                 in feed_types), sonst die mit SOURCE markierten, sonst alle.
                 Die Einspeisung ist, wo die Anlage an der Aussenwelt hängt;
                 ein Port, der im Modell an nichts hängt, wird von ausserhalb
                 gespeist.
    groups       IfcSystem: Ein Sektor wird an den Ports geschaltet, auf die
                 seine IfcRelAssignsToProduct zeigen (originPorts, einer pro
                 Einspeisung); ein Schalterantriebssystem enthält den Antrieb,
                 dessen IfcRelFlowControlElements den bewegten Schalter nennt
                 (`drives`); ein IfcDistributionSystem ist das Netz über den
                 Sektoren (kind "network")
    serves       IfcRelReferencedInSpatialStructure mit dem Sektor als
                 Related Element -> IfcSpatialZone (eine ältere Datei:
                 IfcRelServicesBuildings)
    colour       Pset OBJ_FS_86_SPEZ."Darstellungsfarbe Sektor"
    structure    IfcRelAggregates, IfcRelContainedInSpatialStructure und
                 IfcRelNests vom IfcProject abwärts, dazu die Systeme

Nicht im IFC und darum hier auch nicht erfunden: Schalterstellungen.  Jeder
Schalter startet geschlossen; ifcSimulation.modeljson.adopt_default_state
übernimmt sie aus einer model.json neben der Datei, wenn es eine gibt.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from ifcSimulation.conventions import Conventions
from ifcSimulation.model import Loaded, Mesh, Node

try:
    import ifcopenshell
except ImportError as exc:                           # pragma: no cover
    raise SystemExit("ifcopenshell fehlt.  Installieren mit:  pip install ifcopenshell") from exc


def read_ifc(path: Path, conv: Conventions | None = None,
             with_geometry: bool = True, progress=None) -> Loaded:
    """Liest das angereicherte IFC.  progress(text) wird ein paar Mal mit einer
    deutschen Statuszeile aufgerufen."""
    conv = conv or Conventions()
    path = Path(path)
    say = progress or (lambda _: None)
    say(f"{path.name} wird gelesen")
    f = ifcopenshell.open(str(path))
    warnings: list[str] = []
    psets = read_psets(f)

    def prop(entity, pset: str, name: str):
        """Der Wert einer Property des Objekts, wie read_psets ihn liefert; None, wenn sie fehlt."""
        return psets.get(entity.id(), {}).get(pset, {}).get(name)

    def designation(entity) -> str | None:
        """Die Bezeichnung nach den Konventionen (Pset SBB-CFF-FFS_LO.Bezeichnung)."""
        return prop(entity, conv.pset_designation, conv.designation_key)

    # ── Elemente ──
    assemblies = {e.id() for e in f.by_type("IfcElementAssembly")}
    features = {e.id() for e in f.by_type("IfcFeatureElement")}
    candidates = list(f.by_type("IfcElement")) + list(f.by_type("IfcSpatialZone"))
    elements: list[dict] = []
    element_of: dict[int, dict] = {}          # Express-ID -> Element-dict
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
        knife = prop(e, conv.knife_pset, conv.knife_key)
        insulating = predefined == "INSULATOR" or (knife is not None and is_false(knife))
        el = {
            "gid": gid,
            "name": designation(e) or e.Name or f"{cls} {eid}",
            "type": prop(e, conv.pset_catalogue, "ObjectTypeName") or cls
            or getattr(e, "ObjectType", None),
            "fdk": prop(e, conv.pset_catalogue, "ObjectTypeID"),
            "class": cls,
            "predefined": None if predefined in (None, "NOTDEFINED") else str(predefined),
            "switchable": e.is_a("IfcSwitchingDevice") and not insulating,
            "insulating": insulating,
        }
        if cls == "IfcSpatialZone" and getattr(e, "ObjectType", None) \
                and not prop(e, conv.pset_catalogue, "ObjectTypeName"):
            el["type"] = str(e.ObjectType)             # eine Zone ausserhalb des Katalogs
        elements.append(el)
        element_of[eid] = el
    if not elements:
        raise ValueError("keine Bauteile im IFC gefunden")

    # ── Ports, per IfcRelNests unter ihrem Element ──
    ports: list[dict] = []
    port_of: dict[int, dict] = {}             # Express-ID -> Port-dict
    taken_ids: set[str] = set()
    for rel in f.by_type("IfcRelNests"):
        owner = element_of.get(rel.RelatingObject.id()) if rel.RelatingObject else None
        if owner is None:
            continue
        for p in rel.RelatedObjects or []:
            if not p.is_a("IfcDistributionPort") or not p.GlobalId:
                continue
            # Port-ID «Bezeichnung.Portname»; bei Doppelungen die GlobalId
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

    # ── Verbindungen, und aus ihrem Fehlen die Einspeisung ──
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
    # Die Einspeisung ist ein Leistungsport, an den nichts angeschlossen ist: das
    # freie Ende der Speiseleitung, wenn das Modell eine hat, sonst der mit SOURCE
    # markierte Port (ein Abgang endet in einem unverbundenen SINK), sonst jeder
    # unverbundene Leistungsport.
    by_gid = {el["gid"]: el for el in elements}
    loose = [p for p in ports
             if (p["systemType"] or conv.power) == conv.power and p["id"] not in wired]
    feeds = ([p["id"] for p in loose if by_gid[p["el"]].get("fdk") in conv.feed_types]
             or [p["id"] for p in loose if p.get("flow") == "SOURCE"]
             or [p["id"] for p in loose])
    if not feeds:
        warnings.append("Kein offener Leistungsport, ohne Einspeisung bleibt die Anlage spannungsfrei")

    # ── Systeme: Sektoren, Schalterantriebe und das Netz über den Sektoren ──
    origins: dict[int, list[int]] = defaultdict(list)   # System-Express-ID -> Produkt-Express-IDs
    for rel in f.by_type("IfcRelAssignsToProduct"):
        if not rel.RelatingProduct:
            continue
        for obj in rel.RelatedObjects or []:
            origins[obj.id()].append(rel.RelatingProduct.id())
    members: dict[int, list[int]] = defaultdict(list)
    for rel in f.by_type("IfcRelAssignsToGroup"):
        if rel.RelatingGroup:
            members[rel.RelatingGroup.id()] += [o.id() for o in rel.RelatedObjects or []]
    aggregated: dict[int, list[int]] = defaultdict(list)
    for rel in f.by_type("IfcRelAggregates"):
        if rel.RelatingObject:
            aggregated[rel.RelatingObject.id()] += [o.id() for o in rel.RelatedObjects or []]
    controls: dict[int, int] = {}             # Antriebs-Express-ID -> der Schalter, den er bewegt
    for rel in f.by_type("IfcRelFlowControlElements"):
        if rel.RelatingFlowElement:
            for c in rel.RelatedControlElements or []:
                controls.setdefault(c.id(), rel.RelatingFlowElement.id())
    systems = list(f.by_type("IfcSystem"))
    system_ids = {s.id() for s in systems}
    serves: dict[int, list[int]] = defaultdict(list)
    for rel in f.by_type("IfcRelReferencedInSpatialStructure"):
        if rel.RelatingStructure:
            for obj in rel.RelatedElements or []:
                if obj.id() in system_ids:
                    serves[obj.id()].append(rel.RelatingStructure.id())
    for rel in f.by_type("IfcRelServicesBuildings"):          # ältere Dateien
        if rel.RelatingSystem:
            serves[rel.RelatingSystem.id()] += [b.id() for b in rel.RelatedBuildings or []]

    groups: list[dict] = []
    # Jedes IfcSystem wird Netz, Sektor oder Antrieb, je nachdem, was es trägt
    for sys_ in systems:
        sid = sys_.id()
        label = designation(sys_) or sys_.Name or f"System {sid}"
        gids = [element_of[i]["gid"] for i in members.get(sid, []) if i in element_of]
        common = {"gid": sys_.GlobalId, "name": label, "class": sys_.is_a(),
                  "fdk": prop(sys_, conv.pset_catalogue, "ObjectTypeID")}
        origin_ports = [port_of[t]["id"] for t in origins.get(sid, []) if t in port_of]
        origin_elements = [t for t in origins.get(sid, []) if t in element_of]
        moved = [controls[i] for i in members.get(sid, []) if i in controls]
        if sys_.is_a("IfcDistributionSystem"):
            groups.append({**common, "kind": "network", "colour": None, "members": gids,
                           "sectors": [f.by_id(i).GlobalId for i in aggregated.get(sid, [])
                                       if i in system_ids]})
        elif origin_ports:
            groups.append({**common, "kind": "sector",
                           "colour": prop(sys_, conv.colour_pset, conv.colour_key),
                           "busbar": (prop(sys_, conv.colour_pset, "Sammelschienenfunktion")
                                      or "").strip().lower() in ("ja", "yes", "true"),
                           "originPorts": origin_ports,
                           "originPort": origin_ports[0],
                           "members": gids,
                           "serves": [element_of[i]["gid"] for i in serves.get(sid, [])
                                      if i in element_of]})
        elif moved or origin_elements:
            target = moved[0] if moved else origin_elements[0]
            groups.append({**common, "kind": "drive", "colour": None,
                           "drives": element_of[target]["gid"], "members": gids})
        else:
            warnings.append(f"„{label}“ wird an keinem Port geschaltet und bewegt keinen "
                            f"Schalter, also weder Sektor noch Antrieb, übersprungen")
    if not any(g["kind"] == "sector" for g in groups):
        warnings.append("Keine Sektoren im Modell, ohne originPort bleibt es eine Farbtabelle")

    # ── die flache Sicht für die IDS-Prüfung ──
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

    # ── der Strukturbaum ──
    structure = read_structure(f, element_of, port_of, assemblies, systems, members, designation)

    # ── Geometrie ──
    geometry: dict[str, Mesh] = {}
    if with_geometry:
        say("Geometrie wird aufbereitet")
        geometry = read_geometry(f, element_of)
        without = [el["name"] for el in elements if el["gid"] not in geometry]
        if without:
            warnings.append("Ohne Geometrie: " + ", ".join(without))

    model = {
        "schema": "ifcSimulation-model/1",
        "model": {"id": None, "name": plant_name(f, assemblies, designation) or path.stem,
                  "units": "m", "geometry": "ifc", "sourceFile": path.name,
                  "source": "Aus dem IFC gelesen (ifcopenshell)"},
        "elements": elements, "ports": ports, "connections": connections,
        "feeds": feeds, "defaultState": {}, "groups": groups,
    }
    return Loaded(model=model, geometry=geometry, entities=entities,
                  warnings=warnings, source=str(path), structure=structure)


# ── Hilfsfunktionen ───────────────────────────────────────────────────────

def is_false(value: str) -> bool:
    """Ein IfcBoolean, wie read_psets ihn ausgibt, oder ein Wort dafür."""
    return str(value).strip().lower() in ("false", "f", ".f.", "0", "nein", "no")


def read_psets(f) -> dict[int, dict[str, dict[str, str]]]:
    """Produkt-Express-ID -> {Pset-Name -> {Property-Name -> Wert}}"""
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
    """Ein Objekt, wie eine IDS-Prüfung es sieht: IFC-Klasse, einfache Attribute
    und jedes Property Set wie geschrieben.  Keine Deutung, keine Vorgaben."""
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
    """Der Name in der Kopfzeile: die Baugruppe, sonst das Projekt, sonst die Datei."""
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
    """Der Baum, wie das IFC zerfällt: das Projekt, seine Sites, Gebäude und
    Geschosse, was jedes enthält oder aggregiert, die Ports unter ihrem Element.
    Ein Element, das sowohl in einem Geschoss enthalten als auch in eine
    Baugruppe aggregiert ist, erscheint einmal, unter der Baugruppe.  Die Systeme
    folgen als zweite Wurzel, Verwaiste als dritte."""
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
        """Der Knoten für eine Express-ID mit allen Kindern; None, wenn schon platziert."""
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
        # Baugruppen zuerst, damit ihre Teile unter ihnen landen und nicht daneben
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
    """Dreiecke pro Element, in Metern und Z nach oben, mit einer flachen Normalen
    pro Eckpunkt.  Elemente ohne Körper werden übersprungen."""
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
        # Netz in einzelne Dreiecke auflösen und pro Dreieck die Flächennormale bilden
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
