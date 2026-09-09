"""
Wiring: the port graph, shared by the simulation and plant.yaml.  The port
names are exactly those fdkMapping writes into the IFC, so the schema window
checks the very network that ends up in the model.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from dxfSchema.fields import Field
from dxfSchema.model import ROLE_BAY, ROLE_FEED, Schema, Switch


@dataclass
class Wiring:
    feeds: list[tuple[str, str]]                      # (port, comment)
    groups: list[tuple[str, list[tuple[str, str, str]]]]   # (title, [(a, b, comment)])
    default_states: list[tuple[str, str, str]]        # (element, state, comment)
    sectors: list[dict]
    ports_of: dict[str, list[str]]
    switchable: dict[str, str]                        # element -> state


def source_word(f: Field) -> str:
    return {"edit": "edit", "assumed": "org, vermutet",
            "org": "org", "missing": "offen"}[f.source]


def busbar_port(schema: Schema, sw: Switch, feeds_count: int, org_only=False) -> str:
    conv = schema.conv
    name = schema.switch_name(sw, org_only)
    if schema.switch_role(sw, org_only) == ROLE_FEED:
        port = conv.port_busbar_in if feeds_count == 1 \
            else f"{conv.port_busbar_in}_{name.lower()}"
        return f"{conv.busbar}.{port}"
    digits = name.rsplit("_", 1)[-1]
    port = conv.port_busbar_out.format(n=digits if digits.isdigit()
                                       else "_" + name.lower())
    return f"{conv.busbar}.{port}"


def wiring(schema: Schema, org_only: bool = False) -> Wiring:
    conv = schema.conv
    ports_of: dict[str, list[str]] = defaultdict(list)
    switchable: dict[str, str] = {}

    def port(key: str) -> str:
        element = key.split(".", 1)[0]
        if key not in ports_of[element]:
            ports_of[element].append(key)
        return key

    feed_switches = schema.feed_switches(org_only)
    feeds = []
    for sw in feed_switches:
        name = schema.switch_name(sw, org_only)
        feeds.append((port(f"{name}.{conv.port_switch_in}"),
                      source_word(sw.role) + ": " + sw.role.note))
        switchable[name] = sw.state

    groups = []
    onto_bus = []
    for sw in feed_switches:
        name = schema.switch_name(sw, org_only)
        onto_bus.append((port(f"{name}.{conv.port_switch_out}"),
                         port(busbar_port(schema, sw, len(feed_switches), org_only)),
                         source_word(sw.role)))
    if onto_bus:
        groups.append(("Speisefeld auf die Sammelschiene", onto_bus))

    bays = [sw for sw in schema.switches if schema.switch_role(sw, org_only) == ROLE_BAY]
    from_bus = []
    for sw in bays:
        name = schema.switch_name(sw, org_only)
        switchable[name] = sw.state
        from_bus.append((port(busbar_port(schema, sw, len(feed_switches), org_only)),
                         port(f"{name}.{conv.port_switch_in}"), source_word(sw.role)))
    if from_bus:
        groups.append(("Sammelschiene auf die Abgangsfelder", from_bus))

    to_wire = []
    for sw in bays:
        sec = schema.switch_feeds(sw, org_only)
        if sec is None:
            continue
        name = schema.switch_name(sw, org_only)
        key = schema.sector_key(sec, org_only)
        note = source_word(sw.feeds) + ': Layer "%s"' % sec.layer
        if sec.key.edited and not org_only:
            note += ", Schluessel %s edit" % key
        to_wire.append((port(f"{name}.{conv.port_switch_out}"),
                        port(f"{conv.wire(key)}.{conv.port_wire_feed}"), note))
    if to_wire:
        groups.append(("Abgangsfelder auf die Fahrdraehte", to_wire))

    default_states = []
    p1, p2 = conv.port_separator
    for sep in schema.separators:
        a, b = schema.separator_sides(sep, org_only)
        if a is None or b is None or a is b:
            continue
        name = schema.separator_name(sep, org_only)
        ka, kb = schema.sector_key(a, org_only), schema.sector_key(b, org_only)
        note = "%s / %s" % (source_word(sep.a), source_word(sep.b))
        groups.append((
            "Streckentrenner %s zwischen %s und %s" % (
                name, schema.sector_long_name(a, org_only),
                schema.sector_long_name(b, org_only)),
            [(port(f"{conv.wire(ka)}.{conv.port_wire_end}"), port(f"{name}.{p1}"), note),
             (port(f"{name}.{p2}"), port(f"{conv.wire(kb)}.{conv.port_wire_end}"), note)]))
        switchable[name] = sep.state
        default_states.append((name, schema.separator_default(sep, org_only),
                               source_word(sep.default_state) + ": " + sep.default_state.note))

    sectors = []
    for sec in schema.sectors:
        feeders = schema.fed_by(sec, org_only)
        key = schema.sector_key(sec, org_only)
        sectors.append({
            "id": sec.id,
            "key": key,
            "long_name": schema.sector_long_name(sec, org_only),
            "colour": schema.sector_colour(sec, org_only),
            "colour_note": sec.colour.note if not sec.colour.edited else "edit",
            "source": (schema.switch_name(feeders[0], org_only) + "." + conv.port_switch_out
                       if feeders else None),
            "key_source": source_word(sec.key),
            "layer": sec.layer,
        })
        port(f"{conv.wire(key)}.{conv.port_wire_feed}")

    return Wiring(feeds, groups, default_states, sectors, dict(ports_of), switchable)
