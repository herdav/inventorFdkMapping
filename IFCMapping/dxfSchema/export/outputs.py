"""
Die Dateien, die ein Lauf neben plant.yaml schreibt: schema.json (das ganze
Herauslösen mit Herkunft), schema.svg (das Schema neu gezeichnet aus dem
Herausgelösten, zum Vergleich mit dem Original) und bericht.md.
"""

from __future__ import annotations

import json
from pathlib import Path

from common.names import known_as
from common.report import Report
from dxfSchema.model import CLOSED, OPEN, ROLE_FEED, SUPPLY_ROLES, Schema, Switch, role_word
from dxfSchema.modelcheck import names_in_use
from dxfSchema.export.plantyaml import plant_yaml
from dxfSchema.simulate import simulate
from dxfSchema.status import open_items, sector_status, separator_status, switch_status
from dxfSchema.wiring import wiring

SOURCE_WORD = {"org": "Zeichnung", "assumed": "vermutet", "edit": "manuell",
               "missing": "offen"}
STATE_WORD = {OPEN: "offen", CLOSED: "geschlossen"}


def line_end(schema: Schema, sw: Switch) -> tuple[float, float, int]:
    """Wo die Speiseleitung eines Speisefelds das Blatt verlässt: (x, y, Seite),
    Seite -1, wenn sie nach links hinausläuft, +1 nach rechts."""
    ext = schema.raw["comp_extent"].get(sw.comp_upper, {})
    x = sw.at[0]
    top = sw.upper[1] if sw.upper else sw.at[1] + 7.5
    xmin, xmax = ext.get("xmin", x - 15), ext.get("xmax", x)
    fy = ext.get("ymax", top + 10)
    if xmax - x > x - xmin:
        return xmax, fy, 1
    return xmin, fy, -1


def schema_json(schema: Schema) -> dict:
    """Das ganze Schema mit Herkunft jedes Werts, Status, Simulation und Befunden."""
    w = wiring(schema)
    sim = simulate(schema)
    return {
        "source": schema.source,
        "plant": {"name": schema.plant.name.as_json(),
                  "chainage": schema.plant.chainage.as_json()},
        "switches": [{
            "id": sw.id, "name": sw.name.as_json(), "role": sw.role.as_json(),
            "feeds": sw.feeds.as_json(), "line": sw.line.as_json(),
            "label": sw.label, "block": sw.block,
            "busbar": schema.busbar_name(sw),
            "at": list(sw.at), "status": switch_status(schema, sw)[0],
        } for sw in schema.switches],
        "separators": [{
            "id": sep.id, "name": {"value": schema.separator_name(sep),
                                   "source": "edit" if sep.name.edited else "org"},
            "a": sep.a.as_json(), "b": sep.b.as_json(),
            "insulating": True, "block": sep.block,
            "at": list(sep.at), "status": separator_status(schema, sep)[0],
        } for sep in schema.separators],
        "busbar_sectors": [{
            "key": schema.busbar_sector_key(i), "busbar": name,
            "members": [name] + [schema.switch_name(sw) for sw in schema.switches_on(i)
                                 if schema.switch_role(sw) != ROLE_FEED],
            "sources": schema.busbar_sector_sources(i),
            "live_in_default_state": sim.busbars[name],
        } for i, name in enumerate(schema.busbar_names())],
        "sectors": [{
            "id": sec.id, "layer": sec.layer, "aci": sec.aci,
            "label": sec.label.as_json(), "key": sec.key.as_json(),
            "colour": sec.colour.as_json(), "extent": sec.extent,
            "segments": sec.segments,
            "fed_by": [schema.switch_name(s) for s in schema.fed_by(sec)],
            "status": sector_status(schema, sec)[0],
            "live_in_default_state": sim.sectors[sec.id],
        } for sec in schema.sectors],
        "busbar": schema.busbar,
        "busbars": [{**bus, "name": name}
                    for bus, name in zip(schema.busbars, schema.busbar_names())],
        "model": ({"source": schema.model["source"],
                   "designations": sorted(schema.model["designations"])}
                  if schema.model else None),
        "feeds": [p for p, _ in w.feeds],
        "connections": [[a, b] for _, pairs in w.groups for a, b, _ in pairs],
        "ports": [p for p, _ in w.loose],
        "default_states": {e: s for e, s, _ in w.default_states},
        "open_items": open_items(schema),
        "findings": schema.findings,
    }


