"""
Simulation: two-valued reachability over the port graph, the same rules as
ifcSimulation.simulate.  A switch is an internal edge that exists while it is
closed; a separator has no internal edge at all, it never conducts;
everything reachable from the feed ports is live.
"""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass

from dxfSchema.model import CLOSED, OPEN, Schema, Sector
from dxfSchema.wiring import wiring


@dataclass
class Simulation:
    live_ports: set[str]
    sectors: dict[str, bool]          # sector id -> live
    switches: dict[str, bool]         # switch id -> out terminal live
    busbars: dict[str, bool]          # busbar name -> live


def simulate(schema: Schema, org_only: bool = False,
             states: dict[str, str] | None = None) -> Simulation:
    conv = schema.conv
    w = wiring(schema, org_only)
    neighbours: dict[str, set[str]] = defaultdict(set)
    for _, pairs in w.groups:
        for a, b, _ in pairs:
            neighbours[a].add(b)
            neighbours[b].add(a)
    for element, ports in w.ports_of.items():
        if element in w.insulating:
            continue
        state = (states or {}).get(element, w.switchable.get(element, CLOSED))
        if element in w.switchable and state == OPEN:
            continue
        for other in ports[1:]:
            neighbours[ports[0]].add(other)
            neighbours[other].add(ports[0])

    live: set[str] = set()
    queue = deque(p for p, _ in w.feeds)
    while queue:
        key = queue.popleft()
        if key in live:
            continue
        live.add(key)
        queue.extend(neighbours[key] - live)

    sectors = {}
    for sec in schema.sectors:
        key = schema.sector_key(sec, org_only)
        sectors[sec.id] = any(p in live for p in w.ports_of.get(conv.wire(key), ()))
    switches = {sw.id: f"{schema.switch_name(sw, org_only)}.{conv.port_switch_out}" in live
                for sw in schema.switches}
    busbars = {name: any(p in live for p in w.ports_of.get(name, ()))
               for name in schema.busbar_names()}
    return Simulation(live, sectors, switches, busbars)


def islands(schema: Schema, org_only: bool = False) -> list[Sector]:
    """Sectors that stay dead even with every device closed: they hang on
    nothing, which is a drawing error, not a state."""
    all_closed = {name: CLOSED for name in wiring(schema, org_only).switchable}
    sim = simulate(schema, org_only, all_closed)
    return [sec for sec in schema.sectors if not sim.sectors[sec.id]]


def reset_states(schema: Schema) -> None:
    for sw in schema.switches:
        sw.state = CLOSED


def set_all_states(schema: Schema, state: str) -> None:
    for sw in schema.switches:
        sw.state = state
