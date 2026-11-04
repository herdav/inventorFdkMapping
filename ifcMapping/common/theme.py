"""
theme — die Farben aller Fenster von ifcMapping, in zwei Themes: «dark»
(Dunkel, die Vorgabe) und «light» (Hell).

PALETTES nennt jede Farbe einmal pro Theme.  COLOURS ist das eine dict, das
jedes Modul importiert: Es hält die Farben des geltenden Themes, und ein
Wechsel schreibt die neuen Werte hinein, statt es zu ersetzen, so bleibt jeder
Import gültig (ebenso STATUS_COLOURS).  Die Meldungsstufen eines Report (step,
note, warn, error) und die Statusstufen eines Schemas (ok, assumed, edit,
missing, error, model) zeigen darauf, so wirkt eine Änderung hier in jedem
Berichtsbereich, jeder Tabelle und jeder Zeichenfläche.

apply_theme(app) stellt die Anwendung beim Start auf die gespeicherte Wahl,
set_theme(name) wechselt zur Laufzeit, merkt sich die Wahl und meldet den
Wechsel über notifier.changed.  Damit ein Wechsel alles erreicht, behält kein
Widget eine Farbe, die es nicht neu holen kann:

    set_tone(widget, stufe)     Text eines Labels oder Eingabefelds, als Regel im Stylesheet
    tint(eintrag, …)            Einträge in Listen, Tabellen und Bäumen
    append_log(log, stufe, …)   Berichtszeilen; jede behält ihre Stufe
    COLOURS beim Zeichnen       was ein paintEvent oder ein Modell selbst malt

Was HTML oder eine Szene mit Farben baut, verbindet eine eigene Methode mit
notifier.changed und baut neu.  Die Farben der Sektoren (variant.yaml) und
der Paletten der Simulation gehören zum Modell und bleiben in beiden Themes
gleich.
"""

from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from common import wheel, winframe
from common.report import PREFIX
from common.stylesheet import stylesheet

DEFAULT_THEME = "dark"
THEMES = {"dark": "Dunkel", "light": "Hell"}           # Name -> Wort am Schalter
SETTINGS = ("ifcMapping", "ifcMapping")                # dieselben Einstellungen wie die App
SETTINGS_KEY = "theme"

PALETTES: dict[str, dict[str, str]] = {
    "dark": {
        "window":    "#1e2228",
        "surface":   "#262b33",
        "raised":    "#2f353f",
        "border":    "#3a414d",
        "text":      "#dfe3ea",
        "muted":     "#8b94a3",
        "accent":    "#4f9dd9",
        "accent_hover": "#62aae4",
        "on_accent": "#1e2228",      # Text auf der Akzentfarbe und auf den Statusfarben
        "step":      "#7fc7a4",
        "note":      "#8b94a3",
        "warn":      "#e0b060",
        "warn_ground": "#3a3424",    # der zarte gelbe Grund eines Hinweisbalkens (Probelauf), Text darauf normal
        "error":     "#e07070",
        "canvas":    "#191d23",
        "dead":      "#5c636e",
        "feed":      "#d64541",
        "missing":   "#f08c3a",
        "live":      "#d64541",
        "input":     "#c455b4",
        "track":     "#3a414d",      # die Schiene eines ausgeschalteten Kippschalters
        "knob":      "#dfe3ea",      # sein Knopf
        "ink":       "#1e2228",      # Text auf dem hellen Ton einer Sektorfarbe, in beiden Themes dunkel
    },
    "light": {
        "window":    "#f6f8fa",
        "surface":   "#ffffff",
        "raised":    "#eef1f4",
        "border":    "#d0d7de",
        "text":      "#1f2328",
        "muted":     "#59636e",
        "accent":    "#0969da",
        "accent_hover": "#0550ae",
        "on_accent": "#ffffff",
        "step":      "#1a7f37",
        "note":      "#59636e",
        "warn":      "#9a6700",
        "warn_ground": "#fff8c5",
        "error":     "#cf222e",
        "canvas":    "#ffffff",      # weiss: das Raster und durchscheinende Teile der 3D-Ansicht bleiben sichtbar
        "dead":      "#8c959f",
        "feed":      "#d64541",      # wie dark: die Einspeisefarbe der Variante (busbar_colour)
        "missing":   "#bc4c00",
        "live":      "#d64541",
        "input":     "#a8409b",
        "track":     "#afb8c1",
        "knob":      "#ffffff",
        "ink":       "#1f2328",
    },
}

COLOURS: dict[str, str] = dict(PALETTES[DEFAULT_THEME])

