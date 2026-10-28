"""
Schritte 1 bis 3: die Vorkommen umklassieren, die Typ-Entities umklassieren,
die räumlichen Zonen aus der Bauteilenthaltung nehmen.
"""

from __future__ import annotations

from common.report import Report
from fdkMapping.config import base_type, lookup_type, split_counter
from fdkMapping.conventions import Conventions
from fdkMapping.ifc import (attach_fdk_psets, attach_pset, designation_of,
                            drop_from_spatial_containment, drop_proxy_psets, reclassify,
                            set_optional, type_name_of, type_of)


def reclassify_occurrences(f, mapping: dict[str, dict], conv: Conventions, r: Report):
    """
    Ersetzt jeden IfcBuildingElementProxy durch die Klasse, die mapping.csv
    zuweist.  Gibt {Bezeichnung: Entity} und {Bezeichnung: Mapping-Zeile} zurück.
    """
    by_designation: dict[str, object] = {}
    rows: dict[str, dict] = {}
    unmapped: set[str] = set()
    counted: set[str] = set()
    outside: set[str] = set()          # Typen ausserhalb des Katalogs (leere fdk_id)
    degraded: list[str] = []
    converted = 0
    separators = 0

    for proxy in list(f.by_type("IfcBuildingElementProxy")):
        proxy_type = type_of(proxy)
        revit_type = (type_name_of(proxy_type.Name if proxy_type else None)
                      or type_name_of(proxy.Name))
        designation = designation_of(proxy.Name)

        # 'FD_A:2' ist Inventor, der ein weiteres Vorkommen von FD_A zählt; es ist
        # ein Stück desselben Dings und gehört dorthin, wo FD_A hingehört.
        base, counter = split_counter(designation)
        if counter and base != revit_type and "_" in base:
            r.note(f"'{designation}' ist ein weiteres Vorkommnis von {base} "
                   f"(Zähler aus Inventor); es zählt als Teil von {base}. "
                   f"Sauberer wäre {base}_{counter}")
        elif ":" in designation or designation == revit_type:
            r.warn(f"Vorkommnis ohne eigene Bezeichnung: '{proxy.Name}'. "
                   f"In Inventor umbenennen, sonst hängt die Anlagenlogik an "
                   f"einer Zählnummer")

        # Zwei Bauteile dürfen nie eine Bezeichnung teilen, die ganze Schaltlogik
        # hängt daran.  Beide behalten, die Kollision sichtbar machen.
        key = designation
        if key in by_designation:
            suffix = 2
            while f"{key}#{suffix}" in by_designation:
                suffix += 1
            key = f"{key}#{suffix}"
            r.warn(f"Bezeichnung '{designation}' kommt mehrfach vor, das "
                   f"weitere Vorkommnis läuft als '{key}'")

        row, via_base = lookup_type(mapping, revit_type)
        if via_base:
            counted.add(revit_type)
        if not row:
            unmapped.add(revit_type)
            by_designation[key] = proxy
            continue

        try:
            element, issue = reclassify(
                f, proxy,
                row["ifc_class"],
                predefined=(row["predefined_type"] or None),
                long_name=(designation
                           if row["ifc_class"] == "IfcSpatialZone" else None),
            )
        except Exception as exc:                     # noqa: BLE001
            r.error(f"{key}: {exc}")
            by_designation[key] = proxy
            continue
        if issue:
            degraded.append(f"{key}: {issue}")

        # Ausserhalb des Katalogs (R2): keine ObjectTypeID, die Spalte fdk_name ist
        # der ObjectType der USERDEFINED-Entity.  Die Perimeterzone ist der Fall: Die
        # Fahrleitungszone OBJ_FS_116 des Katalogs ist ein Unterhaltsperimeter über
        # mehrere Sektoren, das Gegenteil eines Körpers pro Sektor, darum darf diese
        # Referenz nicht geschrieben werden.
        if not row["fdk_id"]:
            set_optional(element, "ObjectType", row["fdk_name"])
            outside.add(revit_type)
        attach_fdk_psets(f, element, conv, row["fdk_id"], row["fdk_name"], designation)

        # Ein Streckentrenner ist laut Katalog ein Schaltgerät (R7).  Diese Variante
        # kennt nur die Art ohne Messer: Die Property sagt es, und damit hat das Teil
        # keine Stellung und leitet nie.
        if row["fdk_id"] == conv.fdk_separator:
            attach_pset(f, element, conv.knife_pset, {conv.knife_key: False})
            separators += 1

        by_designation[key] = element
        rows[key] = row
        converted += 1

    # Zusammenfassung für den Bericht
    r.step(f"{converted} Bauteile umklassiert und mit FDK-Psets versehen")
    if separators:
        r.note(f"{separators} Streckentrenner als IfcSwitchingDevice mit "
               f"{conv.knife_pset}.\"{conv.knife_key}\" = FALSE: ohne Trennmesser, "
               f"keine Stellung, leitet nie")
    stale = drop_proxy_psets(f)
    if stale:
        r.step(f"{stale} nicht mehr zutreffende Pset_BuildingElementProxyCommon "
               f"entfernt")
    for name in sorted(counted):
        r.note(f"Typ '{name}' als '{base_type(name)}' gelesen: das Zählsuffix "
               f"stammt von einer Kopie in Inventor")
    for name in sorted(outside):
        row = mapping.get(name) or mapping.get(base_type(name)) or {}
        r.note(f"Typ '{name}' ist kein FDK-Objekt: {row.get('ifc_class')} USERDEFINED "
               f"mit ObjectType '{row.get('fdk_name')}', ohne ObjectTypeID")
    for name in sorted(unmapped):
        r.warn(f"Typ '{name}' steht nicht in mapping.csv, bleibt "
               f"IfcBuildingElementProxy")
    for entry in degraded:
        r.warn(entry)
    return by_designation, rows


