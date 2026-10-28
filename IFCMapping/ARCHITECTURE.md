# IFCMapping — architecture and interfaces

How the application and its three packages fit together, which files and
Python objects form the seams between them, and what to check before a
change crosses one of those seams.  Read this before working on one
package on its own; the tests under `tests/` enforce what is written here.

## 1. Packages and the dependency rule

```
ifcmapping.py ── app/ ───┬──▶ dxfSchema/  ──┐
                         ├──▶ fdkMapping/ ──┼──▶ common/
                         └──▶ ifcSimulation/    ──┘
```

| Package | Role | Depends on |
|---|---|---|
| `common/` | report, variant reader, colour theme, generic widgets, designation helpers (`names.py`) | PySide6, pyyaml |
| `dxfSchema/` | step 1: drawing (DXF) → topology → `plant.yaml` | `common` |
| `fdkMapping/` | step 2: Revit IFC + `plant.yaml` → enriched IFC, `model.json` | `common`, ifcopenshell |
| `ifcSimulation/` | step 3: enriched IFC → port graph, simulation, 3D, IDS check | `common`, ifcopenshell, numpy |
| `app/` | projects, steps, snapshots; composes the three panels | everything above |

The rule: **a package imports itself and `common`, nothing else.**  Never
`dxfSchema` from `fdkMapping`, never `ifcSimulation` from `dxfSchema`.  `common`
imports no package.  `app` is the only place where the three meet.  Each
package runs on its own:

| Package | Command line | Own window | Launcher from anywhere |
|---|---|---|---|
| dxfSchema | `python -m dxfSchema plan.dxf` | `python dxfSchema/dxfSchemaGui.py` | `dxfSchema/dxfSchema.py` |
| fdkMapping | `python -m fdkMapping model.ifc --plant plant.yaml` | `python fdkMapping/fdkMappingGui.py` | `fdkMapping/fdkMapping.py` |
| ifcSimulation | `python -m ifcSimulation model_fdk.ifc` | `python ifcSimulation/ifcSimulationGui.py` | `ifcSimulation/ifcSimulation.py` |

Commands run from the `IFCMapping` folder; the launchers put that folder on
`sys.path` themselves.

## 2. The data flow: files are the interfaces

```
plan.dxf ─────┐
edits.json ───┴─▶ dxfSchema ──▶ plant.yaml ───────────────┐
                     │                                    ▼
                     └─▶ schema.json, schema.svg,     fdkMapping ──▶ <name>_fdk.ifc ──▶ ifcSimulation ──▶ pruefbericht.md
                         bericht.md                   ▲   │                            ▲   │        pruefung.json
                                                      │   └──▶ model.json ─────────────┘   │        szenario.json
                                     revit.ifc ───────┤                                    │
                                     mapping.csv ─────┘                       rules.ids ───┘

variant.yaml ──▶ dxfSchema, fdkMapping, ifcSimulation (through their Conventions)
```

Inside a project the app keeps them here:

| File | Written by | Read by |
|---|---|---|
| `input/<plan>.dxf`, `input/<model>.ifc` | the user | dxfSchema, fdkMapping |
| `config/edits.json` | dxfSchema (SchemaPanel.save_edits) | dxfSchema |
| `config/plant.yaml` | dxfSchema (step 1), the editor in step 2 | fdkMapping |
| `out/schema/*` | dxfSchema | nobody, documentation |
| `out/mapping/<model>_fdk.ifc` | fdkMapping | ifcSimulation |
| `out/mapping/model.json` | fdkMapping | ifcSimulation (defaultState) |
| `out/mapping/bericht.md` | fdkMapping | nobody |
| `out/simulation/szenario.json` | app (step 3) | app (step 3) |
| `out/simulation/pruefung.json`, `pruefbericht.md` | app (step 3) | app (step 3) |
| `variants/<v>/variant.yaml`, `mapping.csv`, `*.ids` | the maintainer, never the app | all three |
| `config/variant/` (the same three files) | app (`app.config`), the Konfiguration page | all three, instead of `variants/<v>/` while it exists |
| `config/ids/*.ids` | app (step 3: chosen, changed or new, `app.config.projectids`) | ifcSimulation, instead of the configuration's IDS while `project.json → ids` names one |

