"""
The schema: switches, separators, sectors, busbars and the plant, every
derived value as a Field with its provenance.  Schema also answers the
effective values (drawing plus edits, or the drawing alone with
org_only=True).

A switch has one of three roles.  A bay feeds a sector.  A supply bay
carries a feeder line that leaves the sheet: incoming (feed, the root of
the reachability) or outgoing (a line onwards, fed from the busbar).  The
drawing cannot tell the two apart, so an outgoing one is always a setting.
When the feeder line carries a text (SPL_1) it is a part of its own and
the feed-in moves onto its free port.  A separator has two sides and no
position: it is an insulating stretch that never conducts.  Every busbar
is a sector too, with the switches on it as members and the supply bay as
its feed; it has no layer and no colour and appears only in the wiring.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from dxfSchema.conventions import Conventions, slug
from dxfSchema.fields import Field

ROLE_FEED, ROLE_BAY, ROLE_OUT = "feed", "bay", "outgoing"
ROLES = (ROLE_FEED, ROLE_BAY, ROLE_OUT)
SUPPLY_ROLES = (ROLE_FEED, ROLE_OUT)          # the line leaves the sheet
ROLE_WORDS = {ROLE_FEED: "Speisung, Zugang", ROLE_OUT: "Speisung, Abgang",
              ROLE_BAY: "Abgangsfeld"}
OPEN, CLOSED = "open", "closed"


def role_word(role: str | None) -> str:
    return ROLE_WORDS.get(role, "offen")


def label_adds(label: str, title: str) -> bool:
    """Whether a sector label says something its long name does not: the
    layer's "Grün" adds nothing to "Sektor Gruen", "Cyan" does to "Sektor A"."""
    return bool(label) and label not in title and slug(label) not in title


@dataclass
class Switch:
    id: str                       # stable: org name, used as key in the edits
    at: tuple[float, float]
    block: str
    label: str | None
    lower: tuple[float, float] | None
    upper: tuple[float, float] | None
    comp_lower: int | None
    comp_upper: int | None
    name: Field
    role: Field                   # ROLE_FEED | ROLE_BAY | ROLE_OUT
    feeds: Field                  # sector id, only meaningful for a bay
    line: Field                   # name of the feeder line (SPL_1), only for a supply bay
    busbar: int | None = None     # index into Schema.busbars
    state: str = CLOSED           # simulation only, never stored


@dataclass
class Separator:
    id: str
    at: tuple[float, float]
    block: str
    ends: tuple[tuple | None, tuple | None]
    comps: tuple[int | None, int | None]
    a: Field                      # sector id left
    b: Field                      # sector id right
    name: Field


@dataclass
class Sector:
    id: str                       # the layer name, stable across reads
    layer: str
    aci: int
    component: int
    extent: dict
    segments: int
    label: Field
    key: Field
    colour: Field


@dataclass
class Plant:
    name: Field
    chainage: Field


