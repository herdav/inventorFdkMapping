"""
Simulation: two-valued reachability over the port graph, the same rules as
railbim.simulate.  A switch or separator is an internal edge that exists
while it is closed; everything reachable from the feed ports is live.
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
    separators: dict[str, tuple[bool, bool]]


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
    separators = {}
    p1, p2 = conv.port_separator
    for sep in schema.separators:
        name = schema.separator_name(sep, org_only)
        separators[sep.id] = (f"{name}.{p1}" in live, f"{name}.{p2}" in live)
    return Simulation(live, sectors, switches, separators)


def islands(schema: Schema, org_only: bool = False) -> list[Sector]:
    """Sectors that stay dead even with every device closed: they hang on
    nothing, which is a drawing error, not a state."""
    all_closed = {name: CLOSED for name in wiring(schema, org_only).switchable}
    sim = simulate(schema, org_only, all_closed)
    return [sec for sec in schema.sectors if not sim.sectors[sec.id]]


def reset_states(schema: Schema) -> None:
    for sw in schema.switches:
        sw.state = CLOSED
    for sep in schema.separators:
        sep.state = schema.separator_default(sep)


def set_all_states(schema: Schema, state: str) -> None:
    for sw in schema.switches:
        sw.state = state
    for sep in schema.separators:
        sep.state = state
