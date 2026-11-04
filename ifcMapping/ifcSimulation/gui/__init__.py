"""
Die Fenster von ifcSimulation: SimulationPanel (3D-Ansicht, Bedienelemente,
Strukturbaum, Inspektor) und das eigenständige MainWindow darum herum.

    viewer      Viewer3D, QOpenGLWidget mit Auswahl über Farb-IDs
    navigation  ViewCube, Umschalter der Projektion und Achsenkreuz darüber
    viewcube    die Rechnung des Würfels: Felder, Treffer, wohin ein Klick dreht
    camera      die Rechnung der Kamera: Blickrichtung, Projektion, Einpassen
    tree        StructureTree, das IFC, wie es zerfällt
    inspector   Inspector, ein Element im Detail
    controls    LensBar, SwitchList, SectorList, CheckCard
    dialogs     IdsRulesDialog, IdsReportDialog, save_image_dialog
    panel       SimulationPanel, das die App einbettet
    window      MainWindow, ifcSimulationGui.py
"""
