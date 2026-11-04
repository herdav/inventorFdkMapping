"""
SchemaView: die Zeichnung, eingefärbt nach dem, was die Simulation sagt.  Ein
Klick auf einen Schalter schaltet ihn um, ein Klick auf irgendetwas wählt es.
Ein Trenner hat keine Stellung, er wird als die isolierende Strecke
gezeichnet, die er ist.  Ein Wechsel des Themes zeichnet die Szene neu.
"""

from __future__ import annotations

import math

from PySide6 import QtCore, QtGui, QtWidgets

from common.theme import COLOURS, OPEN_LEVELS, SOURCE_WORDS, STATUS_COLOURS, STATUS_WORDS, notifier
from dxfSchema.model import CLOSED, ROLE_BAY, ROLE_FEED, SUPPLY_ROLES, Schema, role_word
from dxfSchema.export.outputs import line_end
from dxfSchema.simulate import simulate
from dxfSchema.status import sector_status, separator_status, switch_status

S = 10.0                       # Zeichnungseinheiten zu Szeneneinheiten
KIND, IDENT = 0, 1             # Datenschlüssel der QGraphicsItems


def P(x: float, y: float) -> QtCore.QPointF:
    """Zeichnungskoordinaten zu Szenenkoordinaten; y zeigt auf dem Papier nach oben."""
    return QtCore.QPointF(x * S, -y * S)


def pen(colour: str, width: float = 2.0, dashed: bool = False) -> QtGui.QPen:
    """Ein Stift in Farbe und Breite, unabhängig vom Zoom, auf Wunsch gestrichelt."""
    p = QtGui.QPen(QtGui.QColor(colour), width)
    p.setCosmetic(True)
    p.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
    p.setJoinStyle(QtCore.Qt.PenJoinStyle.RoundJoin)
    if dashed:
        p.setStyle(QtCore.Qt.PenStyle.DashLine)
    return p


