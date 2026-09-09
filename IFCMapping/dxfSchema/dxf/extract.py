"""
Extraction: pure geometry, no interpretation yet.

  1. every LINE / LWPOLYLINE becomes a segment, every INSERT a symbol
  2. union-find over the segment endpoints yields the electrical components;
     a point lying ON a segment is joined to it as well (T-junction), because
     a bay taps the busbar mid-span, not at its end
  3. a switch body and a separator gap break the network by construction
  4. for each switch: its lower and upper terminal in its own column
  5. for each separator: the conductor ends left and right of its gap
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from pathlib import Path

from dxfSchema.conventions import Conventions
from dxfSchema.dxf.reader import many, one, read_entities
from dxfSchema.dxf.geometry import Nodes, point_on_segment


def extract(path: Path, conv: Conventions) -> dict:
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
                pts.append(pts[0])                       # closed polyline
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

    # very short segments are connection dots, not conductors
    dots = [s for s in segments if math.dist(s["a"], s["b"]) < conv.dot]
    conductors = [s for s in segments if math.dist(s["a"], s["b"]) >= conv.dot]

    # ── electrical components ──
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
        s["comp"] = root                              # for the GUI colouring
        comp_layers[root][s["layer"]] += 1
        comp_pts[root] += [s["a"], s["b"]]

    def component_at(p) -> int | None:
        i = nodes.lookup(p) if p else None
        return nodes.find(i) if i is not None else None

    def sector_layer(root) -> str | None:
        for lay in comp_layers.get(root, {}):
            if conv.is_sector_layer(lay):
                return lay
        return None

    def extent(pts) -> dict:
        return {"xmin": min(p[0] for p in pts), "xmax": max(p[0] for p in pts),
                "ymin": min(p[1] for p in pts), "ymax": max(p[1] for p in pts)}

    # ── switches ──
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
        # the label is the switch-layer text just right of the symbol
        cands = [t for t in texts if t["layer"] == conv.layer_switch
                 and t["at"][0] >= x - 0.2 and t["text"]]
        label = min(cands, key=lambda t: t["at"][0] - x)["text"] if cands else None
        switches.append({
            "block": sym["block"], "at": sym["at"], "label": label,
            "lower": lower, "upper": upper,
            "comp_lower": component_at(lower), "comp_upper": component_at(upper),
        })
    switches.sort(key=lambda s: s["at"][0])

    # ── separators ──
    separators = []
    for sym in symbols:
        if sym["layer"] != conv.layer_separator:
            continue
        x, y = sym["at"]
        ends = [p for s in conductors for p in (s["a"], s["b"])
                if math.dist(p, (x, y)) <= conv.gap and abs(p[1] - y) <= 1.0]
        left = [p for p in ends if p[0] < x]
        right = [p for p in ends if p[0] > x]
        a = max(left, key=lambda p: p[0]) if left else None
        b = min(right, key=lambda p: p[0]) if right else None
        separators.append({
            "block": sym["block"], "at": sym["at"], "a": a, "b": b,
            "comp_a": component_at(a), "comp_b": component_at(b),
        })
    separators.sort(key=lambda s: s["at"][0])

    # ── feed hints: an arrow symbol sitting on a component ──
    arrow_comps = set()
    for sym in symbols:
        if any(h in sym["block"].lower() for h in conv.feed_block_hints):
            root = component_at(sym["at"])
            if root is not None:
                arrow_comps.add(root)

    # ── busbar: the longest horizontal conductor on the post layer ──
    horiz = [s for s in conductors
             if s["layer"] == conv.layer_post and abs(s["a"][1] - s["b"][1]) < tol]
    busbar = max(horiz, key=lambda s: abs(s["a"][0] - s["b"][0])) if horiz else None

    # ── sectors: one per component that carries a sector layer ──
    sectors = {}
    for root, lays in comp_layers.items():
        lay = sector_layer(root)
        if not lay:
            continue
        if lay in sectors:                            # two components, one layer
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

    post_texts = [t["text"] for t in texts if t["layer"] == conv.layer_post and t["text"]]

    return {
        "layers": layers, "texts": texts, "post_texts": post_texts,
        "conductors": conductors, "dots": dots, "symbols": symbols,
        "switches": switches, "separators": separators, "sectors": sectors,
        "busbar": busbar, "arrow_comps": arrow_comps,
        "comp_layers": {k: dict(v) for k, v in comp_layers.items()},
        "comp_extent": {k: extent(v) for k, v in comp_pts.items()},
        "sector_of_component": {root: sector_layer(root) for root in comp_layers},
    }
