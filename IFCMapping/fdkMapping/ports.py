"""
Schritt 4: Ports und Verbindungen.  Es entstehen genau die Ports, die
plant.yaml nennt, verschachtelt in ihre Bauteile und paarweise verbunden.
Zwei Netze werden gelesen: connections führen Leistung, control trägt die
Verdrahtung von der Schalttafel zu den Antrieben.  Jeder Port merkt sich, zu
welchem er gehört, damit die Erreichbarkeitssuche im Leistungsnetz bleiben kann.

FlowDirection (R8): Ein verbundener Port ist SOURCEANDSINK, weil bei 15 kV
16,7 Hz die Leistung in beide Richtungen fliesst und die Speiserichtung durch
IfcRelAssignsToProduct angegeben wird, nicht durch den Port.  Nur die freien
Enden der Anlage tragen eine Richtung: Ein Port in `feeds` ist die SOURCE, von
der die Anlage gespeist wird, ein Port in `ports` (der Abgang eines
Speisefelds, der die Zeichnung verlässt) ist ein SINK, so behält der Schalter
zwei Anschlüsse, und ifcSimulation hält das lose Ende nicht für eine Einspeisung.
"""

from __future__ import annotations

from collections import defaultdict

from common.report import Report
from fdkMapping.config import resolve_designation
from fdkMapping.conventions import Conventions
from fdkMapping.ifc import new_entity

BOTH_WAYS = "SOURCEANDSINK"


def build_ports(f, by_designation, plant: dict, conv: Conventions, r: Report):
    """Legt die Ports an, verbindet sie paarweise pro Netz und nestet sie in ihre
    Bauteile.  Gibt (ports, ports_per_component, port_system) zurück.
    """
    ports: dict[str, object] = {}
    port_system: dict[str, str] = {}
    ports_per_component: dict[str, list] = defaultdict(list)
    resolved: dict[str, object] = {}     # Anlagenname -> Element; ein Stück, wenn die Anlage die Familie nennt
    feeds = plant.get("feeds") or []
    networks = conv.network_map

    def component_for(component_name: str):
        """Das Element zu einem Anlagennamen, einmal aufgelöst und gemerkt."""
        if component_name not in resolved:
            element, actual = resolve_designation(by_designation, component_name)
            if element is not None and actual != component_name:
                r.note(f"'{component_name}' gibt es im Modell nur in Stücken, die Ports "
                       f"hängen an {actual}")
            resolved[component_name] = element
        return resolved[component_name]

    def port(key: str, system: str):
        """Der Port zu einem Schlüssel «Bauteil.Port», beim ersten Mal angelegt."""
        if key in ports:
            if port_system[key] != system:
                r.warn(f"Port '{key}' steht in zwei Netzen "
                       f"({port_system[key]} und {system}), das erste gilt")
            return ports[key]
        component_name, _, port_name = key.partition(".")
        component = component_for(component_name)
        if component is None:
            r.error(f"plant.yaml nennt '{key}', aber '{component_name}' gibt "
                    f"es im Modell nicht")
            return None
        entity = new_entity(f, "IfcDistributionPort",
                            Name=port_name or "P",
                            FlowDirection=BOTH_WAYS,
                            PredefinedType=conv.port_predefined_type,
                            SystemType=system)
        ports[key] = entity
        port_system[key] = system
        ports_per_component[component_name].append(entity)
        return entity

    pairs = 0
    for section, system in networks.items():
        for source_key, sink_key in (plant.get(section) or []):
            source_port = port(source_key, system)
            sink_port = port(sink_key, system)
            if source_port is None or sink_port is None:
                continue
            new_entity(f, "IfcRelConnectsPorts",
                       RelatingPort=source_port, RelatedPort=sink_port)
            pairs += 1

    # Die freien Enden: wo die Anlage gespeist wird und wo eine Leitung sie verlässt.
    for feed_key in feeds:
        entity = port(feed_key, conv.power)
        if entity is not None:
            entity.FlowDirection = "SOURCE"
    for loose_key in plant.get("ports") or []:
        entity = port(loose_key, conv.power)
        if entity is not None:
            entity.FlowDirection = "SINK"

    for component_name, port_list in ports_per_component.items():
        component = resolved.get(component_name)
        if component is not None:
            new_entity(f, "IfcRelNests",
                       RelatingObject=component, RelatedObjects=port_list)

    control = sum(1 for s in port_system.values() if s != conv.power)
    r.step(f"{len(ports)} Ports an {len(ports_per_component)} Bauteilen, "
           f"{pairs} Portverbindungen, davon {control} Ports im Steuernetz; "
           f"{len(feeds)} Einspeisung(en) als SOURCE, alles Verbundene SOURCEANDSINK")
    return ports, ports_per_component, port_system
