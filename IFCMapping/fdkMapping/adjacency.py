"""
Adjazenz einer model.json: ihre connections[] als Kanten eines Portgraphen
(common.graph), einmal mit den Ports, wie sie heissen, einmal mit den
Bauteilen, zu denen sie gehören.  Der Weg durch ein Bauteil, von in nach out
eines geschlossenen Schalters, ist keine Verbindung und erscheint nicht;
ebenso wenig ein Bauteil, das keine Verbindung berührt.
"""

from __future__ import annotations

from common.graph import Adjacency, Edge, adjacency_of, networks_of


def edges_of(model: dict) -> dict[str, list[Edge]]:
    """Die Verbindungen als Kanten pro Ebene: "port" wie geschrieben, "element"
    mit jedem Port ersetzt durch das Bauteil, zu dem er gehört."""
    names = {e["gid"]: e["name"] for e in model.get("elements", [])}
    owner = {p["id"]: names.get(p.get("el")) for p in model.get("ports", [])}

    def part(port_id: str) -> str:
        """Das Bauteil eines Ports; unbekannt: der Teil der Port-ID vor dem Punkt."""
        return owner.get(port_id) or port_id.split(".")[0]

    ports = [(c["a"], c["b"], c.get("systemType") or "") for c in model.get("connections", [])]
    return {"element": [(part(a), part(b), n) for a, b, n in ports], "port": ports}


def systems_of(model: dict) -> list[str]:
    """Die Netze, die die Verbindungen nennen, die bekannten zuerst."""
    return networks_of(edges_of(model)["port"])


def adjacency(model: dict, level: str = "element", system: str | None = None,
              directed: bool = False) -> Adjacency:
    """Die Adjazenz eines Netzes (None: aller) auf der Ebene der Bauteile
    ("element") oder der Ports ("port")."""
    return adjacency_of(edges_of(model)[level], system, directed)
