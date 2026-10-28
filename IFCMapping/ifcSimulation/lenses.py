"""
A lens answers one question: what colour is this element right now?

    lens.paint(element, context) -> (colour, opacity)

The 3D view knows nothing about sectors or states, it asks a lens.  Every
new use case is a new lens, not a new application.  On screen a lens is
called "Ansicht".  Two lenses: the switching state, which paints a live
element in the colour of its sector, and the object type, which takes its
colours from one of the palettes below and can show one type alone, in
its colour, with every other one grey.  The state colour is also what the
lists and the inspector show next to a name, so one rule holds
everywhere: sector colour means live, grey means dead.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from ifcSimulation.conventions import Conventions
from ifcSimulation.graph import POWER
from ifcSimulation.model import origin_ports
from ifcSimulation.simulate import DEAD, LIVE

GREY = "#8c8f93"
FOCUS_OTHERS = 0.3            # opacity of the other types while one is shown alone

# The palettes of the object type lens: id -> (name on screen, colours).
# One colour per FDK object type, in the sorted order of the ids, so the
# same type keeps its colour across models of the same variant.
PALETTES: dict[str, tuple[str, list[str]]] = {
    "okabe-ito": ("Farbsicher (Okabe-Ito)", [
        "#e69f00", "#56b4e9", "#009e73", "#f0e442", "#0072b2", "#d55e00",
        "#cc79a7", "#999999", "#b5a642", "#66c2a5", "#8da0cb", "#e78ac3"]),
    "kontrast": ("Kontrast", [
        "#1f6e8c", "#2e7a4f", "#b0341f", "#7a5c9e", "#a8700f", "#3f7d7a",
        "#8c3d6b", "#4a6fa5", "#6b8f2e", "#a34a2a", "#556b7d", "#8a6d3b"]),
    "gedaempft": ("Gedämpft", [
        "#6f8fa6", "#7fa38a", "#b58a7a", "#9a8db5", "#b9a06a", "#7aa0a0",
        "#a88399", "#8f9bb0", "#9db07f", "#b09080", "#8c96a3", "#a3977c"]),
    "erdtoene": ("Erdtöne", [
        "#8b5a2b", "#a67c52", "#6b8e23", "#556b2f", "#b8860b", "#8fbc8f",
        "#cd853f", "#708090", "#bc8f8f", "#9acd32", "#d2b48c", "#5f9ea0"]),
}
DEFAULT_PALETTE = "okabe-ito"


def palette(palette_id: str | None) -> list[str]:
    return PALETTES.get(palette_id or "", PALETTES[DEFAULT_PALETTE])[1]


@dataclass
class Context:
    index: object
    state: dict
    sim: object
    conv: Conventions = field(default_factory=Conventions)
    colours: list[str] = field(default_factory=lambda: palette(DEFAULT_PALETTE))
    fdk_types: list[str] | None = None
    sectors_of: dict[str, dict] | None = None      # gid -> sector, built once
    focus: str | None = None                       # the object type shown alone, None for all

    def sector_of(self, gid: str) -> dict | None:
        """The sector an element belongs to: as the device that feeds it
        (the owner of one of the sector's origin ports), as a member, as
        the zone it serves, or as a device whose port is wired to a part of
        exactly one sector.  A feeding bay is also a member of the busbar
        sector; the sector it feeds wins, so the bay carries that colour
        while the busbar sector, which has none, keeps its members in the
        plain live colour.  A busbar wired to bays of several sectors and
        an insulator between two sectors keep the plain live colour too."""
        if self.sectors_of is None:
            found: dict[str, dict] = {}
            parts: dict[str, dict] = {}                 # members and zones only
            for s in self.index.sectors:
                for member in (s.get("members") or []) + (s.get("serves") or []):
                    if s.get("busbar"):
                        parts.setdefault(member, s)
                    else:
                        parts[member] = s               # a coloured sector wins over the busbar
                for port_id in origin_ports(s):
                    origin = self.index.ports.get(port_id)
                    owner = origin.get("el") if origin else None
                    if not owner:
                        continue
                    # a bay switches its own sector and, from the other side,
                    # the busbar sector of a second frame: its own sector wins
                    if owner not in found or (found[owner].get("busbar") and not s.get("busbar")):
                        found[owner] = s
            found = {**parts, **found}
            neighbours: dict[str, set[str]] = {}
            for c in self.index.model.get("connections", []):
                if (c.get("systemType") or POWER) != POWER:
                    continue
                neighbours.setdefault(c["a"], set()).add(c["b"])
                neighbours.setdefault(c["b"], set()).add(c["a"])
            for el_gid, ports in self.index.ports_of.items():
                if el_gid in found:
                    continue
                touched: dict[str, dict] = {}
                for p in ports:
                    for other in neighbours.get(p["id"], ()):
                        owner = (self.index.ports.get(other) or {}).get("el")
                        sector = parts.get(owner) if owner else None
                        if sector:
                            touched[sector["gid"]] = sector
                if len(touched) == 1:
                    found[el_gid] = next(iter(touched.values()))
            self.sectors_of = found
        return self.sectors_of.get(gid)

    def types(self) -> list[str]:
        """The object types in the model, sorted, built once: the FDK id, or
        the type name of an object outside the catalogue (the perimeter)."""
        if self.fdk_types is None:
            self.fdk_types = sorted({type_key(e) for e in self.index.model.get("elements", [])
                                     if type_key(e)})
        return self.fdk_types

    def type_colour(self, key: str | None) -> str | None:
        if not key:
            return None
        types = self.types()
        return self.colours[types.index(key) % len(self.colours)] if key in types else None


def type_key(el: dict) -> str | None:
    """What the object type lens keys an element by."""
    return el.get("fdk") or el.get("type") or None


@dataclass(frozen=True)
class Lens:
    id: str
    label: str
    paint: Callable[[dict, Context], tuple[str, float]]


def state_colour(el: dict, ctx: Context) -> tuple[str, float]:
    """Live in the colour of its sector; in the plain live colour when it
    belongs to no sector (busbar, feeder bay) or its sector is dead (an
    open bay that is still under tension on the busbar side); grey when
    dead; faint when it has no power ports at all."""
    state = ctx.sim.element_state.get(el["gid"])
    if state == LIVE:
        sector = ctx.sector_of(el["gid"])
        if sector and ctx.sim.sector_state.get(sector["gid"]) == LIVE:
            return sector.get("colour") or ctx.conv.colour_live, 1.0
        return ctx.conv.colour_live, 1.0
    if state == DEAD:
        return ctx.conv.colour_dead, 1.0
    return ctx.conv.colour_outside, 0.25


def build_lenses(conv: Conventions | None = None) -> list[Lens]:
    conv = conv or Conventions()

    def objekttyp(el: dict, ctx: Context) -> tuple[str, float]:
        key = type_key(el)
        if ctx.focus and key != ctx.focus:
            return conv.colour_dead, FOCUS_OTHERS
        colour = ctx.type_colour(key)
        if colour is None:
            return conv.colour_outside, 0.35
        return colour, 1.0

    return [Lens("schaltzustand", "Schaltzustand", state_colour),
            Lens("objekttyp", "Objekttyp", objekttyp)]
