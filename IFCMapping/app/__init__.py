"""
app — the IFCMapping desktop application: one window, several projects,
three steps per project.

    main.py         starts the application
    window.py       the main window: start page plus one tab per open project
    startpage.py    the flow diagram above, the projects on disk below
    flow.py         the flow diagram: steps, inputs, handovers, results; a click
                    on a box opens its description
    flowtexts.py    the short descriptions behind those boxes
    projectview.py  one project: step cards and history on the left, the
                    current step on the right
    steps/          the three step pages (schema, mapping, simulation)
    config/         the configuration page, the variant copy, the IDS of step 3
    project.py      Project: folder layout, inputs, step status, project.json
    history.py      snapshots of a project ("Arbeitsstände"): restore and cleanup
    workspace.py    recently opened projects
    widgets.py      header, path rows, step cards, history panel
    dialogs.py      new project, new default, snapshot name, snapshot cleanup
    testswindow.py  the test suite in a window
"""
