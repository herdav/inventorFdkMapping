# fdkMapping

Enriches an IFC from the chain Inventor → Revit with plant semantics
following the SBB data catalogue FDK R17.0.0 (section 03 Fahrstrom).
`IfcBuildingElementProxy` becomes the matching IFC 4.3 entity, the names
become ports, connections, sectors and perimeters. Step 2 of ifcMapping, also
runs on its own.

```
python -m fdkMapping model.ifc --plant config/plant.yaml --dry-run   # check first
python -m fdkMapping model.ifc --plant config/plant.yaml             # then write
python fdkMapping/fdkMappingGui.py [model.ifc]                       # own window
```

`mapping.csv` comes from the variant (`--variant`) unless `--mapping` names
another. Output goes to `--out-dir`, by default `fdkMapping/out/`.

**Always start with `--dry-run`.** It runs everything, checks the
configuration against the model and writes nothing. In the window this is
the mode `Probelauf`, the default.

**Export IFC4X3_ADD2 from Revit.** The railway classes and enumerations of
the FDK exist from IFC 4.3 on. With IFC4 the script reports what is missing
and falls back to `USERDEFINED` with `ObjectType`.

| Output | Contents |
|---|---|
| `<name>_fdk.ifc` | the enriched model |
| `model.json` | the port graph, see below |
| `bericht.md` | what was done, what is missing, which checks fail |

## Configuration

`mapping.csv` (in the variant) holds per Revit type name: FDK object type,
IFC class, type class, PredefinedType, role, switchable. `plant.yaml` (in the
project) describes one plant:

```yaml
feeds: [SPL_1.in]       # root of reachability
connections:            # power network, the first port feeds
  - [SPL_1.out, S_1.in]
  - [S_1.out, SS_1.in]
  - [SS_1.out2, S_2.in]
  - [S_2.out, FD_A.feed]
ports: [S_8.out]        # optional: terminals without counterpart
control:                # control network, cabinet to motor drive
  - [SA_1.ctrl2, MA_2.ctrl]
default_states: {}      # anything not named is closed
sectors:
  SS_1: {long_name: "Sektor SS_1", busbar: true, members: [SS_1, S_2],
         colour: "#d64541", source: S_1.out}
  A: {long_name: "Sektor A", colour: "#b0479f", source: S_2.out}
  C: {long_name: "Sektor C", colour: "#1f96a8",
      source: [S_3.out, S_7.out]}  # fed from two frames
drives: {S_1: , S_2: }  # one drive system per switch
assembly:
  name: "Schaltposten SP 1"
  exclude_types: [Fahrdraht, Fahrleitungssektor, Streckentrenner, Speiseleitung]
```

What the model already tells is derived, not configured: parts and placement,
the FDK type through the Revit type name, sector members and perimeters
through the name suffix (`A` gives `FD_A`, `FS_A`), drives through the number
(`S_3` gives `MA_3`, `G_3`).

## What it does

1. **Reclassify parts.** Each proxy becomes its class from `mapping.csv`.
   GlobalId, name, placement and geometry stay. Each occurrence gets
   `SBB-CFF-FFS` (`ObjectTypeID`, `ObjectTypeName`) and `SBB-CFF-FFS_LO`
   (`Bezeichnung`). A row without `fdk_id` gets `USERDEFINED`. A section
   insulator gets `Trennmesser eingebaut = FALSE`.
2. **Reclassify types** as the FDK column `IFC4x3-Mapping_Type` says.
3. **Detach perimeters** from the spatial containment: an `IfcSpatialZone`
   overlays, it does not contain.
4. **Ports and connections** for exactly the ports in `plant.yaml`:
   `connections` as `ELECTRICAL`, `control` as `CONTROL`. Connected ports
   are `SOURCEANDSINK`, free ends `SOURCE` (feed) or `SINK` (outgoing).
5. **Sectors.** One `IfcSystem` (OBJ_FS_86) per sector, fed through
   `IfcRelAssignsToProduct` to the outgoing port of a switch, one per feed.
   The perimeter is an `IfcSpatialZone` linked through
   `IfcRelReferencedInSpatialStructure`.
6. **Drive systems.** One `IfcSystem` (OBJ_FS_175) per switch. The drive acts
   on the switch through `IfcRelFlowControlElements`.
7. **Root system.** An `IfcDistributionSystem ELECTRICAL` aggregates the
   sectors and holds what lies above them.
8. **Assembly.** `IfcElementAssembly TRACTION_SWITCHING_ASSEMBLY` (OBJ_FS_90)
   over the station. Catenary and feeder line stay outside.
9. **Check.** B1: every sector has a feed. B2: every switching device has at
   least two power ports. B3: with all switches closed, every live conductor
   is reachable from a feed. Only the power network counts, and a section
   insulator is no edge. B4: every conductor (contact wire, busbar) is a
   member of exactly one sector.
10. **Write** IFC, `model.json` and report.

## The key relation

"Switch `S_2` feeds sector A" reads

```
IfcRelAssignsToProduct(RelatedObjects=[Sektor A], RelatingProduct=Port S_2.out)
```

A sector is live exactly when one of these ports is reachable.
`IfcRelAssignsToGroup` only says *belongs to*: contact wires to their sector,
switches to the busbar sector.

## Deviations from the catalogue

