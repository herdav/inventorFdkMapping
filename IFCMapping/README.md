# IFCMapping — from the single-line diagram to a simulable IFC model

Desktop application for traction power switching posts.  From the
single-line diagram (DXF) and the IFC export from Revit it produces an
IFC4.3 model according to the SBB object type catalogue (FDK), in which
switching states can be simulated and the model checked against an IDS.
Three steps per project, several projects side by side, every intermediate
state kept.  Everything runs locally, nothing leaves the machine.

```
pip install -r requirements.txt
python ifcmapping.py                        # start page with all projects
python ifcmapping.py projects/<name>        # open one project directly
```

The application opens on its start page; a project is loaded when it is
chosen there or named on the command line.  `Neues Projekt` asks for a
name, the variant (the plant type, see below), the drawing and the IFC
export.  Projects live under `projects/`, which is yours and stays out of
git.

## The three steps

**1  Schema aus DXF.** The drawing is read and the topology derived: which
switch feeds which sector, where a section insulator separates, which text
names the feeder line.  A click on a switch operates it, the sectors take
the colour of their state; a section insulator has no position, it never
conducts.  Every busbar is a sector of its own, and a sector fed from two
frames names both bays.  What the drawing does not say is set in the
tables on the right (role, sector and feeder line of a switch, name and
sides of an insulator, key of a sector) and can be taken back with undo
and redo.  Every name is checked against the IFC model.  At the end the
step writes `config/plant.yaml`, the plant configuration for step 2; the
sections the drawing cannot know (`control`, `drives`, `assembly`) are
kept from the previous file.

**2  FDK-Mapping.** The IFC export from Revit consists of
`IfcBuildingElementProxy` only.  The step turns them into the proper IFC4.3
classes with the FDK property sets, creates ports and connections, builds
sectors, drive systems, the root system over the sectors and the assembly,
and checks three graph rules.  Where the catalogue and the plant logic
part, the model follows the catalogue and registers the deviation: the
section insulator is a switching device without a knife, the perimeter
body of a sector is no catalogue object, the root system has no catalogue
type (see `fdkMapping/README.md`).
First as a dry run, then written: `out/mapping/<name>_fdk.ifc`,
`model.json` and `bericht.md`.  `plant.yaml` can be edited in the tab next
to the report, and the `Modell (IFC-Eingang)` tab shows the IFC as it arrives: every
type with its mapping row, every occurrence with its designation and GUID,
what is wrong with a name, and what `plant.yaml` names that the model
lacks, so a finding of the report can be traced to a part.

**3  Simulation und Prüfung.** The enriched model in 3D: a click on a
switching device, and its sector goes dead.  Two views: the switching
state, which paints every live part in the colour of its sector and every
dead part grey, and the object type.  The switches as toggle switches
with a dot in the same colour, the IFC as a collapsible structure tree
from the project down to the ports, an inspector
that keeps apart what the IFC says and what the simulation makes of it,
and the check against the IDS of the variant with a report.  The default
switch positions come from `plant.yaml` by way of `model.json`; the IFC
itself has no place for them.  A section insulator is an
`IfcSwitchingDevice` by catalogue but carries `Trennmesser eingebaut =
FALSE`: it never conducts and has no toggle.  A sector fed from two sides
is live as long as one side is.  A logic table lists every combination of
switch positions with the sectors each one leaves live; a row chosen there
is set in the view.  The IDS is the variant's by default; step 3 can choose
another one, change it or write a new one, kept under `config/ids/` of the
project.

**Konfiguration.** Next to the steps, the card *Konfiguration* in the
sidebar opens everything that steers the project: `variant.yaml`,
`mapping.csv` as a table, the IDS with its rules, and the two project
files `edits.json` and `plant.yaml`.  While the project runs on the
default of its variant, the files are shown but locked; `Im Projekt
anpassen` copies them into the project, and from then on they are
editable there (see *Variants* below).  A saved change turns the steps
that read the file stale.

A step is *done* once it ran on the current files.  When one of its inputs
changes afterwards (the manual settings, `plant.yaml`, the IFC, the
configuration it reads) or an earlier step becomes stale, it turns
*stale* and has to run again.  Step 3
also turns stale when its model is reloaded by hand, because the check
result is gone with it.  A step whose output is missing is *open*.

## Projects

A project is a folder:

```
projects/<name>/
  project.json          name, variant, inputs, the IDS of step 3, status of the steps
  input/                drawing (DXF) and IFC export
  config/
    edits.json          manual settings from step 1
    plant.yaml          plant configuration, written by step 1, editable in step 2
    variant/            the project's own copy of the variant, only once adapted:
                        variant.yaml (with based_on), mapping.csv, the IDS
    ids/                IDS files step 3 chose, changed or wrote, only once it did
  out/
    schema/             schema.json, schema.svg, bericht.md
    mapping/            <name>_fdk.ifc, model.json, bericht.md
    simulation/         szenario.json (switch positions), pruefung.json, pruefbericht.md
  history/              snapshots, see below
```

The start page shows how the three steps and their files hang together; a
click on a box opens a short description of it.  `Neues Projekt` creates
the folder and copies drawing and IFC into
`input/`.  `Projekt öffnen` takes any folder with a `project.json`.  Every
open project is a tab; projects under `projects/` appear on the start page
by themselves.

## Snapshots

