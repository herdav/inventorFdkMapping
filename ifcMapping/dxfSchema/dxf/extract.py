"""
Herauslösen: reine Geometrie, noch keine Deutung.

  1. jede LINE / LWPOLYLINE wird ein Segment, jeder INSERT ein Symbol
  2. Union-Find über die Segmentendpunkte ergibt die elektrischen
     Komponenten; ein Punkt, der AUF einem Segment liegt, wird ebenfalls
     damit verbunden (T-Stoss), weil ein Feld die Sammelschiene in der
     Spannweite abgreift, nicht an ihrem Ende
  3. ein Schalterkörper und eine Trennerlücke unterbrechen das Netz von selbst
  4. pro Schalter: sein unterer und oberer Anschluss in seiner eigenen Spalte
  5. pro Trenner: die Leiterenden beidseits seiner Lücke, entlang der Achse,
     in die das Symbol gedreht ist (eine Querverbindung läuft schräg)
  6. eine Sammelschiene ist die Komponente, die die unteren Anschlüsse der
     Schalter teilen; eine Zeichnung mit zwei Gerüsten hat zwei davon, von
     links gezählt
  7. ein Text auf dem Posten-Layer wie SPL_1 am Leiter oberhalb eines
     Schalters benennt diesen Leiter: die Speiseleitung vom Unterwerk
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from pathlib import Path

from dxfSchema.conventions import Conventions
from dxfSchema.dxf.reader import many, one, read_entities
from dxfSchema.dxf.geometry import Nodes, point_on_segment

ACROSS = 1.0        # wie weit ein Leiterende neben der Trennerachse liegen darf
LINE_TEXT = 3.0     # wie weit ein Speiseleitungstext ausserhalb der Ausdehnung seines Leiters liegen darf


def is_line_text(text: dict, conv: Conventions) -> bool:
    """Ein Text auf dem Posten-Layer, der eine Speiseleitung benennt, SPL_1."""
    return (text["layer"] == conv.layer_post
            and text["text"].startswith(conv.feed_line_prefix))


def extract(path: Path, conv: Conventions) -> dict:
    """Liest die DXF und gibt die Rohdaten zurück: Segmente, Symbole, Texte,
    Komponenten, Schalter, Trenner, Sammelschienen und Sektoren.
    """
    entities, layers = read_entities(path)
    segments, symbols, texts = [], [], []
    tol = conv.tol

    for e in entities:
        t, lay = e["type"], one(e, 8, "0")
        if t == "LINE":
            segments.append({
                "layer": lay,
                "a": (float(one(e, 10)), float(one(e, 20))),
                "b": (float(one(e, 11)), float(one(e, 21))),
            })
        elif t == "LWPOLYLINE":
            pts = [(float(x), float(y)) for x, y in zip(many(e, 10), many(e, 20))]
            if one(e, 70, "0").strip() in ("1", "129") and len(pts) > 2:
                pts.append(pts[0])                       # geschlossene Polylinie
            for p, q in zip(pts, pts[1:]):
                segments.append({"layer": lay, "a": p, "b": q})
        elif t == "INSERT":
            symbols.append({
                "layer": lay, "block": one(e, 2, ""),
                "at": (float(one(e, 10)), float(one(e, 20))),
                "rot": float(one(e, 50, 0) or 0),
            })
        elif t in ("TEXT", "MTEXT"):
            text = one(e, 1, "") or ""
            if t == "MTEXT":
                text = "".join(many(e, 3)) + text
            texts.append({
                "layer": lay, "text": text.strip(),
                "at": (float(one(e, 10)), float(one(e, 20))),
            })

    # sehr kurze Segmente sind Verbindungspunkte, keine Leiter
    dots = [s for s in segments if math.dist(s["a"], s["b"]) < conv.dot]
    conductors = [s for s in segments if math.dist(s["a"], s["b"]) >= conv.dot]

    # ── elektrische Komponenten ──
    nodes = Nodes(tol)
    for s in conductors:
        nodes.union(nodes.id(s["a"]), nodes.id(s["b"]))
    for s in conductors:
        ia = nodes.id(s["a"])
        (ax, ay), (bx, by) = s["a"], s["b"]
        box = (min(ax, bx) - tol, min(ay, by) - tol,
               max(ax, bx) + tol, max(ay, by) + tol)
        for j in list(nodes.in_bbox(*box)):
            if point_on_segment(nodes.points[j], s["a"], s["b"], tol):
                nodes.union(ia, j)

    comp_layers: dict[int, Counter] = defaultdict(Counter)
    comp_pts: dict[int, list] = defaultdict(list)
    for s in conductors:
        root = nodes.find(nodes.id(s["a"]))
        s["comp"] = root                              # für die Einfärbung in der GUI
        comp_layers[root][s["layer"]] += 1
        comp_pts[root] += [s["a"], s["b"]]

    def component_at(p) -> int | None:
        """Die Komponente (Union-Find-Wurzel) an einem Punkt, oder None."""
        i = nodes.lookup(p) if p else None
        return nodes.find(i) if i is not None else None

    def sector_layer(root) -> str | None:
        """Der erste Sektorlayer, auf dem die Komponente Leiter hat."""
        for lay in comp_layers.get(root, {}):
            if conv.is_sector_layer(lay):
                return lay
        return None

    def extent(pts) -> dict:
        """Das umschliessende Rechteck einer Punktliste."""
        return {"xmin": min(p[0] for p in pts), "xmax": max(p[0] for p in pts),
                "ymin": min(p[1] for p in pts), "ymax": max(p[1] for p in pts)}

    # ── Schalter ──
    switches = []
    for sym in symbols:
        if sym["layer"] != conv.layer_switch:
            continue
        x, y = sym["at"]
        col = [p for s in conductors + dots for p in (s["a"], s["b"])
               if abs(p[0] - x) <= conv.column]
        below = [p for p in col if p[1] < y - tol]
        above = [p for p in col if p[1] > y + tol]
        lower = max(below, key=lambda p: p[1]) if below else None
        upper = min(above, key=lambda p: p[1]) if above else None
        # die Beschriftung ist der Text auf dem Schalterlayer gleich rechts vom Symbol
        cands = [t for t in texts if t["layer"] == conv.layer_switch
                 and t["at"][0] >= x - 0.2 and t["text"]]
        label = min(cands, key=lambda t: t["at"][0] - x)["text"] if cands else None
        # ein Speiseleitungstext (SPL_1) auf dem Posten-Layer am Leiter oberhalb
        comp_upper = component_at(upper)
        line_label = None
        if comp_upper is not None and comp_pts.get(comp_upper):
            box = extent(comp_pts[comp_upper])
            named = [t for t in texts if is_line_text(t, conv)
                     and box["xmin"] - LINE_TEXT <= t["at"][0] <= box["xmax"] + LINE_TEXT
                     and box["ymin"] - LINE_TEXT <= t["at"][1] <= box["ymax"] + LINE_TEXT]
            line_label = named[0]["text"] if named else None
        switches.append({
            "block": sym["block"], "at": sym["at"], "label": label,
            "lower": lower, "upper": upper,
            "comp_lower": component_at(lower), "comp_upper": comp_upper,
            "line_label": line_label,
            "busbar": None,
        })
    switches.sort(key=lambda s: s["at"][0])

    # ── Trenner: das nächste Leiterende beidseits der Lücke ──
    separators = []
    for sym in symbols:
        if sym["layer"] != conv.layer_separator:
            continue
        x, y = sym["at"]
        rad = math.radians(sym["rot"])
        dx, dy = math.cos(rad), math.sin(rad)
        before, after = [], []
        for s in conductors:
            for p in (s["a"], s["b"]):
                px, py = p[0] - x, p[1] - y
                along = px * dx + py * dy              # mit Vorzeichen, auf der Symbolachse
                across = abs(px * dy - py * dx)        # neben der Achse
                if along == 0 or abs(along) > conv.gap or across > ACROSS:
                    continue
                (before if along < 0 else after).append((abs(along), p))
        a = min(before)[1] if before else None
        b = min(after)[1] if after else None
        separators.append({
            "block": sym["block"], "at": sym["at"], "rot": sym["rot"], "a": a, "b": b,
            "comp_a": component_at(a), "comp_b": component_at(b),
        })
    separators.sort(key=lambda s: s["at"][0])

    # ── Einspeisehinweise: ein Pfeilsymbol auf einer Komponente ──
    arrow_comps = set()
    for sym in symbols:
        if any(h in sym["block"].lower() for h in conv.feed_block_hints):
            root = component_at(sym["at"])
            if root is not None:
                arrow_comps.add(root)

    # ── Sammelschienen: woran die unteren Anschlüsse der Schalter hängen ──
    def longest_horizontal(pool) -> dict | None:
        """Das längste waagrechte Segment, bevorzugt auf dem Posten-Layer."""
        flat = [s for s in pool if abs(s["a"][1] - s["b"][1]) < tol]
        post = [s for s in flat if s["layer"] == conv.layer_post]
        flat = post or flat
        return max(flat, key=lambda s: abs(s["a"][0] - s["b"][0])) if flat else None

    busbars = []
    for root in dict.fromkeys(s["comp_lower"] for s in switches if s["comp_lower"] is not None):
        seg = longest_horizontal([s for s in conductors if s["comp"] == root])
        if seg is not None:
            busbars.append({"layer": seg["layer"], "a": seg["a"], "b": seg["b"], "comp": root})
    if not busbars:                                   # kein Schalter erreicht eine: den
        seg = longest_horizontal([s for s in conductors if s["layer"] == conv.layer_post])
        if seg is not None:                           # längsten Leiter auf dem Posten-Layer nehmen
            busbars.append({"layer": seg["layer"], "a": seg["a"], "b": seg["b"],
                            "comp": seg["comp"]})
    busbars.sort(key=lambda bus: min(bus["a"][0], bus["b"][0]))
    index_of = {bus["comp"]: i for i, bus in enumerate(busbars)}
    for s in switches:
        s["busbar"] = index_of.get(s["comp_lower"])

    # ── Sektoren: einer pro Komponente, die einen Sektorlayer trägt ──
    sectors = {}
    for root, lays in comp_layers.items():
        lay = sector_layer(root)
        if not lay:
            continue
        if lay in sectors:                            # zwei Komponenten, ein Layer
            sectors[lay]["split"] = sectors[lay].get("split", 1) + 1
            continue
        pts = comp_pts[root]
        aci = layers.get(lay, {}).get("aci", 7)
        own_texts = [t["text"] for t in texts if t["layer"] == lay and t["text"]]
        sectors[lay] = {
            "layer": lay, "component": root, "aci": aci,
            "extent": extent(pts), "segments": lays[lay],
            "text": own_texts[0] if own_texts else None,
        }

    post_texts = [t["text"] for t in texts if t["layer"] == conv.layer_post and t["text"]
                  and not is_line_text(t, conv)]

    return {
        "layers": layers, "texts": texts, "post_texts": post_texts,
        "conductors": conductors, "dots": dots, "symbols": symbols,
        "switches": switches, "separators": separators, "sectors": sectors,
        "busbars": busbars, "busbar": busbars[0] if busbars else None,
        "arrow_comps": arrow_comps,
        "comp_layers": {k: dict(v) for k, v in comp_layers.items()},
        "comp_extent": {k: extent(v) for k, v in comp_pts.items()},
        "sector_of_component": {root: sector_layer(root) for root in comp_layers},
    }
