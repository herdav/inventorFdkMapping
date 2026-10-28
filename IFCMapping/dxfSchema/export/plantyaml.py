"""
plant.yaml in der Form, die fdkMapping liest, von Hand geschrieben, damit
jede Zeile ihre Herkunft als Kommentar tragen kann (eine YAML-Bibliothek
würde die Kommentare verwerfen).

Die Abschnitte, von denen die Zeichnung nichts weiss (vorgegeben control,
drives, assembly), werden aus einer Vorlage übernommen, meist der plant.yaml,
die ersetzt wird, oder aus dem Modell und den Konventionen hergeleitet.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from common.report import Report
from dxfSchema.edits import edits_path_for
from dxfSchema.model import Schema
from dxfSchema.wiring import wiring

try:
    import yaml
except ImportError:                                  # optional, siehe Export
    yaml = None


def yaml_str(text: str) -> str:
    """Ein Text als YAML-String in doppelten Anführungszeichen."""
    return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"') + '"'


def plant_yaml(schema: Schema, kept: dict | None = None,
               kept_from: str | None = None, edits_name: str | None = None) -> str:
    """Der ganze Text der plant.yaml: Kopf, Einspeisung, Verbindungen, Grundstellung,
    Sektoren, dann die übernommenen oder hergeleiteten Handabschnitte.
    """
    w = wiring(schema)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    edits_name = edits_name or edits_path_for(Path(schema.source)).name
    L = []
    L.append("# " + "─" * 77)
    L.append("# plant.yaml — abgeleitet aus %s durch dxfSchema, %s"
             % (schema.source, stamp))
    L.append("#")
    L.append("# Jede Zeile nennt ihre Herkunft:  org  steht so in der Zeichnung,")
    L.append("#                                  edit wurde in der Oberflaeche von Hand gesetzt.")
    L.append("# Aenderungen an org-Zeilen gehoeren in die Zeichnung, edit-Zeilen in die")
    L.append("# Datei %s." % edits_name)
    L.append("# " + "─" * 77)
    L.append("")
    L.append("plant:")
    p = schema.plant
    L.append('  name:      %-28s # %s: %s' % (yaml_str(schema.plant_name()),
                                                p.name.source if p.name.value else "fehlt",
                                                p.name.note))
    if p.chainage.value:
        L.append('  chainage:  %-28s # %s: %s' % (yaml_str(p.chainage.value),
                                                    p.chainage.source, p.chainage.note))
    L.append('  source:    %s' % yaml_str(schema.source))
    L.append("")
    L.append("# ── Einspeisung: Wurzel der Erreichbarkeit ──")
    L.append("feeds:")
    for port, note in w.feeds:
        L.append("  - %-14s # %s" % (port, note))
    if not w.feeds:
        L.append("  []            # offen: keine Einspeisung erkannt")
    L.append("")
    L.append("# ── Portverbindungen: erster Port speist, zweiter wird gespeist ──")
    L.append("connections:")
    for title, pairs in w.groups:
        L.append("  # " + title)
        for a, b, note in pairs:
            L.append("  - %-30s # %s" % ("[%s, %s]" % (a, b), note))
    if not w.groups:
        L.append("  []")
    if w.loose:
        L.append("")
        L.append("# ── Ports ohne Gegenstueck: die Leitung eines Abgangs verlaesst das Blatt ──")
        L.append("ports:")
        for port, note in w.loose:
            L.append("  - %-14s # %s" % (port, note))
    L.append("")
    L.append("# ── Grundstellung der Schaltgeraete, alles Ungenannte gilt als geschlossen; ──")
    L.append("# ── ein Streckentrenner hat keine Stellung, er leitet nie                    ──")
    L.append("default_states:")
    for element, state, note in w.default_states:
        L.append("  %-14s # %s" % (element + ": " + state, note))
    if not w.default_states:
        L.append("  {}")
    L.append("")
    L.append("# ── Sektoren: FDK OBJ_FS_86, ein IfcSystem je Sektor; source nennt den Port, an ──")
    L.append("# ── dem der Sektor geschaltet wird, eine Liste bei zweiseitiger Speisung        ──")
    L.append("sectors:")
    for s in w.sectors:
        if s.get("busbar"):
            L.append("  %s:   # Sammelschienen-Sektor: die Schiene und ihre Felder, "
                     "Sammelschienenfunktion = Ja" % s["key"])
            L.append("    long_name: %s" % yaml_str(s["long_name"]))
            L.append("    busbar:    true")
            L.append("    members:   [%s]" % ", ".join(s["members"]))
        else:
            L.append("  %s:%s" % (s["key"], "" if s["key_source"] == "org"
                                  else "   # Schluessel %s" % s["key_source"]))
            L.append("    long_name: %s" % yaml_str(s["long_name"]))
        L.append("    colour:    %-12s # %s" % (yaml_str(s["colour"]), s["colour_note"]))
        sources = s.get("sources") or []
        if len(sources) > 1:
            L.append("    source:    [%s]   # %s" % (
                ", ".join(sources),
                "von beiden Seiten speisbar" if not s.get("busbar")
                else "Spannung erreicht die Schiene ueber diese Felder"))
        elif sources:
            L.append("    source:    %s" % sources[0])
        elif s.get("busbar"):
            L.append("    # source: offen, kein Speisefeld an dieser Sammelschiene")
        else:
            L.append("    # source: offen, kein Schalter speist diesen Sektor")
    if not w.sectors:
        L.append("  {}")
    L.append("")

    L.append("# ── Nicht aus der Zeichnung ableitbar ──")
    kept = kept or {}
    if kept:
        L.append("# Die Abschnitte %s stammen unveraendert aus %s."
                 % (", ".join(kept), kept_from))
        L.append("")
        if yaml is not None:
            dumped = yaml.safe_dump(kept, allow_unicode=True, sort_keys=False,
                                    default_flow_style=None, width=80)
            L.append(dumped.rstrip("\n"))
            L.append("")
    L += default_sections(schema, set(kept))
    return "\n".join(L) + "\n"


def default_sections(schema: Schema, have: set[str]) -> list[str]:
    """control, drives und assembly für einen Export ohne Vorlage.  Das Modell
    sagt, wenn bekannt, welche Antriebe und welche Steuerverkabelung es gibt;
    ohne Modell steht die Regel «ein Antrieb pro Schalter» als Annahme da."""
    conv = schema.conv
    L = []
    names = [schema.switch_name(sw) for sw in schema.switches]
    known = schema.model["designations"] if schema.model else None

    def control_pair(suffix: str) -> str:
        """Ein Paar der Steuerverkabelung: Schalterschrank-Ausgang -> Antrieb-Eingang."""
        return "[%s.%s, %s%s.%s]" % (conv.switchboard,
                                     conv.port_control_out.format(n=suffix),
                                     conv.drive_prefix, suffix, conv.port_control_in)

    if "control" not in have:
        wired = []
        if known is not None and conv.switchboard in known:
            for name in names:
                suffix = name.rsplit("_", 1)[-1]
                if f"{conv.drive_prefix}{suffix}" in known:
                    wired.append((name, suffix))
        if wired:
            L.append("# Steuerverkabelung vom Schalterschrank zu den Motorantrieben,")
            L.append("# aus dem Modell %s: %s und %s vorhanden."
                     % (schema.model["source"], conv.switchboard,
                        ", ".join(f"{conv.drive_prefix}{s}" for _, s in wired)))
            L.append("control:")
            for _, suffix in wired:
                L.append("  - " + control_pair(suffix))
        else:
            L.append("# Steuerverkabelung: steht nicht im Schema. Muster, bei Bedarf")
            L.append("# einkommentieren (Schalterschrank -> Motorantrieb je Schalter):")
            L.append("# control:")
            for name in names:
                L.append("#   - " + control_pair(name.rsplit("_", 1)[-1]))
        L.append("")

    if "drives" not in have and names:
        if known is not None:
            with_drive = [n for n in names
                          if f"{conv.drive_prefix}{n.rsplit('_', 1)[-1]}" in known
                          or f"{conv.rod_prefix}{n.rsplit('_', 1)[-1]}" in known]
            L.append("# Schalterantriebssysteme (FDK OBJ_FS_175): je Schalter, dessen")
            L.append("# Motorantrieb oder Gestaenge das Modell kennt. Mitglieder leitet")
            L.append("# fdkMapping aus der Nummer ab (%s3 -> %s3, %s3)."
                     % (conv.switch_prefix, conv.drive_prefix, conv.rod_prefix))
        else:
            with_drive = names
            L.append("# Schalterantriebssysteme (FDK OBJ_FS_175): Annahme, je Schalter eines.")
            L.append("# Mitglieder leitet fdkMapping aus der Nummer ab (%s3 -> %s3, %s3)"
                     % (conv.switch_prefix, conv.drive_prefix, conv.rod_prefix))
            L.append("# und meldet, was das Modell nicht hat.")
        L.append("drives:")
        for name in with_drive:
            L.append("  %s:" % name)
        if not with_drive:
            L[-1] = "drives: {}"
        L.append("")

    if "assembly" not in have:
        L.append("# Baugruppe (FDK OBJ_FS_90, TRACTION_SWITCHING_ASSEMBLY): alles im Posten.")
        L.append("# Fahrleitung und Speiseleitung bleiben draussen, siehe fdkMapping/README.md.")
        L.append("assembly:")
        L.append("  name: %s" % yaml_str(conv.assembly_name.format(plant=schema.plant_name())))
        L.append("  exclude_types:")
        for name in conv.assembly_exclude:
            L.append("    - %s" % name)
        L.append("")
    return L


def read_kept_sections(template: Path, sections: tuple[str, ...]) -> tuple[dict, str | None]:
    """Die von Hand geschriebenen Abschnitte einer plant.yaml, die als Vorlage dient."""
    if not template.exists():
        return {}, f"{template.name} gibt es nicht"
    if yaml is None:
        return {}, "pyyaml fehlt"
    data = yaml.safe_load(template.read_text(encoding="utf-8")) or {}
    return {k: data[k] for k in sections if k in data}, None


def prune_drives(schema: Schema, kept: dict) -> list[str]:
    """Ein aus der Vorlage übernommener Antrieb muss noch zu einem Schalter dieses
    Schemas gehören; ein umbenannter oder verschwundener Schalter nimmt seinen
    Eintrag mit.  Gibt die verworfenen Namen zurück."""
    drives = kept.get("drives")
    if not isinstance(drives, dict):
        return []
    names = {schema.switch_name(sw) for sw in schema.switches}
    gone = [name for name in drives if name not in names]
    for name in gone:
        del drives[name]
    return gone


def template_candidates(config_dir: Path) -> list[Path]:
    """plant.yaml zuerst, wenn es sie gibt, dann jede andere YAML im Ordner, die
    neueste zuerst: eine beiseitegelegte plant-0.yaml ist der übliche Fall."""
    config_dir = Path(config_dir)
    target = config_dir / "plant.yaml"
    others = sorted((p for p in config_dir.glob("*.y*ml") if p != target),
                    key=lambda p: p.stat().st_mtime, reverse=True)
    return ([target] if target.exists() else []) + others


def export_plant_yaml(schema: Schema, target: Path, r: Report,
                      keep_from: Path | None = None,
                      edits_name: str | None = None) -> Path:
    """Schreibt plant.yaml nach target (eine Datei oder ein Ordner, der plant.yaml
    bekommt).  Eine bestehende Datei wird als plant.yaml.bak gesichert.  Die
    Abschnitte, die die Zeichnung nicht kennen kann, werden aus keep_from
    übernommen; None heisst «Vorgaben herleiten»."""
    target = Path(target)
    if target.is_dir() or target.suffix.lower() not in (".yaml", ".yml"):
        target = target / "plant.yaml"
    target.parent.mkdir(parents=True, exist_ok=True)
    sections = schema.conv.kept_sections
    kept = {}
    if keep_from is not None:
        kept, problem = read_kept_sections(Path(keep_from), sections)
        if problem:
            r.warn(f"{problem}: die Abschnitte {', '.join(sections)} "
                   f"werden abgeleitet statt uebernommen")
        gone = prune_drives(schema, kept)
        if gone:
            r.note(f"drives aus {Path(keep_from).name} ohne Schalter im Schema, "
                   f"weggelassen: {', '.join(gone)}")
    if target.exists():
        backup = target.with_suffix(".yaml.bak")
        backup.write_bytes(target.read_bytes())
        r.note(f"Bisheriges {target.name} gesichert als {backup.name}")
    text = plant_yaml(schema, kept, Path(keep_from).name if kept else None, edits_name)
    target.write_text(text, encoding="utf-8")
    if kept:
        r.step(f"Uebernommen aus {Path(keep_from).name}: " + ", ".join(kept))
    derived = [k for k in sections if k not in kept]
    if derived:
        r.note("Abgeleitet, nicht aus einer Vorlage: " + ", ".join(derived))
    if yaml is not None:
        yaml.safe_load(text)                          # muss sich lesen lassen
    r.step(f"plant.yaml geschrieben: {target}")
    return target
