"""
Konventionen des Simulationsschritts: welche Property Sets Katalogreferenz,
Bezeichnung und Sektorfarbe tragen, wie das Leistungsnetz heisst, die Farben
der Zustandslinse, die IDS der Variante.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Conventions:
    """Die Konventionen von Schritt 3; die Vorgaben gelten für den Schaltposten."""
    pset_catalogue: str = "SBB-CFF-FFS"
    pset_designation: str = "SBB-CFF-FFS_LO"
    designation_key: str = "Bezeichnung"
    colour_pset: str = "OBJ_FS_86_SPEZ"
    colour_key: str = "Darstellungsfarbe Sektor"
    knife_pset: str = "OBJ_FS_27_LO"          # ein Streckentrenner mit «Trennmesser eingebaut»
    knife_key: str = "Trennmesser eingebaut"  # = FALSE leitet nie und hat keine Stellung
    feed_types: frozenset[str] = frozenset({"OBJ_FS_68"})   # die Speiseleitung: ihr freier Port ist die Einspeisung
    power: str = "ELECTRICAL"
    colour_live: str = "#d64541"         # unter Spannung, in keinem Sektor: die Einspeisefarbe von Schritt 1
    colour_dead: str = "#7e8388"
    colour_outside: str = "#b9bcc0"
    ids_path: Path | None = None

    @classmethod
    def from_variant(cls, variant: Any | None) -> "Conventions":
        """Liest die Abschnitte mapping und simulation der Variante; was fehlt, bleibt Vorgabe."""
        if variant is None:
            return cls()
        m = variant.section("mapping")
        psets = m.get("psets") or {}
        sim = variant.section("simulation")
        colours = sim.get("colours") or {}
        base = cls()
        sector_fdk = (m.get("fdk") or {}).get("sector")
        colour_pset = (str(sector_fdk[0]) + psets.get("colour_suffix", "_SPEZ")
                       if sector_fdk else base.colour_pset)
        return cls(
            pset_catalogue=psets.get("catalogue", base.pset_catalogue),
            pset_designation=psets.get("designation", base.pset_designation),
            designation_key=psets.get("designation_key", base.designation_key),
            colour_pset=colour_pset,
            colour_key=psets.get("colour_key", base.colour_key),
            knife_pset=psets.get("knife_pset", base.knife_pset),
            knife_key=psets.get("knife_key", base.knife_key),
            feed_types=frozenset((m.get("fdk") or {}).get("feed_types") or base.feed_types),
            power=m.get("power", base.power),
            colour_live=colours.get("live", base.colour_live),
            colour_dead=colours.get("dead", base.colour_dead),
            colour_outside=colours.get("outside", base.colour_outside),
            ids_path=variant.file("simulation", "ids"),
        )
