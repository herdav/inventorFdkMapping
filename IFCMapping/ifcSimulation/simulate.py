"""
Two-valued reachability over the power network.  LIVE / DEAD is a statement
about the sector concept, not about a work site; earthing happens in the
field with earthing rods and is deliberately not modelled.  AUSSERHALB marks
elements without power ports (masts, footings, brackets).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ifcSimulation.graph import POWER, adjacency, is_open, reach
from ifcSimulation.model import Index, natural_key, origin_ports

LIVE = "LIVE"
DEAD = "DEAD"
OUTSIDE = "AUSSERHALB"
MAX_COMBINED = 12            # switching devices in a logic table: 2^12 = 4096 rows


@dataclass
class Simulation:
    live: set[str] = field(default_factory=set)               # port ids
    element_state: dict[str, str] = field(default_factory=dict)  # gid -> LIVE/DEAD/OUTSIDE
    sector_state: dict[str, str] = field(default_factory=dict)   # sector gid -> LIVE/DEAD


def simulate(index: Index, state: dict[str, str]) -> Simulation:
    adj = adjacency(index, state, POWER)
    live = reach(adj, index.model.get("feeds", []))

    element_state: dict[str, str] = {}
    for el in index.model.get("elements", []):
        own = [p for p in index.ports_of.get(el["gid"], [])
               if (p.get("systemType") or POWER) == POWER]
        if not own:
            element_state[el["gid"]] = OUTSIDE
            continue
        element_state[el["gid"]] = LIVE if any(p["id"] in live for p in own) else DEAD

    # A sector is live exactly when one of its origin ports is live.  Those
    # ports are the IfcRelAssignsToProduct targets, one per feed, the one
    # relation the whole thing rests on.  A member without power ports of
    # its own (a further piece of the contact wire) and the perimeter the
    # sector serves take the sector's state; a member with ports (a switch
    # on the busbar) keeps what its ports say.
    sector_state: dict[str, str] = {}
    for s in index.sectors:
        on = any(p in live for p in origin_ports(s))
        sector_state[s["gid"]] = LIVE if on else DEAD
        for gid in s.get("members") or []:
            if element_state.get(gid, OUTSIDE) == OUTSIDE:
                element_state[gid] = LIVE if on else DEAD
        for gid in s.get("serves") or []:
            element_state[gid] = LIVE if on else DEAD

    return Simulation(live, element_state, sector_state)


def switches_feeding(index: Index, state: dict[str, str], sector_gid: str) -> list[str]:
    """Which single switches take this sector off tension?"""
    out = []
    for el in index.model.get("elements", []):
        if not el.get("switchable") or is_open(state, el["gid"]):
            continue
        probe = dict(state)
        probe[el["gid"]] = "open"
        if simulate(index, probe).sector_state.get(sector_gid) == DEAD:
            out.append(el["gid"])
    return out


def combinations(index: Index) -> tuple[list[dict], list[dict[str, str]]]:
    """Every combination of positions of the switching devices, for a logic
    table: the devices in natural order, and one state per row in counting
    order, the first device the highest digit, 0 open and 1 closed.  The
    first row has everything open, the last everything closed.  An
    insulating element has no position and no column.  Raises ValueError
    beyond MAX_COMBINED devices."""
    devices = sorted(index.switchable(), key=lambda d: natural_key(d["name"]))
    n = len(devices)
    if n > MAX_COMBINED:
        raise ValueError(f"{n} Schaltgeräte ergeben {2 ** n} Kombinationen; die Logiktabelle "
                         f"zeigt höchstens {MAX_COMBINED} Schaltgeräte.")
    states = [{d["gid"]: "closed" if (number >> (n - 1 - i)) & 1 else "open"
               for i, d in enumerate(devices)}
              for number in range(2 ** n)]
    return devices, states


def row_of(devices: list[dict], state: dict[str, str]) -> int:
    """The row of combinations() a state stands on."""
    number = 0
    for d in devices:
        number = number * 2 + (0 if is_open(state, d["gid"]) else 1)
    return number


def islands(index: Index) -> list[str]:
    """With every switch closed, what is still not reachable from the feed?
    Those elements hang on nothing: a modelling error, not a state."""
    sim = simulate(index, {})
    return [e["gid"] for e in index.model.get("elements", [])
            if sim.element_state.get(e["gid"]) == DEAD]