# Eine Farbe pro Statusstufe, genutzt von Tabellen, Markierungen und Abzeichen:
# die Stufe und der Schlüssel in COLOURS, aus dem sie ihre Farbe nimmt.
STATUS_TONES = {"ok": "step", "assumed": "warn", "edit": "accent", "missing": "missing",
                "error": "error", "model": "error", "done": "step", "open": "muted",
                "stale": "warn", "pending": "muted"}
STATUS_COLOURS = {status: COLOURS[key] for status, key in STATUS_TONES.items()}
STATUS_WORDS = {"ok": "Zeichnung", "assumed": "vermutet", "edit": "manuell",
                "missing": "offen", "error": "Fehler", "model": "nicht im Modell"}
SOURCE_WORDS = {"org": "Zeichnung", "assumed": "vermutet", "edit": "manuell",
                "missing": "offen"}
OPEN_LEVELS = ("missing", "error", "model")

# Die Schlüssel aus COLOURS, nach denen sich ein Text färben lässt; mit den
# Statusstufen zusammen die Stufen von set_tone, tint und chip.
TEXT_TONES = ("text", "muted", "accent", "on_accent", "step", "note", "warn", "error",
              "missing", "dead", "feed", "live", "input", "ink")

TINT = QtCore.Qt.ItemDataRole.UserRole + 0x100          # die Farbschlüssel eines Eintrags, siehe tint()
LEVEL = QtGui.QTextFormat.Property.UserProperty + 1     # die Stufe einer Berichtszeile, siehe append_log()
REPORT = "report"                                       # Eigenschaft eines Bereichs mit solchen Zeilen

_current = DEFAULT_THEME


class ThemeNotifier(QtCore.QObject):
    """Meldet einen Wechsel des Themes.  changed(name) kommt, wenn Farben,
    Palette und Stylesheet schon umgestellt sind; wer HTML oder eine Szene mit
    Farben baut, verbindet eine eigene Methode damit (keine lambda, damit die
    Verbindung mit dem Widget endet) und baut neu."""

    changed = QtCore.Signal(str)


notifier = ThemeNotifier()


# ── Farben ────────────────────────────────────────────────────────────────────

def colour(key: str) -> QtGui.QColor:
    """Eine Farbe aus COLOURS als QColor."""
    return QtGui.QColor(COLOURS[key])


def tone_colour(tone: str) -> str:
    """Die Farbe einer Stufe: ein Schlüssel aus COLOURS, sonst aus STATUS_COLOURS,
    sonst gedämpft."""
    return COLOURS.get(tone) or STATUS_COLOURS.get(tone) or COLOURS["muted"]


def tones() -> dict[str, str]:
    """Jede Stufe, nach der sich ein Text färben lässt, mit ihrer Farbe im geltenden Theme."""
    out = {tone: COLOURS[tone] for tone in TEXT_TONES}
    out.update({status: value for status, value in STATUS_COLOURS.items() if status not in out})
    return out


def repolish(widget: QtWidgets.QWidget) -> None:
    """Lässt das Stylesheet ein Widget neu beurteilen, etwa nach einer geänderten
    Eigenschaft oder einem neuen Objektnamen."""
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)


def set_tone(widget: QtWidgets.QWidget, tone: str | None) -> None:
    """Färbt ein Label (den Text) oder ein Eingabefeld (Text und Rahmen) nach einer
    Stufe aus TEXT_TONES oder STATUS_COLOURS; eine unbekannte Stufe ist gedämpft,
    None nimmt die Färbung weg.  Die Farbe steht als Regel im Stylesheet, so folgt
    sie jedem Wechsel des Themes."""
    if tone is not None and tone not in TEXT_TONES and tone not in STATUS_COLOURS:
        tone = "muted"
    if widget.property("tone") == tone:
        return
    widget.setProperty("tone", tone)
    if widget.testAttribute(QtCore.Qt.WidgetAttribute.WA_WState_Polished):
        repolish(widget)                     # sonst beurteilt das Stylesheet es beim Zeigen


def tint(item, foreground: str | None = None, background: str | None = None,
         column: int | None = None, alpha: int = 255) -> None:
    """Färbt einen Eintrag einer Liste, einer Tabelle oder, in column, eines Baums
    nach Stufen wie set_tone; alpha ist die Deckkraft des Hintergrunds.  Die
    Stufen bleiben am Eintrag, ein Wechsel des Themes färbt ihn neu."""
    spec = (foreground, background, alpha)
    if column is None:
        item.setData(TINT, spec)
    else:
        item.setData(column, TINT, spec)
    _paint_item(item, column, spec)


