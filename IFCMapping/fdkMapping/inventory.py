"""
Inventar: was das Eingangs-IFC vor jedem Mapping enthält, aufbereitet für die
Fehlersuche.  Jedes Element nach seinem Revit-Typ gruppiert, die
Mapping-Zeile, auf die dieser Typ führt, die Bezeichnung jedes Vorkommens mit
dem, was daran nicht stimmt, und die Namen, die plant.yaml verwendet, das
Modell aber nicht hat.  Nichts hier ändert das Modell; es ist, was das Fenster
neben dem Bericht zeigt, damit sich ein Befund zu einem Teil zurückverfolgen lässt.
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
    """Ein Vorkommen im Eingangs-IFC mit Status und Hinweis."""
    gid: str
    full_name: str                 # der IFC-Name wie exportiert
    designation: str               # wie die Anlage es nennt
    ifc_class: str                 # was es jetzt ist, vor dem Mapping
    status: str = OK
    text: str = ""
    wired: list[str] = field(default_factory=list)   # Abschnitte von plant.yaml, die es nennen


@dataclass
class TypeGroup:
    """Alle Vorkommen eines Revit-Typs mit der Mapping-Zeile, auf die er führt."""
    revit_type: str
    ifc_class: str
    row: dict | None               # die Mapping-Zeile, wenn es eine gibt
    via_base: bool                 # über den Grundnamen gefunden (Fahrdraht-2)
    occurrences: list[Occurrence]
    status: str = OK
    text: str = ""

    @property
    def target(self) -> str:
        """Was das Mapping aus diesem Typ macht, als eine Zeile."""
        if not self.row:
            return ""
        out = f"{self.row.get('fdk_id', '')} {self.row.get('fdk_name', '')}".strip()
        out += f", {self.row.get('ifc_class', '')}"
        if self.row.get("predefined_type"):
            out += f"/{self.row['predefined_type']}"
        return out


@dataclass
class Inventory:
    """Das ganze Inventar: Typgruppen und die Namen aus plant.yaml, die im Modell fehlen."""
    source: str
    groups: list[TypeGroup]
    missing: list[tuple[str, str]]     # (Name, den plant.yaml verwendet, Abschnitte)

    @property
    def occurrences(self) -> list[Occurrence]:
        """Alle Vorkommen aller Gruppen in einer Liste."""
        return [o for g in self.groups for o in g.occurrences]

    def counts(self) -> dict[str, int]:
        """Die Zahlen, die die Zusammenfassungszeile zeigt."""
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
    """S_2 vor S_10."""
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
    """Bezeichnung -> die Abschnitte von plant.yaml, die sie nennen."""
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
    """Die Bezeichnungs-Property, wenn das Modell sie schon trägt (ein
    angereichertes IFC), sonst der mittlere Teil des exportierten Namens."""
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
    """Die Teile: jedes IfcElement, dazu die räumlichen Zonen, die ein angereichertes
    Modell schon trägt (ein Revit-Export hat sie ohnehin als Proxies)."""
    out = list(f.by_type("IfcElement"))
    try:
        out += list(f.by_type("IfcSpatialZone"))
    except RuntimeError:                              # ein Schema ohne Zonen
        pass
    return out


def inventory_of(f, source: str, mapping: dict | None = None, plant: dict | None = None,
                 conv: Conventions | None = None) -> Inventory:
    """Baut das Inventar einer geöffneten Datei: Typgruppen, Status jedes Vorkommens
    und die Namen aus plant.yaml, die im Modell fehlen.
    """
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

    # Status jedes Vorkommens: ohne Bezeichnung, doppelt vergeben oder ein gezähltes Stück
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

    # Status jeder Typgruppe: über mapping.csv, den Grundnamen oder schon klassiert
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
    """Öffnet das IFC und baut sein Inventar."""
    return inventory_of(open_ifc(ifc_path), Path(ifc_path).name, mapping, plant, conv)
