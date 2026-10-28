"""
The port graph.  Two networks live in the same model, ELECTRICAL (power) and
CONTROL, and they must never touch: an edge is only ever drawn between ports
of the same systemType, including the internal edge inside a component.
"""

from __future__ import annotations

from collections import defaultdict

from ifcSimulation.model import Index

POWER = "ELECTRICAL"


def default_state(model: dict) -> dict[str, str]:
    """The switch positions the model ships with.  Anything unnamed is closed."""
    return dict(model.get("defaultState") or {})


def is_open(state: dict[str, str], gid: str) -> bool:
    return state.get(gid) == "open"


def adjacency(index: Index, state: dict[str, str],
              system_type: str = POWER) -> dict[str, set[str]]:
    """
    Adjacency for one network.  Nodes are port ids plus one synthetic node
    per element ("el:<gid>"), so a busbar with four ports has four edges
    instead of six.
    """
    adj: dict[str, set[str]] = defaultdict(set)

    def link(a: str, b: str) -> None:
        adj[a].add(b)
        adj[b].add(a)

    # external edges: the wiring from plant.yaml
    for c in index.model.get("connections", []):
        if (c.get("systemType") or POWER) != system_type:
            continue
        link(c["a"], c["b"])

    # internal edges: the component itself
    for gid, ports in index.ports_of.items():
        el = index.elements.get(gid)
        own = [p for p in ports if (p.get("systemType") or POWER) == system_type]
        if len(own) < 2:
            continue
        if el and (el.get("insulating") or el.get("predefined") == "INSULATOR"):
            continue                                    # never conducts, whatever a state says
        if el and el.get("switchable") and is_open(state, gid):
            continue                                    # open = edge missing
        for p in own:
            link(p["id"], "el:" + gid)

    return adj


def reach(adj: dict[str, set[str]], starts) -> set[str]:
    """Breadth-first search from a set of start nodes."""
    seen: set[str] = set()
    queue: list[str] = []
    for s in starts:
        if s in adj and s not in seen:
            seen.add(s)
            queue.append(s)
    i = 0
    while i < len(queue):
        for nxt in adj.get(queue[i], ()):
            if nxt in seen:
                continue
            seen.add(nxt)
            queue.append(nxt)
        i += 1
    return seen
