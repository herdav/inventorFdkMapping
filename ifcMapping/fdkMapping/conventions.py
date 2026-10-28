"""
Conventions — was fdkMapping ins IFC schreibt und wie es herleitet, was
plant.yaml offen lässt.  Die Vorgaben beschreiben die Variante Schaltposten;
eine Variante (variants/<name>/variant.yaml) überschreibt sie.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Conventions:
    """Die Konventionen von Schritt 2, gruppiert nach FDK, Property Sets, Netzen und Namen."""
    # FDK-Kennungen, die das Mapping selbst anlegt, statt sie aus mapping.csv zu lesen
    fdk_sector: tuple[str, str] = ("OBJ_FS_86", "Sektor")
    fdk_post: tuple[str, str] = ("OBJ_FS_90", "Schaltposten (FS)")
    fdk_drive: tuple[str, str] = ("OBJ_FS_175", "Schalterantriebssystem")
    fdk_separator: str = "OBJ_FS_27"         # laut Katalog ein Schaltgerät; ohne Messer leitet es nie
    fdk_feed_types: frozenset[str] = frozenset({"OBJ_FS_68"})   # die Speiseleitung: ihr freier Port ist die Einspeisung
    fdk_live: frozenset[str] = frozenset({"OBJ_FS_23", "OBJ_FS_89", "OBJ_FS_158", "OBJ_FS_27", "OBJ_FS_68"})
    fdk_contact_wire: str = "OBJ_FS_23"

    # die Wurzel der elektrischen Systeme und die Perimeterzone, beide ausserhalb des Katalogs
    root_system: str = "Bahnstrom 15 kV 16,7 Hz"   # IfcDistributionSystem ELECTRICAL über den Sektoren (R1)
    perimeter_object_type: str = "Sektorperimeter"  # ObjectType der USERDEFINED IfcSpatialZone (R2)

    # die Property Sets
    pset_catalogue: str = "SBB-CFF-FFS"
    pset_designation: str = "SBB-CFF-FFS_LO"
    designation_key: str = "Bezeichnung"
    colour_pset_suffix: str = "_SPEZ"
    colour_key: str = "Darstellungsfarbe Sektor"
    busbar_function_key: str = "Sammelschienenfunktion"   # in OBJ_FS_86_SPEZ, «Ja» beim Sammelschienensektor
    knife_pset: str = "OBJ_FS_27_LO"                       # IfcBoolean «Trennmesser eingebaut», hier immer FALSE
    knife_key: str = "Trennmesser eingebaut"

    # die beiden Portnetze, {Schlüssel in plant.yaml: Wert von IfcDistributionSystemEnum}
    networks: tuple[tuple[str, str], ...] = (("connections", "ELECTRICAL"),
                                             ("control", "CONTROL"))
    power: str = "ELECTRICAL"
    port_predefined_type: str = "CABLE"

    # Namen, um Mitglieder und Antriebe aus dem Suffix herzuleiten
    contact_wire_prefix: str = "FD_"
    perimeter_prefix: str = "FS_"
    drive_prefix: str = "MA_"
    rod_prefix: str = "G_"
    sector_long_name: str = "Sektor {key}"
    assembly_name: str = "Schaltposten"
    assembly_predefined: str = "TRACTION_SWITCHING_ASSEMBLY"

    true_words: frozenset[str] = frozenset({"yes", "ja", "true", "1"})

    @property
    def network_map(self) -> dict[str, str]:
        """Die Netze als dict: Schlüssel in plant.yaml -> SystemType."""
        return dict(self.networks)

    @property
    def colour_pset(self) -> str:
        """Der Name des Property Sets mit der Sektorfarbe, z. B. OBJ_FS_86_SPEZ."""
        return f"{self.fdk_sector[0]}{self.colour_pset_suffix}"

    def is_true(self, value: str | None) -> bool:
        """True für «yes», «ja», «true» oder «1», gross oder klein geschrieben."""
        return (value or "").strip().lower() in self.true_words

    def long_name(self, key: str) -> str:
        """Der lange Name eines Sektors, z. B. «Sektor A»."""
        return self.sector_long_name.format(key=key)

    @classmethod
    def from_variant(cls, variant: Any | None) -> "Conventions":
        """Liest die Abschnitte mapping und naming der Variante; was fehlt, bleibt Vorgabe."""
        if variant is None:
            return cls()
        m = variant.section("mapping")
        n = variant.section("naming")
        fdk = m.get("fdk") or {}
        psets = m.get("psets") or {}
        base = cls()

        def pair(key: str, default: tuple[str, str]) -> tuple[str, str]:
            """Ein Paar (FDK-id, FDK-Name) aus der Variante, sonst die Vorgabe."""
            value = fdk.get(key)
            return (str(value[0]), str(value[1])) if value else default

        networks = m.get("networks")
        return cls(
            fdk_sector=pair("sector", base.fdk_sector),
            fdk_post=pair("post", base.fdk_post),
            fdk_drive=pair("drive", base.fdk_drive),
            fdk_separator=str(fdk.get("separator", base.fdk_separator)),
            fdk_feed_types=frozenset(fdk.get("feed_types") or base.fdk_feed_types),
            fdk_live=frozenset(fdk.get("live_types") or base.fdk_live),
            fdk_contact_wire=fdk.get("contact_wire", base.fdk_contact_wire),
            root_system=str(m.get("root_system", base.root_system)),
            perimeter_object_type=str(m.get("perimeter_object_type", base.perimeter_object_type)),
            pset_catalogue=psets.get("catalogue", base.pset_catalogue),
            pset_designation=psets.get("designation", base.pset_designation),
            designation_key=psets.get("designation_key", base.designation_key),
            colour_pset_suffix=psets.get("colour_suffix", base.colour_pset_suffix),
            colour_key=psets.get("colour_key", base.colour_key),
            busbar_function_key=psets.get("busbar_function_key", base.busbar_function_key),
            knife_pset=psets.get("knife_pset", base.knife_pset),
            knife_key=psets.get("knife_key", base.knife_key),
            networks=tuple(networks.items()) if networks else base.networks,
            power=m.get("power", base.power),
            port_predefined_type=m.get("port_predefined_type", base.port_predefined_type),
            contact_wire_prefix=n.get("contact_wire_prefix", base.contact_wire_prefix),
            perimeter_prefix=n.get("perimeter_prefix", base.perimeter_prefix),
            drive_prefix=n.get("drive_prefix", base.drive_prefix),
            rod_prefix=n.get("rod_prefix", base.rod_prefix),
            sector_long_name=n.get("sector_long_name", base.sector_long_name),
        )
