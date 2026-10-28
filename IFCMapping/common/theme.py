"""
theme — eine dunkle Palette für jedes Fenster von IFCMapping.

COLOURS nennt jede Farbe einmal.  Die Meldungsstufen eines Report (step,
note, warn, error) und die Statusstufen eines Schemas (ok, assumed, edit,
missing, error, model) zeigen darauf, so wirkt eine Änderung hier in jedem
Berichtsbereich, jeder Tabelle und jeder Zeichenfläche.
"""

from __future__ import annotations

from PySide6 import QtGui, QtWidgets

from common.report import PREFIX

COLOURS = {
    "window":    "#1e2228",
    "surface":   "#262b33",
    "raised":    "#2f353f",
    "border":    "#3a414d",
    "text":      "#dfe3ea",
    "muted":     "#8b94a3",
    "accent":    "#4f9dd9",
    "accent_hover": "#62aae4",
    "step":      "#7fc7a4",
    "note":      "#8b94a3",
    "warn":      "#e0b060",
    "error":     "#e07070",
    "canvas":    "#191d23",
    "dead":      "#5c636e",
    "feed":      "#d64541",
    "missing":   "#f08c3a",
    "live":      "#d64541",
    "input":     "#c455b4",
}

# Eine Farbe pro Statusstufe, genutzt von Tabellen, Markierungen und Abzeichen.
STATUS_COLOURS = {"ok": COLOURS["step"], "assumed": COLOURS["warn"],
                  "edit": COLOURS["accent"], "missing": COLOURS["missing"],
                  "error": COLOURS["error"], "model": COLOURS["error"],
                  "done": COLOURS["step"], "open": COLOURS["muted"],
                  "stale": COLOURS["warn"], "pending": COLOURS["muted"]}
STATUS_WORDS = {"ok": "Zeichnung", "assumed": "vermutet", "edit": "manuell",
                "missing": "offen", "error": "Fehler", "model": "nicht im Modell"}
SOURCE_WORDS = {"org": "Zeichnung", "assumed": "vermutet", "edit": "manuell",
                "missing": "offen"}
OPEN_LEVELS = ("missing", "error", "model")


def colour(key: str) -> QtGui.QColor:
    """Eine Farbe aus COLOURS als QColor."""
    return QtGui.QColor(COLOURS[key])


def stylesheet() -> str:
    """Das Stylesheet aller Fenster, aus den Farben von COLOURS gebaut."""
    c = COLOURS
    return f"""
        QWidget {{ font-size: 13px; }}
        QGroupBox {{
            border: 1px solid {c['border']};
            border-radius: 6px;
            margin-top: 14px;
            padding: 10px 10px 8px 10px;
        }}
        QGroupBox::title {{
            subcontrol-origin: margin;
            left: 10px;
            padding: 0 4px;
            color: {c['muted']};
        }}
        QLineEdit, QComboBox, QSpinBox {{
            background: {c['surface']};
            border: 1px solid {c['border']};
            border-radius: 4px;
            padding: 4px 7px;
            selection-background-color: {c['accent']};
        }}
        QLineEdit:focus, QComboBox:focus {{ border-color: {c['accent']}; }}
        QLineEdit:read-only {{ color: {c['muted']}; }}
        QComboBox::drop-down {{ border: none; width: 18px; }}
        QComboBox QAbstractItemView {{
            background: {c['raised']};
            selection-background-color: {c['accent']};
        }}
        QPushButton, QToolButton {{
            background: {c['raised']};
            border: 1px solid {c['border']};
            border-radius: 4px;
            padding: 6px 14px;
        }}
        QPushButton:hover, QToolButton:hover {{ border-color: {c['accent']}; }}
        QPushButton:disabled, QToolButton:disabled {{ color: {c['muted']}; }}
        QPushButton:checked, QToolButton:checked {{
            border-color: {c['accent']};
            background: {c['surface']};
            color: {c['accent']};
        }}
        QPushButton#run {{
            background: {c['accent']};
            color: {c['window']};
            border: none;
            font-weight: 600;
            padding: 7px 20px;
        }}
        QPushButton#run:hover {{ background: {c['accent_hover']}; }}
        QPushButton#run:disabled {{
            background: {c['raised']};
            color: {c['muted']};
        }}
        QPushButton#small, QToolButton#small {{ padding: 3px 10px; }}
        QPushButton#quiet {{ background: transparent; border-color: transparent; }}
        QPushButton#quiet:hover {{ border-color: {c['border']}; }}
        QPlainTextEdit, QTextEdit {{
            background: {c['canvas']};
            border: 1px solid {c['border']};
            border-radius: 6px;
            padding: 6px;
            selection-background-color: {c['accent']};
        }}
        QGraphicsView {{
            background: {c['canvas']};
            border: 1px solid {c['border']};
            border-radius: 6px;
        }}
        QTableWidget, QListWidget, QTreeWidget {{
            background: {c['surface']};
            gridline-color: {c['border']};
            border: 1px solid {c['border']};
            border-radius: 4px;
            alternate-background-color: {c['raised']};
        }}
        QListWidget::item {{ padding: 4px 6px; }}
        QListWidget::item:selected, QTreeWidget::item:selected {{
            background: {c['accent']}; color: {c['window']};
        }}
        QHeaderView::section {{
            background: {c['raised']};
            color: {c['muted']};
            border: none;
            border-bottom: 1px solid {c['border']};
            padding: 4px 6px;
        }}
        QTabWidget::pane {{
            border: 1px solid {c['border']};
            border-radius: 4px;
            top: -1px;
        }}
        QTabBar::tab {{
            background: {c['raised']};
            border: 1px solid {c['border']};
            border-bottom: none;
            border-top-left-radius: 4px;
            border-top-right-radius: 4px;
            padding: 5px 12px;
            margin-right: 2px;
            color: {c['muted']};
        }}
        QTabBar::tab:selected {{ background: {c['surface']}; color: {c['text']}; }}
        QSplitter::handle {{ background: {c['border']}; }}
        QSplitter::handle:horizontal {{ width: 3px; }}
        QSplitter::handle:vertical {{ height: 3px; }}
        QRadioButton, QCheckBox {{ spacing: 6px; }}
        QMenuBar {{ background: {c['window']}; border-bottom: 1px solid {c['border']};
                    padding: 2px 6px; }}
        QMenuBar::item {{ padding: 4px 10px; border-radius: 4px; }}
        QMenuBar::item:selected {{ background: {c['raised']}; }}
        QMenu {{ background: {c['raised']}; border: 1px solid {c['border']}; padding: 4px; }}
        QMenu::item {{ padding: 5px 24px 5px 12px; border-radius: 4px; }}
        QMenu::item:selected {{ background: {c['accent']}; color: {c['window']}; }}
        QMenu::item:disabled {{ color: {c['muted']}; }}
        QMenu::separator {{ height: 1px; background: {c['border']}; margin: 4px 6px; }}
        QToolButton#tabclose {{ background: transparent; border: none; border-radius: 8px;
                                padding: 0; color: {c['muted']}; font-size: 11px; }}
        QToolButton#tabclose:hover {{ background: {c['border']}; color: {c['text']}; }}
        QToolTip {{ background: {c['raised']}; color: {c['text']};
                    border: 1px solid {c['border']}; }}
        QProgressBar {{
            background: {c['surface']};
            border: none;
            border-radius: 2px;
            max-height: 4px;
        }}
        QProgressBar::chunk {{ background: {c['accent']}; border-radius: 2px; }}
        QScrollArea {{ border: none; }}
        QFrame#card {{
            background: {c['surface']};
            border: 1px solid {c['border']};
            border-radius: 6px;
        }}
        QFrame#card[active="true"] {{ border-color: {c['accent']}; }}
        QFrame#sidebar {{ background: {c['surface']}; }}
        QFrame#zone {{ background: {c['canvas']}; }}
        QLabel#title {{ font-size: 18px; font-weight: 600; }}
        QLabel#subtitle {{ color: {c['muted']}; }}
        QLabel#heading {{ font-size: 11px; color: {c['muted']}; letter-spacing: 1px; }}
        QLabel#muted {{ color: {c['muted']}; }}
        QDialog {{ background: {c['window']}; }}
    """


