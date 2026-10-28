# ifcSimulation — switching simulation and IDS check

The switching simulation as a Python package: read
the enriched IFC, build the port graph, compute reachability, colour
elements through lenses, check the model against an IDS, and show all of
it in a 3D view with structure tree and inspector.  Step 3 of IFCMapping,
runs on its own as well.

```
python -m ifcSimulation model_fdk.ifc                        # sectors and switches in Grundstellung
python -m ifcSimulation model_fdk.ifc --open S_2 ST_AB       # with these switches open
python -m ifcSimulation model_fdk.ifc --ids rules.ids --report pruefbericht.md
python -m ifcSimulation model_fdk.ifc --dump model.json      # the graph as ifcSimulation reads it
python -m ifcSimulation model.json                           # without IFC and geometry
python ifcSimulation/ifcSimulationGui.py [model_fdk.ifc]           # own window
```

Without `--ids` the command line takes the IDS of the variant (`--variant`,
otherwise the first under `variants/`); `--no-ids` skips the check.  The
exit code is 1 when the model cannot be read, 2 when the check finds
violations.

## Where the data comes from

`ifcSimulation.ifc.read_ifc()` reads from the IFC the same structure fdkMapping
writes as `model.json` (contract `ifcSimulation-model/1`), plus the triangles per
element for the 3D view, a flat view of every entity for the IDS check, and
the structure tree.  `ifcSimulation.modeljson.load_model_json()` reads a finished
`model.json`, then without geometry.

| Field | IFC source |
|---|---|
| `gid` | `GlobalId`, the only key |
| `name` | Pset `SBB-CFF-FFS_LO.Bezeichnung`, else `Name` |
| `type`, `fdk` | Pset `SBB-CFF-FFS.ObjectTypeName` / `.ObjectTypeID`; a perimeter zone outside the catalogue has its `ObjectType` as type and no `fdk` |
| `class`, `predefined` | IFC class and `PredefinedType` |
| `insulating` | `PredefinedType INSULATOR`, or a switching device whose Pset `OBJ_FS_27_LO."Trennmesser eingebaut"` is FALSE: the section insulator without a knife |
| `switchable` | `IfcSwitchingDevice` that is not insulating |
| `ports[]` | `IfcRelNests`: element → `IfcDistributionPort` |
| `connections[]` | `IfcRelConnectsPorts` |
| `feeds[]` | the ELECTRICAL ports no `IfcRelConnectsPorts` touches: those of a feeder line (`ObjectTypeID` OBJ_FS_68), else those marked `SOURCE`, else all of them |
| sector | `IfcSystem` whose `IfcRelAssignsToProduct` point at ports; those are its `originPorts`, one per feed |
| drive system | `IfcSystem` whose member actuator moves a switch through `IfcRelFlowControlElements`; that switch is `drives` |
| network | `IfcDistributionSystem` over the sectors, with what lies upstream of them as members |
| `members` | `IfcRelAssignsToGroup` |
| `serves` | `IfcRelReferencedInSpatialStructure` with the sector as related element → `IfcSpatialZone` |
| `colour` | Pset `OBJ_FS_86_SPEZ."Darstellungsfarbe Sektor"` |
| structure | `IfcRelAggregates`, `IfcRelContainedInSpatialStructure`, `IfcRelNests` from the `IfcProject` down; the systems as a second root |

The feed-in is where the plant hangs on the outside world: the free port
of the feeder line, or, when the model has none, the port marked `SOURCE`.
The IFC knows no switch position; after reading, every switching device is
closed.  The default positions come from the `model.json` fdkMapping
writes next to the IFC (`adopt_default_state`), which carries
`defaultState` from `plant.yaml`.

## The rules

* **`gid` is the only key** between graph, geometry, tree and check.
  Never match by name or by order.
* **Two port networks that never touch.**  `systemType` is `ELECTRICAL`
  or `CONTROL`.  The reachability search runs in the power network only,
  and the internal edge of an element joins only ports of the same system
  type.  Otherwise the control cable would count as a current path.
* **The simulation is two-valued.**  `LIVE` or `DEAD`, plus `AUSSERHALB`
  for elements without power ports.  The subject is the sector concept, not
  the work on site; earthing there happens with earthing rods, an action
  and not a plant state.
* **A sector is live exactly when one of its `originPorts` is reachable.**
  Those are the `IfcRelAssignsToProduct` from the IFC, one per feed; a
  sector fed from two frames stays live while one of them feeds it.  A
  member without power ports (a further piece of the contact wire) and
  the perimeter take the sector's state; a member with ports, such as a
  switch on the busbar, keeps what its ports say.
