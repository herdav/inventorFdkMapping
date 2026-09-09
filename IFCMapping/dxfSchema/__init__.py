"""
dxfSchema — derives the plant topology from a single-line diagram in DXF.

The drawing carries its semantics in the layer names: the conductors of one
sector live on one "Sektor -*" layer, switches are block references on
"Schalter", separators on "Streckentrenner", everything inside the switching
post on "Schaltposten".  Geometry supplies what the layers cannot: which
switch feeds which sector.  Out of that comes plant.yaml, the configuration
fdkMapping reads.

Modules, in the order a run passes through them:

    conventions   what the drawing looks like and how things are named
    dxf           the DXF reader
    geometry      points with tolerance, union-find
    extract       geometry -> segments, symbols, components
    derive        components -> switches, separators, sectors (Schema)
    edits         manual settings, stored as JSON and applied on every read
    modelcheck    designations of the IFC, for the name check
    status        what is still open, per object
    wiring        the port graph
    simulate      two-valued reachability over the port graph
    checks        the German findings
    plantyaml     plant.yaml with provenance comments
    outputs       schema.json, schema.svg, bericht.md
    pipeline      load_schema() and run()
    cli           the command line
    gui/          the Qt panel and the standalone window
"""

from dxfSchema.conventions import Conventions, slug
from dxfSchema.fields import Field
from dxfSchema.model import (CLOSED, OPEN, ROLE_BAY, ROLE_FEED, Plant, Schema,
                             Sector, Separator, Switch)
from dxfSchema.pipeline import load_schema, newest_dxf, run

__all__ = ["Conventions", "slug", "Field", "Schema", "Switch", "Separator",
           "Sector", "Plant", "ROLE_FEED", "ROLE_BAY", "OPEN", "CLOSED",
           "load_schema", "newest_dxf", "run"]
