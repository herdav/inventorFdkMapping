# ifcMapping

Desktop app for traction power switching stations. It turns the single-line
diagram (DXF) and the IFC export from Revit into an IFC 4.3 model following
the SBB data catalogue (FDK), simulates switching states in it and checks it
against an IDS. Everything runs locally.

```
pip install -r requirements.txt
python main.py                        # start page with all projects
python main.py projects/<name>        # open one project
```

The GUI is German. `F1` opens the help at the document for the current page.
The switch at the right end of the menu row toggles dark and light theme.

## Steps

| Step | Package | Input | Output |
|---|---|---|---|
| 1 Schema aus DXF | [dxfSchema](dxfSchema/README.md) | drawing (DXF) | `config/plant.yaml`: topology, feeds, sectors |
| 2 FDK-Mapping | [fdkMapping](fdkMapping/README.md) | Revit IFC, `plant.yaml` | `<name>_fdk.ifc`, `model.json`, report |
| 3 Simulation und Prüfung | [ifcSimulation](ifcSimulation/README.md) | enriched IFC | switching states, 3D view, IDS check |

A step is *erledigt* (done) once it ran on the current files. Step 2 counts
only in mode `Schreiben`, a dry run (`Probelauf`) writes nothing. When an
input changes or an earlier step becomes outdated, the step is *veraltet*
(outdated) and has to run again. A step without output is *offen* (open).

## Projects

A project is a folder. Folders under `projects/` appear on the start page by
themselves, any other folder with a `project.json` can be opened.

```
projects/<name>/
  project.json     name, variant, inputs, IDS of step 3, state of the steps
  input/           drawing (DXF) and IFC export
  config/          edits.json and plant.yaml from step 1, variant/ (own copy
                   of the variant), ids/ (IDS chosen or edited in step 3)
  out/             schema/, mapping/, simulation/: what the steps write
  history/         snapshots
```

The start page lists each project with the state of its steps and a preview
of the 3D view (`out/simulation/vorschau.png`, written when step 3 is left,
ignored by git).

The repository holds two test plants and five fault copies of each. All
three steps have run on them.

| Project | Contents |
|---|---|
| `Testanlage-1` | one frame, switches `S_1` to `S_4`, three sectors |
| `Testanlage-2` | second frame, sectors fed from both sides, outgoing bay `S_8` |
| `_P1` to `_P4` | one error in `config/plant.yaml` at `S_2` and sector Magenta, each breaks exactly one graph rule B1 to B4 |
| `_P5` | faulty IFC export (names, Revit types), found by the IDS check |

Each error is marked `Fehler Pn (Testprojekt)`. Running step 1 again on
`_P1` to `_P4` overwrites `plant.yaml` and removes the error.

## Snapshots

After steps 1 and 2 the app stores `config/`, `out/` and `project.json` under
`history/`, `Sichern` adds a named snapshot. `Zurück zu diesem Stand` restores
one and saves the current state first. `Bereinigen` deletes old automatic
snapshots, never named ones. Step 1 has undo and redo per edit.

## Variants

Everything that describes a plant type lives in one folder under `variants/`:
`variant.yaml`, `mapping.csv` and the IDS (see [Variants](variants/README.md)).
The steps read their conventions from there only, and the app never writes
there. On the page *Konfiguration*, `Im Projekt anpassen` copies the variant
into the project, where it can be edited, dropped (`Zurück zur Vorgabe`) or
published as a new variant (`Als neue Vorgabe ablegen`).

## Help

The help window shows the READMEs, [OVERVIEW.md](OVERVIEW.md) and
[ARCHITECTURE.md](ARCHITECTURE.md) as GitHub renders them, with a chapter
tree, history (`Alt+Left`, `Alt+Right`) and search (`Ctrl+F`, `F3`).

## Packages on their own

Each step runs without the app, on the command line or in its own window:

```
python -m dxfSchema projects/X/input/plan.dxf --export projects/X/config
python -m fdkMapping projects/X/input/model.ifc --plant projects/X/config/plant.yaml
python -m ifcSimulation projects/X/out/mapping/model_fdk.ifc --open S_2
python dxfSchema/dxfSchemaGui.py
python fdkMapping/fdkMappingGui.py
python ifcSimulation/ifcSimulationGui.py
```

How they fit together and the contracts between them:
[ARCHITECTURE.md](ARCHITECTURE.md).

## Tests

```
python -m unittest discover
python -m unittest ifcSimulation.tests.test_viewcube tests.test_help tests.test_preview_gl tests.test_look_native tests.test_wheel
```

The first command runs contract, interface, project and GUI tests offscreen,
including the whole chain on `projects/Testanlage-1`. The second runs what
needs OpenGL, QtWebEngine or native Windows events, in invisible windows.

## Layout

```
main.py          starts the app
app/             window, start page, project view, steps/, config/, help/
common/          shared code: report, variant reader, themes, widgets
dxfSchema/       step 1
fdkMapping/      step 2
ifcSimulation/   step 3
variants/        presets per plant type
tests/           tests and fixtures
projects/        projects, including the two test plants
```

Code and READMEs are English. Comments, GUI, reports, OVERVIEW.md and
ARCHITECTURE.md are German. IFC and IDS terms stay English.

## Dependencies

| Package | Used for |
|---|---|
| PySide6 | GUI, 3D view (OpenGL 3.3), help (QtWebEngine) |
| ifcopenshell | reading and writing IFC, geometry |
| pyyaml | `variant.yaml`, `plant.yaml` |
| numpy | triangles of the 3D view |
| markdown-it-py | the help documents |