Contracts A to D below describe the four seams.  Everything else a package
writes is its own business.

## 3. Contract A: `plant.yaml` (dxfSchema → fdkMapping)

One YAML document, nine top-level sections, one of them optional.
dxfSchema writes the first six from the drawing and its manual settings and
carries the last three over from a template (usually the previous
`plant.yaml`) or derives them.  fdkMapping reads with
`fdkMapping.config.load_plant` and uses:

| Section | Shape | Used by |
|---|---|---|
| `plant` | `{name, chainage?, source}` | assembly name, model name |
| `feeds` | `[port id, …]` the free end of the feeder line (`SPL_1.in`) when the drawing names one, else the supply bay's terminal (`S_1.in`) | roots of the reachability, `FlowDirection SOURCE`, `model.json` |
| `connections` | `[[a, b], …]` port ids, first feeds second | power network, `SystemType ELECTRICAL`, both ports `SOURCEANDSINK` |
| `ports` (optional) | `[port id, …]` terminals without a partner: the line of an outgoing supply bay leaves the drawing | power ports, `FlowDirection SINK`, so the switch keeps two terminals |
| `default_states` | `{designation: open}` switching devices only; a section insulator has no position | `model.json defaultState` |
| `sectors` | `{key: {long_name, colour, source, busbar?, members?}}`; `source` is one port id or a list of them | one `IfcSystem` per key, one `IfcRelAssignsToProduct` per port in `source`; `busbar: true` marks the busbar sector (`Sammelschienenfunktion = Ja`, members named) |
| `control` | `[[a, b], …]` | control network, `SystemType CONTROL` |
| `drives` | `{switch designation: null}` | one drive system per switch, members `MA_n`, `G_n`; the actuator acts on the switch (`IfcRelFlowControlElements`) |
| `assembly` | `{name, exclude_types}` | the `IfcElementAssembly`; the feeder line stays outside |

Rules:

* A port id is `<designation>.<port>`, for example `S_2.out`.  The
  designation must equal `SBB-CFF-FFS_LO.Bezeichnung` of an element in the
  IFC, the port names follow `variant.yaml → naming.ports`.
* Busbars are numbered from the left, `SS_1`, `SS_2`; a switch hangs on
  the busbar its lower terminal reaches (`SS_2.out7 → S_7.in`).  Every
  busbar is a sector of its own (key `SS_1`, `busbar: true`): the busbar
  and the switches on it are its members, it is switched at the outgoing
  port of its supply bay, or, on a frame without one, at the incoming
  ports of the bays whose sectors are fed from elsewhere.  A sector fed
  from two frames lists both bays in `source`.
* A section insulator (`ST_<a>-<b>`) is wired on both sides and never
  conducts; it gets no entry in `default_states`.  A feeder line is a part
  of its own only when the drawing carries its text (`SPL_1`); then the
  feed-in is its free port and it delivers onto the supply bay.
* The comments dxfSchema writes carry provenance (`org`, `edit`, `vermutet`)
  and are dropped by every YAML reader.  Nothing may depend on them.
* The section names live in `dxfSchema.conventions.Conventions.kept_sections`
  and `fdkMapping.conventions.Conventions.networks`; the test
  `PlantYamlContract` checks that fdkMapping reads no other section.

Fixture: `tests/fixtures/plant.yaml`.

## 4. Contract B: `model.json`, schema `ifcSimulation-model/1` (fdkMapping → ifcSimulation)

