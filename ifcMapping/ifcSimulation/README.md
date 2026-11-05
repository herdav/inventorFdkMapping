# ifcSimulation

Switching simulation and IDS check for the enriched IFC. It reads the model,
builds the port graph, computes which parts are live, colours them through
lenses and shows everything in a 3D view with structure tree and inspector.
Step 3 of ifcMapping, also runs on its own.

```
python -m ifcSimulation model_fdk.ifc                      # default state
python -m ifcSimulation model_fdk.ifc --open S_2 S_3       # these switches open
python -m ifcSimulation model_fdk.ifc --ids rules.ids --report pruefbericht.md
python -m ifcSimulation model_fdk.ifc --dump model.json    # the graph as read
python -m ifcSimulation model.json                         # without IFC and geometry
python ifcSimulation/ifcSimulationGui.py [model_fdk.ifc]   # own window
```

The command line lists each switching device with position and state and
each sector with the switches it hangs on. Without `--ids` it uses the IDS of
the variant, `--no-ids` skips the check. Exit code 1 means the model is not
readable, 2 that the check found violations.

## Data

`read_ifc()` reads from the IFC the same structure that fdkMapping writes as
`model.json` (contract `ifcSimulation-model/1`), plus the triangles of each
element, a flat view of each entity for the IDS check and the structure
tree. `load_model_json()` reads a `model.json`, without geometry.

| Field | Source in the IFC |
|---|---|
| `gid` | `GlobalId`, the only key |
| `name` | `SBB-CFF-FFS_LO.Bezeichnung`, else `Name` |
| `type`, `fdk` | `SBB-CFF-FFS.ObjectTypeName` and `.ObjectTypeID` |
| `insulating` | `PredefinedType INSULATOR`, or `Trennmesser eingebaut = FALSE` |
| `switchable` | an `IfcSwitchingDevice` that does not insulate |
| `ports[]`, `connections[]` | `IfcRelNests`, `IfcRelConnectsPorts` |
| `feeds[]` | free `ELECTRICAL` ports: of the feeder line, else those marked `SOURCE` |
| sector | `IfcSystem` with `IfcRelAssignsToProduct` to ports, its `originPorts` |
| drive system | `IfcSystem` whose drive moves a switch through `IfcRelFlowControlElements` |
| `members`, `serves` | `IfcRelAssignsToGroup`, `IfcRelReferencedInSpatialStructure` |
| `colour` | `OBJ_FS_86_SPEZ."Darstellungsfarbe Sektor"` |

The IFC has no switch position, so after reading every switch is closed. The
default state comes from the `model.json` that fdkMapping writes next to the
IFC.

## Rules

* **`gid` is the only key** between graph, geometry, tree and check.
* **Two port networks that never touch,** `ELECTRICAL` and `CONTROL`.
  Reachability runs in the power network only.
* **Two states,** `LIVE` and `DEAD`, plus `AUSSERHALB` for elements without
  power ports. Earthing is an action on site, not a plant state.
* **A sector is live exactly when one of its `originPorts` is reachable.** A
  sector fed from two frames stays live while one of them feeds it. Members
  without ports take the state of their sector.
* **An insulating element never conducts** and has no toggle.
* **Each use case is a lens.** `lens.paint(element, context)` returns colour
  and opacity, the 3D view knows neither sectors nor states. Two lenses:
  switching state (live parts in their sector colour, dead ones grey) and
  object type.

## Window

Controls left, 3D view in the middle, IFC structure and inspector right.

* **Ansicht.** `Schaltzustand | Objekttyp` picks the lens. Object types come
  with a palette (default: colour-blind safe Okabe-Ito) and a legend with
  counts; a click on a type shows it alone.
* **Schaltgeräte.** A toggle per device, with a dot filled in the sector
  colour while live. `Logiktabelle` lists every combination of switch
  positions with the sectors it leaves live. A selected row is applied, and
  the table can be docked below the 3D view.
* **Prüfung.** Name of the IDS, number of rules and result. `Bericht` shows
  the result rule by rule, in the app with a button for `pruefbericht.md`; a
  click on a rule shows it in the IDS. `IDS` shows the rules, each entity
  linked to its page in the buildingSMART documentation, and an editor.
* **Struktur** and **Auswahl.** The IFC tree from project to ports (a double
  click frames the element) and the inspector, which separates what the IFC
  says from what the simulation derives.

## 3D view

Metres, Z up. Left mouse rotates, right or middle pans, the wheel zooms.
`Home`, `F` or a double click shows everything. A click selects the element
under the cursor; transparent elements let the click through.

* **ViewCube** top right. A click on a face, edge or corner turns the view
  there (26 directions). Vorne looks from −y, like the south view in Revit. A
  second click on Oben turns the plant until its main direction lies
  horizontal.
* **Projection.** A right click on the cube offers `Perspektivisch` and
  `Orthogonal`, the key `P` switches too. In perspective the cube is drawn in
  perspective as well.
* **Axis triad** bottom left. Arrows for x (red), y (green) and z (blue), each
  name just beyond its tip. When an axis points at the eye, its name stays on
  the side the view came from and glides instead of jumping.

`Ansicht als Bild` saves the view as PNG. In the app, step 3 writes a preview
for the start page to `out/simulation/vorschau.png` when its page is left.

## IDS check

`ifcSimulation.ids` reads a buildingSMART IDS 1.0 and checks the facets
`entity`, `attribute` and `property` (simpleValue, enumeration, pattern,
length and bounds; cardinality required, prohibited, optional; minOccurs and
maxOccurs). `classification`, `material` and `partOf` are not implemented: a
rule that needs one counts as unchecked, never as passed. The result can be
written as Markdown and survives a round trip through JSON. The window shows
entities as `IfcActuator`, the IDS file and the Markdown report keep
`IFCACTUATOR`.

## Layout

```
conventions.py   property sets, power network, colours, the IDS of the variant
model.py         Index, Loaded (model, geometry, entities, structure), Node
ifc.py           reads the IFC: graph, geometry in metres with Z up, structure
modeljson.py     reads model.json, takes defaultState from the companion file
graph.py         adjacency per network, breadth-first search
simulate.py      LIVE, DEAD, AUSSERHALB, feeds of a sector, combinations
lenses.py        colour per element
ids.py           reads, describes, runs and saves an IDS check
locate.py        where models are looked for by default
cli.py           command line
gui/
  viewer.py      Viewer3D: OpenGL view, picking, hover names, image, preview
  camera.py      orbit, projection, fit, main direction
  viewcube.py    the 26 directions and what a click hits
  navigation.py  cube, projection switch and axis triad over the scene
  tree.py        StructureTree
  inspector.py   Inspector
  controls.py    LensBar, PaletteChooser, SwitchList, SectorList, CheckCard
  dialogs.py     rules and report of an IDS, saving an image
  logictable.py  LogicTable, docked or in a LogicTableWindow
  idseditor.py   IdsEditor: an IDS as text, with its rules
  panel.py       SimulationPanel, embedded by the app
  window.py      the window on its own
tests/           test_simulate.py (against testanlage.json), test_viewcube.py
```