def schema_svg(schema: Schema) -> str:
    """Das Schema neu gezeichnet aus dem Herausgelösten, nicht aus der
    Eingangsgeometrie: Was hier falsch ist, wurde falsch gelesen."""
    sw, sep, sectors = schema.switches, schema.separators, schema.sectors
    fallback_y = min((s.at[1] for s in sw), default=0) - 5

    def bus_y_of(s: Switch) -> float:
        """Die Höhe der Sammelschiene, an der ein Schalter hängt."""
        bus = schema.busbar_of(s)
        return bus["a"][1] if bus else fallback_y

    # Zeichenbereich aus allen Schaltern, Sektoren, Sammelschienen und Speiseleitungen
    xs = [s.at[0] for s in sw] + [e for sec in sectors
                                  for e in (sec.extent["xmin"], sec.extent["xmax"])]
    ys = [bus_y_of(s) for s in sw] + [sec.extent["ymax"] for sec in sectors] \
        + [s.at[1] + 10 for s in sw]
    for bus in schema.busbars:
        xs += [bus["a"][0], bus["b"][0]]
        ys.append(bus["a"][1])
    for s in sw:                                      # die Speiseleitung verlässt das Blatt
        if schema.switch_role(s) in SUPPLY_ROLES:
            fx, fy, _ = line_end(schema, s)
            xs.append(fx)
            ys.append(fy)
    if not xs:
        return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"/>'
    pad = 8
    x0, x1 = min(xs) - pad, max(xs) + pad
    y0, y1 = min(ys) - 12, max(ys) + pad
    W, H = x1 - x0, y1 - y0
    S = 6.0

    # Zeichnungskoordinaten -> SVG-Pixel (y nach unten)
    def X(x): return (x - x0) * S
    def Y(y): return (y1 - y) * S

    sim = simulate(schema)
    svg = ['<svg viewBox="0 0 %.0f %.0f" xmlns="http://www.w3.org/2000/svg" '
           'font-family="Arial, sans-serif">' % (W * S, H * S),
           '<rect width="100%" height="100%" fill="#ffffff"/>']

    # Sektoren als Linie in ihrer Farbe, gestrichelt, wenn spannungslos
    for sec in sectors:
        e, col = sec.extent, schema.sector_colour(sec)
        dash = '' if sim.sectors[sec.id] else ' stroke-dasharray="6 4"'
        svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" '
                   'stroke-width="3"%s/>' % (X(e["xmin"]), Y(e["ymax"]),
                                            X(e["xmax"]), Y(e["ymax"]), col, dash))
        key, label = schema.sector_key(sec), schema.sector_label(sec)
        svg.append('<text x="%.1f" y="%.1f" font-size="11" fill="%s">%s%s</text>'
                   % (X(e["xmin"]), Y(e["ymax"]) - 7, col, schema.sector_long_name(sec),
                      " [%s]" % key if key != label else ""))

    # Streckentrenner als zwei senkrechte Striche
    for p in sep:
        x, y = p.at
        level, _ = separator_status(schema, p)
        col = "#b0341f" if level in ("missing", "error") else "#3a3a3a"
        svg.append('<g stroke="%s" stroke-width="2" fill="none">'
                   '<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f"/>'
                   '<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f"/></g>'
                   % (col, X(x) - 7, Y(y) - 7, X(x) - 7, Y(y) + 7,
                      X(x) + 7, Y(y) - 7, X(x) + 7, Y(y) + 7))
        svg.append('<text x="%.1f" y="%.1f" font-size="10" fill="%s" '
                   'text-anchor="middle">%s%s</text>'
                   % (X(x), Y(y) + 22, col, schema.separator_name(p),
                      " ?" if level in ("missing", "error") else ""))

    for bus, name in zip(schema.busbars, schema.busbar_names()):
        bx, by = [bus["a"][0], bus["b"][0]], bus["a"][1]
        svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#16181c" '
                   'stroke-width="5"/>' % (X(min(bx)), Y(by), X(max(bx)), Y(by)))
        svg.append('<text x="%.1f" y="%.1f" font-size="11" fill="#16181c">%s '
                   'Sammelschiene</text>' % (X(min(bx)), Y(by) + 18, name))

    # Schalter: Abzweig zum Sektor, zur Speiseleitung oder offen, dazu Symbol und Name
    for s in sw:
        x = s.at[0]
        bus_y = bus_y_of(s)
        level, text = switch_status(schema, s)
        role = schema.switch_role(s)
        sec = schema.switch_feeds(s)
        ext = schema.raw["comp_extent"].get(s.comp_upper, {})
        if sec:
            top, col = sec.extent["ymax"], schema.sector_colour(sec)
            svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" '
                       'stroke-width="2"%s/>' % (X(x), Y(bus_y), X(x), Y(top), col,
                                                 ' stroke-dasharray="6 4"' if level == "edit" else ''))
        elif role in SUPPLY_ROLES:
            fx, top, side = line_end(schema, s)
            on = role == ROLE_FEED or sim.switches[s.id]
            col = "#b0341f" if on else "#8a8e96"
            svg.append('<polyline points="%.1f,%.1f %.1f,%.1f %.1f,%.1f" fill="none" '
                       'stroke="%s" stroke-width="2"/>'
                       % (X(x), Y(bus_y), X(x), Y(top), X(fx), Y(top), col))
            tip, base = ((fx - side * 1.5, fx) if role == ROLE_FEED else (fx, fx - side * 1.5))
            svg.append('<polygon points="%.1f,%.1f %.1f,%.1f %.1f,%.1f" fill="%s"/>'
                       % (X(tip), Y(top), X(base), Y(top) - 4.5, X(base), Y(top) + 4.5, col))
            line = schema.line_name(s)
            svg.append('<text x="%.1f" y="%.1f" font-size="11" fill="%s"%s>%s%s%s</text>'
                       % (X(fx) + (2 if side < 0 else -2), Y(top) - 7, col,
                          '' if side < 0 else ' text-anchor="end"', role_word(role),
                          " (vermutet)" if level == "assumed" else "",
                          " %s" % line if line else ""))
        else:
            top, col = ext.get("ymax", s.at[1] + 15), "#e0a020"
            svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" '
                       'stroke-width="2" stroke-dasharray="4 4"/>'
                       % (X(x), Y(bus_y), X(x), Y(top), col))
            svg.append('<text x="%.1f" y="%.1f" font-size="11" fill="%s" '
                       'text-anchor="middle">? %s</text>' % (X(x), Y(top) - 7, col, text))
        svg.append('<circle cx="%.1f" cy="%.1f" r="3.5" fill="#16181c"/>'
                   % (X(x), Y(bus_y)))
        svg.append('<rect x="%.1f" y="%.1f" width="16" height="16" fill="%s" '
                   'stroke="#16181c" stroke-width="2"/>'
                   % (X(x) - 8, Y(bus_y) - 42,
                      "#ffffff" if s.state == CLOSED else "#dddddd"))
        svg.append('<text x="%.1f" y="%.1f" font-size="12" font-weight="bold" '
                   'fill="#16181c" text-anchor="middle">%s</text>'
                   % (X(x) + 22, Y(bus_y) - 30, schema.switch_name(s)))

    svg.append('<text x="6" y="%.0f" font-size="10" fill="#8a8e96">'
               'aus %s abgeleitet, dxfSchema; gestrichelt = spannungsfrei '
               'in Grundstellung</text>' % (H * S - 6, schema.source))
    svg.append("</svg>")
    return "\n".join(svg)


