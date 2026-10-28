"""
Zweiwertige Erreichbarkeit über das Leistungsnetz.  LIVE / DEAD ist eine
Aussage über das Sektorkonzept, nicht über eine Arbeitsstelle; geerdet wird im
Feld mit Erdungsstangen, das ist bewusst nicht modelliert.  AUSSERHALB
markiert Elemente ohne Leistungsports (Masten, Fundamente, Ausleger).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ifcSimulation.graph import POWER, adjacency, is_open, reach
from ifcSimulation.model import Index, natural_key, origin_ports

LIVE = "LIVE"
DEAD = "DEAD"
OUTSIDE = "AUSSERHALB"
MAX_COMBINED = 12            # Schaltgeräte in einer Logiktabelle: 2^12 = 4096 Zeilen


@dataclass
class Simulation:
    """Das Ergebnis einer Simulation für einen Schaltzustand."""
    live: set[str] = field(default_factory=set)               # Port-IDs unter Spannung
    element_state: dict[str, str] = field(default_factory=dict)  # gid -> LIVE/DEAD/OUTSIDE
    sector_state: dict[str, str] = field(default_factory=dict)   # Sektor-gid -> LIVE/DEAD


def simulate(index: Index, state: dict[str, str]) -> Simulation:
    """Simuliert einen Schaltzustand: welche Ports, Elemente und Sektoren unter Spannung stehen."""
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

    # Ein Sektor steht genau dann unter Spannung, wenn einer seiner Ursprungsports
    # unter Spannung steht.  Diese Ports sind die Ziele von IfcRelAssignsToProduct,
    # einer pro Einspeisung, die eine Beziehung, auf der alles ruht.  Ein Mitglied
    # ohne eigene Leistungsports (ein weiteres Stück Fahrdraht) und der Perimeter,
    # den der Sektor versorgt, übernehmen den Zustand des Sektors; ein Mitglied mit
    # Ports (ein Schalter an der Sammelschiene) behält, was seine Ports sagen.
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
    """Welche einzelnen Schalter nehmen diesen Sektor ausser Spannung?"""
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
    """Jede Kombination von Stellungen der Schaltgeräte, für eine Logiktabelle:
    die Geräte in natürlicher Reihenfolge und ein Zustand pro Zeile in
    Zählreihenfolge, das erste Gerät die höchste Stelle, 0 offen und 1
    geschlossen.  Die erste Zeile hat alles offen, die letzte alles geschlossen.
    Ein isolierendes Element hat keine Stellung und keine Spalte.  Wirft
    ValueError über MAX_COMBINED Geräten."""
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
    """Die Zeile von combinations(), auf der ein Zustand steht."""
    number = 0
    for d in devices:
        number = number * 2 + (0 if is_open(state, d["gid"]) else 1)
    return number


def islands(index: Index) -> list[str]:
    """Was ist mit jedem Schalter geschlossen immer noch nicht von der Einspeisung
    erreichbar?  Diese Elemente hängen an nichts: ein Modellierfehler, kein Zustand."""
    sim = simulate(index, {})
    return [e["gid"] for e in index.model.get("elements", [])
            if sim.element_state.get(e["gid"]) == DEAD]
