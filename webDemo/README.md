# webDemo

A browser version of ifcMapping for presentations. It shows every project under
`ifcMapping/projects/` with the same layout, colours and themes as the desktop app.

Open `site/index.html` in a browser. It runs offline and also works by double-click
(`file://`). No server or internet connection is needed.

## What it does

- **Start page**: flow diagram (click a box for its description) and the project list.
- **Step 1**: the drawing from the DXF. A click on a switch opens or closes it, the
  sectors follow live. Edit and org view, link tables, graph and report.
- **Step 2**: Probelauf and Schreiben replay the recorded run. plant.yaml, the IFC
  from Revit as a tree and model.json as raw text and graph.
- **Step 3**: the enriched model in 3D with ViewCube and axis triad. Switches toggle
  live, the sectors and the 3D view follow. Logiktabelle, Objekttyp lens, structure
  tree, inspector, IDS rules and Prüfbericht.
- **Konfiguration**, **Hilfe** (F1) and the dark and light theme.

Everything except the switching is precomputed. Buttons that would change files are
disabled.

## Update the data

After changing a project, export again from the repository root:

```
python webDemo/export.py
```

`export.py` reads each project the way the app does and writes `site/data/`. The
step 1 and step 2 pages come from the real app panels, run without a window
(`scrape.py`). Nothing in the projects is written.

## Layout

```
webDemo/
  export.py, scrape.py   exporter (Python, needs the ifcMapping environment)
  site/
    index.html
    css/app.css          theme colours of common/theme.py
    js/                  one file per page: start, project, schema, mapping,
                         simulation, viewer, dialogs, help, graph, core
    vendor/three.min.js  three.js r128
    data/                generated: index.js, projects/<id>.js, previews/
```

The simulations in `js/schema.js` and `js/simulation.js` follow
`dxfSchema/simulate.py` and `ifcSimulation/simulate.py`. They must stay equal: a
change there needs the same change here.
