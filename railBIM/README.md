# railbim-web — switching simulation in the browser

Static web app for the IFC model of the traction power switching post.
Choose an IFC, click a switch, and the overhead line sector it feeds goes
dead, computed in the browser, without server logic, without a database.

## Running locally

The page has to be served over HTTP, not from `file://`: ES modules and
`fetch()` do not work otherwise.

```bash
python serve.py            # http://localhost:8000   (recommended, in the repo)
npm start                  # the same through package.json
```

The browser asks for a name and a password.  The name is arbitrary, the
password is `railbim2026`, or whatever the environment variable
`RAILBIM_PASSWORD` holds.

**Live Server** in VS Code works as well, but knows no password.

## Password protection on the web host

The page is static; a password in JavaScript would be scenery only.  The
protection therefore lies with the server: `.htaccess` and `.htpasswd` in
the folder set up HTTP Basic Auth for Apache, user `railbim`.  When
deploying, enter the absolute path to `.htpasswd` in `.htaccess`.

`.htpasswd` is deliberately not in the repository, so no password hash
lands on GitHub.  The file is created directly on the server:

```bash
htpasswd -B -c .htpasswd railbim
```

Without the Apache tools one line `railbim:{SHA}<base64(sha1(password))>`
is enough.

On first load the page fetches three.js from jsDelivr, on the first IFC
web-ifc as well (browser cache afterwards).  **Entirely without internet:**

```bash
npm install three web-ifc
```

and activate the commented-out second import map in `index.html` (the one
pointing at `./node_modules/…`).  The `.wasm` file finds itself from there.

## Choosing a model

Two ways sit next to each other in the header:

* the **menu** lists what is registered in `models/index.json`.  An entry
  points either at an `.ifc` or at a finished `model.json`.  `?model=<id>`
  links an entry directly.
* **IFC öffnen …** takes any file from disk.

An `.ifc` is read and converted in the browser in both cases, semantics and
geometry in one pass, nothing is uploaded.  A large model takes a few
seconds; messages about it appear at the bottom left of the 3D view.

## Checking against an IDS

**IDS laden** in the header reads a buildingSMART *Information Delivery
Specification* and first shows it in a window: title, version, author,
purpose, and every rule as a card with *Gilt für* and *Verlangt*, the
values as chips, the cardinality as a tag.  The check runs only on
**Prüfung starten**.  The report opens in a second window, per rule passed,
violated or untested, violated rules expanded with the objects and the
reason.  A click on a name closes the window and selects the part in 3D.
On the left under **Prüfung** a card remains with the tally and the buttons
*Bericht*, *Regeln* and *Erneut prüfen*.  When the model changes, the report
goes, the IDS stays loaded.

Included is `ids/sbb-fdk-schaltposten.ids` with 19 rules on FDK
conformity: FDK object type id and name, designation, per object type the
correct IFC class with `PredefinedType` and name pattern, the display
colour on the sector and the `SystemType` on every port.  The file is
validated against `ids.xsd` 1.0.0.  On the included IFC one rule fails,
the section insulator, see below.

A part of the standard is checked, and `app/ids.js` says in its header
which part: the facets `entity`, `attribute` and `property`, with
`simpleValue`, `xs:enumeration`, `xs:pattern`, length and value bounds, and
the cardinality `required` / `prohibited` / `optional`.  `classification`,
`material` and `partOf` are **not** implemented.  A rule that uses one of
them appears as *untested* and never as passed.

## Tests

```bash
npm test                   # node --test, no dependencies
```

Six tests on the simulation: default positions, isolating a sector,
back-feed through the section insulator, feeder bay open, separation of
power and control network, island search.  They run against
`test/testanlage.json`, the hand-written twin of the IFC, and need neither
browser nor web-ifc.

## Layout

```
index.html                 skeleton, import map, three columns
app/
  main.js                  wiring: choose → read → compute → draw
  ifc.js                   IFC → model.json + geometry, web-ifc as wasm
  ids.js                   read IDS 1.0 and check against it
  graph.js                 port graph, two networks, default positions
  simulate.js              reachability, sector state, island search
  viewer.js                three.js, the only file that knows three
  ui.js                    header, panels, inspector, the two windows
  lenses/                  one view per file: (part, state) → colour
  style.css
models/
  index.json               what the menu offers
  Schaltposten_IFC4X3_ADD2_fdk/…ifc    the enriched IFC
ids/sbb-fdk-schaltposten.ids           the FDK check rules
test/
  simulate.test.mjs
  testanlage.json          hand-written twin, carries the tests
serve.py                   development server with password
.htaccess                  password on the web host (Apache, .htpasswd only there)
```

