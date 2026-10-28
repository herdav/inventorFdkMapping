# IFCMapping — overview

The short form of the five READMEs of this folder: the application, the
three packages it is made of, and the variants that hold the conventions.
Each section names its source; the full text is there.  How the packages
fit together technically, and what the contracts between them are, is in
[ARCHITECTURE.md](ARCHITECTURE.md).

| Source | Subject |
|---|---|
| [README.md](README.md) | the application: three steps, projects, snapshots, variants, tests |
| [dxfSchema/README.md](dxfSchema/README.md) | step 1: the drawing (DXF) becomes a topology and `plant.yaml` |
| [fdkMapping/README.md](fdkMapping/README.md) | step 2: the Revit IFC becomes an IFC4.3 model according to the FDK |
| [ifcSimulation/README.md](ifcSimulation/README.md) | step 3: simulation, 3D view, IDS check |
| [variants/README.md](variants/README.md) | the defaults per plant type and a project's own copy |

## What the application does

Desktop application for traction power switching posts.  From the
single-line diagram (DXF) and the IFC export from Revit it produces an
IFC4.3 model according to the SBB object type catalogue (FDK R17.0.0,
domain 03 traction power), in which switching states can be simulated and
the model checked against an IDS.  Three steps per project, several
projects side by side, every intermediate state kept.  Everything runs
locally, nothing leaves the machine.

```
pip install -r requirements.txt
python ifcmapping.py                        # start page with all projects
python ifcmapping.py projects/<name>        # open one project directly
```

The application opens on its start page.  `Neues Projekt` asks for a name,
the variant, the drawing and the IFC export.  Projects live under
`projects/`, which is yours and stays out of git.

## The three steps

**1  Schema aus DXF.**  The drawing is read and the topology derived:
which switch feeds which sector, where a section insulator separates,
which text names the feeder line.  A click on a switch operates it, the
sectors take the colour of their state; a section insulator has no
position, it never conducts.  Every busbar is a sector of its own, and a
sector fed from two frames names both bays.  What the drawing does not
say is set in the tables on the right and can be taken back with undo
and redo.  Every name is checked against the IFC model.  The step writes
`config/plant.yaml`; the sections the drawing cannot know (`control`,
`drives`, `assembly`) are kept from the previous file.

**2  FDK-Mapping.**  The IFC export from Revit consists of
`IfcBuildingElementProxy` only.  The step turns them into the proper IFC4.3
classes with the FDK property sets, creates ports and connections, builds
sectors, drive systems, the root system over the sectors and the
assembly, and checks three graph rules.  Where the catalogue and the
plant logic part, the model follows the catalogue and registers the
deviation.  First as a dry run, then written: `out/mapping/<name>_fdk.ifc`,
`model.json` and `bericht.md`.  The `Modell (IFC-Eingang)` tab shows the IFC as it
arrives, so a finding of the report can be traced to a part.

**3  Simulation und Prüfung.**  The enriched model in 3D: a click on a
switching device, and its sector goes dead.  Two views, the switching state
and the object type, the switches as toggle switches, the IFC as a
structure tree, an inspector that keeps apart what the IFC says and what
the simulation makes of it, and the check against the IDS of the variant
with a report.  The default switch positions come from `plant.yaml` by way
of `model.json`; the IFC itself has no place for them.  A section
insulator is an `IfcSwitchingDevice` by catalogue but carries
`Trennmesser eingebaut = FALSE`: it never conducts and has no toggle.  A
sector fed from two sides is live as long as one side is.

**Status per step.**  A step is *done* once it ran on the current files.
When one of its inputs changes afterwards or an earlier step becomes stale,
it turns *stale*.  A step whose output is missing is *open*.

## Projects, configuration, snapshots

A project is a folder with `project.json` (name, variant, inputs, status),
`input/` (drawing and IFC export), `config/` (`edits.json` from step 1,
`plant.yaml`, and once adapted the project's own `variant/`), `out/` (one
folder per step) and `history/`.  Every open project is a tab; projects
under `projects/` appear on the start page by themselves and can be
removed from the list or deleted there.

The card *Konfiguration* opens everything that steers the project:
`variant.yaml`, `mapping.csv` as a table, the IDS, and the two project
files.  A saved change turns the steps that read the file stale.

After step 1 and step 2 the application stores a snapshot of `config/`,
`out/` and `project.json` under `history/`; further ones are taken by hand.
`Zurück zu diesem Stand` resets the files, storing the current state first;
`Bereinigen …` deletes old automatic snapshots in one go.
Step 1 has undo and redo per setting, step 3 keeps the switch positions in
`szenario.json` on every change.

## Variants

Everything that describes the plant type sits in one folder under
`variants/`: `variant.yaml` (layer names, designations and port names, FDK
object types, property sets, colours), `mapping.csv` (Revit type name → FDK
object type → IFC class) and the IDS.  The three steps read their
conventions from there and nowhere else.  `schaltposten` is the SBB
switching post and at the same time the built-in default of the packages.

