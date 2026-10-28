# fdkMapping — the switching post according to the object type catalogue

Enriches an IFC from the chain **Inventor → Revit** with plant semantics
according to the SBB object type catalogue FDK R17.0.0, domain 03 traction
power.  `IfcBuildingElementProxy` becomes the proper IFC4.3 entities, the
designations become ports, connections, sectors and perimeters.  Step 2 of
IFCMapping, runs on its own as well.

```
python -m fdkMapping model.ifc --plant projects/X/config/plant.yaml --dry-run   # check first
python -m fdkMapping model.ifc --plant projects/X/config/plant.yaml             # then write
python fdkMapping/fdkMappingGui.py [model.ifc]                                  # own window
```

`mapping.csv` comes from the variant (`--variant`, otherwise the first
under `variants/`), `--mapping` takes another one.  Output goes to
`--out-dir`, otherwise `fdkMapping/out/`.

**Always `--dry-run` on the first run.**  It computes everything, checks
the configuration against the model and writes nothing.

**The export from Revit must be IFC4X3_ADD2.**  The railway-specific
classes and enumerations of the FDK exist from IFC4.3 on.  On an IFC4
export `IfcDistributionBoard` for the switch cabinet and the enumeration
values `CONTACTWIRESEGMENT` and `TRACTION_SWITCHING_ASSEMBLY` are missing;
the script reports that and falls back to `USERDEFINED` with `ObjectType`.

Produced:

| File | Content |
|---|---|
| `<name>_fdk.ifc` | the enriched model |
| `model.json` | the port graph in the contract `ifcSimulation-model/1`, see below |
| `bericht.md` | what was done, what is missing, which check rules failed |

## The two configuration files

`mapping.csv` (in the variant) holds for every plant that uses the same
part types: Revit type name, FDK object type, IFC class, type class,
PredefinedType, role, switchable.  `plant.yaml` (in the project) describes
this one plant:

```yaml
feeds: [SPL_1.in]                   # root of the reachability: the feeder line's free port
connections:                        # power network, the first port feeds
  - [SPL_1.out, S_1.in]
  - [S_1.out, SS_1.in]
  - [SS_1.out2, S_2.in]
  - [S_2.out, FD_A.feed]
ports: [S_8.out]                    # optional: terminals without a partner (an outgoing line)
control:                            # control network, switch cabinet to motor drive
  - [SA_1.ctrl2, MA_2.ctrl]
default_states: {}                  # default positions, anything unnamed closed; an insulator has none
sectors:
  SS_1: {long_name: "Sektor SS_1", busbar: true, members: [SS_1, S_2], colour: "#d64541", source: S_1.out}
  A: {long_name: "Sektor A", colour: "#b0479f", source: S_2.out}
  C: {long_name: "Sektor C", colour: "#1f96a8", source: [S_3.out, S_7.out]}   # fed from two frames
drives: {S_1: , S_2: }              # one drive system per switch
assembly: {name: "Schaltposten SP 1", exclude_types: [Fahrdraht, Fahrleitungssektor, Streckentrenner, Speiseleitung]}
```

**Derivable** from the model and therefore not configured: which parts
exist and where they are, the FDK object type through the Revit type name,
the sector members and perimeters through the name suffix (`A` gives
`FD_A`, `FS_A`), the drives through the number (`S_3` gives `MA_3`, `G_3`).
The file only holds what the CAD does not know: the topology, the feed-in,
the default positions, the sector colours.  dxfSchema writes the topology
from the drawing; `control`, `drives` and `assembly` stay by hand.

## What the script does

