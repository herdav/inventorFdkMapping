"""
fdkMapping — reichert ein IFC aus der Kette Inventor → Revit mit der
Schaltsemantik eines SBB-Fahrstrom-Schaltpostens an.

Revit exportiert jedes Bauteil als IfcBuildingElementProxy: Geometrie und
Identität überstehen die Kette, die Semantik nicht.  Dieses Paket stellt sie
aus zwei Konfigurationsdateien wieder her, nach dem SBB-Fachdatenkatalog (FDK
R17.0.0, Fachbereich 03 Fahrstrom).

Module, in der Reihenfolge, in der ein Lauf sie durchgeht:

    conventions   FDK-Kennungen, Property-Set-Namen, Netze, Namenspräfixe
    config        mapping.csv und plant.yaml
    ifc           Hilfsfunktionen auf ifcopenshell: umklassieren, Property Sets, Namen
    reclassify    Schritte 1 bis 3: Vorkommen, Typen, räumliche Zonen
    ports         Schritt 4: Ports und Verbindungen, zwei Netze
    systems       Schritte 5 bis 7: Sektoren, Antriebssysteme, Wurzelsystem
    assembly      Schritt 8: der Schaltposten als IfcElementAssembly
    checks        Schritt 9: B1, B2, B3
    modeljson     der Portgraph als model.json (Contract von ifcSimulation)
    pipeline      run_mapping()
    cli           die Kommandozeile
    inventory     das Eingangs-IFC als Typen und Vorkommen, für das Fenster
    adjacency     eine model.json als Adjazenzliste und -matrix, für das Fenster
    gui/          das Qt-Panel und das eigenständige Fenster
"""

from fdkMapping.conventions import Conventions
from fdkMapping.pipeline import MappingResult, output_targets, run_mapping

__all__ = ["Conventions", "MappingResult", "output_targets", "run_mapping"]
