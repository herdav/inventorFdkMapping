"""
A minimal DXF reader: group code pairs, the ENTITIES section and the layer
table.  No dependencies, enough for LINE, LWPOLYLINE, INSERT, TEXT and MTEXT.
"""

from __future__ import annotations

from pathlib import Path


def read_pairs(path: Path):
    """Yields (group code, value).  DXF 2007+ is UTF-8, older files use the
    Windows code page; the fallback covers the umlauts in the layer names."""
    raw = Path(path).read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    lines = text.splitlines()
    for i in range(0, len(lines) - 1, 2):
        try:
            yield int(lines[i].strip()), lines[i + 1].rstrip("\r\n")
        except ValueError:
            continue


def read_entities(path: Path):
    """Returns the ENTITIES section as dicts, plus the layer table."""
    entities, layers = [], {}
    section, ent, cur_layer = None, None, None
    it = read_pairs(path)
    for code, val in it:
        if code == 0 and val == "SECTION":
            nxt = next(it, None)
            section = nxt[1] if nxt else None
            ent, cur_layer = None, None
            continue
        if code == 0 and val == "ENDSEC":
            if ent and section == "ENTITIES":
                entities.append(ent)
            ent, section, cur_layer = None, None, None
            continue

        if section == "TABLES":
            if code == 0:
                cur_layer = {} if val == "LAYER" else None
            elif cur_layer is not None:
                if code == 2:
                    cur_layer["name"] = val
                    layers[val] = cur_layer
                elif code == 62:
                    cur_layer["aci"] = abs(int(val))
            continue

        if section != "ENTITIES":
            continue
        if code == 0:
            if ent:
                entities.append(ent)
            ent = {"type": val, "codes": []}
        elif ent is not None:
            ent["codes"].append((code, val))
    return entities, layers


def one(ent, code, default=None):
    for c, v in ent["codes"]:
        if c == code:
            return v
    return default


def many(ent, code):
    return [v for c, v in ent["codes"] if c == code]