1. **Reclassify parts.**  Every proxy becomes its class from `mapping.csv`.
   GlobalId, name, placement and geometry stay, every reference in the
   model is redirected.  Per part `Pset SBB-CFF-FFS` with `ObjectTypeID`
   and `ObjectTypeName` and `SBB-CFF-FFS_LO` with the `Bezeichnung`.  A
   row without `fdk_id` is an object outside the catalogue: it gets
   `USERDEFINED` with the `fdk_name` as `ObjectType` and the designation
   only (the perimeter, see below).  A section insulator (OBJ_FS_27) gets
   `OBJ_FS_27_LO."Trennmesser eingebaut" = FALSE`.  The now inapplicable
   `Pset_BuildingElementProxyCommon` is removed.  The FDK psets hang on
   the occurrence only, not on the type: a viewer merges type and
   occurrence psets into one list and would show `SBB-CFF-FFS` twice.
2. **Reclassify type entities.**  `IfcBuildingElementProxyType` becomes
   `IfcColumnType`, `IfcFootingType` and so on, as the FDK names it in the
   column `IFC4x3-Mapping_Type`.
3. **Detach perimeters.**  `IfcSpatialZone` must not appear in
   `IfcRelContainedInSpatialStructure`; it is a non-hierarchical overlay.
4. **Ports and connections.**  Exactly the ports that occur in
   `plant.yaml`, nested through `IfcRelNests`, connected through
   `IfcRelConnectsPorts`.  Two separate networks: `connections` is the
   power network (`SystemType ELECTRICAL`), `control` the control cabling
   (`SystemType CONTROL`).  Every connected port is `SOURCEANDSINK`, power
   flows both ways at 15 kV 16,7 Hz; only the free ends carry a
   direction, `SOURCE` at the feed-in, `SINK` at an outgoing line.
5. **Sectors.**  One `IfcSystem` (OBJ_FS_86) per sector.  The feed comes
   through `IfcRelAssignsToProduct` on the outgoing port of the switch,
   one per feed: a sector fed from two frames has two.  The busbar sector
   (`busbar: true`) holds the busbar and its switches and carries
   `Sammelschienenfunktion = Ja` in `OBJ_FS_86_SPEZ`.  The modelled
   perimeter body is an `IfcSpatialZone USERDEFINED` with `ObjectType
   Sektorperimeter`; the sector serves it through
   `IfcRelReferencedInSpatialStructure` with the sector as related element
   (`IfcRelServicesBuildings` is deprecated in IFC4.3).
6. **Drive systems.**  One `IfcSystem` (OBJ_FS_175) per switch over motor
   drive and rod.  The actuator acts on the switch through
   `IfcRelFlowControlElements`, the schema's relation from a control
   element to the flow element it controls.  Deliberately without a port:
   it would join control and power side in the same part.
7. **Root system.**  One `IfcDistributionSystem ELECTRICAL`
   («Bahnstrom 15 kV 16,7 Hz») aggregates the sectors and holds as direct
   members what lies upstream of them, the feeder line and the supply bay.
   No catalogue object: the FDK has no traction power object for the
   whole plant, and `IfcRelDeclares` needs a root.
8. **Assembly.**  `IfcElementAssembly` with `TRACTION_SWITCHING_ASSEMBLY`
   (OBJ_FS_90) over everything that belongs to the post; the parts are
   placed through the assembly.  The overhead line and the feeder line
   stay outside.
9. **Check.**  B1: every sector has at least one feed assignment.  B2:
   every switching device has at least two power ports.  B3: every live
   conductor is reachable from the feed-in with all switches closed.  The
   search runs in the power network only; ports of different system types
   are never joined, not even inside one part, and a section insulator is
   no edge.
10. **Write.**  IFC, `model.json`, report.

## The key relation

The statement "switch `S_2` feeds sector A" is

```
IfcRelAssignsToProduct(RelatedObjects=[Sektor A], RelatingProduct=Port S_2.out)
```

Directed, unambiguous and independent of geometry.  A sector is live
exactly when one of these ports is reachable.  Without this field there
is no simulation, only a colour table.  `IfcRelAssignsToGroup` on the
other hand says *belongs to* and makes the contact wires members of their
sector, and the switches members of the busbar sector.

## Where the model leaves the catalogue

For a delivery the catalogue is binding; every deviation is registered
here with its reason.

