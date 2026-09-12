"""
Status: what is still open, per switch, separator and sector.  The level is
one of ok | assumed | edit | model | missing | error and drives the colouring
in the tables, the canvas and the report.
"""

from __future__ import annotations

from dxfSchema.model import ROLE_FEED, ROLE_OUT, Schema, Sector, Separator, Switch, role_word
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
    line = schema.line_name(sw)
    if line and (mismatch := model_mismatch(schema, line, names_in_use(schema) - {line})):
        return "model", mismatch
    if role in (ROLE_FEED, ROLE_OUT):
        if sw.role.edited or sw.line.edited:
            return "edit", f"{role_word(role)}, von Hand gesetzt"
        if sw.role.assumed:
            return "assumed", f"{role_word(role)} vermutet"
        return "ok", role_word(role)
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
    """A sector fed from two frames (one bay per busbar) is in order; two
    bays of the same busbar on one sector point at a slip in the drawing."""
    feeders = schema.fed_by(sec)
    if not feeders:
        return "missing", "keine Speisung"
    names = ", ".join(schema.switch_name(s) for s in feeders)
    busbars = {schema.busbar_name(s) for s in feeders}
    if len(feeders) > len(busbars):
        return "error", "mehrfach von derselben Sammelschiene gespeist: " + names
    member = schema.conv.wire(schema.sector_key(sec))
    if mismatch := model_mismatch(schema, member, names_in_use(schema) - {member}):
        return "model", mismatch
    if sec.key.edited or sec.label.edited:
        return "edit", "gespeist von " + names
    return "ok", "gespeist von " + names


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