class SchemaView(QtWidgets.QGraphicsView):
    """Die Zeichenfläche von Schritt 1; meldet Klicks auf Geräte und Auswahl."""

    device_clicked = QtCore.Signal(str, str)          # Art, id
    element_selected = QtCore.Signal(str, str)        # Art, id

    def __init__(self) -> None:
        super().__init__()
        self.setScene(QtWidgets.QGraphicsScene(self))
        self.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        self.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing)
        self.setDragMode(QtWidgets.QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(
            QtWidgets.QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setBackgroundBrush(QtGui.QColor(COLOURS["canvas"]))
        self._user_zoomed = False
        self.selected: tuple[str, str] | None = None
        self._shown: tuple = (None, False, False)          # was render() zuletzt zeichnete
        notifier.changed.connect(self._follow_theme)

    def _follow_theme(self, _theme: str) -> None:
        """Ein anderes Theme: Hintergrund und Szene in seinen Farben."""
        self.setBackgroundBrush(QtGui.QColor(COLOURS["canvas"]))
        self.render(*self._shown)

    # ── Aufbau ────────────────────────────────────────────────────────────────

    def render(self, schema: Schema | None, org_only: bool, show_raw: bool) -> None:
        """Zeichnet die Szene neu: Leiter, Sammelschienen, Sektoren, Schalter, Trenner.
        show_raw zeigt die Leiter der Zeichnung statt der vereinfachten Darstellung.
        """
        self._shown = (schema, org_only, show_raw)
        scene = self.scene()
        scene.clear()
        if schema is None:
            return
        sim = simulate(schema, org_only)
        sector_of_comp = schema.raw.get("sector_of_component", {})
        supply = {sw.comp_upper: sw for sw in schema.switches
                  if schema.switch_role(sw, org_only) in SUPPLY_ROLES
                  and sw.comp_upper is not None}
        bus_live = {i: any(p.startswith(name + ".") for p in sim.live_ports)
                    for i, name in enumerate(schema.busbar_names())}
        live_by_comp = {bus["comp"]: bus_live[i] for i, bus in enumerate(schema.busbars)}
        any_live = any(bus_live.values())

        def supply_on(sw) -> bool:
            """Eine Einspeisung steht immer unter Spannung; ein Abgang nur, wenn sein
            Schalter geschlossen ist und die Sammelschiene unter Spannung steht."""
            return schema.switch_role(sw, org_only) == ROLE_FEED or sim.switches[sw.id]

        if show_raw:
            for c in schema.raw["conductors"]:
                comp = c.get("comp")
                sec = schema.sector(sector_of_comp.get(comp))
                if sec is not None:
                    live = sim.sectors[sec.id]
                    colour = schema.sector_colour(sec, org_only) if live else COLOURS["dead"]
                    width = 3.0
                elif comp in supply:
                    colour = COLOURS["feed"] if supply_on(supply[comp]) else COLOURS["dead"]
                    width = 2.5
                else:
                    on = live_by_comp.get(comp, any_live)
                    colour = COLOURS["text"] if on else COLOURS["dead"]
                    width = 2.0
                line = scene.addLine(QtCore.QLineF(P(*c["a"]), P(*c["b"])),
                                     pen(colour, width))
                line.setZValue(1)
                line.setOpacity(0.9)

        for i, (bus, name) in enumerate(zip(schema.busbars, schema.busbar_names())):
            a, b = bus["a"], bus["b"]
            colour = COLOURS["text"] if bus_live[i] else COLOURS["dead"]
            bar = scene.addLine(QtCore.QLineF(P(*a), P(*b)), pen(colour, 5))
            bar.setZValue(2)
            self._label(scene, P(min(a[0], b[0]), a[1]),
                        f"{name} Sammelschiene", COLOURS["muted"], 10, dy=12)

        for sec in schema.sectors:
            e = sec.extent
            live = sim.sectors[sec.id]
            colour = schema.sector_colour(sec, org_only) if live else COLOURS["dead"]
            level, text = sector_status(schema, sec)
            if not show_raw:
                bar = scene.addLine(QtCore.QLineF(P(e["xmin"], e["ymax"]),
                                                  P(e["xmax"], e["ymax"])),
                                    pen(colour, 4))
                bar.setZValue(1)
            title = schema.sector_caption(sec, org_only, gap="  ")
            self._label(scene, P(e["xmin"], e["ymax"]), title, colour, 12, bold=True, dy=-30)
            marker = None
            if level == "model" and not org_only:
                marker = ("≠ " + text, STATUS_COLOURS[level])
            elif level in ("missing", "error") and not org_only:
                marker = ("?  " + text, STATUS_COLOURS[level])
            elif level == "edit" and not org_only:
                marker = ("✎ manuell", STATUS_COLOURS["edit"])
            second = self._label(scene, P(e["xmin"], e["ymax"]), "spannungsfrei",
                                 COLOURS["muted"], 10, dy=-13) if not live else None
            if marker:
                dx = (second.rect().width() + 2) if second is not None else 0
                self._label(scene, P(e["xmin"], e["ymax"]), marker[0], marker[1], 10,
                            bold=True, dx=dx, dy=-13)
            hit = scene.addRect(QtCore.QRectF(P(e["xmin"], e["ymax"] + 0.3),
                                              P(e["xmax"], e["ymax"] - 0.6)),
                                QtGui.QPen(QtCore.Qt.PenStyle.NoPen),
                                QtGui.QBrush(QtCore.Qt.BrushStyle.NoBrush))
            hit.setData(KIND, "sector")
            hit.setData(IDENT, sec.id)
            hit.setToolTip(self._sector_tip(schema, sec, org_only))
            hit.setZValue(5)

        for sw in schema.switches:
            self._switch(scene, schema, sim, sw, bus_live, org_only, show_raw)
        for sep in schema.separators:
            self._separator(scene, schema, sim, sep, org_only)

        rect = scene.itemsBoundingRect().adjusted(-60, -60, 60, 60)
        scene.setSceneRect(rect)
        if not self._user_zoomed:
            self.fitInView(rect, QtCore.Qt.AspectRatioMode.KeepAspectRatio)

    def _switch(self, scene, schema, sim, sw, bus_live, org_only, show_raw) -> None:
        """Zeichnet einen Schalter: Stich zur Sammelschiene, Anschlüsse, Messer in der
        aktuellen Stellung, Verbindung zum Sektor oder zur Speiseleitung, Name und Status.
        """
        x, y = sw.at
        top = sw.upper[1] if sw.upper else y + 7.5
        level, text = switch_status(schema, sw)
        role = schema.switch_role(sw, org_only)
        sec = schema.switch_feeds(sw, org_only)
        name = schema.switch_name(sw, org_only)
        bus = schema.busbar_of(sw)
        bus_y = bus["a"][1] if bus else None
        in_live = bus_live.get(sw.busbar or 0, False)
        body = COLOURS["text"]

        if bus_y is not None and not show_raw:
            stub = scene.addLine(QtCore.QLineF(P(x, bus_y), P(x, y)),
                                 pen(COLOURS["text"] if in_live else COLOURS["dead"], 2))
            stub.setZValue(1)
        r = 0.75 * S
        for ty in (y, top):
            dot = scene.addEllipse(QtCore.QRectF(P(x, ty).x() - r, P(x, ty).y() - r, 2 * r, 2 * r),
                                   pen(body, 2),
                                   QtGui.QBrush(QtGui.QColor(COLOURS["canvas"])))
            dot.setZValue(4)
        if sw.state == CLOSED:
            blade = QtCore.QLineF(P(x, y + 0.75), P(x, top - 0.75))
        else:
            angle = math.radians(35)
            length = (top - y) - 1.5
            blade = QtCore.QLineF(P(x, y + 0.75),
                                  P(x + length * math.sin(angle), y + 0.75 + length * math.cos(angle)))
        scene.addLine(blade, pen(body, 3)).setZValue(4)

        supply_colour = None
        if role in SUPPLY_ROLES:
            on = role == ROLE_FEED or sim.switches[sw.id]
            supply_colour = COLOURS["feed"] if on else COLOURS["dead"]

        if not show_raw or level in ("edit", "missing", "error"):
            if role == ROLE_BAY and sec is not None:
                colour = (schema.sector_colour(sec, org_only)
                          if sim.sectors[sec.id] else COLOURS["dead"])
                dashed = level == "edit" and not org_only
                target_y = sec.extent["ymax"]
                path = QtGui.QPainterPath(P(x, top))
                if sec.extent["xmin"] - 0.5 <= x <= sec.extent["xmax"] + 0.5:
                    path.lineTo(P(x, target_y))
                else:
                    tx = sec.extent["xmin"] if x < sec.extent["xmin"] else sec.extent["xmax"]
                    path.lineTo(P(x, target_y - 3))
                    path.lineTo(P(tx, target_y - 3))
                    path.lineTo(P(tx, target_y))
                link = scene.addPath(path, pen(colour, 2.5 if dashed else 2, dashed))
                link.setZValue(3 if dashed else 1)
            elif role in SUPPLY_ROLES and not show_raw:
                fx, fy, _ = line_end(schema, sw)
                path = QtGui.QPainterPath(P(x, top))
                path.lineTo(P(x, fy))
                path.lineTo(P(fx, fy))
                scene.addPath(path, pen(supply_colour, 2.5)).setZValue(1)
            elif role not in SUPPLY_ROLES and (sec is None or level == "error"):
                colour = STATUS_COLOURS.get(level, COLOURS["missing"])
                stub = scene.addLine(QtCore.QLineF(P(x, top), P(x, top + 6)),
                                     pen(colour, 2, dashed=True))
                stub.setZValue(3)
                self._marker(scene, P(x, top + 6), "?", colour)
        if role in SUPPLY_ROLES:
            # Ein Pfeil am Blattrand: nach innen für eine Einspeisung, nach aussen für
            # einen Abgang.
            fx, fy, side = line_end(schema, sw)
            inward = role == ROLE_FEED
            tip, base = ((fx - side * 1.6, fx) if inward else (fx, fx - side * 1.6))
            arrow = QtGui.QPolygonF([P(tip, fy), P(base, fy + 0.7), P(base, fy - 0.7)])
            scene.addPolygon(arrow, pen(supply_colour, 1),
                             QtGui.QBrush(QtGui.QColor(supply_colour))).setZValue(3)
            line_name = schema.line_name(sw, org_only)
            self._label(scene, P(fx, fy),
                        role_word(role) + (" (vermutet)" if level == "assumed" else "")
                        + (f"  {line_name}" if line_name else ""),
                        COLOURS["warn"] if level == "assumed" else supply_colour, 10,
                        dx=8 if side < 0 else -8, dy=-14,
                        align="left" if side < 0 else "right")

        self._label(scene, P(x, top), name, body, 12, bold=True, dx=11, dy=-8)
        if not org_only and level != "ok":
            self._label(scene, P(x, top), STATUS_WORDS[level], STATUS_COLOURS[level], 10,
                        bold=level in OPEN_LEVELS, dx=11, dy=9)

        hit = scene.addRect(QtCore.QRectF(P(x - 1.5, top + 1), P(x + 1.5, y - 1)),
                            QtGui.QPen(QtCore.Qt.PenStyle.NoPen),
                            QtGui.QBrush(QtCore.Qt.BrushStyle.NoBrush))
        hit.setData(KIND, "switch")
        hit.setData(IDENT, sw.id)
        hit.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        hit.setToolTip(self._switch_tip(schema, sw, level, text, org_only))
        hit.setZValue(6)
        if self.selected == ("switch", sw.id):
            self._highlight(scene, hit.rect())

    def _separator(self, scene, schema, sim, sep, org_only) -> None:
        """Zeichnet einen Trenner als zwei kurze Striche mit Name und Status."""
        x, y = sep.at
        level, text = separator_status(schema, sep)
        name = schema.separator_name(sep, org_only)
        colour = STATUS_COLOURS[level] if level in OPEN_LEVELS else COLOURS["text"]
        h = 1.3
        for dx in (-1.5, 1.5):
            bar = scene.addLine(QtCore.QLineF(P(x + dx, y - h), P(x + dx, y + h)), pen(colour, 2.5))
            bar.setZValue(4)
        self._label(scene, P(x, y), name, colour, 11, bold=True, dy=16, align="center")
        if not org_only and level != "ok":
            self._label(scene, P(x, y),
                        STATUS_WORDS[level] + (" ?" if level in ("missing", "error") else ""),
                        STATUS_COLOURS[level], 10, bold=level in OPEN_LEVELS,
                        dy=32, align="center")
        hit = scene.addRect(QtCore.QRectF(P(x - 2.5, y + 2), P(x + 2.5, y - 2)),
                            QtGui.QPen(QtCore.Qt.PenStyle.NoPen),
                            QtGui.QBrush(QtCore.Qt.BrushStyle.NoBrush))
        hit.setData(KIND, "separator")
        hit.setData(IDENT, sep.id)
        hit.setToolTip(self._separator_tip(schema, sep, level, text, org_only))
        hit.setZValue(6)
        if self.selected == ("separator", sep.id):
            self._highlight(scene, hit.rect())

    def _highlight(self, scene, rect: QtCore.QRectF) -> None:
        """Ein gestrichelter Rahmen um das gewählte Element."""
        box = scene.addRect(rect.adjusted(-4, -4, 4, 4), pen(COLOURS["accent"], 1.5, dashed=True),
                            QtGui.QBrush(QtCore.Qt.BrushStyle.NoBrush))
        box.setZValue(7)

    @staticmethod
    def _label(scene, anchor: QtCore.QPointF, text: str, colour: str, size: int,
               bold: bool = False, dx: float = 0.0, dy: float = 0.0,
               align: str = "left") -> QtWidgets.QGraphicsItem:
        """Eine Beschriftung, an einen Zeichnungspunkt geheftet.  Sie behält bei jedem
        Zoom ihre Pixelgrösse, darum sind auch dx und dy Pixel, und ein Grund in der
        Farbe der Zeichenfläche, fast deckend, hält sie lesbar, wo sie einen Leiter
        kreuzt."""
        font = QtGui.QFont()
        font.setPointSize(size)
        font.setBold(bold)
        metrics = QtGui.QFontMetricsF(font)
        w, h = metrics.horizontalAdvance(text), metrics.height()
        if align == "right":
            dx -= w
        elif align == "center":
            dx -= w / 2
        backdrop = QtGui.QColor(COLOURS["canvas"])
        backdrop.setAlpha(210)
        box = scene.addRect(QtCore.QRectF(dx - 3, dy - h / 2 - 1, w + 6, h + 2),
                            QtGui.QPen(QtCore.Qt.PenStyle.NoPen), QtGui.QBrush(backdrop))
        box.setPos(anchor)
        box.setFlag(QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
        box.setZValue(8)
        item = QtWidgets.QGraphicsSimpleTextItem(text, box)
        item.setFont(font)
        item.setBrush(QtGui.QBrush(QtGui.QColor(colour)))
        item.setPos(dx, dy - h / 2)
        return box

    @staticmethod
    def _marker(scene, anchor: QtCore.QPointF, text: str, colour: str) -> None:
        """Ein Ring mit einem Buchstaben, in Pixelgrösse, für ein offenes Ende."""
        ring = scene.addEllipse(QtCore.QRectF(-11, -11, 22, 22), pen(colour, 2),
                                QtGui.QBrush(QtGui.QColor(COLOURS["canvas"])))
        ring.setPos(anchor)
        ring.setFlag(QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
        ring.setZValue(8)
        font = QtGui.QFont()
        font.setPointSize(12)
        font.setBold(True)
        metrics = QtGui.QFontMetricsF(font)
        item = QtWidgets.QGraphicsSimpleTextItem(text, ring)
        item.setFont(font)
        item.setBrush(QtGui.QBrush(QtGui.QColor(colour)))
        item.setPos(-metrics.horizontalAdvance(text) / 2, -metrics.height() / 2)

    # ── Tooltips ──────────────────────────────────────────────────────────────

    @staticmethod
    def _switch_tip(schema, sw, level, text, org_only) -> str:
        """Der Tooltip eines Schalters: Rolle, gespeister Sektor, Herkunft, Status."""
        sec = schema.switch_feeds(sw, org_only)
        role = schema.switch_role(sw, org_only)
        lines = [f"<b>{schema.switch_name(sw, org_only)}</b>, Block {sw.block}, "
                 f"an {schema.busbar_name(sw)}",
                 f"Rolle: {role_word(role)} ({SOURCE_WORDS[sw.role.source]})",
                 "speist: " + (schema.sector_long_name(sec, org_only) if sec else "keinen Sektor")
                 + f" ({SOURCE_WORDS[sw.feeds.source]})",
                 f"Zeichnung: {sw.role.note}"]
        if role in SUPPLY_ROLES:
            line_name = schema.line_name(sw, org_only)
            lines.append("Speiseleitung: " + (f"{line_name} ({SOURCE_WORDS[sw.line.source]})"
                                              if line_name else "kein eigenes Bauteil"))
        lines += [f"Status: {STATUS_WORDS[level]}, {text}",
                  "Klick: Schalter öffnen oder schliessen"]
        return "<br>".join(lines)

    @staticmethod
    def _separator_tip(schema, sep, level, text, org_only) -> str:
        """Der Tooltip eines Trenners: beide Seiten mit Herkunft und Status."""
        a, b = schema.separator_sides(sep, org_only)
        lines = [f"<b>{schema.separator_name(sep, org_only)}</b>, Block {sep.block}",
                 "Seite 1: " + (schema.sector_long_name(a, org_only) if a else "offen")
                 + f" ({SOURCE_WORDS[sep.a.source]})",
                 "Seite 2: " + (schema.sector_long_name(b, org_only) if b else "offen")
                 + f" ({SOURCE_WORDS[sep.b.source]})",
                 "Trennstelle ohne Trennmesser: keine Stellung, leitet nie",
                 f"Status: {STATUS_WORDS[level]}, {text}"]
        return "<br>".join(lines)

    @staticmethod
    def _sector_tip(schema, sec, org_only) -> str:
        """Der Tooltip eines Sektors: Layer, Schlüssel, Einspeiser, Anzahl Leiter."""
        feeders = ", ".join(schema.switch_name(s, org_only) for s in schema.fed_by(sec, org_only))
        return "<br>".join([
            f"<b>{schema.sector_long_name(sec, org_only)}</b>, Layer {sec.layer}, ACI {sec.aci}",
            f"Schlüssel: {schema.sector_key(sec, org_only)} ({SOURCE_WORDS[sec.key.source]})",
            f"gespeist von: {feeders or 'offen'}",
            f"Leiter: {sec.segments}"])

    # ── Bedienung ─────────────────────────────────────────────────────────────

    def _device_at(self, pos: QtCore.QPoint):
        """(Art, id) des obersten Elements unter dem Mauszeiger, oder None."""
        for item in self.items(pos):
            kind = item.data(KIND)
            if kind:
                return kind, item.data(IDENT)
        return None

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        """Ein Klick auf ein Element wählt es, auf einen Schalter schaltet er ihn zudem um."""
        hit = self._device_at(event.position().toPoint())
        if hit and event.button() == QtCore.Qt.MouseButton.LeftButton:
            kind, ident = hit
            self.selected = (kind, ident)
            self.element_selected.emit(kind, ident)
            if kind == "switch":
                self.device_clicked.emit(kind, ident)
            event.accept()
            return
        super().mousePressEvent(event)

    def wheelEvent(self, event: QtGui.QWheelEvent) -> None:
        """Zoomen mit dem Mausrad; danach passt sich die Ansicht nicht mehr selbst an."""
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        self.scale(factor, factor)
        self._user_zoomed = True

    def reset_zoom(self) -> None:
        """Zurück zur Gesamtansicht, die sich wieder an die Fenstergrösse anpasst."""
        self._user_zoomed = False
        self.resetTransform()
        self.fitInView(self.sceneRect(), QtCore.Qt.AspectRatioMode.KeepAspectRatio)

    def resizeEvent(self, event: QtGui.QResizeEvent) -> None:
        """Ohne eigenen Zoom bleibt die ganze Zeichnung im Bild."""
        super().resizeEvent(event)
        if not self._user_zoomed and self.scene().items():
            self.fitInView(self.sceneRect(), QtCore.Qt.AspectRatioMode.KeepAspectRatio)
