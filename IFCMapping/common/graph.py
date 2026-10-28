"""
graph — Adjazenzliste und Adjazenzmatrix einer Kantenmenge, für die Fenster,
die einen Portgraphen zeigen: das Schema von Schritt 1, die model.json von
Schritt 2.  Nichts hier kennt Ports oder Bauteile; die Pakete machen aus
ihren eigenen Daten Kanten (a, b, Netz), eine Liste pro Ebene.
"""

from __future__ import annotations

from dataclasses import dataclass

LEVELS = {"element": "Bauteile", "port": "Ports"}
SINGULAR = {"element": "Bauteil", "port": "Port"}
NETWORK_WORDS = {"ELECTRICAL": "Leistung", "CONTROL": "Steuerung"}     # IfcDistributionSystemEnum

Edge = tuple[str, str, str]          # a (speist) b, Netz; "", wenn es nur eines gibt


def natural(text: str) -> tuple:
    """S_2 vor S_10."""
    parts: list[tuple[int, object]] = []
    number = ""
    for ch in str(text):
        if ch.isdigit():
            number += ch
        else:
            if number:
                parts.append((1, int(number)))
                number = ""
            parts.append((0, ch.lower()))
    if number:
        parts.append((1, int(number)))
    return tuple(parts)


@dataclass
class Adjacency:
    """Knoten und Nachbarn eines Graphen, gerichtet oder nicht."""
    nodes: list[str]                       # natürliche Reihenfolge
    neighbours: dict[str, list[str]]       # Knoten -> die Knoten, mit denen er verbunden ist (die er speist, wenn gerichtet)
    directed: bool

    def matrix(self) -> list[list[int]]:
        """1, wo Zeilenknoten und Spaltenknoten verbunden sind, Zeilen und Spalten in
        der Reihenfolge der Knoten."""
        position = {node: i for i, node in enumerate(self.nodes)}
        out = [[0] * len(self.nodes) for _ in self.nodes]
        for node, near in self.neighbours.items():
            for other in near:
                out[position[node]][position[other]] = 1
        return out

    def incoming(self) -> dict[str, list[str]]:
        """Knoten -> die mit ihm verbundenen Knoten: gerichtet die, die ihn speisen."""
        out: dict[str, list[str]] = {node: [] for node in self.nodes}
        for node in self.nodes:
            for other in self.neighbours[node]:
                out[other].append(node)
        return {node: sorted(near, key=natural) for node, near in out.items()}

    def edge_count(self) -> int:
        """Die Zahl der Kanten; ungerichtet zählt jede Kante einmal."""
        total = sum(len(near) for near in self.neighbours.values())
        return total if self.directed else total // 2


def networks_of(edges: list[Edge]) -> list[str]:
    """Die Netze, die die Kanten nennen, die bekannten zuerst."""
    found = {network for _, _, network in edges if network}
    return [n for n in NETWORK_WORDS if n in found] + sorted(found - set(NETWORK_WORDS))


def adjacency_of(edges: list[Edge], network: str | None = None, directed: bool = False) -> Adjacency:
    """Die Adjazenz eines Netzes (None: aller).  Ungerichtet, ausser `directed`:
    dann läuft eine Kante von ihrem ersten zu ihrem zweiten Knoten.  Eine
    Schleife auf einem Knoten fällt weg, ebenso ein Knoten ohne Kante."""
    pairs: set[tuple[str, str]] = set()
    for a, b, n in edges:
        if network and n != network:
            continue
        if a == b:
            continue
        pairs.add((a, b))
        if not directed:
            pairs.add((b, a))
    nodes = sorted({node for pair in pairs for node in pair}, key=natural)
    neighbours = {node: sorted((b for a, b in pairs if a == node), key=natural) for node in nodes}
    return Adjacency(nodes, neighbours, directed)
