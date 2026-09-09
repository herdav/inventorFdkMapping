# railbim — switching simulation and IDS check

The switching simulation of the railBIM web app as a Python package: read
the enriched IFC, build the port graph, compute reachability, colour
elements through lenses, check the model against an IDS, and show all of
it in a 3D view with structure tree and inspector.  Step 3 of IFCMapping,
runs on its own as well.

```
python -m railbim model_fdk.ifc                        # sectors and switches in Grundstellung
python -m railbim model_fdk.ifc --open S_2 ST_AB       # with these switches open
python -m railbim model_fdk.ifc --ids rules.ids --report pruefbericht.md
python -m railbim model_fdk.ifc --dump model.json      # the graph as railbim reads it
python -m railbim model.json                           # without IFC and geometry
python railbim/railbimGui.py [model_fdk.ifc]           # own window
```

Without `--ids` the command line takes the IDS of the variant (`--variant`,
otherwise the first under `variants/`); `--no-ids` skips the check.  The
exit code is 1 when the model cannot be read, 2 when the check finds
violations.

## Where the data comes from

`railbim.ifc.read_ifc()` reads from the IFC the same structure fdkMapping
writes as `model.json` (contract `railbim-model/1`), plus the triangles per
element for the 3D view, a flat view of every entity for the IDS check, and
the structure tree.  `railbim.modeljson.load_model_json()` reads a finished
`model.json`, then without geometry.

| Field | IFC source |
|---|---|
| `gid` | `GlobalId`, the only key |
| `name` | Pset `SBB-CFF-FFS_LO.Bezeichnung`, else `Name` |
| `type`, `fdk` | Pset `SBB-CFF-FFS.ObjectTypeName` / `.ObjectTypeID` |
| `class`, `predefined` | IFC class and `PredefinedType` |
| `switchable` | `IfcSwitchingDevice` |
| `ports[]` | `IfcRelNests`: element → `IfcDistributionPort` |
| `connections[]` | `IfcRelConnectsPorts` |
| `feeds[]` | every ELECTRICAL port no `IfcRelConnectsPorts` touches and that is a `SOURCE` (every untouched one when none is) |
| sector | `IfcSystem` whose `IfcRelAssignsToProduct` points at a port; that port is `originPort` |
| drive system | `IfcSystem` whose `IfcRelAssignsToProduct` points at an element; that element is `drives` |
| `members` | `IfcRelAssignsToGroup` |
| `serves` | `IfcRelServicesBuildings` → `IfcSpatialZone` |
| `colour` | Pset `OBJ_FS_86_SPEZ."Darstellungsfarbe Sektor"` |
| structure | `IfcRelAggregates`, `IfcRelContainedInSpatialStructure`, `IfcRelNests` from the `IfcProject` down; the systems as a second root |

The feed-in is not an object: a power port that hangs on nothing inside
the model is fed from outside.  The IFC knows no switch position; after
reading, every switching device is closed.  The default positions come
from the `model.json` fdkMapping writes next to the IFC
(`adopt_default_state`), which carries `defaultState` from `plant.yaml`.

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
* **A sector is live exactly when its `originPort` is reachable.**  That
  is the `IfcRelAssignsToProduct` from the IFC.
* **An insulator never conducts.**  `predefined == INSULATOR` gets no
  internal edge, ports or not.
* **Every use case is a lens.**  `lens.paint(element, context)` returns
  colour and opacity; the 3D view knows neither sectors nor states.  Two
  lenses: the switching state, which paints a live part in the colour of
  its sector (the busbar and the feeder bay, which belong to no sector, in
  the plain live colour) and a dead part grey, and the object type.  A
  bay belongs to the sector of the contact wire its port is wired to, so
  the second feeder of a sector, on the other busbar, is painted like the
  first; an insulator between two sectors belongs to neither.  The
  same rule, `state_colour`, gives the lists and the inspector their dots.
  On screen a lens is called "Ansicht".

## The window

Left the views, the switching devices as toggle switches with a dot that
is filled in the sector colour when the device is under tension, the
sectors with the switches that feed them, and the check card.  With the
object type view a palette can be chosen (Okabe-Ito, safe for colour-blind
readers, is the default; three more) and a legend lists every object type
in the model with its colour and count; the choice is kept in the
scenario.
In the middle the 3D view: orbit with the left mouse button, pan with the
right one, zoom with the wheel, `Home` or `F` frames everything, a double
click on a row of the tree frames that element.  A click selects the
element under the cursor; see-through elements (masts, brackets, anything
outside the power network) let the click through to the element behind.
Right the structure of the IFC, project down to the ports, with a filter
line and the lens colour in front of every element, and below it the
inspector, which separates "Aus dem IFC" from "Aus Simulation und
Bedienung".

## The IDS check

`railbim.ids` reads a buildingSMART *Information Delivery Specification*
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
simulate.py      LIVE / DEAD / AUSSERHALB, feeders of a sector, islands
lenses.py        colour per element
ids.py           read, describe, run and persist an IDS check
locate.py        where models are looked for by default
cli.py           command line
gui/
  viewer.py      Viewer3D: QOpenGLWidget with colour-id picking
  tree.py        StructureTree
  inspector.py   Inspector
  controls.py    LensBar, SwitchList, SectorList, CheckCard
  dialogs.py     the rules and the report of an IDS, saving an image
  panel.py       SimulationPanel, what the app embeds
  window.py      the standalone window
tests/           six tests against testanlage.json, the hand-written twin
                 of the test model (with ST_AD open in Grundstellung)
```