@dataclass
class Schema:
    source: str
    plant: Plant
    busbars: list[dict]           # from the left: {"layer", "a", "b", "comp"}
    switches: list[Switch]
    separators: list[Separator]
    sectors: list[Sector]
    raw: dict                     # conductors, dots, texts, symbols, extents
    conv: Conventions = field(default_factory=Conventions)
    findings: list[str] = field(default_factory=list)
    model: dict | None = None     # {"source": name, "designations": set}

    # ── lookups ──
    def sector(self, sector_id: str | None) -> Sector | None:
        for sec in self.sectors:
            if sec.id == sector_id:
                return sec
        return None

    def switch(self, switch_id: str) -> Switch | None:
        return next((s for s in self.switches if s.id == switch_id), None)

    def separator(self, sep_id: str) -> Separator | None:
        return next((s for s in self.separators if s.id == sep_id), None)

    # ── busbars ──
    @property
    def busbar(self) -> dict | None:
        """The first busbar, for everything that needs just one."""
        return self.busbars[0] if self.busbars else None

    def busbar_of(self, sw: Switch) -> dict | None:
        if sw.busbar is not None and sw.busbar < len(self.busbars):
            return self.busbars[sw.busbar]
        return self.busbar

    def busbar_name(self, sw: Switch) -> str:
        """SS_1 for a switch on the first busbar, SS_2 on the second."""
        return self.conv.busbar_name((sw.busbar or 0) + 1)

    def busbar_names(self) -> list[str]:
        return [self.conv.busbar_name(i + 1) for i in range(len(self.busbars))]

    def switches_on(self, index: int) -> list[Switch]:
        return [sw for sw in self.switches if (sw.busbar or 0) == index]

    # ── effective values, org_only switches the view to the drawing alone ──
    def switch_name(self, sw: Switch, org_only: bool = False) -> str:
        return sw.name.get(org_only) or sw.id

    def switch_role(self, sw: Switch, org_only: bool = False) -> str | None:
        return sw.role.get(org_only)

    def switch_feeds(self, sw: Switch, org_only: bool = False) -> Sector | None:
        if self.switch_role(sw, org_only) != ROLE_BAY:
            return None
        return self.sector(sw.feeds.get(org_only))

    def line_name(self, sw: Switch, org_only: bool = False) -> str | None:
        """The feeder line of a supply bay, when the drawing or a setting
        names one; None means the bay itself is the end of the plant."""
        if self.switch_role(sw, org_only) not in SUPPLY_ROLES:
            return None
        return sw.line.get(org_only) or None

    def busbar_sector_key(self, index: int) -> str:
        """The key of the busbar sector: the busbar's own name."""
        return self.conv.busbar_name(index + 1)

    def busbar_sector_sources(self, index: int, org_only: bool = False) -> list[str]:
        """The ports the busbar sector is switched at: the outgoing port of
        every supply bay on it; without one, the incoming port of every bay
        on it whose sector is fed from another busbar as well, because that
        is where tension reaches this frame."""
        conv = self.conv
        on_it = self.switches_on(index)
        feeds = [sw for sw in on_it if self.switch_role(sw, org_only) == ROLE_FEED]
        if feeds:
            return [f"{self.switch_name(sw, org_only)}.{conv.port_switch_out}" for sw in feeds]
        out = []
        for sw in on_it:
            sec = self.switch_feeds(sw, org_only)
            if sec is None:
                continue
            others = [x for x in self.fed_by(sec, org_only) if (x.busbar or 0) != index]
            if others:
                out.append(f"{self.switch_name(sw, org_only)}.{conv.port_switch_in}")
        return out

    def sector_key(self, sec: Sector, org_only: bool = False) -> str:
        return sec.key.get(org_only) or slug(sec.layer)

    def sector_label(self, sec: Sector, org_only: bool = False) -> str:
        return sec.label.get(org_only) or sec.layer

    def sector_colour(self, sec: Sector, org_only: bool = False) -> str:
        return sec.colour.get(org_only) or self.conv.default_colour

    def sector_long_name(self, sec: Sector, org_only: bool = False) -> str:
        """Follows the key, so that key A yields "Sektor A" like FD_A and
        FS_A in the model, unless somebody typed a label by hand."""
        if sec.label.edited and not org_only:
            return self.conv.long_name(sec.label.edit)
        return self.conv.long_name(self.sector_key(sec, org_only))

    def sector_caption(self, sec: Sector, org_only: bool = False, gap: str = " ") -> str:
        """The long name, and the label in brackets only when it adds
        something: "Sektor A  (Cyan)", but "Sektor Gruen" for "Grün"."""
        title = self.sector_long_name(sec, org_only)
        label = self.sector_label(sec, org_only)
        return f"{title}{gap}({label})" if label_adds(label, title) else title

    def fed_by(self, sec: Sector, org_only: bool = False) -> list[Switch]:
        """The bays feeding this sector, from the left; the first one is the
        sector's source port in plant.yaml."""
        return [sw for sw in self.switches
                if self.switch_feeds(sw, org_only) is sec]

    def feed_switches(self, org_only: bool = False) -> list[Switch]:
        return [sw for sw in self.switches
                if self.switch_role(sw, org_only) == ROLE_FEED]

    def outgoing_switches(self, org_only: bool = False) -> list[Switch]:
        return [sw for sw in self.switches
                if self.switch_role(sw, org_only) == ROLE_OUT]

    def separator_sides(self, sep: Separator, org_only: bool = False):
        return self.sector(sep.a.get(org_only)), self.sector(sep.b.get(org_only))

    def separator_name(self, sep: Separator, org_only: bool = False) -> str:
        """ST_<a>-<b> from the two sector keys (the pattern of the variant),
        unless set by hand.  The drawing decides the order of the sides;
        when the model knows only the other order, that one is used."""
        if sep.name.edited and not org_only:
            return sep.name.edit
        a, b = self.separator_sides(sep, org_only)
        if a and b:
            ka, kb = self.sector_key(a, org_only), self.sector_key(b, org_only)
            name = self.conv.separator_name(ka, kb)
            if self.model and name not in self.model["designations"]:
                swapped = self.conv.separator_name(kb, ka)
                if swapped in self.model["designations"]:
                    return swapped
            return name
        return sep.name.org or sep.id

    def plant_name(self, org_only: bool = False) -> str:
        return self.plant.name.get(org_only) or self.conv.default_plant_name

    def has_edits(self) -> bool:
        from dxfSchema.edits import collect_edits
        edits = collect_edits(self)
        return any(edits[k] for k in ("plant", "sectors", "switches", "separators"))
