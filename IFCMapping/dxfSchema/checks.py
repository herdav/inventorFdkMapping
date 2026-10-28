"""
Prüfungen: die deutschen Befunde, die in den Bericht kommen.  Nichts wird
stillschweigend geraten; was nicht aus der Zeichnung folgt, steht als Befund da.
"""

from __future__ import annotations

from collections import Counter

from common.report import Report
from dxfSchema.conventions import slug
from dxfSchema.model import ROLE_BAY, ROLE_FEED, Schema, role_word
from dxfSchema.simulate import islands
from dxfSchema.status import sector_status, separator_status, switch_status


def check(schema: Schema, r: Report) -> list[str]:
    """Meldet, was gefunden wurde, was angenommen werden musste und was fehlt.
    Gibt die Befunde als Liste zurück und legt sie am Schema ab."""
    conv = schema.conv
    findings: list[str] = []

    def add(level: str, text: str) -> None:
        """Ein Befund in die Liste und mit seiner Stufe in den Bericht."""
        findings.append(text)
        getattr(r, level)(text)

    r.step(f"{len(schema.switches)} Schaltgeraete, {len(schema.separators)} "
           f"Streckentrenner, {len(schema.sectors)} Sektoren, "
           f"{len(schema.busbars)} Sammelschiene(n), "
           f"{len(schema.raw['conductors'])} Leiter")

    if not schema.busbars:
        add("error", f"Keine Sammelschiene: kein waagrechter Leiter auf Layer "
                     f"`{conv.layer_post}`, an dem ein Schaltgeraet haengt.")
    if not schema.switches:
        add("error", f"Kein Schaltgeraet: keine Blockreferenz auf Layer "
                     f"`{conv.layer_switch}`.")
    if not schema.sectors:
        add("error", f"Kein Sektor: kein Leiter auf einem Layer, der mit "
                     f"`{conv.sector_layer_prefix}` beginnt.")
    if len(schema.busbars) > 1:
        parts = []
        for i, name in enumerate(schema.busbar_names()):
            on = ", ".join(schema.switch_name(sw) for sw in schema.switches_on(i)) or "nichts"
            parts.append(f"`{name}` mit {on}")
        add("note", f"{len(schema.busbars)} Sammelschienen (Gerueste) erkannt, von links: "
                    + "; ".join(parts) + ". Die Nummer folgt der Reihenfolge von links; "
                    "im Modell muessen die Bezeichnungen so heissen.")

    # ── Schalter ──
    for sw in schema.switches:
        name = schema.switch_name(sw)
        level, text = switch_status(schema, sw)
        if level == "error":
            add("error", f"**{name}** hat keinen Leiter nach unten und haengt "
                         f"nicht an einer Sammelschiene.")
        elif level == "missing":
            add("warn", f"**{name}** {text}. Der Leiter oberhalb liegt auf "
                        f"keinem Sektorlayer oder fehlt. Verknuepfung von Hand "
                        f"setzen oder Zeichnung berichtigen.")
        elif level == "model":
            add("error", f"**{name}**: {text}. fdkMapping findet das Bauteil "
                         f"sonst nicht. Name hier setzen oder in Inventor "
                         f"umbenennen.")
        elif level == "assumed":
            add("note", f"**{name}** ist eine Speisung: {sw.role.note}. "
                        f"**Muss bestaetigt werden**: Zugang oder Abgang, die "
                        f"Zeichnung sagt es nicht.")
        elif level == "edit":
            org_sector = schema.sector(sw.feeds.org) if sw.feeds.org else None
            if sw.role.org == ROLE_BAY and org_sector is not None:
                org = f"{role_word(ROLE_BAY)} auf Layer {org_sector.layer}"
            else:
                org = role_word(sw.role.org) + (", vermutet" if sw.role.assumed else "")
            target = schema.switch_feeds(sw)
            add("note", f"**{name}**: von Hand gesetzt, "
                        + (f"speist {schema.sector_long_name(target)}"
                           if target else role_word(schema.switch_role(sw)))
                        + f" (Zeichnung: {org}).")

    if not schema.feed_switches():
        add("warn", "Keine Einspeisung: kein Schalter, dessen Leiter das Blatt "
                    "verlaesst, und keiner von Hand als Speisung, Zugang gesetzt. "
                    "Ohne Einspeisung bleibt in der Simulation alles "
                    "spannungsfrei.")
    for sw in schema.feed_switches():
        line = schema.line_name(sw)
        if line:
            add("note", f"**{schema.switch_name(sw)}** wird von der Speiseleitung "
                        f"`{line}` gespeist ({sw.line.note}). Die Einspeisung ist "
                        f"`{line}.{conv.port_line_in}`, die Leitung muss im Modell "
                        f"so heissen.")
        else:
            add("note", f"**{schema.switch_name(sw)}**: {sw.line.note}. Mit einem Text "
                        f"`{conv.feed_line_prefix}1` am Leiter wird sie ein Bauteil.")

    # ── Sammelschienensektoren ──
    for i, name in enumerate(schema.busbar_names()):
        sources = schema.busbar_sector_sources(i)
        members = [schema.switch_name(sw) for sw in schema.switches_on(i)
                   if schema.switch_role(sw) != ROLE_FEED]
        long_name = conv.long_name(schema.busbar_sector_key(i))
        if sources:
            add("note", f"**{long_name}** (Sammelschienenfunktion): `{name}` und "
                        f"{', '.join(members) or 'kein Feld'}, geschaltet an "
                        f"{', '.join(sources)}.")
        else:
            add("error", f"**{long_name}**: Sammelschiene `{name}` hat weder ein "
                         f"Speisefeld noch ein Abgangsfeld auf einen Sektor, der auch "
                         f"anderswo gespeist wird. Der Sammelschienen-Sektor bleibt "
                         f"ohne Speisung.")

    # Schalter, die knapp neben der Sammelschiene sitzen und nur dank Toleranz anschliessen
    for sw in schema.switches:
        bus = schema.busbar_of(sw)
        if sw.lower and bus is not None:
            bus_y = bus["a"][1]
            d = abs(sw.lower[1] - bus_y)
            if 1e-9 < d:
                add("note", f"**{schema.switch_name(sw)}** sitzt {d:.4f} "
                            f"Zeichnungseinheiten neben der Sammelschiene "
                            f"{schema.busbar_name(sw)} (Anschluss y={sw.lower[1]:.5f}, "
                            f"Schiene y={bus_y:.5f}). Die Toleranz von {conv.tol} "
                            f"faengt es ab, sauber angeschlossen ist es nicht.")

    labels = Counter(sw.label for sw in schema.switches if sw.label)
    for label, n in labels.items():
        if n > 1:
            where = ", ".join(f"{schema.switch_name(sw)} bei x = {sw.at[0]:.1f}"
                              for sw in schema.switches if sw.label == label)
            add("warn", f"Beschriftung `{label}` kommt {n}-mal vor ({where}). Das "
                        f"Skript zaehlt die weiteren durch; Zeichnung berichtigen "
                        f"oder den Namen im Reiter Schalter setzen.")

    # ── Streckentrenner ──
    for sep in schema.separators:
        name = schema.separator_name(sep)
        level, text = separator_status(schema, sep)
        if level in ("missing", "error"):
            add("warn", f"**{name}** bei x = {sep.at[0]:.3f}: {text}. "
                        f"Ein Streckentrenner braucht auf beiden Seiten je "
                        f"einen Sektorleiter innerhalb von {conv.gap} Einheiten "
                        f"in seiner Achse.")
        elif level == "model":
            add("error", f"**{name}**: {text}. Der Name folgt der Konvention "
                         f"{conv.separator_pattern} aus den Sektorschluesseln. "
                         f"Entweder das Bauteil in Inventor so nennen oder hier "
                         f"den Modellnamen setzen.")
        elif level == "edit":
            a, b = schema.separator_sides(sep)
            org_a, org_b = schema.sector(sep.a.org), schema.sector(sep.b.org)
            drawn = (f" (Zeichnung: {schema.sector_long_name(org_a)} und "
                     f"{schema.sector_long_name(org_b)})" if org_a and org_b else "")
            add("note", f"**{name}**: von Hand gesetzt, trennt "
                        f"{schema.sector_long_name(a)} und "
                        f"{schema.sector_long_name(b)}{drawn}.")
    if schema.separators:
        add("note", f"{len(schema.separators)} Streckentrenner ohne Trennmesser: "
                    f"keine Stellung, leiten nie. Im Modell IfcSwitchingDevice mit "
                    f"\"Trennmesser eingebaut\" = FALSE, wie der Katalog es abbildet.")

    # ── Sektoren ──
    for sec in schema.sectors:
        level, text = sector_status(schema, sec)
        long_name = schema.sector_long_name(sec)
        if level in ("missing", "error"):
            add("warn", f"**{long_name}** (`{sec.layer}`): {text}.")
        elif level == "model":
            add("error", f"**{long_name}** (`{sec.layer}`): "
                         f"{text}. Der Fahrdraht heisst im Modell "
                         f"{conv.wire('<Schluessel>')}; Schluessel im Reiter "
                         f"Sektoren passend setzen.")
        feeders = schema.fed_by(sec)
        if len(feeders) > 1 and level != "error":
            add("note", f"**{long_name}** wird von {len(feeders)} Feldern gespeist "
                        f"({', '.join(f'{schema.switch_name(s)} auf {schema.busbar_name(s)}' for s in feeders)}): "
                        f"zweiseitig speisbar, jedes Feld wird in plant.yaml ein "
                        f"Speiseport des Sektors.")
        perimeter = conv.perimeter(schema.sector_key(sec))
        if schema.model and perimeter not in schema.model["designations"]:
            add("note", f"**{long_name}**: kein Perimeter "
                        f"`{perimeter}` im Modell, fdkMapping legt dann keine "
                        f"Zone an.")
        if schema.raw["sector_split"].get(sec.id, 1) > 1:
            add("warn", f"Layer `{sec.layer}` traegt {schema.raw['sector_split'][sec.id]} "
                        f"getrennte Leiterzuege. Einer bestimmt die Ausdehnung des "
                        f"Sektors; Schalter und Trenner an den anderen werden ueber "
                        f"den Layer zugeordnet. Sauberer: die Leiter verbinden.")
    if schema.model:
        for name in schema.busbar_names():
            if name not in schema.model["designations"]:
                add("error", f"Sammelschiene `{name}` gibt es im Modell nicht. "
                             f"Das Bauteil in Inventor so nennen oder den Namen "
                             f"in der Variante anpassen.")
    for sec in islands(schema):
        if schema.fed_by(sec):
            add("warn", f"**{schema.sector_long_name(sec)}** ist auch bei "
                        f"geschlossenen Schaltern nicht erreichbar, die "
                        f"Speisung haengt an nichts.")

    # Doppelt vergebene Schlüssel und Namen
    keys = Counter(schema.sector_key(sec) for sec in schema.sectors)
    for key, n in keys.items():
        if n > 1:
            add("error", f"Sektorschluessel `{key}` ist {n}-mal vergeben. "
                         f"Jeder Sektor braucht einen eigenen Schluessel.")
    names = Counter(schema.switch_name(sw) for sw in schema.switches)
    for name, n in names.items():
        if n > 1:
            add("error", f"Schaltername `{name}` ist {n}-mal vergeben.")

    # ── Sauberkeit der Geometrie ──
    for c in schema.raw["conductors"]:
        dx, dy = abs(c["a"][0] - c["b"][0]), abs(c["a"][1] - c["b"][1])
        if 1e-9 < dx < conv.tol and dy > 1:
            add("note", f"Leiter auf `{c['layer']}` ab ({c['a'][0]:.3f}, "
                        f"{c['a'][1]:.3f}) ist um {dx:.4f} Einheiten aus dem "
                        f"Lot. Ohne Toleranz wuerde die Verbindung nicht erkannt.")

    # Hinweise zur Zeichnung: Layernamen, Beschriftungen, Blöcke, Anlagenname
    ugly = [sec.layer for sec in schema.sectors
            if slug(sec.layer) != sec.layer.replace(" ", "")
            or " -" in sec.layer or "  " in sec.layer]
    if ugly:
        add("note", "Die Layernamen sind fuer die Weiterverarbeitung unguenstig: "
                    + ", ".join("`%s`" % l for l in ugly)
                    + ". Leerzeichen und Umlaute. Das Skript bildet daraus "
                      "ASCII-Schluessel, sauberer waere eine Konvention wie "
                      "`SEKTOR_A` im Layernamen.")
    unlabeled = [sec for sec in schema.sectors
                 if sec.label.source != "edit" and "Layernamen" in sec.label.note]
    if unlabeled:
        add("note", "Die Sektoren tragen **keine Bezeichnung in der Zeichnung**, "
                    "sie sind nur ueber den Layernamen unterscheidbar. Fuer den "
                    f"Bezug zum 3D-Modell (`{conv.wire('A')}`, `{conv.perimeter('A')}`) "
                    "braucht jeder Sektor den Schluessel des Modells; im Schema "
                    "von Hand setzen oder die Zeichnung beschriften.")
    labels = [sw.label for sw in schema.switches if sw.label]
    if labels and all(l.isdigit() for l in labels):
        add("note", f"Die Schalterbeschriftungen sind blosse Zaehler "
                    f"({', '.join(labels)}), keine Anlagenbezeichnungen. Der "
                    f"Bezug zum 3D-Modell entsteht ueber `{conv.switch_prefix}<Nummer>`.")
    blocks = {sw.block for sw in schema.switches}
    if len(blocks) == 1 and schema.switches:
        add("note", f"Alle Schaltgeraete verwenden denselben Block "
                    f"`{next(iter(blocks))}`. Ein Zustand (EIN/AUS) ist damit "
                    f"nicht codiert, richtig so fuer ein Anlagenschema.")

    if not schema.plant.name.value:
        add("note", f"Kein Anlagenname: kein Text auf Layer `{conv.layer_post}`. "
                    f"Der Export verwendet '{conv.default_plant_name}'.")

    schema.findings = findings
    return findings