| | Catalogue | Model | Why |
|---|---|---|---|
| Streckentrenner | `IfcSwitchingDevice SWITCHDISCONNECTOR` with `Trennmesser eingebaut` | as the catalogue says, the property always FALSE | this variant knows only separators without a knife; such a part has no position and never conducts, the reachability search treats it so |
| Perimeter of a sector | Fahrleitungszone OBJ_FS_116 groups one or more sectors, a maintenance perimeter | `IfcSpatialZone USERDEFINED`, `ObjectType Sektorperimeter`, no `ObjectTypeID` | the opposite cardinality: one body per sector, below the sector; an `OBJ_FS_116` would let a catalogue check read a maintenance zone |
| Root of the systems | no object for the whole traction power plant | `IfcDistributionSystem ELECTRICAL` | the sectors need a container and `IfcRelDeclares` a root |
| Feed of a sector | no relation between sector and switch | `IfcRelAssignsToProduct` sector → port, "switched at this port", one per feed | the schema documents it for `IfcDistributionCircuit`; the catalogue makes the sector an `IfcSystem`, so the meaning is a convention |
| Drive on switch | Schalterantriebssystem without a link to its switch | `IfcRelFlowControlElements` actuator → switch | the schema's own relation for it |
| Sector on perimeter | – | `IfcRelReferencedInSpatialStructure` sector → zone | `IfcRelServicesBuildings` is deprecated |
| Ports | no rule | `SOURCEANDSINK` on every connected port | power flows both ways; the feed direction is the assignment above |

## Terms

| Code | Meaning | FDK | IFC4.3 |
|---|---|---|---|
| `S_n` | circuit breaker in a feeder bay | OBJ_FS_158 | `IfcSwitchingDevice` / `SWITCHDISCONNECTOR` |
| `MA_n` | motor drive of the switch | OBJ_FS_56 | `IfcActuator` / `ELECTRICACTUATOR` |
| `G_n` | rod from drive to switch | OBJ_FS_176 | `IfcMechanicalFastener` |
| `M_n` | mast | OBJ_FS_144 | `IfcColumn` |
| `F_n` | foundation | OBJ_FS_2 | `IfcFooting` / `PAD_FOOTING` |
| `QS_n` | cross braces carrying switches and drives | OBJ_FS_47 Apparatekonsole | `IfcDiscreteAccessory` / `BRACKET` |
| `SS_n` | busbar | OBJ_FS_89 | `IfcCableSegment` / `BUSBARSEGMENT` |
| `SPL_n` | feeder line from the substation | OBJ_FS_68 Hochspannungskabel | `IfcCableSegment` / `CONDUCTORSEGMENT` |
| `SA_n` | switch cabinet | OBJ_FS_60 | `IfcDistributionBoard` / `SWITCHBOARD` |
| `ST_x-y` | section insulator between two sectors, without a knife | OBJ_FS_27 | `IfcSwitchingDevice` / `SWITCHDISCONNECTOR`, `Trennmesser eingebaut = FALSE` |
| `FD_x` | contact wire of a sector | OBJ_FS_23 | `IfcCableSegment` / `CONTACTWIRESEGMENT` |
| `FS_x` | perimeter body of a sector | none (not OBJ_FS_116) | `IfcSpatialZone` / `USERDEFINED`, `ObjectType Sektorperimeter` |
| `Sektor x` | sector, the logical switching group | OBJ_FS_86 | `IfcSystem` |
| `Sektor SS_n` | the busbar sector, `Sammelschienenfunktion = Ja` | OBJ_FS_86 | `IfcSystem` |
| | switch drive system | OBJ_FS_175 | `IfcSystem` |
| | the root system over the sectors | none | `IfcDistributionSystem` / `ELECTRICAL` |
| | the switching post as a whole | OBJ_FS_90 | `IfcElementAssembly` / `TRACTION_SWITCHING_ASSEMBLY` |

`M_n` is the mast, not the motor; that one is `MA_n`.  `SS_n` is the
busbar, not the supply.  Object types, IFC assignments and property set
names come from the catalogue `fdk-specification-17.0.0-de-DE.xlsx`, which
the variant names as reference; it is not part of the repository.