Written by `fdkMapping.modeljson.build_model_json`, read by
`ifcSimulation.modeljson.load_model_json`.  The schema
name is one constant on each side (`SCHEMA`), and the test
`ModelJsonContract` keeps them equal.

| Field | Content |
|---|---|
| `schema` | `"ifcSimulation-model/1"` |
| `model` | `id`, `name`, `units`, `geometry` (`"ifc"`: the meshes come from the IFC), `ifcSchema`, `sourceFile`, `source` |
| `elements[]` | `gid`, `name`, `type`, `fdk` (null outside the catalogue), `class`, `predefined`, `role`, `switchable`, `insulating` (never conducts: the section insulator without a knife), `pos` |
| `ports[]` | `id` (`S_1.in`), `gid`, `name`, `el` (element gid), `flow`, `systemType` |
| `connections[]` | `a`, `b` (port ids), `systemType` |
| `feeds[]` | port ids |
| `defaultState` | element gid → `"open"`; anything unnamed is closed |
| `groups[]` | `kind: "sector"` with `originPorts` (the ports the sector is switched at; `originPort` is the first of them, kept for older readers), `busbar`, `members`, `serves`, `colour`; `kind: "drive"` with `drives`, `members`; `kind: "network"` with `members` (upstream of the sectors) and `sectors` |

`ifcSimulation.modeljson.REQUIRED` names the fields a reader refuses to live
without.  The sidecar rule: when ifcSimulation reads an IFC it looks for a
`model.json` in the same folder and, if `model.sourceFile` names the same
model (with or without `_fdk`), takes `defaultState` from it
(`adopt_default_state`).  The IFC itself has no switch positions.

Fixture: `tests/fixtures/model.json`.

## 5. Contract C: the enriched IFC (fdkMapping → ifcSimulation)

`ifcSimulation.ifc.read_ifc` derives the same structure as `model.json` from the
IFC, plus meshes, the structure tree and a flat entity view for the IDS
check.  It relies on exactly this:

| ifcSimulation field | IFC source, written by fdkMapping |
|---|---|
| `gid` | `GlobalId`, the only key anywhere |
| `name` | Pset `SBB-CFF-FFS_LO.Bezeichnung`, else `Name` |
| `type`, `fdk` | Pset `SBB-CFF-FFS.ObjectTypeName` / `.ObjectTypeID`; an object outside the catalogue (the perimeter, `IfcSpatialZone USERDEFINED` with `ObjectType = Sektorperimeter`) has no catalogue pset, its `type` is the `ObjectType` |
| `class`, `predefined` | IFC class and `PredefinedType` |
| `insulating` | `PredefinedType INSULATOR`, or Pset `OBJ_FS_27_LO."Trennmesser eingebaut"` = FALSE on a switching device: the section insulator without a knife (R7) |
| `switchable` | the class `IfcSwitchingDevice`, unless insulating |
| `ports[]` | `IfcRelNests` element → `IfcDistributionPort`, with `FlowDirection`, `SystemType` |
| `connections[]` | `IfcRelConnectsPorts` |
| `feeds[]` | the ELECTRICAL ports no `IfcRelConnectsPorts` touches: those of a feeder line (`ObjectTypeID` in `feed_types`, OBJ_FS_68), else those marked `SOURCE`, else all of them (an outgoing line ends in an untouched `SINK`; every connected port is `SOURCEANDSINK`, R8) |
| sector | `IfcSystem` whose `IfcRelAssignsToProduct` point at **ports** (`originPorts`, one per feed, R4); `busbar` when `OBJ_FS_86_SPEZ.Sammelschienenfunktion` is `Ja` |
| drive | `IfcSystem` one of whose members is the control element of an `IfcRelFlowControlElements`; its `RelatingFlowElement` is `drives` (R5) |
| network | `IfcDistributionSystem` (`ELECTRICAL`, `Bahnstrom 15 kV 16,7 Hz`, R1): its members lie upstream of the sectors, `IfcRelAggregates` names the sectors |
| `members` | `IfcRelAssignsToGroup` |
| `serves` | `IfcRelReferencedInSpatialStructure` with the sector as related element → `IfcSpatialZone` (R6); an older file: `IfcRelServicesBuildings` |
| `colour` | Pset `OBJ_FS_86_SPEZ."Darstellungsfarbe Sektor"` |
| structure | `IfcRelAggregates`, `IfcRelContainedInSpatialStructure`, `IfcRelNests` from `IfcProject` down |
| elements | `IfcElement` and `IfcSpatialZone`, without `IfcElementAssembly` and feature elements |

