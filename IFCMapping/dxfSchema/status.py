"""
Status: what is still open, per switch, separator and sector.  The level is
one of ok | assumed | edit | model | missing | error and drives the colouring
in the tables, the canvas and the report.
"""

from __future__ import annotations

from dxfSchema.model import ROLE_FEED, Schema, Sector, Separator, Switch
from dxfSchema.modelcheck import model_mismatch, names_in_use

OPEN_LEVELS = ("missing", "error", "model")


def switch_status(schema: Schema, sw: Switch) -> tuple[str, str]:
    role = schema.switch_role(sw)
    if sw.lower is None or sw.comp_lower is None:
        return "error", "nicht an der Sammelschiene"
    if role is None:
        return "missing", "Rolle offen: kein Leiter oberhalb"
    if mismatch := model_mismatch(schema, schema.switch_name(sw),
                                  names_in_use(schema) - {schema.switch_name(sw)}):
        return "model", mismatch
    if role == ROLE_FEED:
        if sw.role.edited:
            return "edit", "Einspeisung, von Hand gesetzt"
        return ("assumed", "Einspeisung vermutet") if sw.role.assumed \
            else ("ok", "Einspeisung")
    if schema.switch_feeds(sw) is None:
        return "missing", "speist keinen Sektor"
    if sw.feeds.edited or sw.role.edited:
        return "edit", "von Hand verknuepft"
    return "ok", "aus der Zeichnung"


def separator_status(schema: Schema, sep: Separator) -> tuple[str, str]:
    a, b = schema.separator_sides(sep)
    if a is None or b is None:
        side = "links" if a is None else "rechts"
        if a is None and b is None:
            side = "beidseitig"
        return "missing", f"Anschluss {side} offen"
    if a is b:
        return "error", "beide Seiten derselbe Sektor"
    name = schema.separator_name(sep)
    if mismatch := model_mismatch(schema, name, names_in_use(schema) - {name}):
        return "model", mismatch
    if sep.a.edited or sep.b.edited or sep.name.edited:
        return "edit", "von Hand gesetzt"
    return "ok", "aus der Zeichnung"


def sector_status(schema: Schema, sec: Sector) -> tuple[str, str]:
    feeders = schema.fed_by(sec)
    if not feeders:
        return "missing", "keine Speisung"
    if len(feeders) > 1:
        return "error", "mehrfach gespeist: " + ", ".join(
            schema.switch_name(s) for s in feeders)
    member = schema.conv.wire(schema.sector_key(sec))
    if mismatch := model_mismatch(schema, member, names_in_use(schema) - {member}):
        return "model", mismatch
    if sec.key.edited or sec.label.edited:
        return "edit", "gespeist von " + schema.switch_name(feeders[0])
    return "ok", "gespeist von " + schema.switch_name(feeders[0])


def open_items(schema: Schema) -> list[str]:
    """Everything a person still has to decide, one line each."""
    out = []
    for sw in schema.switches:
        level, text = switch_status(schema, sw)
        if level in OPEN_LEVELS:
            out.append(f"{schema.switch_name(sw)}: {text}")
    for sep in schema.separators:
        level, text = separator_status(schema, sep)
        if level in OPEN_LEVELS:
            out.append(f"{schema.separator_name(sep)}: {text}")
    for sec in schema.sectors:
        level, text = sector_status(schema, sec)
        if level in OPEN_LEVELS:
            out.append(f"{schema.sector_long_name(sec)}: {text}")
    return out


def open_counts(schema: Schema) -> tuple[int, int, int]:
    """(switches, separators, sectors) still open, for the tab badges."""
    return (sum(switch_status(schema, x)[0] in OPEN_LEVELS for x in schema.switches),
            sum(separator_status(schema, x)[0] in OPEN_LEVELS for x in schema.separators),
            sum(sector_status(schema, x)[0] in OPEN_LEVELS for x in schema.sectors))
