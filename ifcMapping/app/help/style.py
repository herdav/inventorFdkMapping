"""
style — das Stylesheet der Hilfeseiten, gebaut, wie GitHub ein Markdown-Dokument
zeigt: Systemschrift in 16 px mit Zeilenhöhe 1.5 in einer Spalte von höchstens
980 px, H1 und H2 mit einer feinen Linie darunter, Tabellen mit Rahmen und
abwechselnden Zeilen, Code in einer Festbreitenschrift auf leicht abgesetztem
Grund, Zitate mit einer Linie links, Links in der Akzentfarbe, mit der Tastatur
angesteuert auch mit einem Rahmen in ihr.  Anders als bei GitHub ist alles eckig
wie in der App: nirgends border-radius, auch nicht an den Bildlaufleisten oder
am Fokusrahmen, der zudem neben dem Text liegt statt auf ihm.  Im Code des
Texts bricht die Zeile nicht nach einem Bindestrich um (die Klasse WHOLE, siehe
render.py), «--plant» bleibt ganz; und Codeblöcke bleiben einfarbig, auch mit
einer Sprache (```yaml), die GitHub einfärbt.

Es kennt keine Farbwerte, nur die Schlüssel der Palette, die css() bekommt
(COLOURS des geltenden Themes).  PAGE ist der Grund der Seite; das Fenster zeigt
ihn auch, bevor eine Seite geladen ist.  Codeblöcke, jede zweite Tabellenzeile
und, etwas deutlicher, Code im Text liegen auf einer Mischung aus diesem Grund
und der Rahmenfarbe: so wenig abgesetzt wie bei GitHub, in beiden Themes gleich.
"""

from __future__ import annotations

from common.widgets import blend

PAGE = "canvas"
FONT = '-apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans", Helvetica, Arial, sans-serif'
MONO = 'Consolas, "Cascadia Mono", "SF Mono", Menlo, monospace'
STRIPE = 0.25              # Anteil der Rahmenfarbe am Grund von Codeblöcken und Tabellenzeilen
CODE = 0.45                # und an dem von Code im Text
WHOLE = "whole"            # Klasse eines Worts im Code des Texts, das nicht umbricht


def css(c: dict[str, str]) -> str:
    """Das Stylesheet für die Palette c."""
    scheme = "dark" if _dark(c[PAGE]) else "light"
    stripe = blend(c[PAGE], c["border"], STRIPE).name()
    code = blend(c[PAGE], c["border"], CODE).name()
    return f"""
:root {{ color-scheme: {scheme}; }}
html, body {{ margin: 0; background: {c[PAGE]}; }}
body {{
    color: {c['text']};
    font-family: {FONT};
    font-size: 16px;
    line-height: 1.5;
    word-wrap: break-word;
}}
.markdown-body {{ box-sizing: border-box; max-width: 980px; margin: 0 auto; padding: 32px 40px 48px; }}
.markdown-body > :first-child {{ margin-top: 0; }}
a {{ color: {c['accent']}; text-decoration: none; }}
a:hover {{ text-decoration: underline; }}
:focus-visible {{ outline: 2px solid {c['accent']}; outline-offset: 1px; }}
strong {{ font-weight: 600; }}
h1, h2, h3, h4, h5, h6 {{
    margin: 24px 0 16px;
    font-weight: 600;
    line-height: 1.25;
    scroll-margin-top: 16px;
}}
h1 {{ font-size: 2em; padding-bottom: .3em; border-bottom: 1px solid {c['border']}; }}
h2 {{ font-size: 1.5em; padding-bottom: .3em; border-bottom: 1px solid {c['border']}; }}
h3 {{ font-size: 1.25em; }}
h4 {{ font-size: 1em; }}
h5 {{ font-size: .875em; }}
h6 {{ font-size: .85em; color: {c['muted']}; }}
p, blockquote, ul, ol, dl, table, pre {{ margin-top: 0; margin-bottom: 16px; }}
ul, ol {{ padding-left: 2em; }}
ul ul, ul ol, ol ol, ol ul {{ margin-top: 0; margin-bottom: 0; }}
li + li {{ margin-top: .25em; }}
blockquote {{ margin-left: 0; margin-right: 0; padding: 0 1em; color: {c['muted']};
              border-left: .25em solid {c['border']}; }}
hr {{ height: .25em; margin: 24px 0; padding: 0; border: 0; background: {c['border']}; }}
img {{ max-width: 100%; }}
code, pre {{ font-family: {MONO}; }}
code {{ padding: .2em .4em; margin: 0; font-size: 85%; white-space: break-spaces; background: {code}; }}
code .{WHOLE} {{ white-space: nowrap; }}
pre {{ padding: 16px; overflow: auto; font-size: 85%; line-height: 1.45; background: {stripe}; }}
pre code {{ padding: 0; font-size: 100%; white-space: pre; background: transparent; }}
table {{ display: block; width: max-content; max-width: 100%; overflow: auto;
         border-spacing: 0; border-collapse: collapse; }}
th, td {{ padding: 6px 13px; border: 1px solid {c['border']}; }}
th {{ font-weight: 600; }}
tr:nth-child(2n) {{ background: {stripe}; }}
::selection {{ background: {c['accent']}; color: {c['on_accent']}; }}
::-webkit-scrollbar {{ width: 11px; height: 11px; background: transparent; }}
::-webkit-scrollbar-thumb {{ background: {c['border']}; }}
::-webkit-scrollbar-thumb:hover {{ background: {c['muted']}; }}
::-webkit-scrollbar-button {{ display: none; }}
::-webkit-scrollbar-corner {{ background: transparent; }}
"""


def _dark(colour: str) -> bool:
    """Ob eine Farbe (#rrggbb) dunkel ist; danach richten sich Formularelemente der Seite."""
    red, green, blue = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    return 0.299 * red + 0.587 * green + 0.114 * blue < 128
