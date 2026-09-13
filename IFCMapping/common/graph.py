"""
graph — adjacency list and adjacency matrix of a set of edges, for the
windows that show a port graph: the schema of step 1, the model.json of
step 2.  Nothing here knows ports or parts; the packages turn their own
data into (a, b, network) edges, one list per level.
"""

from __future__ import annotations

from dataclasses import dataclass

LEVELS = {"element": "Bauteile", "port": "Ports"}
SINGULAR = {"element": "Bauteil", "port": "Port"}
NETWORK_WORDS = {"ELECTRICAL": "Leistung", "CONTROL": "Steuerung"}     # IfcDistributionSystemEnum

Edge = tuple[str, str, str]          # a (feeds) b, network; "" when there is only one


def natural(text: str) -> tuple:
    """S_2 before S_10."""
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
    nodes: list[str]                       # natural order
    neighbours: dict[str, list[str]]       # node -> the nodes it is joined to (it feeds, when directed)
    directed: bool

    def matrix(self) -> list[list[int]]:
        """1 where row node and column node are joined, rows and columns in
        the order of nodes."""
        position = {node: i for i, node in enumerate(self.nodes)}
        out = [[0] * len(self.nodes) for _ in self.nodes]
        for node, near in self.neighbours.items():
            for other in near:
                out[position[node]][position[other]] = 1
        return out

    def incoming(self) -> dict[str, list[str]]:
        """node -> the nodes joined to it: when directed, the ones that feed it."""
        out: dict[str, list[str]] = {node: [] for node in self.nodes}
        for node in self.nodes:
            for other in self.neighbours[node]:
                out[other].append(node)
        return {node: sorted(near, key=natural) for node, near in out.items()}

    def edge_count(self) -> int:
        total = sum(len(near) for near in self.neighbours.values())
        return total if self.directed else total // 2


def networks_of(edges: list[Edge]) -> list[str]:
    """The networks the edges name, the known ones first."""
    found = {network for _, _, network in edges if network}
    return [n for n in NETWORK_WORDS if n in found] + sorted(found - set(NETWORK_WORDS))


def adjacency_of(edges: list[Edge], network: str | None = None, directed: bool = False) -> Adjacency:
    """The adjacency of one network (None: all of them).  Undirected unless
    `directed`: then an edge runs from its first node to its second.  A
    loop on one node is left out, and so is a node without an edge."""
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
