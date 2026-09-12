"""
IFC helpers on top of ifcopenshell: create entities with owner history,
reclassify an entity into another class while keeping every reference,
build and attach property sets, read names.

ifcopenshell hands out a fresh wrapper per access, so two wrappers for the
same entity are never the same object.  Compare with ==, never with "is".
"""

from __future__ import annotations

from fdkMapping.conventions import Conventions

try:
    import ifcopenshell
    import ifcopenshell.guid as guid
except ImportError as exc:                           # pragma: no cover
    raise SystemExit("ifcopenshell fehlt.  Installieren mit:  pip install ifcopenshell") from exc


def new_entity(f, ifc_class: str, **kwargs):
    """Creates an entity with a fresh GlobalId and the file's owner history."""
    kwargs.setdefault("GlobalId", guid.new())
    if "OwnerHistory" not in kwargs:
        history = f.by_type("IfcOwnerHistory")
        if history:
            kwargs["OwnerHistory"] = history[0]
    return f.create_entity(ifc_class, **kwargs)


def set_optional(entity, attribute: str, value) -> bool:
    """Sets an attribute the target class may or may not know."""
    if value is None:
        return False
    try:
        setattr(entity, attribute, value)
        return True
    except Exception:                                # noqa: BLE001
        return False


def apply_predefined(entity, value: str | None) -> str | None:
    """
    Sets PredefinedType and falls back to USERDEFINED where the enumeration
    does not know the value.

    Several FDK values are rail additions of IFC4.3, such as
    CONTACTWIRESEGMENT or TRACTION_SWITCHING_ASSEMBLY.  On an IFC4 file they
    do not exist, and the schema's own escape hatch is USERDEFINED plus the
    literal in ObjectType.  Returns a German note when that happened.
    """
    if not value:
        return None
    if set_optional(entity, "PredefinedType", value):
        return None
    if set_optional(entity, "PredefinedType", "USERDEFINED"):
        set_optional(entity, "ObjectType", value)
        return (f"{entity.is_a()} kennt PredefinedType '{value}' nicht, "
                f"als USERDEFINED mit ObjectType '{value}' geschrieben")
    return f"{entity.is_a()} kennt PredefinedType '{value}' nicht"


def reclassify(f, old, ifc_class: str, predefined: str | None = None,
               long_name: str | None = None):
    """
    Replaces an entity by the same thing in a different IFC class.

    Every attribute the target class also knows is carried over, so GlobalId,
    name, placement and geometry survive.  All references in the file are bent
    onto the new entity before the old one is removed.  Returns the new entity
    and, where the predefined type had to be degraded, a note about it.
    """
    values = old.get_info(include_identifier=False, recursive=False)
    values.pop("type", None)

    replacement = f.create_entity(ifc_class)
    for attribute, value in values.items():
        set_optional(replacement, attribute, value)

    set_optional(replacement, "LongName", long_name)
    issue = apply_predefined(replacement, predefined)

    for referrer in list(f.get_inverse(old)):
        for i, value in enumerate(referrer):
            if isinstance(value, tuple):
                if any(item == old for item in value):
                    referrer[i] = tuple(replacement if item == old else item
                                        for item in value)
            elif value == old:
                referrer[i] = replacement

    f.remove(old)
    return replacement, issue


def make_pset(f, name: str, properties: dict[str, object]):
    """Builds an IfcPropertySet, or None if nothing is set.  A str becomes
    an IfcLabel, a bool an IfcBoolean (the catalogue types "Trennmesser
    eingebaut" so)."""
    single_values = [
        f.create_entity("IfcPropertySingleValue", Name=key,
                        NominalValue=f.create_entity("IfcBoolean" if isinstance(value, bool)
                                                     else "IfcLabel", value))
        for key, value in properties.items() if value not in (None, "")
    ]
    if not single_values:
        return None
    return new_entity(f, "IfcPropertySet", Name=name,
                      HasProperties=single_values)


