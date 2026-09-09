"""
Steps 5 and 6: sectors and switch drive systems, both IfcSystem.

A sector (FDK OBJ_FS_86) carries no geometry, so the modelled perimeter body
stays a separate IfcSpatialZone (OBJ_FS_116) linked through
IfcRelServicesBuildings.  The feed goes onto the outgoing port through
IfcRelAssignsToProduct: that is the relation stating which switch feeds
which sector.  A drive system (OBJ_FS_175) groups actuator and rod and points
at the switch it moves, deliberately without a port.
"""

from __future__ import annotations

from common.report import Report
from fdkMapping.config import of_sector
from fdkMapping.conventions import Conventions
from fdkMapping.ifc import attach_fdk_psets, attach_pset, new_entity


def build_sectors(f, by_designation, rows, plant: dict, ports, conv: Conventions,
                  r: Report):
    systems: dict[str, object] = {}
    perimeters: dict[str, object] = {}
    fdk_id, fdk_name = conv.fdk_sector

    for key, config in (plant.get("sectors") or {}).items():
        config = config or {}
        long_name = config.get("long_name") or conv.long_name(key)
        system = new_entity(f, "IfcSystem", Name=long_name)
        attach_fdk_psets(f, system, conv, fdk_id, fdk_name, long_name)
        if config.get("colour"):
            attach_pset(f, system, f"{fdk_id}{conv.colour_pset_suffix}",
                        {conv.colour_key: config["colour"]})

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

        # Perimeter body: named, or derived from the suffix.
        perimeter_name = config.get("perimeter")
        if not perimeter_name:
            candidates = [name for name, row in rows.items()
                          if row["ifc_class"] == "IfcSpatialZone"
                          and of_sector(name, key)]
            perimeter_name = candidates[0] if candidates else None
        perimeter = (by_designation.get(perimeter_name)
                     if perimeter_name else None)

        if perimeter is not None:
            new_entity(f, "IfcRelServicesBuildings",
                       Name=f"Perimeter Sektor {key}",
                       RelatingSystem=system, RelatedBuildings=[perimeter])
            perimeters[key] = perimeter
            if members:
                new_entity(f, "IfcRelReferencedInSpatialStructure",
                           RelatedElements=members, RelatingStructure=perimeter)
            r.note(f"Sektor {key}: Perimeter '{perimeter_name}' zugewiesen, "
                   f"{len(members)} Leiter darin referenziert")
        else:
            r.warn(f"Sektor {key}: kein Perimeterkörper gefunden, erwartet "
                   f"{conv.perimeter_prefix}{key}. Im 3D gibt es dann nur den "
                   f"Fahrdraht zu färben")

        # The key relation: the sector originates at this port.
        source_port = ports.get(config.get("source", ""))
        if source_port is not None:
            new_entity(f, "IfcRelAssignsToProduct",
                       Name=f"Speisung Sektor {key}",
                       RelatedObjects=[system], RelatingProduct=source_port)
        else:
            r.warn(f"Sektor {key}: Speiseport '{config.get('source')}' nicht "
                   f"gefunden. Ohne IfcRelAssignsToProduct weiss niemand, "
                   f"welcher Schalter ihn speist")

        systems[key] = system

    declared = list(systems.values())
    declared += [p for p in dict.fromkeys(perimeters.values())]
    if declared:
        project = f.by_type("IfcProject")[0]
        new_entity(f, "IfcRelDeclares",
                   RelatingContext=project, RelatedDefinitions=declared)
        r.step(f"{len(systems)} Sektoren als IfcSystem angelegt, mit "
               f"{len(perimeters)} Perimeterzonen im Projekt deklariert")
    return systems, perimeters


def build_drive_systems(f, by_designation, plant: dict, conv: Conventions, r: Report):
    """
    One IfcSystem per switch grouping what moves it.  The catalogue says a
    Schalterantriebssystem can consist of Handantrieb, Flexball, Motorantrieb
    and Gestaenge; the switch itself is not part of it.  Members are derived
    from the number suffix when they are not named: S_3 -> MA_3, G_3.
    """
    systems: dict[str, object] = {}
    fdk_id, fdk_name = conv.fdk_drive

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
        if switch is not None:
            new_entity(f, "IfcRelAssignsToProduct",
                       Name=f"Antrieb {switch_name}",
                       RelatedObjects=[system], RelatingProduct=switch)
        else:
            r.warn(f"Antrieb {switch_name}: das Schaltgerät gibt es im Modell "
                   f"nicht")

        systems[switch_name] = system

    if systems:
        project = f.by_type("IfcProject")[0]
        new_entity(f, "IfcRelDeclares", RelatingContext=project,
                   RelatedDefinitions=list(systems.values()))
        r.step(f"{len(systems)} Schalterantriebssysteme als IfcSystem "
               f"angelegt und im Projekt deklariert")
    return systems