Simulation rules on top: two networks that never touch (an internal edge
joins only ports of the same `SystemType`), a sector is live exactly when
one of its `originPorts` is reachable, an insulating element never
conducts whatever a state says, a member without power ports of its own
takes its sector's state while a member with ports (a switch on the busbar)
keeps what its ports say.
Names: the sector key is a word (`Cyan`, `A`, `1`); the insulator between
two sectors is `ST_<a>-<b>` (`variant.yaml → naming.separator_name`); a
designation `FD_A_2` or Inventor's counted occurrence `FD_A:2` is a further
piece of `FD_A` and a member of the same sector, and when the model has
only pieces, the plant name stands for the first one (`FD_Blau` →
`FD_Blau:1`, the ports go there, see `common.names`); a type name with a
copy counter (`Fahrdraht-2`) is read as its base type.
The pset and network names come from `variant.yaml → mapping.psets` and
`mapping.power`, read by both `fdkMapping.conventions` and
`ifcSimulation.conventions`.

Test: `EnrichedIfcContract` builds the smallest such IFC with ifcopenshell
and reads it back; `EndToEnd` runs the real chain when the example project
is on disk.

## 6. Contract D: `variant.yaml` (→ all three)

One file per plant type under `variants/<name>/`, read through
`common.variant.Variant`.  Each package turns it into a frozen
`Conventions` object with `Conventions.from_variant(variant)`; the built-in
defaults of every `Conventions` equal the `schaltposten` variant, and
`VariantContract` fails when they drift apart.