def reclassify_types(f, mapping: dict[str, dict], r: Report) -> int:
    """
    Ersetzt jeden IfcBuildingElementProxyType durch die Typklasse, die der FDK in
    seiner Spalte IFC4x3-Mapping_Type nennt, damit Vorkommen und Typ passen.
    Keine FDK-Property-Sets am Typ: Ein Viewer führt Typ- und Vorkommens-Sets in
    einer Liste zusammen und zeigte die Katalogreferenz doppelt.
    """
    converted = 0
    for proxy_type in list(f.by_type("IfcBuildingElementProxyType")):
        revit_type = type_name_of(proxy_type.Name)
        row, _ = lookup_type(mapping, revit_type)
        if not row or not row.get("ifc_type_class"):
            continue
        try:
            replacement, issue = reclassify(
                f, proxy_type,
                row["ifc_type_class"],
                predefined=(row["predefined_type"] or None),
                long_name=(row["fdk_name"]
                           if row["ifc_type_class"] == "IfcSpatialZoneType"
                           else None),
            )
        except Exception as exc:                     # noqa: BLE001
            r.error(f"Typ {revit_type}: {exc}")
            continue
        if issue:
            r.warn(f"Typ {revit_type}: {issue}")
        if not row.get("fdk_id"):                    # ausserhalb des Katalogs: der
            set_optional(replacement, "ElementType", row["fdk_name"])   # eigene Ausweg des Typs
        converted += 1

    if converted:
        r.step(f"{converted} Typentitäten auf die FDK-Typklassen umklassiert")
    return converted


def detach_zones(f, by_designation, rows, r: Report):
    """
    IfcSpatialZone ist ein räumliches Element und darf nicht in
    IfcRelContainedInSpatialStructure.RelatedElements erscheinen.  Es ist eine
    nicht hierarchische Überlagerung und wird stattdessen im Projektkontext
    deklariert, was zusammen mit den Sektoren geschieht.
    """
    zones = [by_designation[name] for name, row in rows.items()
             if row["ifc_class"] == "IfcSpatialZone" and name in by_designation]
    if not zones:
        return []
    drop_from_spatial_containment(f, zones)
    r.step(f"{len(zones)} Sektorperimeter aus der Bauteilenthaltung gelöst")
    return zones
