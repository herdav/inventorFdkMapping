"""
stylesheet — das Stylesheet aller Fenster, aus den Farben eines Themes gebaut.

Es kennt keine Farbwerte, nur Schlüssel: common.theme gibt ihm die Palette des
geltenden Themes und die Farbe jeder Stufe.  Was im Programm nach einer Stufe
gefärbt wird (theme.set_tone), steht hier als Regel auf die Eigenschaft
«tone»; ein neues Stylesheet färbt so alles um, ohne dass ein Widget seine
Farbe selbst kennt.

Alles ist eckig: Knöpfe, Felder, Karten, Listen, Reiter, Menüs, Bildlaufleisten.
Rund sind nur die Schrittnummern und die Chips; Kippschalter, Punkte und
Radioknöpfe zeichnen ihre Form selbst.  Die Bildlaufleisten stehen hier, weil
Fusion ihren Griff sonst rund zeichnet; die Ecke, in der sich zwei treffen,
bleibt ohne Rahmen, sonst stünde dort einer wie ein leeres Ankreuzfeld.  Ein
Menütitel hat einen durchsichtigen Grund, so setzt das Stylesheet seinen Text
mittig in den Eintrag, wie unter der Maus und wie ein Label den seinen.  Fusion
setzte ihn einen Pixel höher: Der Titel sprang beim Überfahren, und die Wörter
des Schalters neben den Menüs stünden tiefer als die Titel.
"""

from __future__ import annotations


def stylesheet(c: dict[str, str], tones: dict[str, str]) -> str:
    """Das Stylesheet für die Palette c; tones nennt die Farbe jeder Stufe."""
    return _widgets(c) + _tones(tones)


