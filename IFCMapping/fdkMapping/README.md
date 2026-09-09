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
| `model.json` | the port graph in the contract `railbim-model/1`, see below |
| `bericht.md` | what was done, what is missing, which check rules failed |

## The two configuration files

`mapping.csv` (in the variant) holds for every plant that uses the same
part types: Revit type name, FDK object type, IFC class, type class,
PredefinedType, role, switchable.  `plant.yaml` (in the project) describes
this one plant:

```yaml
feeds: [S_1.in]                     # root of the reachability
connections:                        # power network, the first port feeds
  - [S_1.out, SS_1.in]
  - [SS_1.out2, S_2.in]
  - [S_2.out, FD_A.feed]
ports: [S_8.out]                    # optional: terminals without a partner (an outgoing line)
control:                            # control network, switch cabinet to motor drive
  - [SA_1.ctrl2, MA_2.ctrl]
default_states: {ST_AB: open}       # default positions, anything unnamed closed
sectors:
  A: {long_name: "Sektor A", colour: "#b0479f", source: S_2.out}
drives: {S_1: , S_2: }              # one drive system per switch
assembly: {name: "Schaltposten SP 1", exclude_types: [Fahrdraht, Fahrleitungssektor, Streckentrenner]}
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
   and `ObjectTypeName` and `SBB-CFF-FFS_LO` with the `Bezeichnung`.  The
   now inapplicable `Pset_BuildingElementProxyCommon` is removed.  The FDK
   psets hang on the occurrence only, not on the type: a viewer merges
   type and occurrence psets into one list and would show `SBB-CFF-FFS`
   twice.
2. **Reclassify type entities.**  `IfcBuildingElementProxyType` becomes
   `IfcColumnType`, `IfcFootingType` and so on, as the FDK names it in the
   column `IFC4x3-Mapping_Type`.
3. **Detach perimeters.**  `IfcSpatialZone` must not appear in
   `IfcRelContainedInSpatialStructure`; it is a non-hierarchical overlay.
4. **Ports and connections.**  Exactly the ports that occur in
   `plant.yaml`, nested through `IfcRelNests`, connected through
   `IfcRelConnectsPorts`.  Two separate networks: `connections` is the
   power network (`SystemType ELECTRICAL`), `control` the control cabling
   (`SystemType CONTROL`).
5. **Sectors.**  One `IfcSystem` (OBJ_FS_86) per sector.  The feed comes
   through `IfcRelAssignsToProduct` on the outgoing port of the switch.
   The modelled perimeter body stays an `IfcSpatialZone` (OBJ_FS_116) and
   hangs on the sector through `IfcRelServicesBuildings`.
6. **Drive systems.**  One `IfcSystem` (OBJ_FS_175) per switch over motor
   drive and rod, pointing at the switch through `IfcRelAssignsToProduct`.
   Deliberately without a port: it would join control and power side in
   the same part.
7. **Assembly.**  `IfcElementAssembly` with `TRACTION_SWITCHING_ASSEMBLY`
   (OBJ_FS_90) over everything that belongs to the post; the parts are
   placed through the assembly.  The overhead line stays outside.
8. **Check.**  B1: every sector has exactly one feed assignment.  B2: every
   switching device has at least two power ports.  B3: every live
   conductor is reachable from the feed-in with all switches closed.  The
   search runs in the power network only; ports of different system types
   are never joined, not even inside one part.
9. **Write.**  IFC, `model.json`, report.

## The key relation

The statement "switch `S_2` feeds sector A" is

```
IfcRelAssignsToProduct(RelatedObjects=[Sektor A], RelatingProduct=Port S_2.out)
```

Directed, unambiguous and independent of geometry.  A sector is live
exactly when this port is reachable.  Without this field there is no
simulation, only a colour table.  `IfcRelAssignsToGroup` on the other hand
says *belongs to* and makes the contact wires members of their sector.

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
| `SA_n` | switch cabinet | OBJ_FS_60 | `IfcDistributionBoard` / `SWITCHBOARD` |
| `ST_xy` | section insulator between two sectors | OBJ_FS_27 | `IfcDiscreteAccessory` / `INSULATOR` |
| `FD_x` | contact wire of a sector | OBJ_FS_23 | `IfcCableSegment` / `CONTACTWIRESEGMENT` |
| `FS_x` | perimeter body of a sector | OBJ_FS_116 Fahrleitungszone | `IfcSpatialZone` |
| | sector, the logical switching group | OBJ_FS_86 | `IfcSystem` |
| | switch drive system | OBJ_FS_175 | `IfcSystem` |
| | the switching post as a whole | OBJ_FS_90 | `IfcElementAssembly` / `TRACTION_SWITCHING_ASSEMBLY` |

`M_n` is the mast, not the motor; that one is `MA_n`.  `SS_n` is the
busbar, not the supply.  Object types, IFC assignments and property set
names come from the catalogue `fdk-specification-17.0.0-de-DE.xlsx`, which
the variant names as reference; it is not part of the repository.

## model.json

The port graph in the contract `railbim-model/1`, as railbim and the web
app read it:

| Field | Content |
|---|---|
| `model` | `name`, `units`, `geometry` (`"ifc"`: the bodies come from the IFC), `sourceFile` |
| `elements[]` | `gid`, `name`, `type`, `fdk`, `class`, `predefined`, `switchable`, `pos` |
| `ports[]` | `id` (`S_1.in`), `gid`, `el` (element gid), `flow`, `systemType` |
| `connections[]` | `a`, `b` (port ids), `systemType` |
| `feeds[]` | port ids, roots of the reachability |
| `defaultState` | element gid → `"open"`, anything unnamed counts as closed |
| `groups[]` | sectors (`kind: "sector"` with `originPort`, `members`, `serves`, `colour`) and drive systems (`kind: "drive"` with `drives`) |

## The window

Choose IFC, `plant.yaml` and `mapping.csv`, dry run or run; the report
appears in colour while it runs.  In the `plant.yaml` tab the configuration
can be edited and saved with a syntax check.  The `Modell` tab shows the
IFC as it arrives, before any mapping: every Revit type with the mapping
row it resolves to, every occurrence with its designation and GUID, what
is wrong with a name (a counted occurrence, one nobody renamed, one used
twice), which sections of `plant.yaml` name it, and the names `plant.yaml`
uses that no part carries.  A filter, a switch for "only what needs
attention" and a detail line for the selected row make a finding of the
report traceable to a part.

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
gui/             worker.py (run in a thread), yamledit.py (plant.yaml editor),
                 modeltree.py (the Modell tab), panel.py (report, editor, model tree),
                 window.py (own window)
```

## Known open points in the test plant

* The section insulator is an `IfcDiscreteAccessory / INSULATOR`: an
  insulating stretch with no position that never conducts, and that is
  what the IDS of the variant demands.  The drawing tool still lets an
  insulator be opened and closed for a what-if and may write a position
  for it into `default_states`; the mapping leaves that position out of
  the model and says so in the report.
* Inventor counts a further occurrence of a part as `FD_A:2` and a copied
  part as type `Fahrdraht-2`.  The mapping reads both as what they are (a
  piece of `FD_A`, the type `Fahrdraht`) and notes it; cleaner names are
  `FD_A_2` and one type per object type.
* The feed-in is not an object.  `S_1.in` is the root of the reachability.
  Once substation or feeder line are modelled, a part comes before it.
* The switching state is only in `model.json`.  The FDK has no state
  property for the circuit breaker; nothing is invented for it.

The spatial structure `IfcProject → IfcSite → IfcBuilding →
IfcBuildingStorey` stays as Revit wrote it.  The move to `IfcRailway` and a
chainage through the property sets
`SBB-CFF-FFS_Punktuale-Gleistrassierung` are steps of their own.
