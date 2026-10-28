"""
The windows of ifcSimulation: SimulationPanel (viewer, controls, structure tree,
inspector) and the standalone MainWindow around it.

    viewer      Viewer3D, QOpenGLWidget with colour-id picking
    tree        StructureTree, the IFC as it decomposes
    inspector   Inspector, one element in detail
    controls    LensBar, SwitchList, SectorList, CheckCard
    dialogs     IdsRulesDialog, IdsReportDialog, save_image_dialog
    panel       SimulationPanel, what the app embeds
    window      MainWindow, ifcSimulationGui.py
"""
