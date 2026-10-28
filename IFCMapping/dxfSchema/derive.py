"""
Herleitung: von der Geometrie zu einem benannten, prüfbaren Schema.

Die Komponente oberhalb eines Schalters nennt über ihren Layer den Sektor,
den er speist.  Eine Komponente, die auf keinem Sektorlayer liegt und das
Blatt verlässt, ist ein Speisefeld; ob die Leitung hereinkommt (Einspeisung)
oder hinausgeht, steht nicht in der Zeichnung, darum gilt sie als
hereinkommend, bis jemand anderes sagt.  Ein Pfeilsymbol daran macht die
Einspeisung zur Tatsache; ein Text SPL_1 an diesem Leiter benennt die
Speiseleitung, die dann in plant.yaml ein eigenes Bauteil wird.  Ein Trenner
sitzt zwischen den beiden Komponenten beidseits seiner Lücke, jede über ihren
Layer benannt; er hat keine Stellung, er leitet nie.  Jeder Wert hält fest,
woher er kommt.
"""

from __future__ import annotations

from collections import Counter

from dxfSchema.conventions import Conventions, slug
from dxfSchema.fields import Field
from dxfSchema.model import (ROLE_BAY, ROLE_FEED, SUPPLY_ROLES, Plant, Schema, Sector,
                             Separator, Switch)


def derive(raw: dict, source: str, conv: Conventions) -> Schema:
    """Baut aus den Rohdaten der Zeichnung das Schema: Sektoren, Schalter, Trenner, Anlage."""
    # Der Layer sagt, zu welchem Sektor ein Leiter gehört, ob er mit dem
    # Hauptzug des Sektors verbunden ist oder nicht; ein loser Stich wird
    # gesondert gemeldet.
    comp_sector = {root: lay for root, lay in raw["sector_of_component"].items()
                   if lay in raw["sectors"]}

    # Sektoren, von links nach rechts
    sectors: list[Sector] = []
    for lay, info in sorted(raw["sectors"].items(),
                            key=lambda kv: kv[1]["extent"]["xmin"]):
        if info.get("text"):
            label = Field(info["text"], note='Text auf Layer "%s"' % lay)
        else:
            label = Field(conv.sector_label_from_layer(lay),
                          note="aus dem Layernamen, die Zeichnung selbst "
                               "beschriftet den Sektor nicht")
        sectors.append(Sector(
            id=lay, layer=lay, aci=info["aci"], component=info["component"],
            extent=info["extent"], segments=info["segments"],
            label=label,
            key=Field(slug(label.org), note="ASCII-Schluessel aus der Bezeichnung"),
            colour=Field(conv.colour_of_aci(info["aci"]),
                         note='ACI %d aus Layer "%s"' % (info["aci"], lay)),
        ))

    # Schalter: Name aus der Beschriftung, Rolle und Sektor aus dem Leiter oberhalb
    switches: list[Switch] = []
    seen: Counter = Counter()
    for i, s in enumerate(raw["switches"], 1):
        base = conv.switch_prefix + (slug(s["label"]) if s["label"] else str(i))
        seen[base] += 1
        sid = base if seen[base] == 1 else "%s_%d" % (base, seen[base])
        name = Field(sid, note=("Beschriftung %r in der Zeichnung" % s["label"]
                                if s["label"] else "keine Beschriftung, "
                                "Nummer nach Reihenfolge von links"))
        sec = comp_sector.get(s["comp_upper"])
        if sec is not None:
            role = Field(ROLE_BAY, note='oberhalb liegt Layer "%s"' % sec)
            feeds = Field(sec, note="der Leiter oberhalb liegt auf diesem Layer")
        elif s["comp_upper"] is None:
            role = Field(None, note="oberhalb des Schalters wurde kein Leiter "
                                    "gefunden")
            feeds = Field(None, note="kein Leiter oberhalb")
        elif s["comp_upper"] in raw["arrow_comps"]:
            role = Field(ROLE_FEED, note="ein Pfeilsymbol markiert die Einspeisung")
            feeds = Field(None, note="Speisung")
        else:
            role = Field(ROLE_FEED, assumed=True,
                         note="der Leiter oberhalb liegt auf keinem Sektorlayer "
                              "und verlaesst das Blatt: eine Speisung, als Zugang "
                              "angenommen; ein Abgang muss gesetzt werden")
            feeds = Field(None, note="Speisung")
        if s.get("line_label"):
            line = Field(s["line_label"], note='Text "%s" auf Layer "%s" am Leiter oberhalb'
                         % (s["line_label"], conv.layer_post))
        elif role.org in SUPPLY_ROLES:
            line = Field(None, note="kein Text %s… am Leiter oberhalb: die Speiseleitung "
                                    "ist kein eigenes Bauteil, das Feld selbst ist die "
                                    "Einspeisung" % conv.feed_line_prefix)
        else:
            line = Field(None, note="kein Speisefeld")
        switches.append(Switch(
            id=sid, at=s["at"], block=s["block"], label=s["label"],
            lower=s["lower"], upper=s["upper"],
            comp_lower=s["comp_lower"], comp_upper=s["comp_upper"],
            name=name, role=role, feeds=feeds, line=line, busbar=s.get("busbar")))

    # Streckentrenner: die Sektoren beidseits der Lücke
    separators: list[Separator] = []
    for i, p in enumerate(raw["separators"], 1):
        a = comp_sector.get(p["comp_a"])
        b = comp_sector.get(p["comp_b"])
        sid = "%s%d" % (conv.separator_prefix, i)
        separators.append(Separator(
            id=sid, at=p["at"], block=p["block"],
            ends=(p["a"], p["b"]), comps=(p["comp_a"], p["comp_b"]),
            a=Field(a, note='Leiterende vor der Luecke auf Layer "%s"' % a if a else
                    "vor der Luecke endet kein Sektorleiter"),
            b=Field(b, note='Leiterende hinter der Luecke auf Layer "%s"' % b if b else
                    "hinter der Luecke endet kein Sektorleiter"),
            name=Field(sid, note="aus den beiden Sektorschluesseln"),
        ))

    # Anlage: Name und Kilometrierung aus den Texten auf dem Schaltposten-Layer
    post = raw["post_texts"]
    name = next((t for t in post if not t.lower().startswith("km")), None)
    km = next((t for t in post if t.lower().startswith("km")), None)
    plant = Plant(
        name=Field(name, note='Text auf Layer "%s"' % conv.layer_post if name
                   else "kein Text auf dem Schaltposten-Layer"),
        chainage=Field(km, note="Text 'km …' auf dem Schaltposten-Layer" if km
                       else "keine Kilometrierung in der Zeichnung"),
    )

    return Schema(
        source=source, plant=plant, busbars=list(raw["busbars"]),
        switches=switches, separators=separators, sectors=sectors,
        raw={"conductors": raw["conductors"], "dots": raw["dots"],
             "texts": raw["texts"], "symbols": raw["symbols"],
             "layers": raw["layers"], "comp_extent": raw["comp_extent"],
             "comp_layers": raw["comp_layers"],
             "sector_of_component": raw["sector_of_component"],
             "sector_split": {k: v.get("split", 1) for k, v in raw["sectors"].items()}},
        conv=conv,
    )