| Catalogue | Model | Why |
|---|---|---|
| Section insulator with `Trennmesser eingebaut` | the property is always FALSE | this variant only knows insulators without blades, they never conduct |
| Perimeter: the zone OBJ_FS_116 groups sectors | `IfcSpatialZone USERDEFINED`, `ObjectType Sektorperimeter`, no `ObjectTypeID` | one body per sector, below the sector |
| No object for the whole plant | `IfcDistributionSystem ELECTRICAL` | the sectors need a container, `IfcRelDeclares` a root |
| No relation from sector to switch | `IfcRelAssignsToProduct` sector → port, one per feed | as the schema documents for `IfcDistributionCircuit` |
| No relation from drive to switch | `IfcRelFlowControlElements` | the schema's own relation for it |
| No relation from sector to perimeter | `IfcRelReferencedInSpatialStructure` | `IfcRelServicesBuildings` is deprecated |
| No rule for ports | `SOURCEANDSINK` on connected ports | power flows both ways |

## Terms

| Name | Meaning | FDK | IFC 4.3 |
|---|---|---|---|
| `S_n` | circuit breaker in a bay | OBJ_FS_158 | `IfcSwitchingDevice` / `SWITCHDISCONNECTOR` |
| `MA_n` | motor drive of the switch | OBJ_FS_56 | `IfcActuator` / `ELECTRICACTUATOR` |
| `G_n` | linkage from drive to switch | OBJ_FS_176 | `IfcMechanicalFastener` |
| `M_n` | mast | OBJ_FS_144 | `IfcColumn` |
| `F_n` | foundation | OBJ_FS_2 | `IfcFooting` / `PAD_FOOTING` |
| `QS_n` | cross beams carrying switches and drives | OBJ_FS_47 | `IfcDiscreteAccessory` / `BRACKET` |
| `SS_n` | busbar | OBJ_FS_89 | `IfcCableSegment` / `BUSBARSEGMENT` |
| `SPL_n` | feeder line from the substation | OBJ_FS_68 | `IfcCableSegment` / `CONDUCTORSEGMENT` |
| `SA_n` | switch cabinet | OBJ_FS_60 | `IfcDistributionBoard` / `SWITCHBOARD` |
| `ST_x-y` | section insulator between two sectors | OBJ_FS_27 | `IfcSwitchingDevice` / `SWITCHDISCONNECTOR` |
| `FD_x` | contact wire of a sector | OBJ_FS_23 | `IfcCableSegment` / `CONTACTWIRESEGMENT` |
| `FS_x` | perimeter body of a sector | none | `IfcSpatialZone` / `USERDEFINED` |
| `Sektor x` | sector, the logical switching group | OBJ_FS_86 | `IfcSystem` |
| `Sektor SS_n` | busbar sector, `Sammelschienenfunktion = Ja` | OBJ_FS_86 | `IfcSystem` |
| | drive system | OBJ_FS_175 | `IfcSystem` |
| | root system above the sectors | none | `IfcDistributionSystem` / `ELECTRICAL` |
| | the station as a whole | OBJ_FS_90 | `IfcElementAssembly` / `TRACTION_SWITCHING_ASSEMBLY` |

`M_n` is the mast, the motor is `MA_n`. Object types, IFC mappings and
property set names come from the catalogue
`fdk-specification-17.0.0-de-DE.xlsx`, which is not in the repository.

## model.json

The port graph in the contract `ifcSimulation-model/1`, as ifcSimulation reads
it:

| Field | Contents |
|---|---|
| `schema` | `"ifcSimulation-model/1"`, ifcSimulation rejects any other |
| `model` | `name`, `units`, `geometry`, `sourceFile` |
| `elements[]` | `gid`, `name`, `type`, `fdk`, `class`, `predefined`, `switchable`, `insulating`, `pos` |
| `ports[]` | `id` (`S_1.in`), `gid`, `el`, `flow`, `systemType` |
| `connections[]` | `a`, `b` (port ids), `systemType` |
| `feeds[]` | port ids, roots of reachability |
| `defaultState` | element gid → `"open"`, anything not named is closed |
| `groups[]` | sectors (`kind: "sector"`), drive systems (`kind: "drive"`), the root (`kind: "network"`) |

## Window

Choose IFC, `plant.yaml` and `mapping.csv` and start the run. The report
fills in while it runs. The switch `Probelauf | Schreiben` decides whether a
run writes; in `Probelauf` a yellow bar says that nothing is written. The
tabs next to the report:

* `plant.yaml`: edit and save with syntax check.
* `Modell (IFC-Eingang)`: the IFC as it arrives, each Revit type with its
  mapping row, each occurrence with name and GUID, what is wrong with a name
  and which names in `plant.yaml` no part carries.
* `model.json (Ergebnis)`: the file of the last run, raw and as adjacency
  list and matrix per network.

## Layout

```
conventions.py   FDK ids, property sets, networks, prefixes, from the variant
config.py        reads mapping.csv and plant.yaml
ifc.py           helpers on ifcopenshell: reclassify, property sets, names
reclassify.py    steps 1 to 3
ports.py         step 4
systems.py       steps 5 to 7
assembly.py      step 8
checks.py        step 9
modeljson.py     model.json
pipeline.py      run_mapping(): all steps, writes the files in step 10
cli.py           command line
inventory.py     the incoming IFC as types and occurrences, for the window
adjacency.py     adjacency list and matrix of a model.json
gui/             worker.py, yamledit.py, modeltree.py, modeljsonview.py,
                 panel.py, window.py
```

## Known limits

* Inventor counts another occurrence as `FD_A:2` and a copied part as type
  `Fahrdraht-2`. The mapping reads both as what they are and notes it.
* The switching state lives only in `model.json`. The FDK has no state
  property for the circuit breaker.
* The spatial structure stays as Revit wrote it. `IfcRailway`, the catenary
  system and positions along an `IfcAlignment` are not modelled.
