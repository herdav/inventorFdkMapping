"""
Two-valued reachability over the power network.  LIVE / DEAD is a statement
about the sector concept, not about a work site; earthing happens in the
field with earthing rods and is deliberately not modelled.  AUSSERHALB marks
elements without power ports (masts, footings, brackets).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from railbim.graph import POWER, adjacency, is_open, reach
from railbim.model import Index, origin_ports

LIVE = "LIVE"
DEAD = "DEAD"
OUTSIDE = "AUSSERHALB"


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


def islands(index: Index) -> list[str]:
    """With every switch closed, what is still not reachable from the feed?
    Those elements hang on nothing: a modelling error, not a state."""
    sim = simulate(index, {})
    return [e["gid"] for e in index.model.get("elements", [])
            if sim.element_state.get(e["gid"]) == DEAD]