def apply_dark_theme(app: QtWidgets.QApplication) -> None:
    """Fusion plus eine ausdrückliche Palette, der einzige Stil, der sich zuverlässig einfärben lässt."""
    app.setStyle("Fusion")
    palette = QtGui.QPalette()
    roles = QtGui.QPalette.ColorRole
    palette.setColor(roles.Window, colour("window"))
    palette.setColor(roles.WindowText, colour("text"))
    palette.setColor(roles.Base, colour("surface"))
    palette.setColor(roles.AlternateBase, colour("raised"))
    palette.setColor(roles.Text, colour("text"))
    palette.setColor(roles.Button, colour("raised"))
    palette.setColor(roles.ButtonText, colour("text"))
    palette.setColor(roles.Highlight, colour("accent"))
    palette.setColor(roles.HighlightedText, colour("window"))
    palette.setColor(roles.ToolTipBase, colour("raised"))
    palette.setColor(roles.ToolTipText, colour("text"))
    palette.setColor(roles.PlaceholderText, colour("muted"))
    palette.setColor(roles.Link, colour("accent"))
    disabled = QtGui.QPalette.ColorGroup.Disabled
    for role in (roles.Text, roles.ButtonText, roles.WindowText):
        palette.setColor(disabled, role, colour("muted"))
    app.setPalette(palette)
    app.setStyleSheet(stylesheet())


def append_log(log: QtWidgets.QPlainTextEdit, level: str, text: str) -> None:
    """Schreibt eine Berichtszeile in einen Berichtsbereich, gefärbt nach Stufe."""
    if not text:
        log.appendPlainText("")
        return
    cursor = log.textCursor()
    cursor.movePosition(QtGui.QTextCursor.MoveOperation.End)
    fmt = QtGui.QTextCharFormat()
    fmt.setForeground(QtGui.QColor(COLOURS.get(level, COLOURS["text"])))
    if level in ("warn", "error"):
        fmt.setFontWeight(QtGui.QFont.Weight.DemiBold)
    cursor.insertText(f"{PREFIX.get(level, '')}{text.replace('**', '')}\n", fmt)
    log.setTextCursor(cursor)
    log.ensureCursorVisible()


def make_log_pane(placeholder: str = "") -> QtWidgets.QPlainTextEdit:
    """Ein schreibgeschützter Berichtsbereich in Festbreitenschrift."""
    log = QtWidgets.QPlainTextEdit()
    log.setReadOnly(True)
    log.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont))
    if placeholder:
        log.setPlaceholderText(placeholder)
    return log
