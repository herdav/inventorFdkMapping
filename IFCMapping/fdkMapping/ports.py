"""
Step 4: ports and connections.  Exactly the ports plant.yaml mentions are
created, nested into their components and connected pairwise.  Two networks
are read: connections carry power, control carries the wiring from the
switchboard to the actuators.  Each port records which one it belongs to, so
the reachability search can stay inside the power network.

FlowDirection (R8): a connected port is SOURCEANDSINK, because at 15 kV
16,7 Hz power flows both ways and the feed direction is stated by
IfcRelAssignsToProduct, not by the port.  Only the free ends of the plant
carry a direction: a port in `feeds` is the SOURCE the plant is fed from,
a port in `ports` (the outgoing line of a supply bay that leaves the
drawing) is a SINK, so the switch keeps two terminals and ifcSimulation does not
mistake the loose end for a feed-in.
"""

from __future__ import annotations

from collections import defaultdict

from common.report import Report
from fdkMapping.config import resolve_designation
from fdkMapping.conventions import Conventions
from fdkMapping.ifc import new_entity

BOTH_WAYS = "SOURCEANDSINK"


def build_ports(f, by_designation, plant: dict, conv: Conventions, r: Report):
    ports: dict[str, object] = {}
    port_system: dict[str, str] = {}
    ports_per_component: dict[str, list] = defaultdict(list)
    resolved: dict[str, object] = {}     # plant name -> element, a piece when the plant names the family
    feeds = plant.get("feeds") or []
    networks = conv.network_map

    def component_for(component_name: str):
        if component_name not in resolved:
            element, actual = resolve_designation(by_designation, component_name)
            if element is not None and actual != component_name:
                r.note(f"'{component_name}' gibt es im Modell nur in Stücken, die Ports "
                       f"hängen an {actual}")
            resolved[component_name] = element
        return resolved[component_name]

    def port(key: str, system: str):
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

    # The free ends: where the plant is fed from, and where a line leaves it.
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