def report_markdown(schema: Schema) -> str:
    """Der Auswertungsbericht als Markdown: Anlage, Topologie, Modellabgleich,
    offene Verknüpfungen und Befunde.
    """
    sim = simulate(schema)
    B = ["# Auswertung %s" % schema.source, ""]
    B.append("Erzeugt von `dxfSchema`. Jede Zeile nennt ihre Herkunft: "
             "*Zeichnung* steht so im DXF, *vermutet* musste das Skript annehmen, "
             "*manuell* wurde in der Oberflaeche gesetzt, *offen* fehlt noch.")
    B.append("")
    B.append("## Anlage")
    B.append("- Name: %s (%s)" % (schema.plant_name(), SOURCE_WORD[schema.plant.name.source]))
    if schema.plant.chainage.value:
        B.append("- Kilometrierung: %s (%s)" % (schema.plant.chainage.value,
                                                SOURCE_WORD[schema.plant.chainage.source]))
    B.append("- Sammelschienen: %s" % (", ".join(schema.busbar_names()) or "**keine**"))
    lines = [schema.line_name(sw) for sw in schema.feed_switches() if schema.line_name(sw)]
    B.append("- Speiseleitung: %s" % (", ".join("`%s`" % n for n in lines)
                                       if lines else "kein eigenes Bauteil, das Speisefeld ist "
                                       "die Einspeisung"))
    for i, name in enumerate(schema.busbar_names()):
        sources = schema.busbar_sector_sources(i)
        B.append("- %s (Sammelschienenfunktion): %s, geschaltet an %s"
                 % (schema.conv.long_name(schema.busbar_sector_key(i)),
                    ", ".join([name] + [schema.switch_name(sw) for sw in schema.switches_on(i)
                                        if schema.switch_role(sw) != ROLE_FEED]),
                    ", ".join(sources) if sources else "**nichts**"))
    B.append("")
    B.append("## Erkannte Topologie")
    B.append("")
    B.append("| Feld | Schiene | Rolle | speist | Herkunft | Position x |")
    B.append("|---|---|---|---|---|---|")
    for sw in schema.switches:
        level, text = switch_status(schema, sw)
        sec = schema.switch_feeds(sw)
        B.append("| %s | %s | %s | %s | %s | %.3f |" % (
            schema.switch_name(sw), schema.busbar_name(sw),
            role_word(schema.switch_role(sw)),
            schema.sector_long_name(sec) if sec else "keiner",
            ("**%s**" if level in ("missing", "error") else "%s") % text,
            sw.at[0]))
    B.append("")
    B.append("| Sektor | Schluessel | Layer | ACI | gespeist von | Grundstellung | Ausdehnung x |")
    B.append("|---|---|---|---|---|---|---|")
    for sec in schema.sectors:
        e = sec.extent
        feeders = ", ".join(schema.switch_name(s) for s in schema.fed_by(sec)) or "**offen**"
        B.append("| %s | %s (%s) | `%s` | %d | %s | %s | %.2f … %.2f |" % (
            schema.sector_long_name(sec), schema.sector_key(sec),
            SOURCE_WORD[sec.key.source], sec.layer, sec.aci, feeders,
            "unter Spannung" if sim.sectors[sec.id] else "spannungsfrei",
            e["xmin"], e["xmax"]))
    B.append("")
    for sep in schema.separators:
        a, b = schema.separator_sides(sep)
        level, text = separator_status(schema, sep)
        B.append("**%s** (`%s`) bei x = %.3f trennt %s und %s: %s; ohne Trennmesser, "
                 "keine Stellung, leitet nie."
                 % (schema.separator_name(sep), sep.block, sep.at[0],
                    schema.sector_long_name(a) if a else "**offen**",
                    schema.sector_long_name(b) if b else "**offen**", text))
    B.append("")
    if schema.model:
        B.append("## Modellabgleich")
        B.append("")
        missing = [n for n in sorted(names_in_use(schema) | set(schema.busbar_names()))
                   if known_as(n, schema.model["designations"]) is None]
        B.append("Bezeichnungen gegen `%s` (%d Bauteile): %s"
                 % (schema.model["source"], len(schema.model["designations"]),
                    "alle vorhanden." if not missing else
                    "**nicht im Modell:** " + ", ".join("`%s`" % n for n in missing)))
        B.append("")
    pending = open_items(schema)
    B.append("## Offene Verknuepfungen")
    B.append("")
    if pending:
        B += ["- " + p for p in pending]
    else:
        B.append("Keine. Jeder Schalter, jeder Trenner und jeder Sektor ist verknuepft.")
    B.append("")
    B.append("## Befunde")
    B.append("")
    for i, f in enumerate(schema.findings, 1):
        B.append("%d. %s" % (i, f))
    B.append("")
    return "\n".join(B) + "\n"


def write_outputs(schema: Schema, out_dir: Path, r: Report,
                  edits_name: str | None = None) -> list[Path]:
    """Schreibt plant.yaml, schema.json, schema.svg und bericht.md in den Ausgabeordner."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    targets = {
        "plant.yaml": plant_yaml(schema, edits_name=edits_name),
        "schema.json": json.dumps(schema_json(schema), indent=2, ensure_ascii=False),
        "schema.svg": schema_svg(schema),
        "bericht.md": report_markdown(schema),
    }
    for name, text in targets.items():
        path = out_dir / name
        path.write_text(text, encoding="utf-8")
        written.append(path)
        r.info(f"-> {path}")
    return written
