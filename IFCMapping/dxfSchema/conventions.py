"""
Conventions — was dxfSchema von der Zeichnung erwartet und wie es Dinge benennt.

Ein eingefrorenes Objekt trägt jede Konvention, damit nichts über einen
Anlagentyp in den Modulen verstreut ist.  Die Vorgaben beschreiben die
Variante Schaltposten; eine Variante (variants/<name>/variant.yaml)
überschreibt sie.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# Farben der AutoCAD-Farbindizes (ACI) 1 bis 7, wie die Zeichnung sie verwendet
ACI_DEFAULT = {1: "#c8342a", 2: "#b8a017", 3: "#2f9e4f", 4: "#1f96a8",
               5: "#2f5fbf", 6: "#b0479f", 7: "#3a3a3a"}

UMLAUT = {"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue",
          "ß": "ss"}


def slug(text: str) -> str:
    """ASCII-Schlüssel für Code, Portnamen und Dateipfade."""
    for k, v in UMLAUT.items():
        text = text.replace(k, v)
    return "".join(c for c in text if c.isalnum() or c in "_-").strip("_-")


@dataclass(frozen=True)
class Conventions:
    """Die Konventionen von Schritt 1: Zeichnung, Namen im Modell, Ports."""
    # ── die Zeichnung ──
    layer_switch: str = "Schalter"            # Blockreferenzen: Schaltgeräte
    layer_separator: str = "Streckentrenner"  # Blockreferenzen: Streckentrenner
    layer_post: str = "Schaltposten"          # Sammelschiene, Stiche, Anlagentexte
    sector_layer_prefix: str = "sektor"       # «Sektor -Gruen» usw., ohne Rücksicht auf Gross- und Kleinschreibung
    feed_block_hints: tuple[str, ...] = ("pfeil", "arrow")
    tol: float = 0.05        # Zeichnungseinheiten; Endpunkte, die näher liegen, sind ein Knoten
    gap: float = 6.0         # grösster Abstand, den ein Trenner überbrücken darf
    dot: float = 1.5         # kürzere Segmente sind Verbindungsmarken
    column: float = 0.5      # x-Toleranz für «in derselben Spalte wie der Schalter»
    aci: dict[int, str] = field(default_factory=lambda: dict(ACI_DEFAULT))
    default_colour: str = "#3a3a3a"
    busbar_colour: str = "#d64541"   # die Darstellungsfarbe des Sammelschienensektors: die Einspeisefarbe von Schritt 1

    # ── die Namen, die das Modell verwendet ──
    busbar: str = "SS_1"      # die erste Sammelschiene; ein zweites Gerüst zählt weiter: SS_2
    switchboard: str = "SA_1"
    switch_prefix: str = "S_"
    feed_line_prefix: str = "SPL_"   # die Speiseleitung vom Unterwerk: ein Text an ihrem Leiter
    wire_prefix: str = "FD_"
    perimeter_prefix: str = "FS_"
    separator_prefix: str = "ST_"
    separator_pattern: str = "ST_{a}-{b}"   # {a} {b}: die Sektorschlüssel, {A} {B}: ihre Anfangsbuchstaben
    drive_prefix: str = "MA_"
    rod_prefix: str = "G_"
    sector_long_name: str = "Sektor {key}"
    assembly_name: str = "Schaltposten {plant}"
    default_plant_name: str = "Schaltposten"

    # ── die Ports, die plant.yaml nennt ──
    port_switch_in: str = "in"
    port_switch_out: str = "out"
    port_line_in: str = "in"          # SPL_1.in, die Einspeisung
    port_line_out: str = "out"        # SPL_1.out auf das Speisefeld
    port_busbar_in: str = "in"
    port_busbar_out: str = "out{n}"
    port_wire_feed: str = "feed"
    port_wire_end: str = "end"
    port_separator: tuple[str, str] = ("p1", "p2")
    port_control_out: str = "ctrl{n}"
    port_control_in: str = "ctrl"

    # ── was fdkMapping über die Zeichnung hinaus braucht ──
    assembly_exclude: tuple[str, ...] = ("Fahrdraht", "Fahrleitungssektor",
                                         "Streckentrenner", "Speiseleitung")
    kept_sections: tuple[str, ...] = ("control", "drives", "assembly")

    # ── Hilfsfunktionen ──
    def is_sector_layer(self, layer: str) -> bool:
        """True, wenn der Layer mit dem Sektorpräfix beginnt."""
        return layer.lower().startswith(self.sector_layer_prefix)

    def sector_label_from_layer(self, layer: str) -> str:
        """'Sektor -Gruen' -> 'Gruen'; 'SEKTOR_A' -> 'A'."""
        rest = (layer[len(self.sector_layer_prefix):]
                if self.is_sector_layer(layer) else layer)
        return rest.strip(" -_:") or layer

    def busbar_name(self, n: int) -> str:
        """SS_1 für die erste Sammelschiene, SS_2 für das zweite Gerüst und so weiter."""
        if n <= 1:
            return self.busbar
        return self.busbar.rstrip("0123456789") + str(n)

    def wire(self, key: str) -> str:
        """Der Fahrdraht eines Sektors, z. B. FD_A."""
        return f"{self.wire_prefix}{key}"

    def perimeter(self, key: str) -> str:
        """Der Perimeter eines Sektors, z. B. FS_A."""
        return f"{self.perimeter_prefix}{key}"

    def long_name(self, key: str) -> str:
        """Der lange Name eines Sektors, z. B. «Sektor A»."""
        return self.sector_long_name.format(key=key)

    def separator_name(self, key_a: str, key_b: str) -> str:
        """ST_Cyan-Gruen aus den beiden Sektorschlüsseln, nach dem Muster der
        Variante (naming.separator_name)."""
        return self.separator_pattern.format(a=key_a, b=key_b,
                                             A=key_a[:1].upper(), B=key_b[:1].upper())

    def colour_of_aci(self, aci: int) -> str:
        """Die Farbe eines AutoCAD-Farbindex; unbekannt ergibt die Vorgabefarbe."""
        return self.aci.get(aci, self.default_colour)

    @classmethod
    def from_variant(cls, variant: Any | None) -> "Conventions":
        """Baut die Konventionen aus einer common.variant.Variant (oder None)."""
        if variant is None:
            return cls()
        d = variant.section("drawing")
        n = variant.section("naming")
        m = variant.section("mapping")
        p = n.get("ports") or {}
        layers = d.get("layers") or {}
        aci = {int(k): str(v) for k, v in (d.get("aci_colours") or {}).items()}
        base = cls()
        sep_ports = p.get("separator") or list(base.port_separator)
        return cls(
            layer_switch=layers.get("switch", base.layer_switch),
            layer_separator=layers.get("separator", base.layer_separator),
            layer_post=layers.get("post", base.layer_post),
            sector_layer_prefix=str(layers.get("sector_prefix", base.sector_layer_prefix)).lower(),
            feed_block_hints=tuple(d.get("feed_block_hints") or base.feed_block_hints),
            tol=float(d.get("tolerance", base.tol)),
            gap=float(d.get("separator_gap", base.gap)),
            dot=float(d.get("dot_length", base.dot)),
            column=float(d.get("column", base.column)),
            aci=aci or dict(ACI_DEFAULT),
            default_colour=d.get("default_colour", base.default_colour),
            busbar_colour=d.get("busbar_colour", base.busbar_colour),
            busbar=n.get("busbar", base.busbar),
            switchboard=n.get("switchboard", base.switchboard),
            switch_prefix=n.get("switch_prefix", base.switch_prefix),
            feed_line_prefix=n.get("feed_line_prefix", base.feed_line_prefix),
            wire_prefix=n.get("contact_wire_prefix", base.wire_prefix),
            perimeter_prefix=n.get("perimeter_prefix", base.perimeter_prefix),
            separator_prefix=n.get("separator_prefix", base.separator_prefix),
            separator_pattern=str(n.get("separator_name", base.separator_pattern)),
            drive_prefix=n.get("drive_prefix", base.drive_prefix),
            rod_prefix=n.get("rod_prefix", base.rod_prefix),
            sector_long_name=n.get("sector_long_name", base.sector_long_name),
            assembly_name=n.get("assembly_name", base.assembly_name),
            port_switch_in=p.get("switch_in", base.port_switch_in),
            port_switch_out=p.get("switch_out", base.port_switch_out),
            port_line_in=p.get("line_in", base.port_line_in),
            port_line_out=p.get("line_out", base.port_line_out),
            port_busbar_in=p.get("busbar_in", base.port_busbar_in),
            port_busbar_out=p.get("busbar_out", base.port_busbar_out),
            port_wire_feed=p.get("wire_feed", base.port_wire_feed),
            port_wire_end=p.get("wire_end", base.port_wire_end),
            port_separator=(str(sep_ports[0]), str(sep_ports[1])),
            port_control_out=p.get("control_out", base.port_control_out),
            port_control_in=p.get("control_in", base.port_control_in),
            assembly_exclude=tuple(m.get("assembly_exclude") or base.assembly_exclude),
            kept_sections=tuple(m.get("kept_sections") or base.kept_sections),
        )