## model.json

The port graph in the contract `ifcSimulation-model/1`, as ifcSimulation reads it:

| Field | Content |
|---|---|
| `model` | `name`, `units`, `geometry` (`"ifc"`: the bodies come from the IFC), `sourceFile` |
| `elements[]` | `gid`, `name`, `type`, `fdk`, `class`, `predefined`, `switchable`, `insulating`, `pos` |
| `ports[]` | `id` (`S_1.in`), `gid`, `el` (element gid), `flow`, `systemType` |
| `connections[]` | `a`, `b` (port ids), `systemType` |
| `feeds[]` | port ids, roots of the reachability |
| `defaultState` | element gid → `"open"`, anything unnamed counts as closed |
| `groups[]` | sectors (`kind: "sector"` with `originPorts`, `busbar`, `members`, `serves`, `colour`), drive systems (`kind: "drive"` with `drives`) and the root (`kind: "network"` with `members`, `sectors`) |

## The window

Choose IFC, `plant.yaml` and `mapping.csv`, dry run or run; the report
appears in colour while it runs.  In the `plant.yaml` tab the configuration
can be edited and saved with a syntax check.  The `Modell (IFC-Eingang)` tab
shows the IFC as it arrives, before any mapping: every Revit type with the mapping
row it resolves to, every occurrence with its designation and GUID, what
is wrong with a name (a counted occurrence, one nobody renamed, one used
twice), which sections of `plant.yaml` name it, and the names `plant.yaml`
uses that no part carries.  A filter, a switch for "only what needs
attention" and a detail line for the selected row make a finding of the
report traceable to a part; every column can be drawn wider or narrower.
The `model.json (Ergebnis)` tab shows the file the last run wrote, raw
(`Roh`), and under `Graph` its wiring as adjacency list and adjacency
matrix (`common.graphview`, the same view step 1 uses): of the parts or of
the ports, per network (power or control), undirected or in the feeding
direction `plant.yaml` gives (first port feeds the second).  The list
names per node how many and which nodes it is joined to, or, with the
direction, what it feeds and what feeds it; the matrix carries the names
on both axes and explains how to read it below.  Only `connections[]` count; the path through a part
is not a connection.

## Layout

```
conventions.py   FDK ids, property sets, networks, prefixes, from the variant
config.py        read mapping.csv and plant.yaml
ifc.py           ifcopenshell helpers: reclassify, property sets, names
reclassify.py    steps 1 to 3
ports.py         step 4
systems.py       steps 5 and 6
assembly.py      step 7
checks.py        step 8
modeljson.py     model.json
pipeline.py      run_mapping()
cli.py           command line
inventory.py     the input IFC as types and occurrences with their status, for the window
adjacency.py     the wiring of a model.json as adjacency list and matrix, for the window
gui/             worker.py (run in a thread), yamledit.py (plant.yaml editor),
                 modeltree.py (the Modell tab), modeljsonview.py (the model.json tab),
                 panel.py (report, editor, model tree, model.json), window.py (own window)
```

## Known open points in the test plant

* Inventor counts a further occurrence of a part as `FD_A:2` and a copied
  part as type `Fahrdraht-2`.  The mapping reads both as what they are (a
  piece of `FD_A`, the type `Fahrdraht`) and notes it; cleaner names are
  `FD_A_2` and one type per object type.
* The feed-in is the free port of the feeder line `SPL_1` once the model
  carries one; until then the supply bay's terminal `S_1.in` is the root
  of the reachability and stays marked `SOURCE`.
* The switching state is only in `model.json`.  The FDK has no state
  property for the circuit breaker; nothing is invented for it.

The spatial structure `IfcProject → IfcSite → IfcBuilding →
IfcBuildingStorey` stays as Revit wrote it.  The move to `IfcRailway`, the
catenary system and a chainage through `IfcAlignment` or the property set
`SBB-CFF-FFS_Lineare-Gleistrassierung` are deliberately not modelled.
