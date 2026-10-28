"""
Schritt 7: eine IfcElementAssembly mit PredefinedType
TRACTION_SWITCHING_ASSEMBLY über allem, was zum Posten gehört (FDK OBJ_FS_90).
Die Concept Template «Spatial Containment» von IFC4.3 verortet die Teile über
die Baugruppe, darum werden sie aus IfcRelContainedInSpatialStructure
genommen, und die Baugruppe tritt dort an ihre Stelle.  Die Fahrleitung
(plant.yaml `exclude_types`) und die Speiseleitung vom Unterwerk bleiben
aussen vor und behalten ihren eigenen Platz in der räumlichen Struktur.
"""

from __future__ import annotations

from common.report import Report
from fdkMapping.conventions import Conventions
from fdkMapping.ifc import (apply_predefined, attach_fdk_psets,
                            drop_from_spatial_containment, new_entity)


def build_assembly(f, by_designation, rows, plant: dict, conv: Conventions, r: Report):
    """Legt die Baugruppe über alle Teile des Postens an und gibt sie zurück;
    None, wenn keine Teile übrig bleiben.
    """
    config = plant.get("assembly") or {}
    excluded = set(config.get("exclude_types") or [])
    parts = [by_designation[name] for name, row in rows.items()
             if row["revit_type"] not in excluded
             and row["fdk_id"] not in conv.fdk_feed_types
             and row["ifc_class"] != "IfcSpatialZone"
             and name in by_designation]
    if not parts:
        r.warn("Keine Bauteile für die Baugruppe übrig, IfcElementAssembly "
               "wird nicht angelegt")
        return None

    name = config.get("name", conv.assembly_name)
    assembly = new_entity(f, "IfcElementAssembly",
                          Name=name, AssemblyPlace="SITE")
    issue = apply_predefined(assembly, conv.assembly_predefined)
    if issue:
        r.warn(f"Baugruppe: {issue}")
    attach_fdk_psets(f, assembly, conv, conv.fdk_post[0], conv.fdk_post[1], name)
    new_entity(f, "IfcRelAggregates",
               RelatingObject=assembly, RelatedObjects=parts)

    dropped = drop_from_spatial_containment(f, parts)
    containment = f.by_type("IfcRelContainedInSpatialStructure")
    if containment:
        containment[0].RelatedElements = (tuple(containment[0].RelatedElements)
                                          + (assembly,))
    else:
        r.warn("Keine IfcRelContainedInSpatialStructure gefunden, die "
               "Baugruppe bleibt räumlich unverortet")

    r.step(f"IfcElementAssembly {conv.assembly_predefined} mit {len(parts)} "
           f"Teilen, {dropped} Teile aus der direkten Geschossenthaltung "
           f"genommen")
    return assembly