def _paint_item(item, column: int | None, spec: tuple) -> None:
    """Setzt die Farben eines Eintrags nach seinen Stufen."""
    foreground, background, alpha = spec
    where = () if column is None else (column,)
    if foreground:
        item.setForeground(*where, QtGui.QBrush(QtGui.QColor(tone_colour(foreground))))
    if background:
        fill = QtGui.QColor(tone_colour(background))
        fill.setAlpha(alpha)
        item.setBackground(*where, QtGui.QBrush(fill))


# ── Berichtsbereiche ──────────────────────────────────────────────────────────

def append_log(log: QtWidgets.QPlainTextEdit, level: str, text: str) -> None:
    """Schreibt eine Berichtszeile in einen Berichtsbereich, gefärbt nach Stufe.
    Die Stufe bleibt an der Zeile, so färbt ein Wechsel des Themes sie neu."""
    if not log.property(REPORT):
        log.setProperty(REPORT, True)
    if not text:
        log.appendPlainText("")
        return
    cursor = log.textCursor()
    cursor.movePosition(QtGui.QTextCursor.MoveOperation.End)
    fmt = QtGui.QTextCharFormat()
    fmt.setProperty(LEVEL, level)
    fmt.setForeground(QtGui.QColor(COLOURS.get(level, COLOURS["text"])))
    if level in ("warn", "error"):
        fmt.setFontWeight(QtGui.QFont.Weight.DemiBold)
    cursor.insertText(f"{PREFIX.get(level, '')}{text.replace('**', '')}\n", fmt)
    log.setTextCursor(cursor)
    log.ensureCursorVisible()


def recolour_log(log: QtWidgets.QPlainTextEdit) -> None:
    """Färbt jede Zeile eines Berichtsbereichs nach ihrer Stufe in den Farben des
    geltenden Themes; Text und Stellung der Ansicht bleiben."""
    document = log.document()
    spans = []
    block = document.begin()
    while block.isValid():
        fragments = block.begin()
        while not fragments.atEnd():
            fragment = fragments.fragment()
            fmt = fragment.charFormat()
            if fmt.hasProperty(LEVEL):
                spans.append((fragment.position(), fragment.length(), fmt.property(LEVEL)))
            fragments += 1
        block = block.next()
    cursor = QtGui.QTextCursor(document)
    cursor.beginEditBlock()
    for start, length, level in spans:
        cursor.setPosition(start)
        cursor.setPosition(start + length, QtGui.QTextCursor.MoveMode.KeepAnchor)
        fmt = QtGui.QTextCharFormat()
        fmt.setForeground(QtGui.QColor(COLOURS.get(level, COLOURS["text"])))
        cursor.mergeCharFormat(fmt)
    cursor.endEditBlock()


def make_log_pane(placeholder: str = "") -> QtWidgets.QPlainTextEdit:
    """Ein schreibgeschützter Berichtsbereich in Festbreitenschrift."""
    log = QtWidgets.QPlainTextEdit()
    log.setReadOnly(True)
    log.setUndoRedoEnabled(False)            # auch das Umfärben nach einem Wechsel legt nichts ab
    log.setProperty(REPORT, True)
    log.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont))
    if placeholder:
        log.setPlaceholderText(placeholder)
    return log


# ── Theme wählen ──────────────────────────────────────────────────────────────

def current_theme() -> str:
    """Der Name des Themes, das gerade gilt."""
    return _current


def theme_settings() -> QtCore.QSettings:
    """Die Einstellungen, in denen die Wahl des Themes steht."""
    return QtCore.QSettings(*SETTINGS)


def saved_theme() -> str:
    """Die gespeicherte Wahl; ohne gültige die Vorgabe."""
    value = theme_settings().value(SETTINGS_KEY, DEFAULT_THEME)
    return value if value in PALETTES else DEFAULT_THEME


