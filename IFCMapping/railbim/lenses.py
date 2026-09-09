"""
A lens answers one question: what colour is this element right now?

    lens.paint(element, context) -> (colour, opacity)

The 3D view knows nothing about sectors or states, it asks a lens.  Every
new use case is a new lens, not a new application.  On screen a lens is
called "Ansicht".  Two lenses: the switching state, which paints a live
element in the colour of its sector, and the object type, which takes its
colours from one of the palettes below.  The state colour is also what
the lists and the inspector show next to a name, so one rule holds
everywhere: sector colour means live, grey means dead.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from railbim.conventions import Conventions
from railbim.simulate import DEAD, LIVE

GREY = "#8c8f93"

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

    def sector_of(self, gid: str) -> dict | None:
        """The sector an element belongs to: as a member, as the zone it
        serves, or as the device that feeds it (the owner of the sector's
        originPort)."""
        if self.sectors_of is None:
            self.sectors_of = {}
            for s in self.index.sectors:
                for member in (s.get("members") or []) + (s.get("serves") or []):
                    self.sectors_of.setdefault(member, s)
                origin = self.index.ports.get(s.get("originPort") or "")
                if origin and origin.get("el"):
                    self.sectors_of.setdefault(origin["el"], s)
        return self.sectors_of.get(gid)

    def types(self) -> list[str]:
        """The FDK object types in the model, sorted, built once."""
        if self.fdk_types is None:
            self.fdk_types = sorted({e["fdk"] for e in self.index.model.get("elements", [])
                                     if e.get("fdk")})
        return self.fdk_types

    def type_colour(self, fdk: str | None) -> str | None:
        if not fdk:
            return None
        types = self.types()
        return self.colours[types.index(fdk) % len(self.colours)] if fdk in types else None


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
        colour = ctx.type_colour(el.get("fdk"))
        if colour is None:
            return conv.colour_outside, 0.35
        return colour, 1.0

    return [Lens("schaltzustand", "Schaltzustand", state_colour),
            Lens("objekttyp", "Objekttyp", objekttyp)]
