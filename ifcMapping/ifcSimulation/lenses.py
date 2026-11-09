"""
Eine Linse beantwortet eine Frage: Welche Farbe hat dieses Element gerade?

    lens.paint(element, context) -> (colour, opacity)

Die 3D-Ansicht weiss nichts von Sektoren oder Zuständen. Sie fragt eine Linse.
Jeder neue Anwendungsfall ist eine neue Linse, keine neue Anwendung. Am
Bildschirm heisst eine Linse «Ansicht».

Es gibt zwei Linsen. Der Schaltzustand malt ein Element unter Spannung in der
Farbe seines Sektors. Der Objekttyp nimmt seine Farben aus einer der Paletten
unten. Er kann einen Typ allein in seiner Farbe zeigen, alle anderen grau.
Die Zustandsfarbe zeigen auch die Listen und der Inspektor neben einem Namen.
So gilt überall dieselbe Regel: Sektorfarbe heisst unter Spannung, grau heisst
spannungslos.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from ifcSimulation.conventions import Conventions
from ifcSimulation.graph import POWER
from ifcSimulation.model import origin_ports
from ifcSimulation.simulate import DEAD, LIVE

GREY = "#8c8f93"
FOCUS_OTHERS = 0.3            # Deckkraft der anderen Typen, während einer allein gezeigt wird

# Die Paletten der Objekttyp-Linse: id -> (Name am Bildschirm, Farben).
# Eine Farbe pro FDK-Objekttyp, in der sortierten Reihenfolge der ids, damit
# derselbe Typ über Modelle derselben Variante seine Farbe behält.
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
    """Die Farben einer Palette; unbekannte id ergibt die Vorgabe."""
    return PALETTES.get(palette_id or "", PALETTES[DEFAULT_PALETTE])[1]


@dataclass
class Context:
    """Was eine Linse zum Malen braucht: Index, Zustand, Simulation, Farben."""
    index: object
    state: dict
    sim: object
    conv: Conventions = field(default_factory=Conventions)
    colours: list[str] = field(default_factory=lambda: palette(DEFAULT_PALETTE))
    fdk_types: list[str] | None = None
    sectors_of: dict[str, dict] | None = None      # gid -> Sektor, einmal aufgebaut
    focus: str | None = None                       # der allein gezeigte Objekttyp, None für alle

    def sector_of(self, gid: str) -> dict | None:
        """Der Sektor, zu dem ein Element gehört. Gesucht wird in dieser Rangfolge:
        als Gerät, das ihn speist (Besitzer eines seiner Ursprungsports), als Mitglied
        oder versorgte Zone, als Gerät mit einem Port an einem Teil genau eines Sektors.
        Ein Einspeisefeld ist auch Mitglied des Sammelschienensektors. Der Sektor, den
        es speist, gewinnt. So trägt das Feld dessen Farbe. Der Sammelschienensektor
        hat keine Farbe und zeigt seine Mitglieder in der einfachen Spannungsfarbe.
        Diese Farbe behalten auch eine Sammelschiene an Feldern mehrerer Sektoren sowie
        ein Isolator zwischen zwei Sektoren."""
        if self.sectors_of is None:
            found: dict[str, dict] = {}
            parts: dict[str, dict] = {}                 # nur Mitglieder und Zonen
            for s in self.index.sectors:
                for member in (s.get("members") or []) + (s.get("serves") or []):
                    if s.get("busbar"):
                        parts.setdefault(member, s)
                    else:
                        parts[member] = s               # ein farbiger Sektor gewinnt gegen die Sammelschiene
                for port_id in origin_ports(s):
                    origin = self.index.ports.get(port_id)
                    owner = origin.get("el") if origin else None
                    if not owner:
                        continue
                    # Ein Feld schaltet seinen eigenen Sektor. Von der anderen Seite schaltet
                    # es den Sammelschienensektor eines zweiten Gerüsts. Der eigene gewinnt.
                    if owner not in found or (found[owner].get("busbar") and not s.get("busbar")):
                        found[owner] = s
            found = {**parts, **found}
            # übrige Geräte: der Sektor der Teile an ihren Ports, falls es genau einer ist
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
        """Die Objekttypen im Modell, sortiert, einmal aufgebaut: die FDK-id oder der
        Typname eines Objekts ausserhalb des Katalogs (der Perimeter)."""
        if self.fdk_types is None:
            self.fdk_types = sorted({type_key(e) for e in self.index.model.get("elements", [])
                                     if type_key(e)})
        return self.fdk_types

    def type_colour(self, key: str | None) -> str | None:
        """Die Farbe eines Objekttyps aus der gewählten Palette; None, wenn unbekannt."""
        if not key:
            return None
        types = self.types()
        return self.colours[types.index(key) % len(self.colours)] if key in types else None


def type_key(el: dict) -> str | None:
    """Wonach die Objekttyp-Linse ein Element einordnet."""
    return el.get("fdk") or el.get("type") or None


@dataclass(frozen=True)
class Lens:
    """Eine Linse: id, Name am Bildschirm, die Malfunktion und ein Satz als Tooltip."""
    id: str
    label: str
    paint: Callable[[dict, Context], tuple[str, float]]
    hint: str = ""


def state_colour(el: dict, ctx: Context) -> tuple[str, float]:
    """Unter Spannung in der Farbe seines Sektors. Die einfache Spannungsfarbe gilt
    ohne Sektor (Sammelschiene, Einspeisefeld) oder bei spannungslosem Sektor (ein
    offenes Feld, auf der Seite der Sammelschiene noch unter Spannung). Grau heisst
    spannungslos, blass heisst ohne Leistungsports."""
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
    """Die beiden Linsen der Simulation: Schaltzustand und Objekttyp."""
    conv = conv or Conventions()

    def objekttyp(el: dict, ctx: Context) -> tuple[str, float]:
        key = type_key(el)
        if ctx.focus and key != ctx.focus:
            return conv.colour_dead, FOCUS_OTHERS
        colour = ctx.type_colour(key)
        if colour is None:
            return conv.colour_outside, 0.35
        return colour, 1.0

    return [Lens("schaltzustand", "Schaltzustand", state_colour,
                 "Unter Spannung in der Farbe des Sektors, spannungslos grau"),
            Lens("objekttyp", "Objekttyp", objekttyp,
                 "Jeder FDK-Objekttyp in einer eigenen Farbe; die Legende zeigt einen Typ allein")]
