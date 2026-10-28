"""
dxfSchema — leitet die Topologie der Anlage aus einem Einlinienschema im DXF ab.

Die Zeichnung trägt ihre Semantik in den Layernamen: Die Leiter eines Sektors
liegen auf einem Layer «Sektor -*», Schalter sind Blockreferenzen auf
«Schalter», Trenner auf «Streckentrenner», alles im Schaltposten auf
«Schaltposten».  Die Geometrie liefert, was die Layer nicht können: welcher
Schalter welchen Sektor speist.  Daraus entsteht plant.yaml, die
Konfiguration, die fdkMapping liest.

Module, in der Reihenfolge, in der ein Lauf sie durchgeht:

    conventions   wie die Zeichnung aussieht und wie Dinge heissen
    dxf           der DXF-Leser
    geometry      Punkte mit Toleranz, Union-Find
    extract       Geometrie -> Segmente, Symbole, Komponenten
    derive        Komponenten -> Schalter, Trenner, Sektoren (Schema)
    edits         manuelle Einstellungen, als JSON gespeichert und bei jedem Lesen angewendet
    modelcheck    Bezeichnungen des IFC, für den Namensabgleich
    status        was noch offen ist, pro Objekt
    wiring        der Portgraph
    simulate      zweiwertige Erreichbarkeit über den Portgraphen
    checks        die deutschen Befunde
    plantyaml     plant.yaml mit Herkunftskommentaren
    outputs       schema.json, schema.svg, bericht.md
    pipeline      load_schema() und run()
    cli           die Kommandozeile
    gui/          das Qt-Panel und das eigenständige Fenster
"""

from dxfSchema.conventions import Conventions, slug
from dxfSchema.fields import Field
from dxfSchema.model import (CLOSED, OPEN, ROLE_BAY, ROLE_FEED, Plant, Schema,
                             Sector, Separator, Switch)
from dxfSchema.pipeline import load_schema, newest_dxf, run

__all__ = ["Conventions", "slug", "Field", "Schema", "Switch", "Separator",
           "Sector", "Plant", "ROLE_FEED", "ROLE_BAY", "OPEN", "CLOSED",
           "load_schema", "newest_dxf", "run"]
