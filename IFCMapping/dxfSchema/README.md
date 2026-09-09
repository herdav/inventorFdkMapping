# dxfSchema — reading the plant schema from DXF

Reads a single-line plant diagram as DXF and derives its topology: which
switch feeds which sector, where a section insulator separates.  From that
it writes the `plant.yaml` fdkMapping reads.  Step 1 of IFCMapping, runs on
its own as well.

```
python -m dxfSchema input/plan.dxf                       # writes to dxfSchema/out/
python -m dxfSchema input/plan.dxf --edits config/edits.json --model model.ifc
python -m dxfSchema input/plan.dxf --export projects/X/config   # plant.yaml there as well
python dxfSchema/dxfSchemaGui.py [input/plan.dxf]        # own window
```

Without an argument the command line takes the newest drawing under
`projects/` and the newest IFC next to it.  `--variant` chooses a variant
folder other than the first under `variants/`.

Produced:

| File | Content |
|---|---|
| `plant.yaml` | the plant configuration in the form fdkMapping reads, every line with its provenance as a comment |
| `schema.json` | the complete extraction with provenance per value, machine-readable |
| `schema.svg` | the schema redrawn from the extraction, to compare with the original |
| `bericht.md` | what was recognised, what was assumed, what is still open |

## How it works

The drawing carries its meaning in the layer names: the conductors of a
sector lie on a `Sektor -*` layer, switching devices are block references
on `Schalter`, insulators on `Streckentrenner`, everything inside the post
on `Schaltposten`.  What the layers do not say, the geometry says.

1. Every `LINE` and `LWPOLYLINE` becomes a segment, every `INSERT` a symbol.
2. Union-find over the segment endpoints yields the electrical components.
   A feeder clamps onto the middle of the busbar, not onto its end, so
   every point that lies *on* a segment is connected as well.
3. A switching device and the gap of an insulator interrupt the network by
   themselves, so the components split exactly where they should.
4. The component above a switch names the sector through its layer.  If it
   lies on no sector layer and leaves the sheet, the switch is presumably
   the feed-in.  An arrow symbol on the conductor turns the presumption
   into a fact.
5. An insulator bridges the two components left and right of its gap.

The simulation is the same reachability search as in railbim: ports as
nodes, a closed switching device as an internal edge, breadth-first search
from the feed ports.  The port names are the ones of the exported
`plant.yaml`, so exactly the network fdkMapping writes into the IFC is
checked.

## Provenance of every value

Every derived value is a `Field` with its provenance: `org` stands so in
the drawing, `vermutet` had to be assumed, `edit` was set by hand, `offen`
is missing.  Manual settings lie as JSON next to the drawing
(`<name>.edits.json`) or where `--edits` points, and are applied again on
every read.  A setting that matches a fact of the drawing is no setting; a
setting that confirms an assumption is.  A setting that refers to something
the drawing no longer has is reported and dropped.

## Model check

Every name in `plant.yaml` must hit an element in the IFC, otherwise
fdkMapping cannot find it.  With `--model` (or the IFC field in the window)
the designations are read straight from the IFC file, without ifcopenshell.
Names the model does not know appear as findings with a suggestion:
*"ST_AB gibt es im Modell nicht, das Modell kennt ST_AD"*.  Then either
name the part in Inventor according to the convention or set the model
name here.

## Conventions

The names follow the variant (`variants/<name>/variant.yaml`, sections
`drawing` and `naming`).  For the switching post:

| What | Rule | Source |
|---|---|---|
| switch | `S_<label>` | text next to the block on layer `Schalter` |
| busbar | `SS_1`, ports `in` and `out<n>` per feeder `S_<n>` | variant |
| contact wire | `FD_<key>`, ports `feed` and `end` | sector key |
| section insulator | `ST_<a><b>` from the two sector keys, ports `p1`, `p2` | derived, can be overridden |
| sector | key `<key>`, `long_name` `Sektor <key>`, colour from the layer ACI | key by hand, colour org |
| feed-in | `feeds: [S_1.in]` | assumed when the conductor leaves the sheet |
| default position | `default_states: {ST_xy: open}` | assumed |
| `control`, `drives`, `assembly` | from the previous `plant.yaml` or derived from the model | template or model |

The sector keys come from the layer name (`Sektor -Grün` becomes `Gruen`).
The 3D model uses `A`, `B`, `C` (`FD_A`, `FS_A`), and the drawing says
nothing about which colour is which letter.  That is the one link that
always comes by hand: set the key in the `Sektoren` tab, then the contact
wire is called `FD_A`, the sector `Sektor A` and the insulator `ST_AB`.

## The window

Left the schema, right the links, below the report.

* A click on a switch or insulator opens or closes it; the sectors take
  the colour of their reachability from the feed-in.  A closed insulator
  feeds backwards.  `Grundstellung`, `Alle zu`, `Alle auf` switch through.
* What the script cannot settle is marked orange: in the schema with a
  `?`, in the tables as status, in the tab with a counter.  Names the model
  does not know are red with `≠`.
* Manual settings are blue, dashed in the schema, `✎ manuell` at the
  sector.  `Original (org)` shows only what the drawing says.  Undo and redo
  (Ctrl+Z, Ctrl+Y) go back setting by setting.
* `plant.yaml exportieren` asks where `control`, `drives` and `assembly`
  come from: the existing file, another YAML in the folder, or derived.  An
  existing file is backed up as `plant.yaml.bak`.

## Layout

```
conventions.py   what the drawing is and how things are named, from the variant
dxf/             reading the drawing, no interpretation yet
  reader.py        read DXF: group codes, ENTITIES, layer table
  geometry.py      points with tolerance, union-find
  extract.py       geometry: segments, symbols, components
derive.py        components: switches, insulators, sectors, plant (Schema)
fields.py        Field: a value and its provenance
model.py         Schema with the effective values
edits.py         read, apply and save manual settings
modelcheck.py    designations of the IFC, comparison
status.py        what is still open per object
wiring.py        the port graph
simulate.py      reachability
checks.py        the findings of the report
export/          what a run writes
  plantyaml.py     plant.yaml with provenance comments
  outputs.py       schema.json, schema.svg, bericht.md
pipeline.py      load_schema() and run()
cli.py           command line
gui/             canvas.py (schema), links.py (tables), panel.py (both with
                 report and undo), window.py (own window)
```

Reading (`dxf/`) knows nothing about switches, the core knows nothing
about files, `export/` only writes.  A module imports downwards, never up.

The script guesses nothing silently: what does not follow from the drawing
stands as a finding in the report, as provenance in `plant.yaml` and as an
open link in the window.  Other layer or block names, bus couplers or
several busbars need a variant of their own.
