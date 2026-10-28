"""
ifcSimulation — die Schaltsimulation als Python-Paket.  Liest das angereicherte
IFC (oder eine model.json), baut den Portgraph, berechnet die zweiwertige
Erreichbarkeit, färbt über Linsen ein und prüft das Modell gegen eine IDS.

    conventions   Property-Set-Namen, das Leistungsnetz, die Farben, die IDS
    model         Index: das Modell einmal indexiert, alles andere arbeitet darauf
    ifc           angereichertes IFC -> Modell, Geometrie, flache Entities, Struktur
    modeljson     model.json -> Modell; defaultState aus der Begleitdatei
    graph         Adjazenz pro Netz, Erreichbarkeit per Breitensuche
    simulate      LIVE / DEAD / AUSSERHALB, Einspeiser eines Sektors, Inseln,
                  die Kombinationen der Logiktabelle
    lenses        (Element, Kontext) -> Farbe
    ids           IDS 1.0: lesen, beschreiben, ausführen, berichten, neue IDS
    cli           python -m ifcSimulation model.ifc [--ids rules.ids]
    gui/          SimulationPanel und das eigenständige Fenster (ifcSimulationGui.py)
    tests/        die Simulationstests gegen testanlage.json

Die Graphregeln: gid ist der einzige Schlüssel, Leistungs- und Steuernetz
berühren sich nie, die Simulation ist zweiwertig, ein Sektor steht genau dann
unter Spannung, wenn sein Ursprungsport erreichbar ist, ein Isolator leitet nie.
"""

from ifcSimulation.conventions import Conventions
from ifcSimulation.graph import POWER, default_state, is_open
from ifcSimulation.model import Index, Loaded, Node
from ifcSimulation.simulate import DEAD, LIVE, OUTSIDE, Simulation, islands, simulate, switches_feeding

__all__ = ["Conventions", "POWER", "default_state", "is_open", "Index", "Loaded", "Node",
           "DEAD", "LIVE", "OUTSIDE", "Simulation", "islands", "simulate",
           "switches_feeding"]
