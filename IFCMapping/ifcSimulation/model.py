"""
The model as the simulation sees it: a dict in the ifcSimulation-model/1 contract,
indexed once.

    model.elements[]     gid, name, type, fdk, class, predefined, switchable,
                         insulating
    model.ports[]        id, gid, name, el (element gid), flow, systemType
    model.connections[]  a, b (port ids), systemType
    model.feeds[]        port ids
    model.defaultState   gid -> "open"
    model.groups[]       kind "sector" (originPorts, members, serves, colour),
                         "drive" (drives, members) or "network" (members,
                         sectors)

Next to the graph a Loaded carries what the graph does not need but a
window does: the meshes, the flat entities for the IDS check, and the
structure tree of the IFC.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Mesh:
    """One element's triangles, already in metres and Z-up, not indexed:
    three vertices per triangle, one normal per vertex."""
    positions: Any            # numpy float32, shape (n, 3)
    normals: Any              # numpy float32, shape (n, 3)


@dataclass
class Node:
    """One row of the structure tree: what the IFC decomposes into.

    kind    spatial   IfcProject, IfcSite, IfcBuilding, IfcBuildingStorey, ...
            assembly  IfcElementAssembly
            element   an element of the model (has a gid in model.elements)
            port      IfcDistributionPort under its element
            system    IfcSystem with its members as children
            group     a synthetic folder ("Systeme", "Ohne Zuordnung"), gid None
    """
    gid: str | None
    name: str
    label: str                                    # IFC class, or a hint
    kind: str
    children: list["Node"] = field(default_factory=list)

    def walk(self):
        yield self
        for child in self.children:
            yield from child.walk()


@dataclass
class Loaded:
    model: dict
    geometry: dict[str, Mesh] = field(default_factory=dict)   # gid -> Mesh
    entities: list[dict] | None = None                        # for the IDS check
    warnings: list[str] = field(default_factory=list)
    source: str = ""
    structure: list[Node] = field(default_factory=list)       # the tree, roots first


def origin_ports(sector: dict) -> list[str]:
    """The ports a sector is switched at.  `originPorts` is the field; an
    older file carries a single `originPort`."""
    ports = sector.get("originPorts")
    if ports:
        return list(ports)
    single = sector.get("originPort")
    return [single] if single else []


def natural_key(name: str) -> tuple:
    """S_2 before S_10."""
    parts: list[tuple[int, object]] = []
    number = ""
    for ch in str(name):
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


class Index:
    """Index the model once.  Everything else works on this."""

    def __init__(self, model: dict) -> None:
        self.model = model
        self.elements: dict[str, dict] = {e["gid"]: e for e in model.get("elements", [])}
        self.ports: dict[str, dict] = {p["id"]: p for p in model.get("ports", [])}
        self.ports_of: dict[str, list[dict]] = defaultdict(list)
        for p in model.get("ports", []):
            self.ports_of[p["el"]].append(p)
        self.port_owner: dict[str, str] = {p["gid"]: p["el"] for p in model.get("ports", [])
                                           if p.get("gid") and p.get("el")}
        self.groups: dict[str, dict] = {g["gid"]: g for g in model.get("groups", [])}
        self.sectors: list[dict] = [g for g in model.get("groups", []) if g.get("kind") == "sector"]
        self.drives: list[dict] = [g for g in model.get("groups", []) if g.get("kind") == "drive"]
        self.networks: list[dict] = [g for g in model.get("groups", []) if g.get("kind") == "network"]
        self.by_name: dict[str, dict] = {e["name"]: e for e in model.get("elements", [])}

    @property
    def name(self) -> str:
        return str((self.model.get("model") or {}).get("name") or "ohne Namen")

    def element_name(self, gid: str) -> str:
        el = self.elements.get(gid)
        return el["name"] if el else gid

    def sector_of(self, gid: str) -> dict | None:
        for s in self.sectors:
            if gid in (s.get("members") or []) or gid in (s.get("serves") or []):
                return s
        return None

    def drive_of(self, gid: str) -> dict | None:
        for d in self.drives:
            if d.get("drives") == gid:
                return d
        return None

    def switchable(self) -> list[dict]:
        return [e for e in self.model.get("elements", []) if e.get("switchable")]

    def resolve(self, gid: str | None) -> str | None:
        """The element a gid stands for: itself, or the owner of a port."""
        if not gid:
            return None
        if gid in self.elements:
            return gid
        return self.port_owner.get(gid)
