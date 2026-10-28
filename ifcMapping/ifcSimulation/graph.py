"""
Der Portgraph.  Im selben Modell leben zwei Netze, ELECTRICAL (Leistung) und
CONTROL, und sie dürfen sich nie berühren: Eine Kante verbindet immer nur Ports
desselben systemType, auch die interne Kante innerhalb eines Bauteils.
"""

from __future__ import annotations

from collections import defaultdict

from ifcSimulation.model import Index

POWER = "ELECTRICAL"


def default_state(model: dict) -> dict[str, str]:
    """Die Schalterstellungen, die das Modell mitbringt.  Was fehlt, ist geschlossen."""
    return dict(model.get("defaultState") or {})


def is_open(state: dict[str, str], gid: str) -> bool:
    """True, wenn der Schalter gid in diesem Zustand offen ist."""
    return state.get(gid) == "open"


def adjacency(index: Index, state: dict[str, str],
              system_type: str = POWER) -> dict[str, set[str]]:
    """
    Adjazenz für ein Netz.  Knoten sind die Port-IDs plus ein künstlicher Knoten
    pro Element («el:<gid>»), so hat eine Sammelschiene mit vier Ports vier Kanten
    statt sechs.
    """
    adj: dict[str, set[str]] = defaultdict(set)

    def link(a: str, b: str) -> None:
        adj[a].add(b)
        adj[b].add(a)

    # externe Kanten: die Verdrahtung aus plant.yaml
    for c in index.model.get("connections", []):
        if (c.get("systemType") or POWER) != system_type:
            continue
        link(c["a"], c["b"])

    # interne Kanten: das Bauteil selbst
    for gid, ports in index.ports_of.items():
        el = index.elements.get(gid)
        own = [p for p in ports if (p.get("systemType") or POWER) == system_type]
        if len(own) < 2:
            continue
        if el and (el.get("insulating") or el.get("predefined") == "INSULATOR"):
            continue                                    # leitet nie, egal was ein Zustand sagt
        if el and el.get("switchable") and is_open(state, gid):
            continue                                    # offen = Kante fehlt
        for p in own:
            link(p["id"], "el:" + gid)

    return adj


def reach(adj: dict[str, set[str]], starts) -> set[str]:
    """Breitensuche ab einer Menge von Startknoten."""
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
