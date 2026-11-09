"""
Inspector: ein Element als Tabelle.  Oben steht, was das IFC sagt.  Unten steht,
was die Simulation berechnet und der Benutzer getan hat.
"""

from __future__ import annotations

from PySide6 import QtCore, QtWidgets

from common.theme import COLOURS
from ifcSimulation.graph import POWER, is_open
from ifcSimulation.ids import ifc_spelling
from ifcSimulation.model import Index, Node
from ifcSimulation.simulate import DEAD, LIVE, Simulation

DOT = "●"          # ein Textzeichen, kein Emoji: es nimmt die Farbe an, die es bekommt
EMPTY = "Nichts ausgewählt. Klick auf ein Bauteil in der 3D-Ansicht oder in der Struktur."


def path_to(roots: list[Node], gid: str) -> list[Node]:
    """Die Kette der Knoten von einer Wurzel bis zur ersten Zeile mit dieser gid."""
    for root in roots:
        stack: list[tuple[Node, list[Node]]] = [(root, [root])]
        while stack:
            node, chain = stack.pop()
            if node.gid == gid:
                return chain
            stack.extend((child, chain + [child]) for child in reversed(node.children))
    return []


class Inspector(QtWidgets.QScrollArea):
    """Zeigt ein Element als HTML-Tabelle: oben aus dem IFC, unten aus der Simulation."""

    def __init__(self) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self.label = QtWidgets.QLabel(EMPTY)
        self.label.setObjectName("muted")
        self.label.setWordWrap(True)
        self.label.setTextFormat(QtCore.Qt.TextFormat.RichText)
        self.label.setAlignment(QtCore.Qt.AlignmentFlag.AlignTop)
        self.label.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.setWidget(self.label)

    def clear(self, text: str = EMPTY) -> None:
        """Leert die Anzeige und zeigt stattdessen einen gedämpften Hinweis."""
        self.label.setObjectName("muted")
        self.label.setText(text)

    def show_element(self, index: Index, state: dict, sim: Simulation, gid: str,
                     structure: list[Node], colour: str | None = None) -> None:
        """Zeigt ein Element.  colour ist die Farbe, in der die 3D-Ansicht es gerade
        malt; der Spannungspunkt übernimmt sie, damit der Inspektor zum Bild passt."""
        el = index.elements.get(gid)
        if el is None:
            self.clear()
            return
        sector = index.sector_of(gid)
        drive = index.drive_of(gid)
        own = index.ports_of.get(gid, [])
        power = [p for p in own if (p.get("systemType") or POWER) == POWER]
        element_state = sim.element_state.get(gid)
        muted_c, text_c, live_c = COLOURS["muted"], COLOURS["text"], colour or COLOURS["live"]

        def group(title: str) -> str:
            # eine Zwischenüberschrift wie QLabel#heading: halbfett und gedämpft
            return (f"<tr><td colspan='2' style='padding:10px 0 4px; color:{muted_c}; "
                    f"font-weight:600;'>{title}</td></tr>")

        def row(key: str, value: str) -> str:
            return (f"<tr><td style='color:{muted_c}; padding:2px 10px 2px 0; "
                    f"vertical-align:top; white-space:nowrap;'>{key}</td>"
                    f"<td style='color:{text_c}; padding:2px 0;'>{value}</td></tr>")

        def flash(on: bool) -> str:
            return (f"<span style='color:{live_c}'>{DOT}</span> unter Spannung" if on
                    else "spannungsfrei")

        entity = ifc_spelling(el["class"], (index.model.get("model") or {}).get("ifcSchema"))
        html = ["<table cellspacing='0' cellpadding='0'>", group("Aus dem IFC"),
                row("Bezeichnung", el["name"]),
                row("Objekttyp", el.get("type") or ""),
                row("FDK", el.get("fdk") or "keine"),
                row("Entity", f"{entity}, {el['predefined']}" if el.get("predefined") else entity)]
        chain = path_to(structure, gid)
        if len(chain) > 1:
            html.append(row("Struktur", " › ".join(n.name for n in chain[:-1])))
        if sector:
            html.append(row("Sektor", sector["name"]))
        if el.get("insulating"):
            html.append(row("Trennstelle", "ohne Trennmesser, keine Stellung, leitet nie"))
        if drive:
            html.append(row("Antriebssystem", ", ".join(index.element_name(g)
                                                       for g in drive.get("members") or [])))
        if own:
            html.append(row("Ports", "<br>".join(
                f"{p['name']}: {p.get('flow') or 'ohne Richtung'}, {p.get('systemType') or POWER}"
                for p in own)))
        html.append(row("GUID", gid))
        html.append(group("Aus Simulation und Bedienung"))
        if el.get("switchable"):
            html.append(row("Stellung", "offen" if is_open(state, gid) else "geschlossen"))
        html.append(row("Zustand", flash(True) if element_state == LIVE else
                        "spannungsfrei" if element_state == DEAD else "ohne Leistungsports"))
        if power:
            html.append(row("Spannung", "<br>".join(
                f"{p['name']} {flash(p['id'] in sim.live)}" for p in power)))
        html.append("</table>")
        self.label.setObjectName("")
        self.label.setText("".join(html))