The application never writes into `variants/`.  `Im Projekt anpassen`
copies the three files into `<project>/config/variant/` with
`based_on: <name>` at the top of the yaml; whatever the copy does not say
itself comes from the default it is based on.  `Zurück zur Vorgabe` drops
the copy, `Als neue Vorgabe ablegen` turns it into a new folder under
`variants/`.  The FDK catalogue the variant refers to
(`fdk-specification-17.0.0-de-DE.xlsx`) is reference material and not part
of the repository.

## dxfSchema — the drawing becomes a topology

The drawing carries its meaning in the layer names: the conductors of a
sector on a `Sektor -*` layer, switching devices on `Schalter`, insulators
on `Streckentrenner`, everything inside the post on `Schaltposten`.  What
the layers do not say, the geometry says.  Lines and polylines become
segments, block references become symbols, and union-find over the
endpoints yields the electrical components; a point lying *on* a segment
counts as connected, because a feeder clamps onto the middle of a busbar.
Switching devices and insulator gaps interrupt the network, so the
components split where they should.  The component above a switch names
its sector; a switch whose conductor leaves the sheet is a supply bay,
incoming or outgoing.  A text `SPL_1` at that conductor names the feeder
line, which then becomes a part of its own with the feed-in on its free
port.  A busbar is what the lower terminals of switches share, so a
drawing with two frames yields `SS_1` and `SS_2`; every busbar is a
sector of its own with the switches on it as members, switched at the
supply bay, or, on a frame without one, at the bays whose sectors are fed
from elsewhere.  A sector fed from both frames names both bays as its
feeds.  A section insulator is wired on both sides and has no position.

Every derived value carries its provenance: `org` stands so in the
drawing, `vermutet` had to be assumed, `edit` was set by hand, `offen` is
missing.  Manual settings lie as JSON and are applied again on every read.
Names in `plant.yaml` that no part of the IFC carries appear as findings
with a suggestion.  The script guesses nothing silently: what does not
follow from the drawing stands in the report, in the yaml and in the
window.

Produced: `plant.yaml`, `schema.json` (the extraction with provenance),
`schema.svg` (the schema redrawn, to compare with the original) and
`bericht.md`.

```
python -m dxfSchema input/plan.dxf --edits config/edits.json --model model.ifc
python dxfSchema/dxfSchemaGui.py
```

## fdkMapping — the model becomes FDK semantics

Two configuration files: `mapping.csv` in the variant holds what every
plant with the same part types shares, `plant.yaml` in the project
describes this one plant — `feeds`, `connections`, `ports`, `control`,
`default_states`, `sectors`, `drives`, `assembly`.  Everything derivable
from the model is not configured: which parts exist, the object type
through the Revit type name, sector members through the name suffix, the
drives through the number.

The run reclassifies parts and type entities according to `mapping.csv`
and gives them the FDK property sets, detaches the perimeters from the
spatial structure, creates exactly the ports of `plant.yaml` and their
connections in two networks (`ELECTRICAL` and `CONTROL`, every connected
port `SOURCEANDSINK`, only the free ends with a direction), builds one
`IfcSystem` per sector and per drive system, one `IfcDistributionSystem`
over the sectors, wraps the post in an `IfcElementAssembly`, and checks
three rules: at least one feed per sector, two power ports per switching
device, every live conductor reachable with all switches closed.

The key relation is
`IfcRelAssignsToProduct(RelatedObjects=[sector], RelatingProduct=port)`,
one per feed: directed, unambiguous, independent of geometry.  A sector
is live exactly when one of those ports is reachable.  Without it there
is no simulation, only a colour table.  The actuator acts on its switch
through `IfcRelFlowControlElements`; the sector serves its perimeter
through `IfcRelReferencedInSpatialStructure`.

Where the model leaves the catalogue, the README registers it: the
section insulator is the catalogue's `IfcSwitchingDevice` with
`Trennmesser eingebaut` always FALSE; the perimeter body of a sector is
no catalogue object (the FDK's Fahrleitungszone is a maintenance
perimeter over several sectors) and becomes an `IfcSpatialZone
USERDEFINED` with `ObjectType Sektorperimeter`; the root system has no
catalogue type; the busbar is a sector with `Sammelschienenfunktion = Ja`.

The export from Revit must be IFC4X3_ADD2; the railway classes and
enumerations of the FDK exist from IFC4.3 on.  Always `--dry-run` first: it
computes everything, checks the configuration against the model and writes
nothing.

Produced: `<name>_fdk.ifc`, `model.json` (the port graph in the contract
`ifcSimulation-model/1`) and `bericht.md`.

```
python -m fdkMapping model.ifc --plant config/plant.yaml --dry-run
python fdkMapping/fdkMappingGui.py
```

## ifcSimulation — simulation and check

Reads from the enriched IFC the same structure fdkMapping writes as
`model.json`, plus the triangles for the 3D view, a flat view of every
entity for the IDS check, and the structure tree; a finished `model.json`
can be read instead, then without geometry.  The rules it holds to:

* `gid` is the only key between graph, geometry, tree and check.  Never
  match by name or by order.
