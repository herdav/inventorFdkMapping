"""
Adjacency of a model.json: its connections[] as the edges of a port graph
(common.graph), of the ports as they are named and of the parts they
belong to.  The path through a part, from in to out of a closed switch, is
not a connection and does not appear; neither does a part that touches no
connection.
"""

from __future__ import annotations

from common.graph import Adjacency, Edge, adjacency_of, networks_of


def edges_of(model: dict) -> dict[str, list[Edge]]:
    """The connections as edges per level: "port" as written, "element"
    with each port replaced by the part it belongs to."""
    names = {e["gid"]: e["name"] for e in model.get("elements", [])}
    owner = {p["id"]: names.get(p.get("el")) for p in model.get("ports", [])}

    def part(port_id: str) -> str:
        return owner.get(port_id) or port_id.split(".")[0]

    ports = [(c["a"], c["b"], c.get("systemType") or "") for c in model.get("connections", [])]
    return {"element": [(part(a), part(b), n) for a, b, n in ports], "port": ports}


def systems_of(model: dict) -> list[str]:
    """The networks the connections name, the known ones first."""
    return networks_of(edges_of(model)["port"])


def adjacency(model: dict, level: str = "element", system: str | None = None,
              directed: bool = False) -> Adjacency:
    """The adjacency of one network (None: all of them) at the level of
    parts ("element") or ports ("port")."""
    return adjacency_of(edges_of(model)[level], system, directed)
