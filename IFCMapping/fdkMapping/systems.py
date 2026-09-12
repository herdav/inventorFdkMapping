"""
Steps 5 and 6: sectors and switch drive systems, both IfcSystem, and the
root system over the sectors.

A sector (FDK OBJ_FS_86) carries no geometry.  It contains its conductors
(IfcRelAssignsToGroup), it serves its perimeter body, a USERDEFINED
IfcSpatialZone outside the catalogue (IfcRelReferencedInSpatialStructure
with the sector as related element, R6), and it is switched at one or more
ports: IfcRelAssignsToProduct from the sector onto the outgoing port of
the bay, one per feed (R4).  That is the relation stating which switch
feeds which sector; a sector fed from two frames has two of them.

The busbar sector is a sector like the others, marked `busbar: true` in
plant.yaml: its members are the busbar and the switches on it, it carries
"Sammelschienenfunktion = Ja" in OBJ_FS_86_SPEZ and is switched at the
outgoing port of the supply bay.  A drive system (OBJ_FS_175) groups
actuator and rod; the actuator acts on the switch through
IfcRelFlowControlElements (R5), deliberately without a port.  The root
system (R1) is an IfcDistributionSystem ELECTRICAL that aggregates the
sectors and holds what lies upstream of them, the feeder line and the
supply bay.
"""

from __future__ import annotations

from common.report import Report
from fdkMapping.checks import reachable_ports
from fdkMapping.config import of_sector, sources_of
from fdkMapping.conventions import Conventions
from fdkMapping.ifc import attach_fdk_psets, attach_pset, new_entity


def build_sectors(f, by_designation, rows, plant: dict, ports, conv: Conventions,
                  r: Report):
    systems: dict[str, object] = {}
    perimeters: dict[str, object] = {}
    fdk_id, fdk_name = conv.fdk_sector

    for key, config in (plant.get("sectors") or {}).items():
        config = config or {}
        is_busbar = bool(config.get("busbar"))
        long_name = config.get("long_name") or conv.long_name(key)
        system = new_entity(f, "IfcSystem", Name=long_name)
        attach_fdk_psets(f, system, conv, fdk_id, fdk_name, long_name)
        spez: dict[str, object] = {}
        if config.get("colour"):
            spez[conv.colour_key] = config["colour"]
        if is_busbar:
            spez[conv.busbar_function_key] = "Ja"
        if spez:
            attach_pset(f, system, conv.colour_pset, spez)

        # Members: named, or derived from the suffix.
        member_names = config.get("members")
        if not member_names:
            member_names = [name for name, row in rows.items()
                            if row["fdk_id"] == conv.fdk_contact_wire
                            and of_sector(name, key)]
            if member_names:
                r.note(f"Sektor {key}: Mitglieder aus dem Namen abgeleitet "
                       f"({', '.join(member_names)})")
        members = [by_designation[name] for name in member_names
                   if name in by_designation]
        for name in member_names:
            if name not in by_designation:
                r.warn(f"Sektor {key}: Mitglied '{name}' gibt es im Modell "
                       f"nicht")
        if members:
            new_entity(f, "IfcRelAssignsToGroup",
                       RelatedObjects=members, RelatingGroup=system)
        else:
            r.warn(f"Sektor {key} hat keine Mitglieder, es gibt nichts zu "
                   f"schalten")

        # Perimeter body: named, or derived from the suffix.  The busbar
        # sector has none, it lives inside the post.
        perimeter_name = config.get("perimeter")
        if not perimeter_name and not is_busbar:
            candidates = [name for name, row in rows.items()
                          if row["ifc_class"] == "IfcSpatialZone"
                          and of_sector(name, key)]
            perimeter_name = candidates[0] if candidates else None
        perimeter = (by_designation.get(perimeter_name)
                     if perimeter_name else None)

        if perimeter is not None:
            new_entity(f, "IfcRelReferencedInSpatialStructure",
                       Name=f"Versorgung Sektor {key}",
                       RelatedElements=[system], RelatingStructure=perimeter)
            perimeters[key] = perimeter
            if members:
                new_entity(f, "IfcRelReferencedInSpatialStructure",
                           RelatedElements=members, RelatingStructure=perimeter)
            r.note(f"Sektor {key}: Perimeter '{perimeter_name}' versorgt, "
                   f"{len(members)} Leiter darin referenziert")
        elif not is_busbar:
            r.warn(f"Sektor {key}: kein Perimeterkörper gefunden, erwartet "
                   f"{conv.perimeter_prefix}{key}. Im 3D gibt es dann nur den "
                   f"Fahrdraht zu färben")

        # The key relation: the sector is switched at these ports, one
        # assignment per feed.
        sources = sources_of(config)
        assigned = 0
        for source in sources:
            source_port = ports.get(source)
            if source_port is None:
                r.warn(f"Sektor {key}: Speiseport '{source}' nicht gefunden")
                continue
            new_entity(f, "IfcRelAssignsToProduct",
                       Name=f"Speisung Sektor {key}",
                       RelatedObjects=[system], RelatingProduct=source_port)
            assigned += 1
        if not assigned:
            r.warn(f"Sektor {key}: keine Speisezuweisung. Ohne "
                   f"IfcRelAssignsToProduct weiss niemand, welcher Schalter "
                   f"ihn speist")
        elif assigned > 1:
            r.note(f"Sektor {key}: {assigned} Speisungen ({', '.join(sources)}), "
                   f"von mehreren Seiten speisbar")

        systems[key] = system

    busbars = sum(1 for cfg in (plant.get("sectors") or {}).values() if (cfg or {}).get("busbar"))
    r.step(f"{len(systems)} Sektoren als IfcSystem angelegt"
           + (f", davon {busbars} mit Sammelschienenfunktion" if busbars else "")
           + f", {len(perimeters)} Perimeterzonen versorgt")
    return systems, perimeters


