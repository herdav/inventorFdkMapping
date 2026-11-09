"""
Das Schema: Schalter, Trenner, Sektoren, Sammelschienen und die Anlage. Jeder
hergeleitete Wert ist ein Field mit seiner Herkunft.  Schema liefert auch die
geltenden Werte: Zeichnung plus Bearbeitungen, mit org_only=True die Zeichnung allein.

Ein Schalter hat eine von drei Rollen.  Ein Abgangsfeld speist einen Sektor.
Ein Speisefeld trägt eine Speiseleitung, die das Blatt verlässt.  Sie kommt herein
(Einspeisung, die Wurzel der Erreichbarkeit) oder geht hinaus (eine Leitung
weiter, von der Sammelschiene gespeist).  Die Zeichnung kann die beiden nicht
unterscheiden, ein Abgang ist darum immer eine Einstellung.  Trägt die
Speiseleitung einen Text (SPL_1), ist sie ein eigenes Bauteil.  Die Einspeisung
wandert dann auf ihren freien Port.  Ein Trenner hat zwei Seiten und keine
Stellung: Er ist eine isolierende Strecke, die nie leitet.  Jede Sammelschiene
ist auch ein Sektor.  Seine Mitglieder sind die Schalter darauf, seine
Einspeisung ist das Speisefeld.  Er hat keinen Layer und keine Farbe und
erscheint nur in der Verdrahtung.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from dxfSchema.conventions import Conventions, slug
from dxfSchema.fields import Field

ROLE_FEED, ROLE_BAY, ROLE_OUT = "feed", "bay", "outgoing"
ROLES = (ROLE_FEED, ROLE_BAY, ROLE_OUT)
SUPPLY_ROLES = (ROLE_FEED, ROLE_OUT)          # die Leitung verlässt das Blatt
ROLE_WORDS = {ROLE_FEED: "Speisung, Zugang", ROLE_OUT: "Speisung, Abgang",
              ROLE_BAY: "Abgangsfeld"}
OPEN, CLOSED = "open", "closed"


def role_word(role: str | None) -> str:
    """Das deutsche Wort für eine Rolle; ohne Rolle «offen»."""
    return ROLE_WORDS.get(role, "offen")


def label_adds(label: str, title: str) -> bool:
    """Ob eine Sektorbeschriftung etwas sagt, das ihr langer Name nicht sagt: Das
    «Grün» des Layers fügt «Sektor Gruen» nichts hinzu, «Cyan» zu «Sektor A» schon."""
    return bool(label) and label not in title and slug(label) not in title


@dataclass
class Switch:
    """Ein Schaltgerät aus der Zeichnung mit Name, Rolle, gespeistem Sektor und Speiseleitung."""
    id: str                       # stabil: der Name aus der Zeichnung, Schlüssel in den Bearbeitungen
    at: tuple[float, float]
    block: str
    label: str | None
    lower: tuple[float, float] | None
    upper: tuple[float, float] | None
    comp_lower: int | None
    comp_upper: int | None
    name: Field
    role: Field                   # ROLE_FEED | ROLE_BAY | ROLE_OUT
    feeds: Field                  # Sektor-id, nur bei einem Abgangsfeld sinnvoll
    line: Field                   # Name der Speiseleitung (SPL_1), nur bei einem Speisefeld
    busbar: int | None = None     # Index in Schema.busbars
    state: str = CLOSED           # nur für die Simulation, nie gespeichert


@dataclass
class Separator:
    """Ein Streckentrenner mit den Sektoren auf seinen beiden Seiten."""
    id: str
    at: tuple[float, float]
    block: str
    ends: tuple[tuple | None, tuple | None]
    comps: tuple[int | None, int | None]
    a: Field                      # Sektor-id links
    b: Field                      # Sektor-id rechts
    name: Field


@dataclass
class Sector:
    """Ein Sektor: ein Layer der Zeichnung mit Beschriftung, Schlüssel und Farbe."""
    id: str                       # der Layername, stabil über mehrere Lesevorgänge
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
    """Name und Kilometrierung der Anlage."""
    name: Field
    chainage: Field


@dataclass
class Schema:
    """Das ganze Schema einer Zeichnung mit Konventionen, Befunden und Modellabgleich."""
    source: str
    plant: Plant
    busbars: list[dict]           # von links: {"layer", "a", "b", "comp"}
    switches: list[Switch]
    separators: list[Separator]
    sectors: list[Sector]
    raw: dict                     # Leiter, Punkte, Texte, Symbole, Ausdehnungen
    conv: Conventions = field(default_factory=Conventions)
    findings: list[str] = field(default_factory=list)
    model: dict | None = None     # {"source": Name, "designations": Menge}

    # ── Nachschlagen ──
    def sector(self, sector_id: str | None) -> Sector | None:
        for sec in self.sectors:
            if sec.id == sector_id:
                return sec
        return None

    def switch(self, switch_id: str) -> Switch | None:
        return next((s for s in self.switches if s.id == switch_id), None)

    def separator(self, sep_id: str) -> Separator | None:
        return next((s for s in self.separators if s.id == sep_id), None)

    # ── Sammelschienen ──
    @property
    def busbar(self) -> dict | None:
        """Die erste Sammelschiene, für alles, was nur eine braucht."""
        return self.busbars[0] if self.busbars else None

    def busbar_of(self, sw: Switch) -> dict | None:
        """Die Sammelschiene, an der ein Schalter hängt."""
        if sw.busbar is not None and sw.busbar < len(self.busbars):
            return self.busbars[sw.busbar]
        return self.busbar

    def busbar_name(self, sw: Switch) -> str:
        """SS_1 für einen Schalter an der ersten Sammelschiene, SS_2 an der zweiten."""
        return self.conv.busbar_name((sw.busbar or 0) + 1)

    def busbar_names(self) -> list[str]:
        return [self.conv.busbar_name(i + 1) for i in range(len(self.busbars))]

    def switches_on(self, index: int) -> list[Switch]:
        """Die Schalter an der Sammelschiene mit diesem Index."""
        return [sw for sw in self.switches if (sw.busbar or 0) == index]

    # ── geltende Werte; org_only schaltet auf die Zeichnung allein um ──
    def switch_name(self, sw: Switch, org_only: bool = False) -> str:
        return sw.name.get(org_only) or sw.id

    def switch_role(self, sw: Switch, org_only: bool = False) -> str | None:
        return sw.role.get(org_only)

    def switch_feeds(self, sw: Switch, org_only: bool = False) -> Sector | None:
        """Der Sektor, den ein Abgangsfeld speist; None für alle anderen Rollen."""
        if self.switch_role(sw, org_only) != ROLE_BAY:
            return None
        return self.sector(sw.feeds.get(org_only))

    def line_name(self, sw: Switch, org_only: bool = False) -> str | None:
        """Die Speiseleitung eines Speisefelds, wenn die Zeichnung oder eine
        Einstellung eine nennt; None heisst, das Feld selbst ist das Ende der Anlage."""
        if self.switch_role(sw, org_only) not in SUPPLY_ROLES:
            return None
        return sw.line.get(org_only) or None

    def busbar_sector_key(self, index: int) -> str:
        """Der Schlüssel des Sammelschienensektors: der eigene Name der Sammelschiene."""
        return self.conv.busbar_name(index + 1)

    def busbar_sector_sources(self, index: int, org_only: bool = False) -> list[str]:
        """Die Ports, an denen der Sammelschienensektor geschaltet wird.  Das ist der
        abgehende Port jedes Speisefelds daran.  Ohne Speisefeld ist es der eingehende
        Port jedes Felds, dessen Sektor auch von einer anderen Sammelschiene gespeist
        wird.  Dort erreicht die Spannung dieses Gerüst."""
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
        """Der lange Name folgt dem Schlüssel: Schlüssel A ergibt wie FD_A und FS_A
        im Modell «Sektor A».  Eine von Hand getippte Beschriftung geht vor."""
        if sec.label.edited and not org_only:
            return self.conv.long_name(sec.label.edit)
        return self.conv.long_name(self.sector_key(sec, org_only))

    def sector_caption(self, sec: Sector, org_only: bool = False, gap: str = " ") -> str:
        """Der lange Name und die Beschriftung in Klammern nur, wenn sie etwas
        hinzufügt: «Sektor A  (Cyan)», aber «Sektor Gruen» für «Grün»."""
        title = self.sector_long_name(sec, org_only)
        label = self.sector_label(sec, org_only)
        return f"{title}{gap}({label})" if label_adds(label, title) else title

    def fed_by(self, sec: Sector, org_only: bool = False) -> list[Switch]:
        """Die Felder, die diesen Sektor speisen, von links; das erste ist der
        Speiseport des Sektors in plant.yaml."""
        return [sw for sw in self.switches
                if self.switch_feeds(sw, org_only) is sec]

    def feed_switches(self, org_only: bool = False) -> list[Switch]:
        return [sw for sw in self.switches
                if self.switch_role(sw, org_only) == ROLE_FEED]

    def outgoing_switches(self, org_only: bool = False) -> list[Switch]:
        return [sw for sw in self.switches
                if self.switch_role(sw, org_only) == ROLE_OUT]

    def separator_sides(self, sep: Separator, org_only: bool = False):
        """Die Sektoren auf beiden Seiten eines Trenners."""
        return self.sector(sep.a.get(org_only)), self.sector(sep.b.get(org_only))

    def separator_name(self, sep: Separator, org_only: bool = False) -> str:
        """ST_<a>-<b> aus den beiden Sektorschlüsseln (das Muster der Variante),
        ausser von Hand gesetzt.  Die Zeichnung bestimmt die Reihenfolge der Seiten;
        kennt das Modell nur die andere Reihenfolge, gilt diese."""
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
        """True, wenn irgendein Feld von Hand gesetzt ist."""
        from dxfSchema.edits import collect_edits
        edits = collect_edits(self)
        return any(edits[k] for k in ("plant", "sectors", "switches", "separators"))
