"""
Checks: the German findings that go into the report.  Nothing is guessed
silently; what does not follow from the drawing is stated as a finding.
"""

from __future__ import annotations

from collections import Counter

from common.report import Report
from dxfSchema.conventions import slug
from dxfSchema.model import Schema
from dxfSchema.simulate import islands
from dxfSchema.status import sector_status, separator_status, switch_status


def check(schema: Schema, r: Report) -> list[str]:
    """Reports what was found, what had to be assumed and what is missing.
    Returns the findings as a list and stores them on the schema."""
    conv = schema.conv
    findings: list[str] = []

    def add(level: str, text: str) -> None:
        findings.append(text)
        getattr(r, level)(text)

    r.step(f"{len(schema.switches)} Schaltgeraete, {len(schema.separators)} "
           f"Streckentrenner, {len(schema.sectors)} Sektoren, "
           f"{len(schema.raw['conductors'])} Leiter")

    if schema.busbar is None:
        add("error", f"Keine Sammelschiene: kein waagrechter Leiter auf Layer "
                     f"`{conv.layer_post}`.")
    if not schema.switches:
        add("error", f"Kein Schaltgeraet: keine Blockreferenz auf Layer "
                     f"`{conv.layer_switch}`.")
    if not schema.sectors:
        add("error", f"Kein Sektor: kein Leiter auf einem Layer, der mit "
                     f"`{conv.sector_layer_prefix}` beginnt.")

    # ── switches ──
    for sw in schema.switches:
        name = schema.switch_name(sw)
        level, text = switch_status(schema, sw)
        if level == "error":
            add("error", f"**{name}** hat keinen Leiter nach unten und haengt "
                         f"nicht an der Sammelschiene.")
        elif level == "missing":
            add("warn", f"**{name}** {text}. Der Leiter oberhalb liegt auf "
                        f"keinem Sektorlayer oder fehlt. Verknuepfung von Hand "
                        f"setzen oder Zeichnung berichtigen.")
        elif level == "model":
            add("error", f"**{name}**: {text}. fdkMapping findet das Bauteil "
                         f"sonst nicht. Name hier setzen oder in Inventor "
                         f"umbenennen.")
        elif level == "assumed":
            add("note", f"**{name}** speist keinen Sektor: {sw.role.note}. "
                        f"**Muss bestaetigt werden**, die Zeichnung sagt es nicht.")
        elif level == "edit":
            org = (schema.sector(sw.feeds.org).layer if sw.feeds.org
                   and schema.sector(sw.feeds.org) else "nichts")
            target = schema.switch_feeds(sw)
            add("note", f"**{name}**: von Hand gesetzt, "
                        + (f"speist {schema.sector_long_name(target)}"
                           if target else "Einspeisung")
                        + f" (Zeichnung: {org}).")

    if not schema.feed_switches():
        add("warn", "Keine Einspeisung: kein Schalter, dessen Leiter das Blatt "
                    "verlaesst, und keiner von Hand als Einspeisung gesetzt. "
                    "Ohne Einspeisung bleibt in der Simulation alles "
                    "spannungsfrei.")

    bus_y = schema.busbar["a"][1] if schema.busbar else None
    for sw in schema.switches:
        if sw.lower and bus_y is not None:
            d = abs(sw.lower[1] - bus_y)
            if 1e-9 < d:
                add("note", f"**{schema.switch_name(sw)}** sitzt {d:.4f} "
                            f"Zeichnungseinheiten neben der Sammelschiene "
                            f"(Anschluss y={sw.lower[1]:.5f}, Schiene y={bus_y:.5f}). "
                            f"Die Toleranz von {conv.tol} faengt es ab, sauber "
                            f"angeschlossen ist es nicht.")

    # ── separators ──
    for sep in schema.separators:
        name = schema.separator_name(sep)
        level, text = separator_status(schema, sep)
        if level in ("missing", "error"):
            add("warn", f"**{name}** bei x = {sep.at[0]:.3f}: {text}. "
                        f"Ein Streckentrenner braucht links und rechts je "
                        f"einen Sektorleiter innerhalb von {conv.gap} Einheiten.")
        elif level == "model":
            add("error", f"**{name}**: {text}. Der Name folgt der Konvention "
                         f"{conv.separator_prefix}<a><b> aus den Sektorschluesseln. "
                         f"Entweder das Bauteil in Inventor so nennen oder hier "
                         f"den Modellnamen setzen.")
        elif level == "edit":
            a, b = schema.separator_sides(sep)
            add("note", f"**{name}**: von Hand gesetzt, trennt "
                        f"{schema.sector_long_name(a)} und "
                        f"{schema.sector_long_name(b)}.")
        if sep.default_state.source == "assumed":
            add("note", f"**{name}** hat **keine Grundstellung** in der "
                        f"Zeichnung. Angenommen: offen. Ob er im Normalbetrieb "
                        f"offen ist, muss die Konfiguration sagen.")

    # ── sectors ──
    for sec in schema.sectors:
        level, text = sector_status(schema, sec)
        if level in ("missing", "error"):
            add("warn", f"**{schema.sector_long_name(sec)}** "
                        f"(`{sec.layer}`): {text}.")
        elif level == "model":
            add("error", f"**{schema.sector_long_name(sec)}** (`{sec.layer}`): "
                         f"{text}. Der Fahrdraht heisst im Modell "
                         f"{conv.wire('<Schluessel>')}; Schluessel im Reiter "
                         f"Sektoren passend setzen.")
        perimeter = conv.perimeter(schema.sector_key(sec))
        if schema.model and perimeter not in schema.model["designations"]:
            add("note", f"**{schema.sector_long_name(sec)}**: kein Perimeter "
                        f"`{perimeter}` im Modell, fdkMapping legt dann keine "
                        f"Zone an.")
        if schema.raw["sector_split"].get(sec.id, 1) > 1:
            add("warn", f"Layer `{sec.layer}` traegt {schema.raw['sector_split'][sec.id]} "
                        f"getrennte Leiterzuege. Nur der erste zaehlt als Sektor; "
                        f"ein Sektor pro Layer, oder die Leiter verbinden.")
    if schema.model and conv.busbar not in schema.model["designations"]:
        add("error", f"Sammelschiene `{conv.busbar}` gibt es im Modell nicht. "
                     f"Den Namen der Sammelschiene in der Variante anpassen.")
    for sec in islands(schema):
        if schema.fed_by(sec):
            add("warn", f"**{schema.sector_long_name(sec)}** ist auch bei "
                        f"geschlossenen Schaltern nicht erreichbar, die "
                        f"Speisung haengt an nichts.")

    keys = Counter(schema.sector_key(sec) for sec in schema.sectors)
    for key, n in keys.items():
        if n > 1:
            add("error", f"Sektorschluessel `{key}` ist {n}-mal vergeben. "
                         f"Jeder Sektor braucht einen eigenen Schluessel.")
    names = Counter(schema.switch_name(sw) for sw in schema.switches)
    for name, n in names.items():
        if n > 1:
            add("error", f"Schaltername `{name}` ist {n}-mal vergeben.")

    # ── geometry hygiene ──
    for c in schema.raw["conductors"]:
        dx, dy = abs(c["a"][0] - c["b"][0]), abs(c["a"][1] - c["b"][1])
        if 1e-9 < dx < conv.tol and dy > 1:
            add("note", f"Leiter auf `{c['layer']}` ab ({c['a'][0]:.3f}, "
                        f"{c['a'][1]:.3f}) ist um {dx:.4f} Einheiten aus dem "
                        f"Lot. Ohne Toleranz wuerde die Verbindung nicht erkannt.")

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
