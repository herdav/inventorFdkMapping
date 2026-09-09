"""
A lens answers one question: what colour is this element right now?

    lens.paint(element, context) -> (colour, opacity)

The 3D view knows nothing about sectors or states, it asks a lens.  Every
new use case is a new lens, not a new application.  On screen a lens is
called "Ansicht".
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from railbim.conventions import Conventions
from railbim.simulate import DEAD, LIVE

GREY = "#8c8f93"

# One colour per FDK object type, deterministic across models.
PALETTE = ["#1f6e8c", "#2e7a4f", "#b0341f", "#7a5c9e", "#a8700f", "#3f7d7a",
           "#8c3d6b", "#4a6fa5", "#6b8f2e", "#a34a2a"]


@dataclass
class Context:
    index: object
    state: dict
    sim: object
    fdk_types: list[str] | None = None


@dataclass(frozen=True)
class Lens:
    id: str
    label: str
    paint: Callable[[dict, Context], tuple[str, float]]


def build_lenses(conv: Conventions | None = None) -> list[Lens]:
    conv = conv or Conventions()

    def schaltzustand(el: dict, ctx: Context) -> tuple[str, float]:
        state = ctx.sim.element_state.get(el["gid"])
        if state == LIVE:
            return conv.colour_live, 1.0
        if state == DEAD:
            return conv.colour_dead, 1.0
        return conv.colour_outside, 0.25

    def sektor(el: dict, ctx: Context) -> tuple[str, float]:
        for s in ctx.index.sectors:
            if el["gid"] in (s.get("members") or []) or el["gid"] in (s.get("serves") or []):
                return s.get("colour") or GREY, 1.0
        return conv.colour_outside, 0.25

    def objekttyp(el: dict, ctx: Context) -> tuple[str, float]:
        if not el.get("fdk"):
            return conv.colour_outside, 0.35
        if ctx.fdk_types is None:
            ctx.fdk_types = sorted({e["fdk"] for e in ctx.index.model.get("elements", [])
                                    if e.get("fdk")})
        return PALETTE[ctx.fdk_types.index(el["fdk"]) % len(PALETTE)], 1.0

    return [Lens("schaltzustand", "Schaltzustand", schaltzustand),
            Lens("sektor", "Sektoren", sektor),
            Lens("objekttyp", "Objekttyp", objekttyp)]
