"""
Wiring: the port graph, shared by the simulation and plant.yaml.  The port
names are exactly those fdkMapping writes into the IFC, so the schema window
checks the very network that ends up in the model.

Every switch hangs on its busbar: a feed delivers onto it (S_1.out ->
SS_1.in), a bay and an outgoing supply are served by it (SS_1.out2 ->
S_2.in).  When the feeder line is a part of its own (a text SPL_1 at its
conductor), the feed-in is its free port and it delivers onto the supply
bay (SPL_1.out -> S_1.in); otherwise the bay's own terminal is the
feed-in.  The outgoing supply's far terminal has no partner in the
drawing; it is listed as a loose port so the model still gets a switch
with two terminals.  A separator is wired on both sides but never
conducts.  Every busbar is a sector of its own (Sammelschienenfunktion):
its members are the busbar and the switches on it, it is switched at the
supply bay's outgoing port.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from dxfSchema.fields import Field
from dxfSchema.model import ROLE_BAY, ROLE_FEED, ROLE_OUT, Schema, Switch, role_word


@dataclass
class Wiring:
    feeds: list[tuple[str, str]]                      # (port, comment)
    groups: list[tuple[str, list[tuple[str, str, str]]]]   # (title, [(a, b, comment)])
    loose: list[tuple[str, str]]                      # ports without a partner
    default_states: list[tuple[str, str, str]]        # (element, state, comment)
    sectors: list[dict]
    ports_of: dict[str, list[str]]
    switchable: dict[str, str]                        # element -> state
    insulating: set[str]                              # elements that never conduct


def source_word(f: Field) -> str:
    return {"edit": "edit", "assumed": "org, vermutet",
            "org": "org", "missing": "offen"}[f.source]


def busbar_port(schema: Schema, sw: Switch, org_only=False) -> str:
    """The port of the switch's own busbar: `in` for its feed (`in_s_8` when
    that busbar has several), `out<n>` for a bay or an outgoing supply."""
    conv = schema.conv
    name = schema.switch_name(sw, org_only)
    bus = schema.busbar_name(sw)
    if schema.switch_role(sw, org_only) == ROLE_FEED:
        feeds_here = [s for s in schema.feed_switches(org_only) if schema.busbar_name(s) == bus]
        port = conv.port_busbar_in if len(feeds_here) == 1 \
            else f"{conv.port_busbar_in}_{name.lower()}"
        return f"{bus}.{port}"
    digits = name.rsplit("_", 1)[-1]
    port = conv.port_busbar_out.format(n=digits if digits.isdigit()
                                       else "_" + name.lower())
    return f"{bus}.{port}"


def wiring(schema: Schema, org_only: bool = False) -> Wiring:
    conv = schema.conv
    ports_of: dict[str, list[str]] = defaultdict(list)
    switchable: dict[str, str] = {}
    insulating: set[str] = set()

    def port(key: str) -> str:
        element = key.split(".", 1)[0]
        if key not in ports_of[element]:
            ports_of[element].append(key)
        return key

    feed_switches = schema.feed_switches(org_only)
    feeds = []
    from_line = []
    for sw in feed_switches:
        name = schema.switch_name(sw, org_only)
        line = schema.line_name(sw, org_only)
        if line:
            feeds.append((port(f"{line}.{conv.port_line_in}"),
                          source_word(sw.line) + ": " + sw.line.note))
            from_line.append((port(f"{line}.{conv.port_line_out}"),
                              port(f"{name}.{conv.port_switch_in}"),
                              source_word(sw.role) + ": " + sw.role.note))
        else:
            feeds.append((port(f"{name}.{conv.port_switch_in}"),
                          source_word(sw.role) + ": " + sw.role.note))
        switchable[name] = sw.state

    groups = []
    if from_line:
        groups.append(("Speiseleitung auf das Speisefeld", from_line))
    onto_bus = []
    for sw in feed_switches:
        name = schema.switch_name(sw, org_only)
        onto_bus.append((port(f"{name}.{conv.port_switch_out}"),
                         port(busbar_port(schema, sw, org_only)),
                         source_word(sw.role)))
    if onto_bus:
        groups.append(("Speisefeld auf die Sammelschiene", onto_bus))

    bays = [sw for sw in schema.switches if schema.switch_role(sw, org_only) == ROLE_BAY]
    from_bus = []
    for sw in bays:
        name = schema.switch_name(sw, org_only)
        switchable[name] = sw.state
        from_bus.append((port(busbar_port(schema, sw, org_only)),
                         port(f"{name}.{conv.port_switch_in}"), source_word(sw.role)))
    if from_bus:
        groups.append(("Sammelschiene auf die Abgangsfelder", from_bus))

    outgoing = []
    loose = []
    for sw in schema.outgoing_switches(org_only):
        name = schema.switch_name(sw, org_only)
        switchable[name] = sw.state
        outgoing.append((port(busbar_port(schema, sw, org_only)),
                         port(f"{name}.{conv.port_switch_in}"), source_word(sw.role)))
        loose.append((port(f"{name}.{conv.port_switch_out}"),
                      source_word(sw.role) + ": " + role_word(ROLE_OUT)
                      + ", die Leitung verlaesst das Blatt"))
    if outgoing:
        groups.append(("Sammelschiene auf die Speisung, Abgang", outgoing))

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

    p1, p2 = conv.port_separator
    for sep in schema.separators:
        a, b = schema.separator_sides(sep, org_only)
        if a is None or b is None or a is b:
            continue
        name = schema.separator_name(sep, org_only)
        ka, kb = schema.sector_key(a, org_only), schema.sector_key(b, org_only)
        note = "%s / %s" % (source_word(sep.a), source_word(sep.b))
        groups.append((
            "Streckentrenner %s zwischen %s und %s, ohne Trennmesser: leitet nie" % (
                name, schema.sector_long_name(a, org_only),
                schema.sector_long_name(b, org_only)),
            [(port(f"{conv.wire(ka)}.{conv.port_wire_end}"), port(f"{name}.{p1}"), note),
             (port(f"{name}.{p2}"), port(f"{conv.wire(kb)}.{conv.port_wire_end}"), note)]))
        insulating.add(name)

    sectors = []
    for i, bus_name in enumerate(schema.busbar_names()):
        on_it = [sw for sw in schema.switches_on(i)
                 if schema.switch_role(sw, org_only) != ROLE_FEED]
        sources = schema.busbar_sector_sources(i, org_only)
        sectors.append({
            "id": bus_name,
            "key": schema.busbar_sector_key(i),
            "long_name": conv.long_name(schema.busbar_sector_key(i)),
            "colour": conv.busbar_colour,
            "colour_note": "die Farbe der Einspeisung, kein Sektorlayer",
            "busbar": True,
            "members": [bus_name] + [schema.switch_name(sw, org_only) for sw in on_it],
            "source": sources[0] if sources else None,
            "sources": sources,
            "also_fed_by": [],
            "key_source": "org",
            "layer": None,
        })
        port(f"{bus_name}.{conv.port_busbar_in}") if any(
            schema.switch_role(sw, org_only) == ROLE_FEED for sw in schema.switches_on(i)) else None
    for sec in schema.sectors:
        feeders = schema.fed_by(sec, org_only)
        key = schema.sector_key(sec, org_only)
        sources = [schema.switch_name(sw, org_only) + "." + conv.port_switch_out
                   for sw in feeders]
        sectors.append({
            "id": sec.id,
            "key": key,
            "long_name": schema.sector_long_name(sec, org_only),
            "colour": schema.sector_colour(sec, org_only),
            "colour_note": sec.colour.note if not sec.colour.edited else "edit",
            "busbar": False,
            "members": None,
            "source": sources[0] if sources else None,
            "sources": sources,
            "also_fed_by": [f"{schema.switch_name(sw, org_only)} ({schema.busbar_name(sw)})"
                            for sw in feeders[1:]],
            "key_source": source_word(sec.key),
            "layer": sec.layer,
        })
        port(f"{conv.wire(key)}.{conv.port_wire_feed}")

    return Wiring(feeds, groups, loose, [], sectors, dict(ports_of), switchable, insulating)


def edges_of(schema: Schema, org_only: bool = False) -> dict[str, list[tuple[str, str, str]]]:
    """The connections of the wiring as edges of a port graph (common.graph),
    for the Graph tab: "port" as plant.yaml names them, the first feeding
    the second, and "element" with each port replaced by its part.  The
    drawing knows one network only, so the network is left empty."""
    ports = [(a, b, "") for _, pairs in wiring(schema, org_only).groups for a, b, _ in pairs]
    parts = [(a.split(".", 1)[0], b.split(".", 1)[0], "") for a, b, _ in ports]
    return {"element": parts, "port": ports}