def build_drive_systems(f, by_designation, plant: dict, conv: Conventions, r: Report):
    """
    One IfcSystem per switch grouping what moves it.  The catalogue says a
    Schalterantriebssystem can consist of Handantrieb, Flexball, Motorantrieb
    and Gestaenge; the switch itself is not part of it.  Members are derived
    from the number suffix when they are not named: S_3 -> MA_3, G_3.  The
    actuator among them acts on the switch: IfcRelFlowControlElements, the
    schema's own relation from a control element to the flow element it
    controls (R5).
    """
    systems: dict[str, object] = {}
    fdk_id, fdk_name = conv.fdk_drive
    acting = 0

    for switch_name, config in (plant.get("drives") or {}).items():
        config = config or {}
        member_names = config.get("members")
        if not member_names:
            _, _, suffix = switch_name.partition("_")
            member_names = [n for n in (f"{conv.drive_prefix}{suffix}",
                                        f"{conv.rod_prefix}{suffix}")
                            if n in by_designation]
            if member_names:
                r.note(f"Antrieb {switch_name}: Mitglieder aus dem Namen "
                       f"abgeleitet ({', '.join(member_names)})")
        members = [by_designation[n] for n in member_names
                   if n in by_designation]
        for name in member_names:
            if name not in by_designation:
                r.warn(f"Antrieb {switch_name}: Mitglied '{name}' gibt es im "
                       f"Modell nicht")
        if not members:
            r.warn(f"Antrieb {switch_name} hat keine Mitglieder, kein "
                   f"IfcSystem angelegt")
            continue

        long_name = (config.get("long_name")
                     or f"{fdk_name} {switch_name}")
        system = new_entity(f, "IfcSystem", Name=long_name)
        attach_fdk_psets(f, system, conv, fdk_id, fdk_name, long_name)
        new_entity(f, "IfcRelAssignsToGroup",
                   RelatedObjects=members, RelatingGroup=system)

        # The mechanical link to the switch it operates.  Deliberately not a
        # port: a port on the switch would join the control side to the power
        # side inside that component and corrupt the reachability search.
        switch = by_designation.get(switch_name)
        controls = [m for m in members if m.is_a("IfcDistributionControlElement")]
        if switch is None:
            r.warn(f"Antrieb {switch_name}: das Schaltgerät gibt es im Modell "
                   f"nicht")
        elif not switch.is_a("IfcDistributionFlowElement"):
            r.warn(f"Antrieb {switch_name}: {switch.is_a()} ist kein "
                   f"IfcDistributionFlowElement, keine Wirkbeziehung")
        elif not controls:
            r.warn(f"Antrieb {switch_name}: kein Steuerelement unter den "
                   f"Mitgliedern, keine Wirkbeziehung auf den Schalter")
        else:
            new_entity(f, "IfcRelFlowControlElements",
                       Name=f"Antrieb {switch_name}",
                       RelatedControlElements=controls, RelatingFlowElement=switch)
            acting += 1

        systems[switch_name] = system

    if systems:
        project = f.by_type("IfcProject")[0]
        new_entity(f, "IfcRelDeclares", RelatingContext=project,
                   RelatedDefinitions=list(systems.values()))
        r.step(f"{len(systems)} Schalterantriebssysteme als IfcSystem "
               f"angelegt, {acting} wirken auf ihren Schalter "
               f"(IfcRelFlowControlElements)")
    return systems


def build_root_system(f, by_designation, rows, plant: dict, ports, ports_per_component,
                      port_system, systems: dict, perimeters: dict,
                      conv: Conventions, r: Report):
    """
    The root of the electrical systems (R1): one IfcDistributionSystem
    ELECTRICAL that aggregates the sectors and, as direct members, holds
    what lies upstream of every sector: the feeder line and the supply bay,
    reached from the feed-in before any sector's origin port.  Above the
    busbar there is no sector.  Declared in the project together with the
    perimeter zones; a catalogue reference it does not carry, it is no FDK
    object.
    """
    root = new_entity(f, "IfcDistributionSystem", Name=conv.root_system,
                      PredefinedType="ELECTRICAL")
    if systems:
        new_entity(f, "IfcRelAggregates", RelatingObject=root,
                   RelatedObjects=list(systems.values()))

    origins = {source for cfg in (plant.get("sectors") or {}).values()
               for source in sources_of(cfg)}
    insulating = {name for name, row in rows.items() if row["fdk_id"] == conv.fdk_separator}
    upstream = reachable_ports(plant, ports_per_component, ports, port_system,
                               conv.power, insulating=insulating, stop_at=origins)
    upstream_names = []
    for name in ports_per_component:
        if any(key.startswith(f"{name}.") for key in upstream) and name in by_designation:
            upstream_names.append(name)
    members = [by_designation[name] for name in upstream_names]
    if members:
        new_entity(f, "IfcRelAssignsToGroup", RelatedObjects=members, RelatingGroup=root)

    declared = [root] + list(dict.fromkeys(perimeters.values()))
    project = f.by_type("IfcProject")[0]
    new_entity(f, "IfcRelDeclares", RelatingContext=project, RelatedDefinitions=declared)
    r.step(f"Wurzelsystem '{conv.root_system}' (IfcDistributionSystem ELECTRICAL) über "
           f"{len(systems)} Sektoren, direkte Mitglieder oberhalb der Sektoren: "
           f"{', '.join(upstream_names) or 'keine'}; mit {len(perimeters)} Perimeterzonen "
           f"im Projekt deklariert")
    return root, upstream_names
