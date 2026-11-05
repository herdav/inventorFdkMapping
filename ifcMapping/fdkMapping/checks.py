"""
Schritt 9: die vier Graphregeln.

    B1  jeder Sektor hat mindestens eine Speisezuweisung; ein Sektor, der von
        zwei Gerüsten gespeist wird, hat zwei
    B2  jedes Schaltgerät hat mindestens zwei Leistungsports
    B3  Inselsuche: Mit jedem Schalter geschlossen ist jeder spannungsführende
        Leiter von der Einspeisung aus erreichbar
    B4  jeder Leiter (Fahrdraht, Sammelschiene) ist Mitglied genau eines
        Sektors; die Speiseleitung liegt oberhalb der Sektoren und zählt nicht

Die Ports zählen am Teil, an dem sie hängen: plant.yaml spricht von FD_Blau,
das Modell hat oft nur FD_Blau:1 (common.names), und build_ports hängt die
Ports an dieses Stück.  So hat auch ein gezählter Leiter oder Schalter seine
eigenen Ports, statt nur als Stück seines Sektors zu gelten.

Die Suche geht nur über das Leistungsnetz.  Ports verschiedener SystemTypes
werden nie verbunden, auch nicht innerhalb eines Bauteils, sonst zählte die
Steuerverkabelung als Spannungsweg.  Ein Streckentrenner ohne Messer
(«Trennmesser eingebaut» = FALSE, die einzige Art, die diese Variante kennt)
ist ebenfalls keine Kante: Er leitet nie, egal was seine Klasse sagt.
"""

from __future__ import annotations

from collections import defaultdict, deque

from common.names import known_as
from common.report import Report
from fdkMapping.config import of_sector, sources_of
from fdkMapping.conventions import Conventions


def power_ports_of(name: str, ports, port_system, power: str) -> set[str]:
    """Die Leistungsports eines Bauteils, ohne Steuerverdrahtung."""
    return {k for k in ports
            if k.startswith(f"{name}.") and port_system.get(k) == power}


def ports_of_elements(ports, port_system, power: str, names) -> dict[str, set[str]]:
    """Die Leistungsports je Element des Modells: ein Port «FD_Blau.feed» bei
    dem Teil, für das FD_Blau steht (FD_Blau:1), wie build_ports ihn anhängt."""
    names = list(names)
    owned: dict[str, set[str]] = defaultdict(set)
    for key in ports:
        if port_system.get(key) != power:
            continue
        actual = known_as(key.partition(".")[0], names)
        if actual is not None:
            owned[actual].add(key)
    return owned


def reachable_ports(plant: dict, ports_per_component, ports, port_system,
                    power: str, insulating: frozenset | set = frozenset(),
                    stop_at: frozenset | set = frozenset()) -> set[str]:
    """Breitensuche ab den Einspeiseports mit jedem Schalter geschlossen.
    Bauteile in `insulating` bekommen keine interne Kante; ein Port in `stop_at`
    (der Ursprungsport eines Sektors) wird erreicht, aber nicht durchlaufen, so
    kann die Suche oberhalb der Sektoren bleiben."""
    neighbours: dict[str, set[str]] = defaultdict(set)
    # Externe Kanten aus der Verdrahtung, interne Kanten durch jedes leitende Bauteil
    for source_key, sink_key in (plant.get("connections") or []):
        neighbours[source_key].add(sink_key)
        neighbours[sink_key].add(source_key)

    for component_name in ports_per_component:
        if component_name in insulating:
            continue
        keys = sorted(power_ports_of(component_name, ports, port_system, power))
        for other in keys[1:]:
            neighbours[keys[0]].add(other)
            neighbours[other].add(keys[0])

    reached: set[str] = set()
    queue = deque(plant.get("feeds") or [])
    while queue:
        key = queue.popleft()
        if key in reached:
            continue
        reached.add(key)
        if key in stop_at:
            continue
        queue.extend(neighbours[key] - reached)
    return reached


