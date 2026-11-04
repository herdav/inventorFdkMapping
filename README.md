# Inventor BIM

Werkzeuge für BIM-Modelle aus Autodesk Inventor, am Beispiel eines
Bahnstrom-Schaltpostens.

| Ordner | Inhalt |
|---|---|
| [ifcMapping](ifcMapping/README.md) | Desktop-Anwendung: vom Einlinienschema (DXF) über den Revit-Export zu einem IFC4.3-Modell nach dem SBB-Fachdatenkatalog, mit Schaltsimulation und IDS-Prüfung. Enthält die eigenständigen Pakete dxfSchema, fdkMapping und ifcSimulation; [ARCHITECTURE.md](ifcMapping/ARCHITECTURE.md) beschreibt, wie sie zusammenspielen. |
| [restructureAssembly](restructureAssembly/README.md) | Inventor-Add-in und iLogic-Regeln, die eine Baugruppe für den IFC-Export umbauen. |

Die Kataloge (FDK) und lokale Hilfsskripte liegen nicht im Repository, die
beiden Testanlagen unter `ifcMapping/projects/` mit Zeichnung und IFC-Modell
schon.
