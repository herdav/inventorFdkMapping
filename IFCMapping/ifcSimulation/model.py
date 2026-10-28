"""
Das Modell, wie die Simulation es sieht: ein dict im Contract
ifcSimulation-model/1, einmal indexiert.

    model.elements[]     gid, name, type, fdk, class, predefined, switchable,
                         insulating
    model.ports[]        id, gid, name, el (gid des Elements), flow, systemType
    model.connections[]  a, b (Port-IDs), systemType
    model.feeds[]        Port-IDs
    model.defaultState   gid -> "open"
    model.groups[]       kind "sector" (originPorts, members, serves, colour),
                         "drive" (drives, members) oder "network" (members,
                         sectors)

Neben dem Graphen trägt ein Loaded, was der Graph nicht braucht, ein Fenster
aber schon: die Netze (Meshes), die flachen Entities für die IDS-Prüfung und
den Strukturbaum des IFC.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Mesh:
    """Die Dreiecke eines Elements, schon in Metern und Z nach oben, nicht
    indexiert: drei Eckpunkte pro Dreieck, eine Normale pro Eckpunkt."""
    positions: Any            # numpy float32, Form (n, 3)
    normals: Any              # numpy float32, Form (n, 3)


@dataclass
class Node:
    """Eine Zeile des Strukturbaums: das, worin das IFC zerfällt.

    kind    spatial   IfcProject, IfcSite, IfcBuilding, IfcBuildingStorey, ...
            assembly  IfcElementAssembly
            element   ein Element des Modells (hat eine gid in model.elements)
            port      IfcDistributionPort unter seinem Element
            system    IfcSystem mit seinen Mitgliedern als Kindern
            group     ein künstlicher Ordner («Systeme», «Ohne Zuordnung»), gid None
    """
    gid: str | None
    name: str
    label: str                                    # IFC-Klasse oder ein Hinweis
    kind: str
    children: list["Node"] = field(default_factory=list)

    def walk(self):
        """Dieser Knoten und alle darunter, in Baumreihenfolge."""
        yield self
        for child in self.children:
            yield from child.walk()


@dataclass
class Loaded:
    """Ein gelesenes Modell: der Graph plus, was nur ein Fenster braucht."""
    model: dict
    geometry: dict[str, Mesh] = field(default_factory=dict)   # gid -> Mesh
    entities: list[dict] | None = None                        # für die IDS-Prüfung
    warnings: list[str] = field(default_factory=list)
    source: str = ""
    structure: list[Node] = field(default_factory=list)       # der Baum, Wurzeln zuerst


def origin_ports(sector: dict) -> list[str]:
    """Die Ports, an denen ein Sektor geschaltet wird.  `originPorts` ist das Feld;
    eine ältere Datei trägt einen einzelnen `originPort`."""
    ports = sector.get("originPorts")
    if ports:
        return list(ports)
    single = sector.get("originPort")
    return [single] if single else []


def natural_key(name: str) -> tuple:
    """S_2 vor S_10."""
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
    """Das Modell einmal indexieren.  Alles andere arbeitet darauf."""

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
        """Der Sektor, zu dem gid gehört oder den es versorgt; None ausserhalb."""
        for s in self.sectors:
            if gid in (s.get("members") or []) or gid in (s.get("serves") or []):
                return s
        return None

    def drive_of(self, gid: str) -> dict | None:
        """Die Antriebsgruppe, die das Schaltgerät gid antreibt."""
        for d in self.drives:
            if d.get("drives") == gid:
                return d
        return None

    def switchable(self) -> list[dict]:
        return [e for e in self.model.get("elements", []) if e.get("switchable")]

    def resolve(self, gid: str | None) -> str | None:
        """Das Element, für das eine gid steht: es selbst oder der Besitzer eines Ports."""
        if not gid:
            return None
        if gid in self.elements:
            return gid
        return self.port_owner.get(gid)