* **An insulating element never conducts.**  A section insulator without a
  knife (`Trennmesser eingebaut = FALSE`, the only kind this variant
  knows) and a `PredefinedType INSULATOR` get no internal edge, ports or
  not, and no toggle.
* **Every use case is a lens.**  `lens.paint(element, context)` returns
  colour and opacity; the 3D view knows neither sectors nor states.  Two
  lenses: the switching state, which paints a live part in the colour of
  its sector and a dead part grey, and the object type.  The busbar sector
  carries the feed colour, so the busbar and the supply bay are painted in
  it; a bay carries the colour of the sector it switches, also when it is
  a member of the busbar sector or switches the busbar sector of a second
  frame from behind; an insulator between two sectors belongs to
  neither.  The same rule, `state_colour`, gives the lists and the
  inspector their dots.  On screen a lens is called "Ansicht".

## The window

Left the views, the switching devices as toggle switches with a dot that
is filled in the sector colour when the device is under tension, the
sectors with the switches that feed them, and the check card.  Next to
`Grundstellung`, `Logiktabelle …` opens a window with every combination of
the switch positions, one row each (1 closed, 0 open), and the state of
every sector in it (1 live, 0 dead); a live sector sits on a light shade
of its colour, a closed switch is bold on a lighter ground; choosing a row
sets it in the panel,
the window stays open and follows a switch moved by hand.  `Im
Hauptfenster anzeigen` docks the table below the 3D view, `Als Fenster
lösen` takes it out again.  `IDS` on the
check card shows the rules, and `IDS öffnen` there hands the IDS to an
editor window where it can be changed; the IDS of a variant opens
read-only and is copied first.  The report stays open while objects are
chosen from it.  With the
object type view a palette can be chosen (Okabe-Ito, safe for colour-blind
readers, is the default; three more) and a legend lists every object type
in the model with its colour and count; the choice is kept in the
scenario.  A click on a type in the legend shows it alone: its parts in
their colour, every other part grey; a second click shows all again.
In the middle the 3D view: orbit with the left mouse button, pan with the
right one, zoom with the wheel, `Home` or `F` frames everything, a double
click on a row of the tree frames that element.  A click selects the
element under the cursor; see-through elements (masts, brackets, anything
outside the power network) let the click through to the element behind.
A pause of the pointer over an element shows its designation.
Right the structure of the IFC, project down to the ports, with a filter
line and the lens colour in front of every element, and below it the
inspector, which separates "Aus dem IFC" from "Aus Simulation und
Bedienung".

## The IDS check

`ifcSimulation.ids` reads a buildingSMART *Information Delivery Specification*
1.0 and holds the entities of the IFC against it.  Checked are the facets
`entity`, `attribute` and `property` with `simpleValue`, `xs:enumeration`,
`xs:pattern`, length and value bounds, the cardinality `required`,
`prohibited`, `optional`, and `minOccurs` / `maxOccurs` of the
applicability.  `classification`, `material` and `partOf` are not
implemented; a rule that uses one counts as *untested* and never as passed.
The report names the violating objects per rule with a reason, can be
written as Markdown, and the result round-trips through JSON so a window
can show it again later.

## Layout

```
conventions.py   property sets, power network, colours, the IDS of the variant
model.py         Index: the model indexed once; Loaded: model, geometry, entities,
                 structure; Node: one row of the tree
ifc.py           read the IFC (ifcopenshell), geometry in metres and Z-up, structure
modeljson.py     read model.json, adopt defaultState from the sidecar
graph.py         adjacency per network, breadth-first search
simulate.py      LIVE / DEAD / AUSSERHALB, feeders of a sector, islands, the
                 combinations of the logic table
lenses.py        colour per element
ids.py           read, describe, run and persist an IDS check; a new IDS to start from
locate.py        where models are looked for by default
cli.py           command line
gui/
  viewer.py      Viewer3D: QOpenGLWidget with colour-id picking, designation on hover
  tree.py        StructureTree
  inspector.py   Inspector
  controls.py    LensBar, SwitchList, SectorList, CheckCard
  dialogs.py     the rules and the report of an IDS, saving an image
  logictable.py  LogicTable: every combination of switch positions, docked
                 below the 3D view or in a LogicTableWindow
  idseditor.py   IdsEditor: an IDS as text, with its rules
  panel.py       SimulationPanel, what the app embeds
  window.py      the standalone window
tests/           simulation tests against testanlage.json, the hand-written
                 twin of the test model (with the knife-less separator ST_AD)
```