def _widgets(c: dict[str, str]) -> str:
    """Die Regeln der Widgets und der Objektnamen, die die Fenster verwenden."""
    return f"""
        QWidget {{ font-size: 13px; }}
        QGroupBox {{
            border: 1px solid {c['border']};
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
            color: {c['on_accent']};
            border: 1px solid {c['accent']};
            font-weight: 600;
            padding: 6px 19px;
        }}
        QPushButton#run:hover {{ background: {c['accent_hover']}; border-color: {c['accent_hover']}; }}
        QPushButton#run:disabled {{
            background: {c['raised']};
            color: {c['muted']};
            border-color: {c['border']};
        }}
        QPushButton#run[small="true"] {{ padding: 3px 10px; }}
        QPushButton#small, QToolButton#small {{ padding: 3px 10px; }}
        QPushButton#quiet {{ background: transparent; border-color: transparent; }}
        QPushButton#quiet:hover {{ border-color: {c['border']}; }}
        QPushButton#swatch {{ border: 2px solid {c['border']}; padding: 3px 10px; }}
        QPushButton#swatch[edited="true"] {{ border-color: {c['accent']}; }}
        QPushButton#segment {{ background: {c['raised']}; border: none; padding: 3px 12px; }}
        QPushButton#segment:checked {{ background: {c['surface']}; color: {c['accent']}; }}
        QPushButton#segment:disabled {{ color: {c['muted']}; }}
        QPlainTextEdit, QTextEdit {{
            background: {c['canvas']};
            border: 1px solid {c['border']};
            padding: 6px;
            selection-background-color: {c['accent']};
        }}
        QGraphicsView {{
            background: {c['canvas']};
            border: 1px solid {c['border']};
        }}
        QTableWidget, QListWidget, QTreeWidget {{
            background: {c['surface']};
            gridline-color: {c['border']};
            border: 1px solid {c['border']};
            alternate-background-color: {c['raised']};
        }}
        QListWidget::item {{ padding: 4px 6px; }}
        QListWidget::item:selected, QTreeWidget::item:selected {{
            background: {c['accent']}; color: {c['on_accent']};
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
            top: -1px;
        }}
        QTabBar::tab {{
            background: {c['raised']};
            border: 1px solid {c['border']};
            border-bottom: none;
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
        QFrame#menurow {{ background: {c['window']}; border-bottom: 1px solid {c['border']}; }}
        QFrame#menurow QMenuBar {{ background: transparent; border: none; }}
        QMenuBar::item {{ padding: 4px 10px; background: transparent; }}
        QMenuBar::item:selected {{ background: {c['border']}; }}
        QMenu {{ background: {c['raised']}; border: 1px solid {c['border']}; padding: 4px; }}
        QMenu::item {{ padding: 5px 24px 5px 12px; }}
        QMenu::item:selected {{ background: {c['accent']}; color: {c['on_accent']}; }}
        QMenu::item:disabled {{ color: {c['muted']}; }}
        QMenu::separator {{ height: 1px; background: {c['border']}; margin: 4px 6px; }}
        QToolButton#tabclose {{ background: transparent; border: none;
                                padding: 0; color: {c['muted']}; font-size: 11px; }}
        QToolButton#tabclose:hover {{ background: {c['border']}; color: {c['text']}; }}
        QToolTip {{ background: {c['raised']}; color: {c['text']};
                    border: 1px solid {c['border']}; }}
        QProgressBar {{
            background: {c['surface']};
            border: none;
            max-height: 4px;
        }}
        QProgressBar::chunk {{ background: {c['accent']}; }}
        QScrollArea {{ border: none; }}
        QScrollBar {{ background: transparent; border: none; margin: 0; }}
        QScrollBar:vertical {{ width: 11px; }}
        QScrollBar:horizontal {{ height: 11px; }}
        QScrollBar::handle {{ background: {c['border']}; border: none; }}
        QScrollBar::handle:hover {{ background: {c['muted']}; }}
        QScrollBar::handle:vertical {{ min-height: 28px; }}
        QScrollBar::handle:horizontal {{ min-width: 28px; }}
        QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: none; background: none; }}
        QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
        QAbstractScrollArea::corner {{ background: transparent; border: none; }}
        QFrame#card {{
            background: {c['surface']};
            border: 1px solid {c['border']};
        }}
        QFrame#card[active="true"] {{ border-color: {c['accent']}; }}
        QFrame#sidebar {{ background: {c['surface']}; }}
        QFrame#zone {{ background: {c['canvas']}; }}
        QFrame#divider {{ background: {c['border']}; }}
        QLabel#title {{ font-size: 18px; font-weight: 600; }}
        QLabel#subtitle {{ color: {c['muted']}; }}
        QLabel#heading {{ font-size: 13px; font-weight: 600; color: {c['muted']}; }}
        QLabel#muted {{ color: {c['muted']}; }}
        QLabel#cardstatus {{ font-size: 12px; }}
        QLabel#notice {{
            background: {c['warn_ground']};
            border-left: 4px solid {c['warn']};
            padding: 6px 10px;
            color: {c['text']};
        }}
        QLabel#stepnumber {{
            border-radius: 14px;
            font-weight: 600;
            color: {c['on_accent']};
            background: {c['muted']};
        }}
        QLabel#chip {{ padding: 1px 8px; border-radius: 9px; font-size: 12px; }}
        QLabel#chip[mono="true"] {{ font-family: Consolas, monospace; }}
        QLabel#chip[link="true"]:hover {{ background: {c['raised']}; }}
        QLabel#info {{
            border: 1px solid {c['muted']};
            color: {c['muted']};
            font-size: 11px;
            font-weight: 600;
        }}
        QLabel#info:hover {{ border-color: {c['accent']}; color: {c['accent']}; }}
        QDialog {{ background: {c['window']}; }}
    """


def _tones(tones: dict[str, str]) -> str:
    """Eine Regel pro Stufe für Labels, Eingabefelder (Text und Rahmen), Chips und den
    Grund der Schrittnummer.  Sie stehen zuletzt, damit sie wie eine eigene Färbung
    über :focus und :read-only stehen."""
    rules = []
    for tone, colour in tones.items():
        rules += [f'QLabel[tone="{tone}"] {{ color: {colour}; }}',
                  f'QLineEdit[tone="{tone}"], QComboBox[tone="{tone}"] '
                  f'{{ color: {colour}; border-color: {colour}; }}',
                  f'QLabel#chip[tone="{tone}"] {{ color: {colour}; border: 1px solid {colour}; }}',
                  f'QLabel#stepnumber[tone="{tone}"] {{ background: {colour}; }}']
    return "\n".join(rules) + "\n"
