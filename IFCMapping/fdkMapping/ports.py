"""
Step 4: ports and connections.  Exactly the ports plant.yaml mentions are
created, nested into their components and connected pairwise.  Two networks
are read: connections carry power, control carries the wiring from the
switchboard to the actuators.  Each port records which one it belongs to, so
the reachability search can stay inside the power network.
"""

from __future__ import annotations

from collections import defaultdict

from common.report import Report
from fdkMapping.conventions import Conventions
from fdkMapping.ifc import new_entity


def build_ports(f, by_designation, plant: dict, conv: Conventions, r: Report):
    ports: dict[str, object] = {}
    port_system: dict[str, str] = {}
    ports_per_component: dict[str, list] = defaultdict(list)
    feeds = plant.get("feeds") or []
    networks = conv.network_map

    sources = set(feeds)
    for section in networks:
        sources |= {pair[0] for pair in (plant.get(section) or [])}

    def port(key: str, system: str):
        if key in ports:
            if port_system[key] != system:
                r.warn(f"Port '{key}' steht in zwei Netzen "
                       f"({port_system[key]} und {system}), das erste gilt")
            return ports[key]
        component_name, _, port_name = key.partition(".")
        component = by_designation.get(component_name)
        if component is None:
            r.error(f"plant.yaml nennt '{key}', aber '{component_name}' gibt "
                    f"es im Modell nicht")
            return None
        entity = new_entity(f, "IfcDistributionPort",
                            Name=port_name or "P",
                            FlowDirection=("SOURCE" if key in sources
                                           else "SINK"),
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

    for feed_key in feeds:
        port(feed_key, conv.power)

    for component_name, port_list in ports_per_component.items():
        component = by_designation.get(component_name)
        if component is not None:
            new_entity(f, "IfcRelNests",
                       RelatingObject=component, RelatedObjects=port_list)

    control = sum(1 for s in port_system.values() if s != conv.power)
    r.step(f"{len(ports)} Ports an {len(ports_per_component)} Bauteilen, "
           f"{pairs} Portverbindungen, davon {control} Ports im Steuernetz")
    return ports, ports_per_component, port_system