* Two port networks that never touch.  The reachability search runs in the
  power network only, and the internal edge of an element joins only ports
  of the same system type.
* The simulation is two-valued, `LIVE` or `DEAD`, plus `AUSSERHALB` for
  elements without power ports.
* A sector is live exactly when one of its `originPorts` is reachable.  A
  member without ports takes the sector's state, a switch on the busbar
  keeps what its ports say.
* An insulating element never conducts: the section insulator without a
  knife, or a `PredefinedType INSULATOR`, ports or not, state or not.
* The feed-in is the free port of the feeder line, else the port marked
  `SOURCE`.
* Every use case is a lens: `lens.paint()` returns colour and opacity, and
  the 3D view knows neither sectors nor states.  A bay carries the colour
  of the sector it switches, the busbar sector the feed colour.  On screen
  a lens is called "Ansicht".

The IDS check reads a buildingSMART Information Delivery Specification 1.0
and holds the entities of the IFC against it: the facets `entity`,
`attribute` and `property` with values, enumerations, patterns and bounds,
the cardinalities and the occurrence bounds of the applicability.
`classification`, `material` and `partOf` are not implemented; a rule that
uses one counts as untested and never as passed.  The report names the
violating objects per rule and round-trips through JSON.

```
python -m ifcSimulation model_fdk.ifc --open S_2
python -m ifcSimulation model_fdk.ifc --ids rules.ids --report pruefbericht.md
python ifcSimulation/ifcSimulationGui.py
```

The exit code is 1 when the model cannot be read, 2 when the check finds
violations.

## Terms

| Code | Meaning | FDK | IFC4.3 |
|---|---|---|---|
| `S_n` | circuit breaker in a feeder bay | OBJ_FS_158 | `IfcSwitchingDevice` / `SWITCHDISCONNECTOR` |
| `MA_n` | motor drive of the switch | OBJ_FS_56 | `IfcActuator` / `ELECTRICACTUATOR` |
| `G_n` | rod from drive to switch | OBJ_FS_176 | `IfcMechanicalFastener` |
| `M_n` | mast | OBJ_FS_144 | `IfcColumn` |
| `F_n` | foundation | OBJ_FS_2 | `IfcFooting` / `PAD_FOOTING` |
| `QS_n` | cross braces carrying switches and drives | OBJ_FS_47 | `IfcDiscreteAccessory` / `BRACKET` |
| `SS_n` | busbar | OBJ_FS_89 | `IfcCableSegment` / `BUSBARSEGMENT` |
| `SPL_n` | feeder line from the substation | OBJ_FS_68 | `IfcCableSegment` / `CONDUCTORSEGMENT` |
| `SA_n` | switch cabinet | OBJ_FS_60 | `IfcDistributionBoard` / `SWITCHBOARD` |
| `ST_x-y` | section insulator between two sectors, no knife | OBJ_FS_27 | `IfcSwitchingDevice` / `SWITCHDISCONNECTOR`, `Trennmesser eingebaut = FALSE` |
| `FD_x` | contact wire of a sector | OBJ_FS_23 | `IfcCableSegment` / `CONTACTWIRESEGMENT` |
| `FS_x` | perimeter body of a sector | none | `IfcSpatialZone` / `USERDEFINED`, `ObjectType Sektorperimeter` |
| `Sektor x` | sector, the logical switching group | OBJ_FS_86 | `IfcSystem` |
| `Sektor SS_n` | the busbar sector, `Sammelschienenfunktion = Ja` | OBJ_FS_86 | `IfcSystem` |
| | switch drive system | OBJ_FS_175 | `IfcSystem` |
| | the root system over the sectors | none | `IfcDistributionSystem` / `ELECTRICAL` |
| | the switching post as a whole | OBJ_FS_90 | `IfcElementAssembly` / `TRACTION_SWITCHING_ASSEMBLY` |

`M_n` is the mast, not the motor; that one is `MA_n`.  `SS_n` is the
busbar, not the supply; the supply is `SPL_n`.

## Tests and dependencies

```
python -m unittest discover
```

runs the contract tests (`plant.yaml`, `model.json`, the enriched IFC,
`variant.yaml`, and that `mapping.csv` agrees with the IDS), the interface
tests, the step status and configuration logic, the six simulation tests of
ifcSimulation, the GUI smoke tests on Qt's offscreen platform, and the regression
test of step 1 on the drawings in `tests/fixtures/`.  The same suite runs
inside the application under *Tests → Tests ausführen*;
`python -m tests.runner` prints the run as JSON lines.

| Package | For |
|---|---|
| PySide6 | user interface and 3D view (OpenGL 3.3) |
| ifcopenshell | reading and writing IFC, geometry for the 3D view |
| pyyaml | `variant.yaml` and `plant.yaml` |
| numpy | triangles for the 3D view |

The extraction from the DXF and the simulation need none of them.

Code and configuration keys are English, the user interface and the reports
German.  Domain terms stay German (`Sektor`, `Bezeichnung`,
`Schaltposten`), IFC class names English.