| Section | Read by | For |
|---|---|---|
| `naming` | dxfSchema, fdkMapping | designations, prefixes (`feed_line_prefix` for `SPL_1`), port names (`line_in`, `line_out`), long names |
| `drawing` | dxfSchema | layer names, tolerances, ACI colours, `busbar_colour` (the busbar sector's Darstellungsfarbe) |
| `mapping` | fdkMapping, ifcSimulation | `table` (mapping.csv), FDK ids (`separator`, `feed_types`, `live_types`), `root_system`, `perimeter_object_type`, psets (`knife_pset`, `knife_key`, `busbar_function_key`), networks, power, kept sections |
| `simulation` | ifcSimulation | `ids` (file), colours of the state lens |

A new key in `variant.yaml` needs a field in the corresponding
`conventions.py` (with the same default) and a line in
`variants/schaltposten/variant.yaml`; nothing else may read the yaml
directly.

**Defaults and copies.**  The folders under `variants/` are the defaults;
the application never writes there.  A variant.yaml may carry
`based_on: <id>` at its top: then `Variant.get`, `section` and `file`
fall back to that default for every key and file the copy does not have
itself (`Variant.base`), `Variant.effective()` is the merged result the
packages see, and `Variant.files()` names the files that make it up.
The app keeps such a copy at `<project>/config/variant/` when a project
adapts its configuration (`app.config.variants`: `adopt`, `drop`,
`publish`); `Project.variant_folder()` says which one is in force, and
the step fingerprints use `Project.variant_digest()`, a hash of the
effective content, so a copy with a comment header is not a change.
The test `VariantContract` covers the fallback, `Configuration` in
`tests/test_project.py` the copy; `test_mapping_and_ids_agree_on_the_classes`
keeps `mapping.csv` and the IDS of a variant from contradicting each other.

## 7. Python interfaces the app uses

The app composes one panel per step.  A panel is a `QWidget` that knows
files only through the methods below and reports through signals; the step
page around it decides which project file goes where.  These names are
checked by `tests/test_interfaces.py`.

### common

| Object | Purpose |
|---|---|
| `common.report.Report(sink)` | `info/step/note/warn/error`, `summary()`, `as_markdown(title, source, clean_line)`, `ok`; `print_sink`, `silent_sink` |
| `common.variant` | `Variant` (`id`, `name`, `description`, `based_on`, `base`, `get(*keys)`, `section(key)`, `file(*keys)`, `effective()`, `files()`), `load_variant(path, root)`, `find_variants`, `default_variant`, `ROOT`, `VARIANTS_DIR`, `VARIANT_FILE` |
| `common.theme` | `COLOURS`, `STATUS_COLOURS`, `STATUS_WORDS`, `SOURCE_WORDS`, `apply_dark_theme(app)`, `append_log(log, level, text)`, `make_log_pane()` |
| `common.widgets` | `heading`, `muted`, `open_path`, `ToggleSwitch`, `FlowLayout`, `chip`, `chips_row`, `ScrollDialog`, `clear_layout` |
| `common.editor` | `TextFileEditor(validator, placeholder, save_text)`: `load(path)`, `reload()`, `save() -> bool`, `set_read_only(flag, why)`, `text()`, `dirty`, `path`, signal `saved(path)`; `yaml_validator`, `json_validator` |
| `common.graph` | `Edge` (a, b, network), `adjacency_of(edges, network, directed) -> Adjacency` (`nodes`, `neighbours`, `matrix()`, `incoming()`, `edge_count()`), `networks_of`, `natural`, `LEVELS` |
| `common.graphview` | `GraphView(basis)`: `set_edges({level: [Edge]})`, attributes `level`, `network`, `directed` (a `ToggleSwitch`), `list`, `matrix`, `current`; used by step 1 (`dxfSchema.wiring.edges_of`) and step 2 (`fdkMapping.adjacency.edges_of`) |

### dxfSchema

| Object | Signature |
|---|---|
| `gui.panel.SchemaPanel()` | signals `changed()`, `loaded(bool)`, `status(text, level)`; `load(dxf_path, edits_path, model_path, conv)`, `set_model(path)`, `clear()`, `refresh()`, `save_edits() -> bool`, `confirm_discard() -> bool`, `open_items() -> list[str]`, `report() -> Report`, `append(level, text)`, `undo()`, `redo()`; attributes `schema`, `dirty`, `edits_path` |
| `pipeline.load_schema(input, edits, report, model, conv) -> Schema` | read, derive, apply edits, check |
| `pipeline.run(...) -> dict` | the command line in one call |
| `export.outputs.write_outputs(schema, out_dir, report, edits_name)` | `schema.json`, `schema.svg`, `bericht.md` |
| `export.plantyaml.export_plant_yaml(schema, target, report, keep_from, edits_name)` | writes `plant.yaml`, keeps the hand sections |
| `export.plantyaml.template_candidates(folder)` | which YAML to keep sections from |
| `conventions.Conventions.from_variant(variant)` | |

### fdkMapping

| Object | Signature |
|---|---|
| `gui.panel.MappingPanel()` | signals `finished(MappingResult)`, `failed(str)`, `status(text, level)`, `busy_changed(bool)`; `configure(input_path, mapping_path, plant_path, out_dir, conv)`, `missing() -> list[str]`, `start(dry_run=None)`, `shutdown()`, `model_json_path()`; attributes `yaml_editor` (`PlantYamlEditor`, a `common.editor.TextFileEditor`), `model_tree`, `model_json` (`ModelJsonView`: raw, adjacency list and matrix), `handle`, `last_result` |
| `adjacency.edges_of(model)`, `adjacency(model, level, system, directed) -> Adjacency`, `systems_of(model)` | the wiring of a model.json as edges for `common.graph`, from `connections[]` only |
| `pipeline.run_mapping(input, mapping, plant, out_dir, dry_run, report, conv) -> MappingResult` | the nine steps |
| `pipeline.output_targets(input, out_dir) -> {ifc, json, report}` | where the files go |
| `pipeline.MappingResult` | `report`, `dry_run`, `schema`, `products`, `targets`, `written`, `checks` |
| `conventions.Conventions.from_variant(variant)` | |

### ifcSimulation

| Object | Signature |
|---|---|
| `gui.panel.SimulationPanel(conv)` | signals `status(text, level)`, `model_loaded(Loaded)`, `checked(IdsResult)`, `scenario_changed()`, `selection_changed(gid)`, `ids_requested()`; `load_ifc(path) -> bool`, `load_json(path) -> bool`, `clear()`, `set_ids(path)`, `set_conventions(conv)`, `scenario() -> dict`, `apply_scenario(dict) -> bool`, `apply_state(state)`, `run_check() -> IdsResult`, `set_result(result)`, `select(gid)`, `frame(gid)`, `toggle(gid, closed)`, `reset_state()`, `set_lens(id)`, `set_focus_type(key)`, `show_logic_table()`, `dock_logic_table(docked)`, `hide_logic_table()`, `show_rules()`, `show_report()`, `summary()`, `check_summary()`, `snapshot() -> QImage`; attributes `current` (Loaded), `index`, `state`, `sim`, `result`, `ids`, `can_check`, `source_path`, `source_name`, `focus_type`, `logic_table` (`LogicTable`), `logic_window`, `logic_docked`, `dock_box`, `report_dialog` |
| `ifc.read_ifc(path, conv, with_geometry, progress) -> Loaded` | |
| `modeljson.load_model_json(path) -> Loaded`, `adopt_default_state(loaded, ifc_path) -> list[str]` | |
| `model.Index(model)`, `model.Loaded`, `model.Node`, `model.natural_key` | |
| `graph.default_state`, `graph.is_open`, `simulate.simulate(index, state) -> Simulation`, `simulate.switches_feeding`, `simulate.islands`, `simulate.combinations(index) -> (devices, states)`, `simulate.row_of(devices, state) -> int` | the logic table: every combination of positions, at most `MAX_COMBINED` devices |
| `lenses.build_lenses(conv) -> list[Lens]`, `lenses.Context(index, state, sim, conv)`, `lenses.state_colour(el, ctx)` | two lenses, `schaltzustand` and `objekttyp`; `state_colour` is the one rule for live and dead |
| `ids.parse_ids(xml, title) -> Ids`, `run_ids(ids, entities) -> IdsResult`, `result_markdown`, `result_to_json`, `result_from_json`, `describe_facet`, `new_ids_text(title, pset, key)` | |
| `gui.dialogs.IdsRulesDialog(parent, ids, on_run, on_open)`, `IdsReportDialog` (`choose(gid)`), `save_image_dialog` | |
| `gui.logictable.LogicTable`, `LogicTableWindow` | the table: signals `chosen(state)`, `dock_toggled()`, `close_requested()`; `set_model(index, state)`, `set_state(state)`, `set_docked(flag)`, `select_row(row)`, `current_row()`, attribute `model`; the window only holds it (`hold(table)`) while it is not docked |
| `gui.idseditor.IdsEditor`, `ids_validator(text)` | signals `saved(path)`, `copy_requested()`; `load(path, read_only, note, copy_text)`, `confirm_close() -> bool`, attribute `path` |
| `conventions.Conventions.from_variant(variant)` | fields incl. `ids_path` |

### How the app binds them

`app.steps.StepContext.build(project, variant)` holds the project, the
variant and the three `Conventions`; `rebind(variant)` swaps them when
the configuration in force changes, and every page's `reload()` drops
what it holds so that the next `enter()` reads again.  Each step page
(`app/steps/*.py`) creates its panel, passes project paths in, and on the
panel's signals writes the project files and emits `completed(summary)`.
The panels never touch `project.json`, snapshots or the other steps'
files; the only file a panel writes by itself is `edits.json` through
`SchemaPanel.save_edits`, at the path it was given in `load()`.  The
Konfiguration page (`app/config/page.py`) edits the variant files of the
project's copy with `common.editor.TextFileEditor` and
`app.config.table.MappingTableEditor` and emits `changed()`; the
`ProjectView` then rebinds the context and reloads the pages.  Step 3
checks against the IDS the project names (`Project.ids`, a file under
`config/ids/` that `app.config.projectids` copies or writes), else against
`ctx.simulation.ids_path`, and opens it in `ifcSimulation.gui.idseditor.IdsEditor`
when the panel emits `ids_requested()`; the IDS of a variant opens
read-only there and is copied into the project before it changes.

## 8. Step status in the app

`app.project.Project` records per step `done`, `stale` or `open` with a
fingerprint (sha1) of the files the step ran on:

| Step | Runs on | Produces | Done when |
|---|---|---|---|
| schema | `input/*.dxf`, `config/edits.json`, the variant | `config/plant.yaml` | "plant.yaml erzeugen" ran |
| mapping | `config/plant.yaml`, `input/*.ifc`, the variant, `mapping.csv` | `out/mapping/*_fdk.ifc` | a run (not a dry run) finished |
| simulation | `out/mapping/*_fdk.ifc`, the variant, the IDS in force (`Project.ids_in_force()`: the project's own under `config/ids/`, else the configuration's) | `out/simulation/pruefbericht.md` | the IDS check ran on the project's own model |

"The variant" is `Project.variant_digest()`, a hash of the effective
content of the configuration in force (Contract D); the other entries
are file hashes.

`refresh_status()` turns a done step stale when its fingerprint changed
**or an earlier step is stale**, and open when its output is gone.  A page
may also call `invalidate_step()` (step 3 does when the model is reloaded
by hand: the check result is gone, the step is stale until the check runs
again).  A snapshot (`app.history`) copies `config/`, `out/` and
`project.json` into `history/` after steps 1 and 2 and on request;
`cleanup_candidates` suggests the automatic ones beyond the newest three
for `delete_snapshots`.

## 9. Working on one package in isolation

Free to change without telling anyone: everything inside a package that
is not listed in sections 3 to 7.  A contract change is one of these:

* a section or field in `plant.yaml`, `model.json` or the IFC relations,
* a key in `variant.yaml` or a field of a `Conventions`,
* a signal, a method or its parameters on a panel, or one of the functions
  in section 7.

Then, in this order: change the writer and the reader (or the panel and
the page), update the fixture or the builder in `tests/test_contracts.py`,
update the table here, run everything:

```
cd IFCMapping
python -m unittest discover          # contracts, interfaces, project status, simulation, GUI smoke
python -m pyflakes app common dxfSchema fdkMapping ifcSimulation tests
python -m dxfSchema --help && python -m fdkMapping --help && python -m ifcSimulation --help
```

**Every fix brings its test.**  A bug that reached the user is a missing
test.  The change that fixes it adds, in the layer where the bug lived,
the test that would have forced it: the check that `mapping.csv` and the
IDS name the same classes is the pattern.  The suite also runs inside the
app (menu *Tests*), so a run costs nothing but a click.

Conventions that hold everywhere: code, comments and configuration keys in
English; user-facing text and reports in German, with the domain terms as
they are (`Sektor`, `Bezeichnung`, `Schaltposten`); READMEs describe what
the software does, not how it was built; nothing plant-specific outside
`variant.yaml` and the defaults in `conventions.py`.