def attach_pset(f, occurrence, name: str, properties: dict[str, str]) -> None:
    """Attaches a property set to an occurrence via IfcRelDefinesByProperties."""
    pset = make_pset(f, name, properties)
    if pset is None:
        return
    new_entity(f, "IfcRelDefinesByProperties",
               RelatedObjects=[occurrence], RelatingPropertyDefinition=pset)


def attach_type_pset(f, type_entity, name: str,
                     properties: dict[str, str]) -> None:
    """Attaches a property set to a type through its HasPropertySets attribute."""
    pset = make_pset(f, name, properties)
    if pset is None:
        return
    existing = tuple(type_entity.HasPropertySets or ())
    type_entity.HasPropertySets = existing + (pset,)


def attach_fdk_psets(f, entity, conv: Conventions, fdk_id: str, fdk_name: str,
                     designation: str, is_type: bool = False) -> None:
    """
    Writes the two cross-domain FDK property sets: the catalogue reference
    and the plant designation.  FDK R17.0.0 defines both for every object
    type used here.  An object outside the catalogue (an empty fdk_id, the
    perimeter zone) gets the designation only: a catalogue reference it
    does not have would be a lie a checker believes.
    """
    attach = attach_type_pset if is_type else attach_pset
    if fdk_id:
        attach(f, entity, conv.pset_catalogue,
               {"ObjectTypeID": fdk_id, "ObjectTypeName": fdk_name})
    attach(f, entity, conv.pset_designation, {conv.designation_key: designation})


def type_of(element):
    """Returns the linked type: IFC4 (IsTypedBy) or IFC2x3 (IsDefinedBy)."""
    for relation in getattr(element, "IsTypedBy", None) or []:
        return relation.RelatingType
    for relation in getattr(element, "IsDefinedBy", None) or []:
        if relation.is_a("IfcRelDefinesByType"):
            return relation.RelatingType
    return None


def designation_of(full_name: str | None) -> str:
    """
    '<assembly>:<designation>:<RevitId>'  ->  '<designation>'

    An occurrence that was never renamed in Inventor yields something like
    'Gestaenge:4', which still contains a colon and is reported as such.
    """
    if not full_name:
        return ""
    parts = full_name.split(":")
    if len(parts) <= 2:
        return parts[-1]
    return ":".join(parts[1:-1])


def type_name_of(full_name: str | None) -> str:
    """'<assembly>:<type>'  ->  '<type>'"""
    return (full_name or "").split(":")[-1]


def drop_proxy_psets(f) -> int:
    """
    Removes Pset_BuildingElementProxyCommon wherever nothing is a proxy anymore.

    The property set is bound to IfcBuildingElementProxy.  Once the occurrence
    has become an IfcSwitchingDevice or an IfcColumn, the set no longer applies
    and every checker flags it.
    """
    removed = 0
    for relation in list(f.by_type("IfcRelDefinesByProperties")):
        pset = relation.RelatingPropertyDefinition
        if getattr(pset, "Name", None) != "Pset_BuildingElementProxyCommon":
            continue
        kept = tuple(o for o in relation.RelatedObjects
                     if o.is_a("IfcBuildingElementProxy"))
        removed += len(relation.RelatedObjects) - len(kept)
        if not kept:
            f.remove(relation)
            f.remove(pset)
        elif len(kept) != len(relation.RelatedObjects):
            relation.RelatedObjects = kept
    return removed


def drop_from_spatial_containment(f, elements) -> int:
    """
    Removes elements from IfcRelContainedInSpatialStructure.  IfcSpatialZone
    must not be contained at all, and the parts of an IfcElementAssembly are
    located through the assembly.
    """
    dropped = 0
    unwanted = set(elements)
    for relation in f.by_type("IfcRelContainedInSpatialStructure"):
        kept = tuple(e for e in relation.RelatedElements if e not in unwanted)
        dropped += len(relation.RelatedElements) - len(kept)
        if len(kept) != len(relation.RelatedElements):
            relation.RelatedElements = kept
    return dropped


def open_ifc(path):
    return ifcopenshell.open(str(path))