def apply_theme(app: QtWidgets.QApplication, name: str | None = None) -> str:
    """Stellt die Anwendung auf ein Theme: Farben, Palette, Stylesheet, Fensterrahmen
    und was offene Widgets an Farben tragen (Berichtszeilen, getönte Einträge).
    None nimmt die gespeicherte Wahl.  Speichert und meldet nichts, darum für den
    Start; zur Laufzeit set_theme.  Gibt den Namen des Themes zurück."""
    global _current
    name = saved_theme() if name is None else name
    if name not in PALETTES:
        raise ValueError(f"unknown theme {name!r}")
    _current = name
    COLOURS.update(PALETTES[name])
    STATUS_COLOURS.update({status: COLOURS[key] for status, key in STATUS_TONES.items()})
    dark = name == "dark"
    hints = app.styleHints()
    if hasattr(hints, "setColorScheme"):         # ab Qt 6.8; die Plattform folgt (Dialoge, Rahmen)
        hints.setColorScheme(QtCore.Qt.ColorScheme.Dark if dark else QtCore.Qt.ColorScheme.Light)
    if not app.styleSheet():
        # Beim ersten Mal Fusion: der einzige Stil, der sich mit Palette und Stylesheet
        # zuverlässig einfärben lässt; als wheel.app_style(), damit das Mausrad über
        # einem Auswahlfeld oder einem Reiter an das geht, was darum liegt
        app.setStyle(wheel.app_style())
    # Beides poliert jedes Widget neu, darum nur, wenn sich etwas ändert
    palette, sheet = _palette(), stylesheet(COLOURS, tones())
    if app.palette() != palette:
        app.setPalette(palette)
    if app.styleSheet() != sheet:
        app.setStyleSheet(sheet)
    winframe.follow(app, dark)
    for widget in app.allWidgets():
        _recolour(widget)
    return name


def set_theme(name: str) -> None:
    """Wechselt das Theme zur Laufzeit: anwenden, unter «theme» speichern, über
    notifier.changed melden und jedes Widget neu zeichnen.  Das geltende Theme
    noch einmal zu wählen tut nichts."""
    if name == _current:
        return
    app = QtWidgets.QApplication.instance()
    apply_theme(app, name)
    theme_settings().setValue(SETTINGS_KEY, name)
    notifier.changed.emit(name)
    for widget in app.allWidgets():
        widget.update()


def _palette() -> QtGui.QPalette:
    """Die Qt-Palette aus COLOURS, mit den Schattierungen, aus denen Fusion Kanten
    zeichnet; den Rest des Aussehens gibt das Stylesheet."""
    palette = QtGui.QPalette()
    roles = QtGui.QPalette.ColorRole
    for role, key in ((roles.Window, "window"), (roles.WindowText, "text"),
                      (roles.Base, "surface"), (roles.AlternateBase, "raised"),
                      (roles.Text, "text"), (roles.Button, "raised"), (roles.ButtonText, "text"),
                      (roles.Highlight, "accent"), (roles.HighlightedText, "on_accent"),
                      (roles.ToolTipBase, "raised"), (roles.ToolTipText, "text"),
                      (roles.PlaceholderText, "muted"), (roles.Link, "accent"),
                      (roles.LinkVisited, "accent"), (roles.Accent, "accent"), (roles.Mid, "border")):
        palette.setColor(role, colour(key))
    palette.setColor(roles.Light, colour("raised").lighter(125))
    palette.setColor(roles.Midlight, colour("raised").lighter(110))
    palette.setColor(roles.Dark, colour("window").darker(150))
    palette.setColor(roles.Shadow, colour("window").darker(300))
    disabled = QtGui.QPalette.ColorGroup.Disabled
    for role in (roles.Text, roles.ButtonText, roles.WindowText):
        palette.setColor(disabled, role, colour("muted"))
    return palette


def _recolour(widget: QtWidgets.QWidget) -> None:
    """Was ein Widget an Farben selbst trägt, in den Farben des geltenden Themes:
    die Zeilen eines Berichtsbereichs und die getönten Einträge einer Ansicht."""
    if isinstance(widget, QtWidgets.QPlainTextEdit):
        if widget.property(REPORT):
            recolour_log(widget)
        return
    if not isinstance(widget, (QtWidgets.QTreeWidget, QtWidgets.QTableWidget, QtWidgets.QListWidget)):
        return
    # Farben sind Daten des Eintrags; ein Signal itemChanged wäre hier falsch
    blocked = widget.blockSignals(True)
    try:
        if isinstance(widget, QtWidgets.QTreeWidget):
            entries = QtWidgets.QTreeWidgetItemIterator(widget)
            while entries.value() is not None:
                item = entries.value()
                for column in range(item.columnCount()):
                    spec = item.data(column, TINT)
                    if spec:
                        _paint_item(item, column, spec)
                entries += 1
            return
        if isinstance(widget, QtWidgets.QTableWidget):
            items = (widget.item(row, column) for row in range(widget.rowCount())
                     for column in range(widget.columnCount()))
        else:
            items = (widget.item(row) for row in range(widget.count()))
        for item in items:
            spec = item.data(TINT) if item is not None else None
            if spec:
                _paint_item(item, None, spec)
    finally:
        widget.blockSignals(blocked)
