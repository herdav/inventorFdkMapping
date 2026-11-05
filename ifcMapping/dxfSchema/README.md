# dxfSchema

Reads the single-line diagram of a plant from a DXF file, derives its
topology (which switch feeds which sector, where a section insulator
separates) and writes the `plant.yaml` that fdkMapping reads. Step 1 of
ifcMapping, also runs on its own.

```
python -m dxfSchema input/plan.dxf                       # writes to dxfSchema/out/
python -m dxfSchema input/plan.dxf --edits config/edits.json --model model.ifc
python -m dxfSchema input/plan.dxf --export projects/X/config
python dxfSchema/dxfSchemaGui.py [input/plan.dxf]        # own window
```

Without arguments it takes the newest drawing under `projects/`. `--model`
names the IFC to check the names against (default: the newest under
`projects/`), `--no-model` skips the check, `--variant` picks a variant.

| Output | Contents |
|---|---|
| `plant.yaml` | plant configuration for fdkMapping, each line commented with its origin |
| `schema.json` | everything derived, with the origin of each value |
| `schema.svg` | the schema redrawn from the derived data |
| `bericht.md` | what was found, what was assumed, what is open |

## How it works

The drawing carries its meaning in layer names: conductors of a sector on
`Sektor -*`, switches as blocks on `Schalter`, section insulators on
`Streckentrenner`, the station on `Schaltposten`.

1. Every `LINE` and `LWPOLYLINE` becomes a segment, every `INSERT` a symbol.
2. Union-find over the segment ends gives the electrical components. A point
   lying on a segment is joined too, since bays attach to the middle of the
   busbar.
3. Switches and insulator gaps split the network by themselves.
4. The component above a switch names its sector through its layer. If it
   leaves the sheet instead, the switch is a feeder bay. The drawing cannot
   tell incoming from outgoing, so the window offers both; an arrow symbol on
   the conductor decides.
5. A section insulator sits between the components on both sides of its gap,
   searched along the rotation of its block. It has no position and never
   conducts.
6. A busbar is what the lower terminals of switches share. Two frames give
   `SS_1` and `SS_2`, counted from the left. Each busbar is a sector of its
   own (`Sektor SS_1`). A sector fed from both frames lists both bays.
7. A text `SPL_1` on the station layer above the feeder bay names the feeder
   line. It becomes a part of its own, and `SPL_1.in` is the feed.

The simulation is the same reachability search as in ifcSimulation, on the
port names of the exported `plant.yaml`.

## Origin of each value

Each derived value is a `Field` with its origin: `org` (in the drawing),
`vermutet` (assumed), `edit` (set by hand), `offen` (missing). Edits are
stored as JSON (`<name>.edits.json` or `--edits`) and applied again on every
read. An edit that points to something the drawing no longer has is reported
and dropped.

## Model check

Every name in `plant.yaml` must match an element in the IFC, otherwise
fdkMapping does not find it. The names are read straight from the IFC file,
without ifcopenshell. Unknown names are reported with a suggestion: either
rename the part in Inventor or set the model name here. A name the model only
has in counted pieces (`FD_Gruen:1`, `FD_Gruen:2`) counts as present.

## Naming

Names follow the variant (`variant.yaml`, sections `drawing` and `naming`).
For the switching station:

| What | Rule |
|---|---|
| Switch | `S_<label>`, from the text next to the block |
| Busbar | `SS_1`, `SS_2` from the left, ports `in` and `out<n>` per bay `S_<n>` |
| Contact wire | `FD_<key>`, ports `feed` and `end` |
| Section insulator | `ST_<a>-<b>` from the two sector keys, ports `p1`, `p2` |
| Sector | key from the layer (`Sektor -Grün` gives `Gruen`), `long_name` `Sektor <key>`, colour from the layer |
| Busbar sector | key `SS_n`, `busbar: true`, members the busbar and its switches |
| Feeder line | text `SPL_1`: `feeds: [SPL_1.in]`, `[SPL_1.out, S_1.in]` |
| Outgoing bay | `[SS_2.out8, S_8.in]`, `ports: [S_8.out]`, set by hand |
| Default state | `default_states: {}`, every switch starts closed |
| `control`, `drives`, `assembly` | kept from the previous `plant.yaml` or derived from the model |

If the model uses other keys (letters, numbers), set them in the tab
`Sektoren`. The edit is saved with the project.

## Window

Schema left, links right, report below. A click on a switch opens or closes
it, and the sectors take the colour of their state. Open questions are
orange (`?`), names missing in the model red (`≠`), edits blue. Undo and redo
(`Ctrl+Z`, `Ctrl+Y`) work per edit. `plant.yaml exportieren` asks where
`control`, `drives` and `assembly` come from and keeps the old file as
`plant.yaml.bak`. The tab `Graph` shows the derived port graph as adjacency
list and matrix.

## Layout

```
conventions.py   drawing and naming rules, from the variant
dxf/             reading the drawing: reader.py, geometry.py, extract.py
derive.py        switches, insulators, sectors, plant
fields.py        Field: a value and its origin
model.py         schema with the values in force
edits.py         manual edits
modelcheck.py    names in the IFC
status.py        what is still open per object
wiring.py        port graph
simulate.py      reachability
checks.py        findings of the report
export/          plantyaml.py, outputs.py (schema.json, schema.svg, bericht.md)
pipeline.py      load_schema() and run()
cli.py           command line
gui/             canvas.py, links.py, panel.py, window.py
```

Modules import downwards only: `dxf/` knows nothing about switches, the core
nothing about files, `export/` only writes. The fixtures
`tests/fixtures/testanlage.dxf` and `tests/fixtures/zweigeruest.dxf` keep the
derivation stable (`tests/test_drawing.py`).
