"""
IDS 1.0: liest eine buildingSMART Information Delivery Specification und
prüft das geladene IFC dagegen.

Der unterstützte Umfang, hier festgehalten, damit niemand ihn aus dem Code
erraten muss:

    facets        entity, attribute, property
    restrictions  simpleValue, xs:enumeration, xs:pattern, xs:length,
                  xs:minLength, xs:maxLength, xs:minInclusive, xs:maxInclusive,
                  xs:minExclusive, xs:maxExclusive
    cardinality   required, prohibited, optional
    applicability minOccurs / maxOccurs auf die Anzahl passender Objekte

classification, material und partOf sind nicht umgesetzt.  Eine
Specification, die eine davon braucht, gilt als ungeprüft, nie als erfüllt:
Ein grünes Häkchen für eine Regel, die niemand geprüft hat, ist schlimmer als
gar keine Regel.

Geprüft wird gegen `entities` aus ifcSimulation.ifc: IFC-Klasse,
PredefinedType, einfache Attribute und Property Sets, alles wie geschrieben.
Die IDS nennt Entities in Grossbuchstaben (IFCACTUATOR); gezeigt werden sie,
wie IFC sie schreibt (IfcActuator, ifc_spelling), Datei und Prüfung bleiben.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import date
from functools import lru_cache
from typing import Callable
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape, quoteattr

CARDINALITIES = ("required", "prohibited", "optional")
UNSUPPORTED = ("classification", "material", "partOf")
FACET_TAGS = ("entity", "attribute", "property") + UNSUPPORTED


# ── Daten ─────────────────────────────────────────────────────────────────

@dataclass
class Matcher:
    """Ein idsValue als Prüffunktion plus Satz, der sagt, was verlangt ist."""
    type: str                       # simple | enum | pattern | range
    values: list[str]
    wanted: str                     # der Satz, der sagt, was verlangt war
    test: Callable[[object], bool]


@dataclass
class Facet:
    """Eine Facet der IDS; broken nennt, warum sie nicht prüfbar ist."""
    kind: str                       # entity | attribute | property | unsupported
    name: Matcher | None = None
    predefined_type: Matcher | None = None
    value: Matcher | None = None
    property_set: Matcher | None = None
    base_name: Matcher | None = None
    data_type: str | None = None
    broken: str | None = None


@dataclass
class Requirement:
    """Eine Facet unter requirements mit ihrer cardinality."""
    facet: Facet
    cardinality: str = "required"
    instructions: str | None = None


@dataclass
class Spec:
    """Eine Specification: Applicability, Requirements und was davon ungeprüft bleibt."""
    name: str
    description: str | None
    instructions: str | None
    ifc_version: str | None
    min_occurs: int
    max_occurs: str
    applicability: list[Requirement]
    requirements: list[Requirement]
    untested: list[str]


@dataclass
class Ids:
    """Eine ganze IDS-Datei: die Angaben aus <info> und die Specifications."""
    title: str
    description: str | None
    version: str | None
    author: str | None
    date: str | None
    purpose: str | None
    milestone: str | None
    copyright: str | None
    ifc_versions: list[str]
    specs: list[Spec]

    @property
    def schema(self) -> str | None:
        """Das erste IFC-Schema, das die IDS nennt (IFC4X3_ADD2), oder None."""
        return self.ifc_versions[0] if self.ifc_versions else None


@dataclass
class SpecResult:
    """Das Ergebnis einer Specification; failures nennt Objekt und Grund."""
    name: str
    description: str | None
    instructions: str | None
    status: str                     # pass | fail | untested
    applicable: int
    passed: int
    failures: list[dict]            # {gid, name, reason}
    note: str | None


@dataclass
class IdsResult:
    """Das Ergebnis einer ganzen IDS mit den Zählern über alle Specifications."""
    title: str
    description: str | None
    entities: int
    specs: list[SpecResult]
    total: int = 0
    passed: int = 0
    failed: int = 0
    untested: int = 0
    scope: dict = field(default_factory=dict)


# ── Lesen ─────────────────────────────────────────────────────────────────

def local(tag: str) -> str:
    """Der Tagname ohne XML-Namespace."""
    return tag.split("}")[-1]


def kids(el: ET.Element | None, name: str) -> list[ET.Element]:
    """Die direkten Kinder mit diesem Tagnamen."""
    if el is None:
        return []
    return [c for c in el if local(c.tag) == name]


def kid(el: ET.Element | None, name: str) -> ET.Element | None:
    """Das erste direkte Kind mit diesem Tagnamen."""
    found = kids(el, name)
    return found[0] if found else None


def text_of(el: ET.Element | None) -> str | None:
    """Der getrimmte Text eines Elements; None, wenn leer."""
    t = (el.text or "").strip() if el is not None else ""
    return t or None


def parse_ids(xml: str, fallback_title: str) -> Ids:
    """Liest den Text einer IDS-Datei; wirft ValueError, wenn er keine IDS ist."""
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise ValueError(f"kein gültiges XML: {exc}") from exc
    if local(root.tag) != "ids":
        raise ValueError(f"Wurzelelement ist <{local(root.tag)}>, erwartet <ids>")
    info = kid(root, "info")
    specs_node = kid(root, "specifications")
    if specs_node is None:
        specs_node = root
    specs = [read_spec(node) for node in kids(specs_node, "specification")]
    if not specs:
        raise ValueError("keine <specification> enthalten")

    def field_(name: str) -> str | None:
        return text_of(kid(info, name)) if info is not None else None

    versions: list[str] = []
    for spec in specs:
        for v in (spec.ifc_version or "").split():
            if v and v not in versions:
                versions.append(v)
    return Ids(
        title=field_("title") or fallback_title,
        description=field_("description"), version=field_("version"),
        author=field_("author"), date=field_("date"), purpose=field_("purpose"),
        milestone=field_("milestone"), copyright=field_("copyright"),
        ifc_versions=versions, specs=specs,
    )


def read_spec(node: ET.Element) -> Spec:
    """Liest eine <specification>; nicht prüfbare Facets landen in untested."""
    applicability_node = kid(node, "applicability")
    untested: list[str] = []
    applicability = [Requirement(facet=f, cardinality="required")
                     for f, _ in read_facets(applicability_node, untested)]
    requirements = [Requirement(facet=f, cardinality=cardinality_of(n),
                                instructions=n.get("instructions") or None)
                    for f, n in read_facets(kid(node, "requirements"), untested)]
    return Spec(
        name=node.get("name") or "ohne Namen",
        description=node.get("description") or None,
        instructions=node.get("instructions") or None,
        ifc_version=node.get("ifcVersion") or None,
        min_occurs=int(applicability_node.get("minOccurs", "1")) if applicability_node is not None else 1,
        max_occurs=applicability_node.get("maxOccurs", "unbounded") if applicability_node is not None else "unbounded",
        applicability=applicability, requirements=requirements, untested=untested,
    )


def read_facets(parent: ET.Element | None, untested: list[str]) -> list[tuple[Facet, ET.Element]]:
    """Die Facets unter parent; jede nicht prüfbare wird in untested vermerkt."""
    if parent is None:
        return []
    out = []
    for node in parent:
        if local(node.tag) not in FACET_TAGS:
            continue
        facet = read_facet(node)
        broken = facet.broken
        if not broken:
            for m in (facet.name, facet.predefined_type, facet.value,
                      facet.property_set, facet.base_name):
                if isinstance(m, str):
                    broken = m
                    break
        if broken:
            facet.broken = broken
            if broken not in untested:
                untested.append(broken)
        out.append((facet, node))
    return out


def read_facet(node: ET.Element) -> Facet:
    """Eine Facet-Node als Facet; nicht unterstützte Arten sind broken."""
    tag = local(node.tag)
    if tag in UNSUPPORTED:
        return Facet(kind=tag, broken=f"Facet <{tag}> wird nicht geprüft")
    if tag == "entity":
        return Facet(kind="entity",
                     name=matcher(kid(node, "name"), "entity/name", True),
                     predefined_type=matcher(kid(node, "predefinedType"), "entity/predefinedType", True))
    if tag == "attribute":
        return Facet(kind="attribute",
                     name=matcher(kid(node, "name"), "attribute/name"),
                     value=matcher(kid(node, "value"), "attribute/value"))
    return Facet(kind="property",
                 property_set=matcher(kid(node, "propertySet"), "property/propertySet"),
                 base_name=matcher(kid(node, "baseName"), "property/baseName"),
                 value=matcher(kid(node, "value"), "property/value"),
                 data_type=node.get("dataType") or None)


def cardinality_of(node: ET.Element) -> str:
    """Die cardinality einer Requirement; fehlt sie oder ist sie unbekannt, required."""
    raw = node.get("cardinality")
    return raw if raw in CARDINALITIES else "required"


def matcher(node: ET.Element | None, label: str, upper: bool = False):
    """Ein idsValue wird zur Prüffunktion plus einem Satz, der sagt, was verlangt
    war, damit ein fehlerhaftes Objekt den Grund erfährt.  Gibt einen Matcher
    zurück, None, wenn die Node fehlt, oder einen str, der nennt, was kaputt ist."""
    if node is None:
        return None

    def fold(v) -> str:
        s = "" if v is None else str(v)
        return s.upper() if upper else s

    simple = kid(node, "simpleValue")
    if simple is not None:
        want = (simple.text or "").strip()
        return Matcher("simple", [want], f"„{want}“", lambda v: fold(v) == fold(want))

    r = kid(node, "restriction")
    if r is None:
        return f"{label}: weder <simpleValue> noch <xs:restriction>"

    checks: list[Callable[[object], bool]] = []
    wanted: list[str] = []

    enums = [e.get("value") or "" for e in kids(r, "enumeration")]
    if enums:
        checks.append(lambda v, enums=enums: any(fold(w) == fold(v) for w in enums))
        wanted.append("eines von " + ", ".join(f"„{w}“" for w in enums))

    patterns = [e.get("value") or "" for e in kids(r, "pattern")]
    for p in patterns:
        try:
            flags = re.IGNORECASE if upper else 0
            rx = re.compile(p, flags)
        except re.error:
            return f"{label}: Pattern „{p}“ ist kein gültiger regulärer Ausdruck"
        checks.append(lambda v, rx=rx: rx.fullmatch("" if v is None else str(v)) is not None)
        wanted.append(f"Pattern {p}")

    for tag, cmp, word in (("minInclusive", lambda v, w: v >= w, "mindestens"),
                           ("maxInclusive", lambda v, w: v <= w, "höchstens"),
                           ("minExclusive", lambda v, w: v > w, "grösser als"),
                           ("maxExclusive", lambda v, w: v < w, "kleiner als")):
        el = kid(r, tag)
        if el is None:
            continue
        bound = float(el.get("value") or "nan")
        checks.append(lambda v, cmp=cmp, bound=bound: is_number(v) and cmp(float(v), bound))
        wanted.append(f"{word} {bound:g}")

    for tag, cmp, word in (("length", lambda n, w: n == w, "genau"),
                           ("minLength", lambda n, w: n >= w, "mindestens"),
                           ("maxLength", lambda n, w: n <= w, "höchstens")):
        el = kid(r, tag)
        if el is None:
            continue
        want = int(el.get("value") or 0)
        checks.append(lambda v, cmp=cmp, want=want: cmp(len("" if v is None else str(v)), want))
        wanted.append(f"{word} {want} Zeichen")

    if not checks:
        return f"{label}: <xs:restriction> ohne prüfbare Einschränkung"
    kind = ("enum" if enums and len(checks) == 1
            else "pattern" if patterns and len(checks) == 1 else "range")
    return Matcher(kind, enums or patterns, " und ".join(wanted),
                   lambda v: all(c(v) for c in checks))


def is_number(v) -> bool:
    try:
        float(v)
        return True
    except (TypeError, ValueError):
        return False


# ── Beschreiben ───────────────────────────────────────────────────────────

def describe_facet(facet: Facet) -> dict:
    """Eine Facet in Worten: Gegenstand, Einschränkung, konkrete Werte, Typ."""
    if facet.broken:
        return {"subject": f"<{facet.kind}>", "constraint": "wird nicht geprüft",
                "values": [], "type": "broken"}
    if facet.kind == "entity":
        pt = facet.predefined_type
        return {"subject": "Entity",
                "constraint": f"mit PredefinedType {pt.wanted}" if pt else "",
                "values": facet.name.values if facet.name else [],
                "type": facet.name.type if facet.name else "simple"}
    if facet.kind == "attribute":
        return {"subject": f"Attribute {facet.name.wanted if facet.name else ''}",
                "constraint": facet.value.wanted if facet.value else "ist gesetzt",
                "values": facet.value.values if facet.value else [],
                "type": facet.value.type if facet.value else "exists"}
    return {"subject": f"{plain(facet.property_set)}.{plain(facet.base_name)}",
            "constraint": facet.value.wanted if facet.value else "ist gesetzt",
            "values": facet.value.values if facet.value else [],
            "type": facet.value.type if facet.value else "exists"}


def plain(m: Matcher | None) -> str:
    """Der Wert eines Matchers für den Fliesstext: der einfache Wert oder der Satz."""
    if m is None:
        return "?"
    return m.values[0] if m.type == "simple" else m.wanted


FALLBACK_SCHEMA = "IFC4X3_ADD2"
IFC_WORD = re.compile(r"\bIFC[A-Z0-9_]+\b")       # ein Wort in Grossbuchstaben, das mit IFC beginnt


def ifc_spelling(text: str, schema: str | None = None) -> str:
    """Der Text mit jedem Namen des IFC-Schemas, wie IFC ihn schreibt:
    IFCACTUATOR wird IfcActuator, IFCBOOLEAN wird IfcBoolean.  Eine IDS schreibt
    Entities in Grossbuchstaben, und so bleiben sie in der Datei und in der
    Prüfung; nur was das Programm zeigt, geht hier durch.  Ein Wort, das das
    Schema nicht kennt, bleibt, wie es steht: IFC4X3_ADD2, Werte wie
    SWITCHDISCONNECTOR, ein schon richtig geschriebener Name.  schema ist das
    Schema der IDS oder des Modells; ohne eines, oder wenn es den Namen nicht
    kennt, gilt IFC4X3_ADD2."""
    if not text or "IFC" not in text:
        return text
    schemas = list(dict.fromkeys(name for name in (schema, FALLBACK_SCHEMA) if name))

    def spell(match: re.Match) -> str:
        for name in schemas:
            found = _spelled(match.group(0), name)
            if found:
                return found
        return match.group(0)
    return IFC_WORD.sub(spell, text)


@lru_cache(maxsize=None)
def _spelled(word: str, schema: str) -> str | None:
    """Wie die Schemadefinition von ifcopenshell einen Namen schreibt; None, wenn
    sie ihn nicht kennt.  Einmal nachgeschlagen pro Wort und Schema."""
    try:
        from ifcopenshell import ifcopenshell_wrapper
        return ifcopenshell_wrapper.schema_by_name(schema).declaration_by_name(word).name()
    except Exception:                       # noqa: BLE001  kein ifcopenshell, kein solches Schema oder kein solcher Name
        return None


# ── Prüfen ────────────────────────────────────────────────────────────────

def run_ids(ids: Ids, entities: list[dict]) -> IdsResult:
    """Prüft alle Specifications gegen die Entities und zählt die Ergebnisse."""
    specs = [run_spec(spec, entities) for spec in ids.specs]
    result = IdsResult(title=ids.title, description=ids.description,
                       entities=len(entities), specs=specs)
    result.total = len(specs)
    result.passed = sum(1 for s in specs if s.status == "pass")
    result.failed = sum(1 for s in specs if s.status == "fail")
    result.untested = sum(1 for s in specs if s.status == "untested")
    return result


def run_spec(spec: Spec, entities: list[dict]) -> SpecResult:
    """Prüft eine Specification: erst Applicability filtern, dann jede Requirement
    pro Objekt, zuletzt minOccurs / maxOccurs.
    """
    head = dict(name=spec.name, description=spec.description, instructions=spec.instructions)
    if spec.untested:
        return SpecResult(**head, status="untested", applicable=0, passed=0,
                          failures=[], note="; ".join(spec.untested))

    applicable = [e for e in entities
                  if all(check(r.facet, e)["satisfied"] for r in spec.applicability)]
    failures = []
    for e in applicable:
        reasons = []
        for req in spec.requirements:
            r = check(req.facet, e)
            if req.cardinality == "prohibited":
                ok = not r["satisfied"]
            elif req.cardinality == "optional":
                ok = (not r["present"]) or r["ok"]
            else:
                ok = r["satisfied"]
            if not ok:
                reasons.append(reason(req, r))
        if reasons:
            failures.append({"gid": e["gid"], "name": e["name"], "reason": "; ".join(reasons)})

    too_few = len(applicable) < spec.min_occurs
    too_many = spec.max_occurs != "unbounded" and len(applicable) > int(spec.max_occurs)
    note = (f"kein passendes Objekt, verlangt sind mindestens {spec.min_occurs}" if too_few
            else f"{len(applicable)} passende Objekte, erlaubt sind höchstens {spec.max_occurs}"
            if too_many else None)
    return SpecResult(**head, status="fail" if (failures or note) else "pass",
                      applicable=len(applicable), passed=len(applicable) - len(failures),
                      failures=failures, note=note)


def check(facet: Facet, e: dict) -> dict:
    """Prüft eine Facet an einem Objekt: present (gefunden), ok (Wert passt),
    found (was gefunden wurde) und satisfied (beides).
    """
    def out(present: bool, ok: bool, found: str | None) -> dict:
        return {"present": present, "ok": ok, "found": found, "satisfied": present and ok}

    if facet.kind == "entity":
        cls = (e.get("class") or "").upper()
        pre = (e.get("predefined") or "").upper()
        ok = ((facet.name is None or facet.name.test(cls))
              and (facet.predefined_type is None or facet.predefined_type.test(pre)))
        found = (f"{e.get('class')}, {e.get('predefined') or 'ohne PredefinedType'}"
                 if facet.predefined_type else e.get("class"))
        return out(True, ok, found)

    if facet.kind == "attribute":
        hits = [(k, v) for k, v in (e.get("attributes") or {}).items()
                if facet.name is not None and facet.name.test(k) and v not in ("", None)]
        return out(bool(hits),
                   bool(hits) and (facet.value is None or any(facet.value.test(v) for _, v in hits)),
                   ", ".join(f"{k} = {v}" for k, v in hits) or None)

    hits = []
    for set_name, props in (e.get("psets") or {}).items():
        if facet.property_set is not None and not facet.property_set.test(set_name):
            continue
        for name, value in props.items():
            if facet.base_name is not None and not facet.base_name.test(name):
                continue
            if value in ("", None):
                continue
            hits.append((name, value))
    return out(bool(hits),
               bool(hits) and (facet.value is None or any(facet.value.test(v) for _, v in hits)),
               ", ".join(f"{n} = {v}" for n, v in hits) or None)


def reason(req: Requirement, r: dict) -> str:
    """Der Satz, warum ein Objekt eine Requirement verletzt."""
    f = req.facet
    what = ("Entity" if f.kind == "entity"
            else f"Attribute {f.name.wanted if f.name else ''}" if f.kind == "attribute"
            else f"Property {f.property_set.wanted if f.property_set else ''}."
                 f"{f.base_name.wanted if f.base_name else ''}")
    if req.cardinality == "prohibited":
        return f"{what} ist vorhanden, darf es aber nicht sein"
    if not r["present"]:
        return f"{what} fehlt"
    want = ((f.value.wanted if f.value else None)
            or (f.predefined_type.wanted if f.predefined_type else None)
            or (f.name.wanted if f.name else None))
    return f"{what} ist {r['found'] or 'leer'}, erwartet {want or 'ein anderer Wert'}"


def result_markdown(result: IdsResult, model_name: str) -> str:
    """Das Ergebnis als Markdown-Prüfbericht."""
    lines = [f"# Prüfbericht {result.title}", "",
             f"Geprüft an: `{model_name}`, {result.entities} Objekte", "",
             f"{result.passed} von {result.total} Regeln erfüllt"
             + (f", {result.failed} verletzt" if result.failed else "")
             + (f", {result.untested} ungeprüft" if result.untested else ""), ""]
    mark = {"pass": "erfüllt", "fail": "verletzt", "untested": "ungeprüft"}
    for spec in result.specs:
        counts = "ungeprüft" if spec.status == "untested" else f"{spec.passed} von {spec.applicable}"
        lines.append(f"## {spec.name}: {mark[spec.status]} ({counts})")
        lines.append("")
        if spec.description:
            lines += [spec.description, ""]
        if spec.note:
            lines += [spec.note, ""]
        for bad in spec.failures:
            lines.append(f"- **{bad['name']}**: {bad['reason']}")
        if spec.failures:
            lines.append("")
    return "\n".join(lines)


# ── Speichern ─────────────────────────────────────────────────────────────

def result_to_json(result: IdsResult) -> dict:
    """Das Ergebnis als einfache Daten, damit ein Fenster es später wieder zeigen kann."""
    return asdict(result)


def result_from_json(data: dict) -> IdsResult:
    """Das Gegenstück zu result_to_json; unbekannte Felder werden übergangen."""
    specs = [SpecResult(**{k: v for k, v in s.items() if k in SpecResult.__dataclass_fields__})
             for s in data.get("specs", [])]
    rest = {k: v for k, v in data.items() if k in IdsResult.__dataclass_fields__ and k != "specs"}
    return IdsResult(specs=specs, **rest)


# ── Eine neue IDS ─────────────────────────────────────────────────────────

def new_ids_text(title: str, pset: str, key: str) -> str:
    """Der Text einer kleinen IDS als Ausgangspunkt, mit einer Regel: Jedes
    Schaltgerät trägt `key` im Property Set `pset` (die Bezeichnung, wie die
    Konventionen sie nennen).  parse_ids liest ihn."""
    rule = f"Jedes Schaltgerät trägt {pset}.{key}"
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<ids xmlns="http://standards.buildingsmart.org/IDS"
     xmlns:xs="http://www.w3.org/2001/XMLSchema"
     xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
     xsi:schemaLocation="http://standards.buildingsmart.org/IDS http://standards.buildingsmart.org/IDS/1.0/ids.xsd">
  <info>
    <title>{escape(title)}</title>
    <version>1.0</version>
    <date>{date.today().isoformat()}</date>
    <purpose>Modellprüfung</purpose>
  </info>
  <specifications>
    <specification name={quoteattr(rule)} ifcVersion="IFC4X3_ADD2">
      <applicability minOccurs="0" maxOccurs="unbounded">
        <entity>
          <name>
            <simpleValue>IFCSWITCHINGDEVICE</simpleValue>
          </name>
        </entity>
      </applicability>
      <requirements>
        <property dataType="IFCLABEL" cardinality="required">
          <propertySet>
            <simpleValue>{escape(pset)}</simpleValue>
          </propertySet>
          <baseName>
            <simpleValue>{escape(key)}</simpleValue>
          </baseName>
        </property>
      </requirements>
    </specification>
  </specifications>
</ids>
"""