def run_checks(f, rows, plant: dict, ports, ports_per_component, port_system,
               sector_systems, conv: Conventions, r: Report, elements: dict) -> dict:
    """Prüft B1 bis B4, schreibt Warnungen in den Bericht und gibt die Fehlerzahlen
    zurück.  elements ist das Element zu jeder Bezeichnung (by_designation)."""
    power = conv.power
    owned = ports_of_elements(ports, port_system, power, rows)

    # B1  Nur die Sektorsysteme werden geprüft; die Antriebssysteme und die
    #     Wurzel tragen keine Speisezuweisung.
    assignments = f.by_type("IfcRelAssignsToProduct")
    failed_b1 = 0
    for system in sector_systems.values():
        count = sum(1 for rel in assignments if system in rel.RelatedObjects)
        if count < 1:
            failed_b1 += 1
            r.warn(f"B1  '{system.Name}': keine Speisezuweisung, erwartet "
                   f"mindestens eine")

    # B2
    failed_b2 = 0
    for name, row in rows.items():
        if not conv.is_true(row.get("switchable")):
            continue
        own = owned.get(name, set())
        if len(own) < 2:
            failed_b2 += 1
            r.warn(f"B2  Schaltgerät '{name}' hat {len(own)} "
                   f"{'Leistungsport' if len(own) == 1 else 'Leistungsports'}, erwartet mindestens zwei")

    # Eine Stellung in plant.yaml für etwas, das nicht schaltbar ist (ein
    # Streckentrenner ohne Messer), hat im Modell keinen Platz.
    for name in (plant.get("default_states") or {}):
        row = rows.get(name)
        if row is not None and not conv.is_true(row.get("switchable")):
            r.note(f"default_states nennt '{name}', laut mapping.csv nicht schaltbar "
                   f"({row.get('ifc_class')}/{row.get('predefined_type') or 'NOTDEFINED'}); "
                   f"die Stellung wird nicht ins Modell übernommen")

    # B3  Ein spannungsführendes Element ohne eigene Ports ist in Ordnung, wenn
    #     es ein Stück eines Sektors ist, von dem ein Einspeiseport erreicht wird
    #     (FD_A:2 neben FD_A); es übernimmt den Zustand seines Sektors.
    # Die Suche kennt die Namen von plant.yaml; ein gezählter Trenner (ST_A-B:1) isoliert ebenso
    separators = {name for name, row in rows.items() if row["fdk_id"] == conv.fdk_separator}
    insulating = {component for component in ports_per_component
                  if known_as(component, rows) in separators}
    reached = reachable_ports(plant, ports_per_component, ports, port_system, power,
                              insulating=insulating)
    sectors = plant.get("sectors") or {}
    reached_keys = {key for key, cfg in sectors.items()
                    if any(source in reached for source in sources_of(cfg))}

    def piece_of_reached_sector(name: str) -> bool:
        """True, wenn name zu einem Sektor gehört, dessen Einspeisung erreicht wird."""
        return any(of_sector(name, key) or name in ((sectors.get(key) or {}).get("members") or [])
                   for key in reached_keys)

    islands = []
    for name, row in rows.items():
        if row["fdk_id"] not in conv.fdk_live:
            continue
        own = owned.get(name, set())
        if not own:
            if not piece_of_reached_sector(name):
                islands.append(f"{name} (keine Ports)")
        elif not (own & reached):
            islands.append(name)
    if islands:
        r.warn(f"B3  nicht von der Einspeisung erreichbar: "
               f"{', '.join(sorted(islands))}")

    # B4  Leiter sind die spannungsführenden Teile, die weder schalten noch
    #     trennen noch speisen: Fahrdraht und Sammelschiene
    key_of = {system.id(): key for key, system in sector_systems.items()}
    sectors_of: dict[int, list[str]] = defaultdict(list)
    for rel in f.by_type("IfcRelAssignsToGroup"):
        key = key_of.get(rel.RelatingGroup.id())
        if key is not None:
            for member in rel.RelatedObjects:
                sectors_of[member.id()].append(key)
    shared = []
    for name, row in rows.items():
        if (row["fdk_id"] not in conv.fdk_live or row["fdk_id"] == conv.fdk_separator
                or row["fdk_id"] in conv.fdk_feed_types or conv.is_true(row.get("switchable"))):
            continue
        element = elements.get(name)
        keys = sorted(set(sectors_of.get(element.id(), []))) if element is not None else []
        if len(keys) != 1:
            shared.append(f"{name} ({', '.join(keys) if keys else 'in keinem'})")
    if shared:
        r.warn(f"B4  nicht in genau einem Sektor: {', '.join(sorted(shared))}")

    if not failed_b1 and not failed_b2 and not islands and not shared:
        r.step("B1 bis B4 bestanden: jeder Sektor gespeist, jedes Schaltgerät "
               "zweipolig, keine Inseln, jeder Leiter in genau einem Sektor")
    return {"b1": failed_b1, "b2": failed_b2, "b3": islands, "b4": shared}