After step 1 and step 2 the application stores a snapshot, a copy of
`config/` (the project's own configuration included), `out/` and
`project.json` under `history/`.  Further snapshots
are taken with `Sichern …` under a name of your choice.  `Zurück zu diesem
Stand` resets the files to that state; the current state is stored first as
"vor Wiederherstellung" so nothing is lost.  `Bereinigen …` deletes
several snapshots at once; it suggests the automatic ones except the three
newest, never one saved under a name, and shows how much space they take.  Within step 1 there is undo
and redo for every single setting; the switch positions of step 3 are kept
in `szenario.json` on every change.

## Variants: the defaults, and a project's own copy

Everything that describes the plant type sits in one folder under
`variants/`, the *default* of that type:

```
variants/schaltposten/
  variant.yaml                 layer names of the drawing, designations and
                               port names, FDK object types, property sets, colours
  mapping.csv                  Revit type name, FDK object type, IFC class
  sbb-fdk-schaltposten.ids     check rules (buildingSMART IDS 1.0)
```

The three steps read their conventions from there and nowhere else.
Another plant type is another folder with the same files; a project names
its variant in `project.json`.  What a `variant.yaml` leaves unset falls
back to the built-in default of the package, which equals the
`schaltposten` variant.  The FDK catalogue the variant refers to
(`fdk-specification-17.0.0-de-DE.xlsx`) is reference material and not part
of the repository.

The IDS has one rule per FDK object type: whatever carries that
`ObjectTypeID` must have the IFC class `mapping.csv` gives it.  The
applicability of such a rule names every class a part of the model can
have, `IFCBUILDINGELEMENTPROXY` included, and the requirements the one
demanded, so a part mapped to the wrong class is reported, not skipped.
`tests/test_contracts.py` keeps the rules and `mapping.csv` in step.

The application never writes into `variants/`.  A project that needs
something different takes a copy: `Im Projekt anpassen` on the
*Konfiguration* page puts `variant.yaml`, `mapping.csv` and the IDS into
`<project>/config/variant/`, with `based_on: schaltposten` at the top of
the yaml, and the project runs on that copy from then on.  Whatever the
copy does not say itself is taken from the default it is based on.  The
sidebar and the start page say which one is in force: *Vorgabe
Schaltposten*, or *eigene, aus Schaltposten*.  `Zurück zur Vorgabe`
drops the copy; `Als neue Vorgabe ablegen` turns it into a new folder
under `variants/` that other projects can choose.

## The tools on their own

The steps are independent packages and run without the application, from
the command line or with their own window:

```
python -m dxfSchema projects/X/input/plan.dxf --edits projects/X/config/edits.json \
    --export projects/X/config
python dxfSchema/dxfSchemaGui.py

python -m fdkMapping projects/X/input/model.ifc --plant projects/X/config/plant.yaml --dry-run
python fdkMapping/fdkMappingGui.py

python -m ifcSimulation projects/X/out/mapping/model_fdk.ifc --open S_2
python ifcSimulation/ifcSimulationGui.py
```

What each package does is in its README: [dxfSchema](dxfSchema/README.md),
[fdkMapping](fdkMapping/README.md), [ifcSimulation](ifcSimulation/README.md).  How
they interact and what the interfaces between them are is in
[ARCHITECTURE.md](ARCHITECTURE.md).

## Tests

```
python -m unittest discover
```

runs the contract tests (`plant.yaml`, `model.json`, the enriched IFC,
`variant.yaml` and that `mapping.csv` agrees with the IDS), the interface
tests (the panels and functions the app relies on), the step status and
configuration logic, the six simulation tests of ifcSimulation, the GUI smoke
tests, which build every panel and page on Qt's offscreen platform
without opening a window, and the regression test of step 1 on the
drawing in `tests/fixtures/` (the example reduced to its layer table and
entities).  The same suite runs inside the application: menu *Tests →
Tests ausführen*, one row per layer with what it guards, one per test
with its result and duration, the message of a failed test below.
`python -m tests.runner` prints the same run as JSON lines.
The full chain from drawing to check runs as well when the example project
is on the machine.

## Layout

```
ifcmapping.py        starts the application
app/                 window, start page, project view, project model, snapshots;
                     steps/ the three step pages, config/ the configuration page
common/              report, variant reader, text editor, colour theme, designation
                     helpers (names.py: FD_Blau stands for FD_Blau:1), generic
                     widgets (shared)
dxfSchema/           step 1: read the drawing (dxf/), derive the topology,
                     write plant.yaml (export/)
fdkMapping/          step 2: enrich the IFC according to the FDK
ifcSimulation/             step 3: port graph, simulation, 3D view, IDS check
variants/            the defaults per plant type, never written by the app
tests/               contract and interface tests with fixtures
projects/            your projects (not in git)
ARCHITECTURE.md      packages, contracts, interfaces
```

Code and configuration keys are English, the user interface and the
reports German.  Domain terms stay German (`Sektor`, `Bezeichnung`,
`Schaltposten`), IFC class names English.

## Dependencies

| Package | For |
|---|---|
| PySide6 | user interface and 3D view (OpenGL 3.3) |
| ifcopenshell | reading and writing IFC, geometry for the 3D view |
| pyyaml | `variant.yaml` and `plant.yaml` |
| numpy | triangles for the 3D view |

The extraction from the DXF and the simulation need none of them; the
command line of dxfSchema runs on plain Python, pyyaml only for the export.
