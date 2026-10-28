"""
IFC-Hilfsfunktionen auf ifcopenshell: Entities mit Owner History anlegen, eine
Entity in eine andere Klasse umklassieren und dabei jede Referenz behalten,
Property Sets bauen und anhängen, Namen lesen.

ifcopenshell gibt bei jedem Zugriff einen neuen Wrapper heraus, zwei Wrapper
derselben Entity sind also nie dasselbe Objekt.  Mit == vergleichen, nie mit «is».
"""

from __future__ import annotations

from fdkMapping.conventions import Conventions

try:
    import ifcopenshell
    import ifcopenshell.guid as guid
except ImportError as exc:                           # pragma: no cover
    raise SystemExit("ifcopenshell fehlt.  Installieren mit:  pip install ifcopenshell") from exc


def new_entity(f, ifc_class: str, **kwargs):
    """Legt eine Entity mit neuer GlobalId und der Owner History der Datei an."""
    kwargs.setdefault("GlobalId", guid.new())
    if "OwnerHistory" not in kwargs:
        history = f.by_type("IfcOwnerHistory")
        if history:
            kwargs["OwnerHistory"] = history[0]
    return f.create_entity(ifc_class, **kwargs)


def set_optional(entity, attribute: str, value) -> bool:
    """Setzt ein Attribut, das die Zielklasse kennen kann oder nicht."""
    if value is None:
        return False
    try:
        setattr(entity, attribute, value)
        return True
    except Exception:                                # noqa: BLE001
        return False


def apply_predefined(entity, value: str | None) -> str | None:
    """
    Setzt PredefinedType und weicht auf USERDEFINED aus, wo die Aufzählung den
    Wert nicht kennt.

    Mehrere FDK-Werte sind Bahn-Ergänzungen von IFC4.3, etwa CONTACTWIRESEGMENT
    oder TRACTION_SWITCHING_ASSEMBLY.  In einer IFC4-Datei gibt es sie nicht, und
    der vorgesehene Ausweg des Schemas ist USERDEFINED plus das Literal in
    ObjectType.  Gibt einen deutschen Hinweis zurück, wenn das geschah.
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
    Ersetzt eine Entity durch dasselbe Ding in einer anderen IFC-Klasse.

    Jedes Attribut, das auch die Zielklasse kennt, wird übernommen, so überleben
    GlobalId, Name, Platzierung und Geometrie.  Alle Referenzen in der Datei
    werden auf die neue Entity umgebogen, bevor die alte entfernt wird.  Gibt die
    neue Entity zurück und, wo der PredefinedType herabgestuft werden musste,
    einen Hinweis dazu.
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
    """Baut ein IfcPropertySet, oder None, wenn nichts gesetzt ist.  Ein str wird
    zu IfcLabel, ein bool zu IfcBoolean (so typisiert der Katalog «Trennmesser
    eingebaut»)."""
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
    """Hängt ein Property Set über IfcRelDefinesByProperties an ein Vorkommen."""
    pset = make_pset(f, name, properties)
    if pset is None:
        return
    new_entity(f, "IfcRelDefinesByProperties",
               RelatedObjects=[occurrence], RelatingPropertyDefinition=pset)


def attach_type_pset(f, type_entity, name: str,
                     properties: dict[str, str]) -> None:
    """Hängt ein Property Set über das Attribut HasPropertySets an einen Typ."""
    pset = make_pset(f, name, properties)
    if pset is None:
        return
    existing = tuple(type_entity.HasPropertySets or ())
    type_entity.HasPropertySets = existing + (pset,)


def attach_fdk_psets(f, entity, conv: Conventions, fdk_id: str, fdk_name: str,
                     designation: str, is_type: bool = False) -> None:
    """
    Schreibt die beiden fachbereichsübergreifenden FDK-Property-Sets: die
    Katalogreferenz und die Anlagenbezeichnung.  FDK R17.0.0 definiert beide für
    jeden hier verwendeten Objekttyp.  Ein Objekt ausserhalb des Katalogs (leere
    fdk_id, die Perimeterzone) bekommt nur die Bezeichnung: Eine Katalogreferenz,
    die es nicht hat, wäre eine Lüge, die ein Prüfprogramm glaubt.
    """
    attach = attach_type_pset if is_type else attach_pset
    if fdk_id:
        attach(f, entity, conv.pset_catalogue,
               {"ObjectTypeID": fdk_id, "ObjectTypeName": fdk_name})
    attach(f, entity, conv.pset_designation, {conv.designation_key: designation})


def type_of(element):
    """Gibt den verknüpften Typ zurück: IFC4 (IsTypedBy) oder IFC2x3 (IsDefinedBy)."""
    for relation in getattr(element, "IsTypedBy", None) or []:
        return relation.RelatingType
    for relation in getattr(element, "IsDefinedBy", None) or []:
        if relation.is_a("IfcRelDefinesByType"):
            return relation.RelatingType
    return None


def designation_of(full_name: str | None) -> str:
    """
    '<Baugruppe>:<Bezeichnung>:<RevitId>'  ->  '<Bezeichnung>'

    Ein Vorkommen, das in Inventor nie umbenannt wurde, ergibt etwa
    'Gestaenge:4', das noch einen Doppelpunkt enthält und als solches gemeldet wird.
    """
    if not full_name:
        return ""
    parts = full_name.split(":")
    if len(parts) <= 2:
        return parts[-1]
    return ":".join(parts[1:-1])


def type_name_of(full_name: str | None) -> str:
    """'<Baugruppe>:<Typ>'  ->  '<Typ>'"""
    return (full_name or "").split(":")[-1]


def drop_proxy_psets(f) -> int:
    """
    Entfernt Pset_BuildingElementProxyCommon überall, wo nichts mehr ein Proxy ist.

    Das Property Set ist an IfcBuildingElementProxy gebunden.  Sobald das
    Vorkommen ein IfcSwitchingDevice oder eine IfcColumn geworden ist, gilt das Set
    nicht mehr, und jedes Prüfprogramm meldet es.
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
    Nimmt Elemente aus IfcRelContainedInSpatialStructure.  IfcSpatialZone darf
    gar nicht enthalten sein, und die Teile einer IfcElementAssembly werden über
    die Baugruppe verortet.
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
    """Öffnet eine IFC-Datei mit ifcopenshell."""
    return ifcopenshell.open(str(path))
