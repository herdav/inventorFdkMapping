"""
Inventory: what the input IFC holds before any mapping, laid out for
troubleshooting.  Every element grouped by its Revit type, the mapping row
that type resolves to, the designation of every occurrence with what is
wrong about it, and the names plant.yaml uses that the model does not
have.  Nothing here changes the model; it is what the window shows next to
the report so a finding can be traced to a part.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from common.names import known_as
from fdkMapping.config import base_type, lookup_type, sources_of, split_counter
from fdkMapping.conventions import Conventions
from fdkMapping.ifc import designation_of, open_ifc, type_name_of, type_of

OK, NOTE, WARN, ERROR = "ok", "note", "warn", "error"
LEVELS = (OK, NOTE, WARN, ERROR)
PROXY = "IfcBuildingElementProxy"
PORT_SECTIONS = ("feeds", "connections", "ports", "control")


@dataclass
class Occurrence:
    gid: str
    full_name: str                 # the IFC Name as exported
    designation: str               # what the plant calls it
    ifc_class: str                 # what it is now, before the mapping
    status: str = OK
    text: str = ""
    wired: list[str] = field(default_factory=list)   # plant.yaml sections naming it


@dataclass
class TypeGroup:
    revit_type: str
    ifc_class: str
    row: dict | None               # the mapping row, when there is one
    via_base: bool                 # found through the base name (Fahrdraht-2)
    occurrences: list[Occurrence]
    status: str = OK
    text: str = ""

    @property
    def target(self) -> str:
        """What the mapping makes of this type, as one line."""
        if not self.row:
            return ""
        out = f"{self.row.get('fdk_id', '')} {self.row.get('fdk_name', '')}".strip()
        out += f", {self.row.get('ifc_class', '')}"
        if self.row.get("predefined_type"):
            out += f"/{self.row['predefined_type']}"
        return out


@dataclass
class Inventory:
    source: str
    groups: list[TypeGroup]
    missing: list[tuple[str, str]]     # (name plant.yaml uses, sections)

    @property
    def occurrences(self) -> list[Occurrence]:
        return [o for g in self.groups for o in g.occurrences]

    def counts(self) -> dict[str, int]:
        """The numbers the summary line shows."""
        occ = self.occurrences
        return {
            "types": len(self.groups),
            "occurrences": len(occ),
            "unmapped": sum(1 for g in self.groups if g.status == WARN),
            "via_base": sum(1 for g in self.groups if g.via_base),
            "unnamed": sum(1 for o in occ if o.status == WARN),
            "duplicates": sum(1 for o in occ if o.status == ERROR),
            "pieces": sum(1 for o in occ if o.status == NOTE),
            "missing": len(self.missing),
        }


def natural(text: str) -> tuple:
    """S_2 before S_10."""
    parts: list[tuple[int, object]] = []
    number = ""
    for ch in str(text):
        if ch.isdigit():
            number += ch
        else:
            if number:
                parts.append((1, int(number)))
                number = ""
            parts.append((0, ch.lower()))
    if number:
        parts.append((1, int(number)))
    return tuple(parts)


def names_in_plant(plant: dict | None) -> dict[str, set[str]]:
    """designation -> the sections of plant.yaml that name it."""
    out: dict[str, set[str]] = defaultdict(set)
    plant = plant or {}
    for section in PORT_SECTIONS:
        for entry in plant.get(section) or []:
            keys = entry if isinstance(entry, (list, tuple)) else [entry]
            for key in keys:
                out[str(key).split(".", 1)[0]].add(section)
    for key, config in (plant.get("sectors") or {}).items():
        config = config or {}
        for source in sources_of(config):
            out[source.split(".", 1)[0]].add("sectors")
        for member in config.get("members") or []:
            out[str(member)].add("sectors")
        if config.get("perimeter"):
            out[str(config["perimeter"])].add("sectors")
    for name in plant.get("drives") or {}:
        out[str(name)].add("drives")
    for name in plant.get("default_states") or {}:
        out[str(name)].add("default_states")
    return out


def designation_from(element, conv: Conventions) -> str:
    """The designation property when the model already carries it (an
    enriched IFC), else the middle part of the exported name."""
    for relation in getattr(element, "IsDefinedBy", None) or []:
        if not relation.is_a("IfcRelDefinesByProperties"):
            continue
        pset = relation.RelatingPropertyDefinition
        if pset is None or not pset.is_a("IfcPropertySet") or pset.Name != conv.pset_designation:
            continue
        for prop in pset.HasProperties or []:
            if prop.is_a("IfcPropertySingleValue") and prop.Name == conv.designation_key \
                    and prop.NominalValue is not None:
                return str(prop.NominalValue.wrappedValue)
    return designation_of(element.Name)


def products(f) -> list:
    """The parts: every IfcElement, plus the spatial zones an enriched model
    already carries (a Revit export has them as proxies anyway)."""
    out = list(f.by_type("IfcElement"))
    try:
        out += list(f.by_type("IfcSpatialZone"))
    except RuntimeError:                              # a schema without zones
        pass
    return out


def inventory_of(f, source: str, mapping: dict | None = None, plant: dict | None = None,
                 conv: Conventions | None = None) -> Inventory:
    mapping = mapping or {}
    conv = conv or Conventions()
    wired = names_in_plant(plant)

    by_type: dict[tuple[str, str], list[Occurrence]] = defaultdict(list)
    for element in products(f):
        if element.is_a("IfcElementAssembly") or element.is_a("IfcFeatureElement"):
            continue
        type_entity = type_of(element)
        revit_type = (type_name_of(type_entity.Name if type_entity is not None else None)
                      or element.is_a())
        by_type[(revit_type, element.is_a())].append(Occurrence(
            gid=element.GlobalId, full_name=element.Name or "",
            designation=designation_from(element, conv), ifc_class=element.is_a()))

    seen = Counter(o.designation for occs in by_type.values() for o in occs)
    for (revit_type, _), occs in by_type.items():
        for o in occs:
            base, counter = split_counter(o.designation)
            o.wired = sorted(wired.get(o.designation, ()))
            if (not o.designation or o.designation == revit_type
                    or (":" in o.designation and not (counter and "_" in base))):
                o.status, o.text = WARN, "ohne eigene Bezeichnung, nur eine Zählnummer aus Inventor"
            elif seen[o.designation] > 1:
                o.status, o.text = ERROR, f"Bezeichnung {seen[o.designation]}-mal vergeben"
            elif counter:
                o.status, o.text = NOTE, f"weiteres Vorkommnis von {base}, zählt als Teil davon"

    groups: list[TypeGroup] = []
    for (revit_type, ifc_class), occs in sorted(by_type.items(), key=lambda kv: natural(kv[0][0])):
        row, via_base = lookup_type(mapping, revit_type)
        group = TypeGroup(revit_type, ifc_class, row, via_base,
                          sorted(occs, key=lambda o: natural(o.designation)))
        if row is not None and via_base:
            group.status, group.text = NOTE, f"über den Grundnamen {base_type(revit_type)} zugeordnet"
        elif row is not None:
            group.status, group.text = OK, "in mapping.csv"
        elif ifc_class != PROXY:
            group.status, group.text = OK, f"bereits klassiert als {ifc_class}"
        else:
            group.status, group.text = WARN, "nicht in mapping.csv, bleibt IfcBuildingElementProxy"
        groups.append(group)

    designations = {o.designation for g in groups for o in g.occurrences}
    missing = sorted(((name, ", ".join(sorted(sections)))
                      for name, sections in wired.items()
                      if known_as(name, designations) is None),
                     key=lambda pair: natural(pair[0]))
    return Inventory(source, groups, missing)


def read_inventory(ifc_path: Path, mapping: dict | None = None, plant: dict | None = None,
                   conv: Conventions | None = None) -> Inventory:
    return inventory_of(open_ifc(ifc_path), Path(ifc_path).name, mapping, plant, conv)