## Where the data comes from

fdkMapping in the neighbouring folder writes the semantics into the IFC
that the Revit export does not bring along.  `app/ifc.js` reads it back
out:

| Field | IFC source |
|---|---|
| `gid` | `GlobalId`, the only key |
| `name` | Pset `SBB-CFF-FFS_LO.Bezeichnung`, else `Name` |
| `type`, `fdk` | Pset `SBB-CFF-FFS.ObjectTypeName` / `.ObjectTypeID` |
| `class`, `predefined` | IFC class and `PredefinedType` |
| `switchable` | `IfcSwitchingDevice` |
| `ports[]` | `IfcRelNests`: part → `IfcDistributionPort` |
| `connections[]` | `IfcRelConnectsPorts` |
| `feeds[]` | every ELECTRICAL port no `IfcRelConnectsPorts` touches |
| sector | `IfcSystem` whose `IfcRelAssignsToProduct` points at a **port**; that port is `originPort` |
| drive system | `IfcSystem` whose `IfcRelAssignsToProduct` points at a **part**; that part is `drives` |
| `members` | `IfcRelAssignsToGroup` |
| `serves` | `IfcRelServicesBuildings` → `IfcSpatialZone` |
| `colour` | Pset `OBJ_FS_86_SPEZ."Darstellungsfarbe Sektor"` |

The feed-in is not an object: a power port that hangs on nothing inside
the model is fed from outside.  That is the whole rule behind `feeds`.

**Not in the IFC and therefore not invented:** the switch position.  After
conversion every switching device is closed.

## The contract: model.json

| Field | Content |
|---|---|
| `model` | `name` (header line), `geometry` (`"ifc"`, `"placeholder"` or missing = `model.glb`) |
| `elements[]` | `gid`, `name`, `type`, `fdk`, `class`, `predefined`, `switchable`, (`pos`, `size` in placeholder mode only) |
| `ports[]` | `id` (GlobalId), `name` (display), `el` (gid), `flow` SOURCE/SINK, **`systemType`** ELECTRICAL/CONTROL |
| `connections[]` | `a`, `b` (port ids), **`systemType`** |
| `feeds[]` | port ids, roots of the reachability |
| `defaultState` | gid → `"open"` (anything unnamed counts as closed) |
| `groups[]` | sectors (`kind: "sector"`, with `originPort`, `members`, `serves`, `colour`) and switch drive systems (`kind: "drive"`, with `drives`) |

Three load-bearing fields: **`gid`** (the only key, semantics ↔ mesh),
**`connections`** (the graph), **`originPort`** (the
`IfcRelAssignsToProduct` from the IFC; without this field there is no
simulation, only a colour table).

## Operation

* **Ansicht** chooses the colouring: switching state, sectors, object type.
  In the code that is a lens (`app/lenses/`), on screen a view.
* **Schaltgeräte** are toggle switches, sorted and, from two object types
  on, grouped by type.  A bolt next to one means live, no bolt means dead.
  The same sign applies to sectors and in the inspector.
* The **columns** can be dragged at the handle next to the 3D view.  The
  browser remembers the width.
* The interface does without dashes, bullets and arrows; it separates with
  a comma or a colon, otherwise the sentence is written out.

## The section insulator

A section insulator is an insulating stretch between two sectors.  It has
no position and never conducts.  In the included IFC `ST_AD` is
nevertheless modelled as `IfcSwitchingDevice / SWITCHDISCONNECTOR` with
ports on both sides, and the page follows that: it appears as a switching
device and starts closed.  That is not an error of the page but of the
mapping in fdkMapping.  IFC4.3 has `IfcDiscreteAccessory / INSULATOR` for
it, and that is exactly what the rule *Streckentrenner (OBJ_FS_27)* in the
IDS demands.  The check of the included IFC therefore reports one violated
rule, and rightly so.  As soon as the IFC carries an insulator, `graph.js`
draws no edge through it, whether it has ports or not.

## The right column

The inspector separates what it shows.  **Aus dem IFC** holds what is in
the file: designation, object type, FDK, IFC class, sector, drive system,
the ports with direction and network, the GlobalId.  **Aus Simulation und
Bedienung** below holds the position you set, the computed state and the
voltage per port.  So it is clear at a glance what the model provides and
what the page makes of it.

## Next steps

1. Put the feed diagram as SVG next to it and couple it with the 3D
   selection (`schema.svg`)
2. Store scenarios in `localStorage` and export them as JSON
3. Bring the default positions of the switching devices into the IFC
4. Add `classification` and `partOf` to `ids.js`
