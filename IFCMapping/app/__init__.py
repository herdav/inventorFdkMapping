"""
app — the IFCMapping desktop application: one window, several projects,
three steps per project.

    main.py         starts the application
    window.py       the main window: start page plus one tab per open project
    startpage.py    the projects on disk, new project, open folder
    projectview.py  one project: step cards and history on the left, the
                    current step on the right
    steps/          the three step pages (schema, mapping, simulation)
    project.py      Project: folder layout, inputs, step status, project.json
    history.py      snapshots of a project ("Arbeitsstände") and their restore
    workspace.py    recently opened projects
    widgets.py      header, path rows, step cards, history panel
    viewer3d.py     the OpenGL viewer of the simulation step
    dialogs.py      new project, IDS rules, IDS report
"""
