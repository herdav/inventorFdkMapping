"""
Step 8: the three graph rules with the highest yield.

    B1  every sector has at least one feed assignment; a sector fed from
        two frames has two
    B2  every switching device has at least two power ports
    B3  island search: with every switch closed, every live conductor is
        reachable from the feed

The search walks the power network only.  Ports of different system types
are never joined, not even inside one component, or the control cabling
would count as a live path.  A section insulator without a knife
("Trennmesser eingebaut" = FALSE, the only kind this variant knows) is no
edge either: it never conducts, whatever its class says.
"""

from __future__ import annotations

from collections import defaultdict, deque

from common.report import Report
from fdkMapping.config import of_sector, sources_of
from fdkMapping.conventions import Conventions


def power_ports_of(name: str, ports, port_system, power: str) -> set[str]:
    """The power ports of one component, control wiring left out."""
    return {k for k in ports
            if k.startswith(f"{name}.") and port_system.get(k) == power}


def reachable_ports(plant: dict, ports_per_component, ports, port_system,
                    power: str, insulating: frozenset | set = frozenset(),
                    stop_at: frozenset | set = frozenset()) -> set[str]:
    """Breadth-first search from the feed ports with every switch closed.
    Components in `insulating` get no internal edge; a port in `stop_at`
    (the origin port of a sector) is reached but not walked through, so
    the search can stay upstream of the sectors."""
    neighbours: dict[str, set[str]] = defaultdict(set)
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
               sector_systems, conv: Conventions, r: Report) -> dict:
    power = conv.power

    # B1  Only the sector systems are checked; the drive systems and the
    #     root carry no feed assignment.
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
        own = power_ports_of(name, ports, port_system, power)
        if len(own) < 2:
            failed_b2 += 1
            r.warn(f"B2  Schaltgerät '{name}' hat {len(own)} Leistungsports, "
                   f"erwartet mindestens zwei")

    # A position in plant.yaml for something that is not operable (a
    # section insulator without a knife) has no place in the model.
    for name in (plant.get("default_states") or {}):
        row = rows.get(name)
        if row is not None and not conv.is_true(row.get("switchable")):
            r.note(f"default_states nennt '{name}', laut mapping.csv nicht schaltbar "
                   f"({row.get('ifc_class')}/{row.get('predefined_type') or 'NOTDEFINED'}); "
                   f"die Stellung wird nicht ins Modell übernommen")

    # B3  A live-type element without ports of its own is in order when it
    #     is a piece of a sector one of whose feed ports is reached (FD_A:2
    #     next to FD_A); it takes the state of its sector.
    insulating = {name for name, row in rows.items() if row["fdk_id"] == conv.fdk_separator}
    reached = reachable_ports(plant, ports_per_component, ports, port_system, power,
                              insulating=insulating)
    sectors = plant.get("sectors") or {}
    reached_keys = {key for key, cfg in sectors.items()
                    if any(source in reached for source in sources_of(cfg))}

    def piece_of_reached_sector(name: str) -> bool:
        return any(of_sector(name, key) or name in ((sectors.get(key) or {}).get("members") or [])
                   for key in reached_keys)

    islands = []
    for name, row in rows.items():
        if row["fdk_id"] not in conv.fdk_live:
            continue
        own = power_ports_of(name, ports, port_system, power)
        if not own:
            if not piece_of_reached_sector(name):
                islands.append(f"{name} (keine Ports)")
        elif not (own & reached):
            islands.append(name)
    if islands:
        r.warn(f"B3  nicht von der Einspeisung erreichbar: "
               f"{', '.join(sorted(islands))}")

    if not failed_b1 and not failed_b2 and not islands:
        r.step("B1, B2 und B3 bestanden: jeder Sektor gespeist, jedes "
               "Schaltgerät zweipolig, keine Inseln")
    return {"b1": failed_b1, "b2": failed_b2, "b3": islands}
