"""
Viewer3D: die 3D-Ansicht der Simulation, ein QOpenGLWidget mit einem kleinen
Shader.  Alles oberhalb dieser Datei spricht Elemente über die gid an und
verlangt eine Farbe: set_geometry() nimmt die Netze, paint() die Farben,
highlight() die Auswahl, und ein Klick meldet die gid unter dem Mauszeiger.

Die Szene steht wie das IFC in Metern mit Z nach oben.  Drehen mit der linken
Maustaste, verschieben mit der rechten oder mittleren, zoomen mit dem Rad,
Pos1 oder F zeigt alles.  Die Auswahl zeichnet die IDs in einen unsichtbaren
Puffer und liest ein Pixel zurück; undurchsichtige Elemente gewinnen gegen
durchscheinende, so geht ein Klick durch einen durchsichtigen Mast hindurch
auf den Schalter dahinter.
"""

from __future__ import annotations

import math

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtGui import QMatrix4x4, QOpenGLFunctions, QSurfaceFormat, QVector3D, QVector4D
from PySide6.QtOpenGL import (QOpenGLBuffer, QOpenGLFramebufferObject,
                              QOpenGLFramebufferObjectFormat, QOpenGLShader,
                              QOpenGLShaderProgram, QOpenGLVertexArrayObject)
from PySide6.QtOpenGLWidgets import QOpenGLWidget

from common.theme import COLOURS
from ifcSimulation.model import Mesh

# Die wenigen OpenGL-Konstanten, die hier gebraucht werden
GL_LINES, GL_TRIANGLES = 0x0001, 0x0004
GL_FLOAT, GL_UNSIGNED_BYTE, GL_RGBA = 0x1406, 0x1401, 0x1908
GL_DEPTH_TEST, GL_BLEND, GL_MULTISAMPLE = 0x0B71, 0x0BE2, 0x809D
GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA = 0x0302, 0x0303
GL_COLOR_BUFFER_BIT, GL_DEPTH_BUFFER_BIT = 0x4000, 0x0100
GL_FRAMEBUFFER = 0x8D40

OPAQUE = 0.999                       # Deckkraft ab diesem Wert gilt als undurchsichtig
HOVER_MS = 400                       # Pause des Mauszeigers, bevor die Bezeichnung erscheint

VERTEX_SHADER = """
#version 330 core
layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
uniform mat4 mvp;
out vec3 vNormal;
void main() {
    vNormal = normal;
    gl_Position = mvp * vec4(position, 1.0);
}
"""

FRAGMENT_SHADER = """
#version 330 core
in vec3 vNormal;
uniform vec4 colour;
uniform vec3 emissive;
uniform vec3 lightDir;
uniform float flat_;
out vec4 fragColour;
void main() {
    if (flat_ > 0.5) { fragColour = colour; return; }
    vec3 n = normalize(vNormal);
    float diffuse = abs(dot(n, normalize(lightDir)));
    float light = 0.42 + 0.58 * diffuse;
    fragColour = vec4(colour.rgb * light + emissive, colour.a);
}
"""


class GpuMesh:
    """Ein Element auf der Grafikkarte."""

    def __init__(self, vao, vbo, count: int, primitive: int,
                 lo: np.ndarray, hi: np.ndarray) -> None:
        self.vao = vao
        self.vbo = vbo
        self.count = count
        self.primitive = primitive
        self.lo = lo
        self.hi = hi

    def release(self) -> None:
        """Gibt Puffer und Vertex Array auf der Grafikkarte frei."""
        self.vbo.destroy()
        self.vao.destroy()


class Viewer3D(QOpenGLWidget):
    """Die 3D-Ansicht; meldet picked(gid) bei einem Klick."""

    picked = QtCore.Signal(str)          # gid, oder "" für leeren Raum

    def __init__(self) -> None:
        super().__init__()
        fmt = QSurfaceFormat()
        fmt.setVersion(3, 3)
        fmt.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)
        fmt.setDepthBufferSize(24)
        fmt.setSamples(4)
        self.setFormat(fmt)
        self.setMinimumSize(200, 200)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus)

        self.gl: QOpenGLFunctions | None = None
        self.program: QOpenGLShaderProgram | None = None
        self._pending: dict[str, Mesh] = {}
        self._meshes: dict[str, GpuMesh] = {}
        self._order: list[str] = []
        self._colours: dict[str, QVector4D] = {}
        self._highlight: str | None = None
        self._grid: GpuMesh | None = None
        self._ground = 0.0

        self.background = QtGui.QColor(COLOURS["canvas"])
        self.target = QVector3D(0.0, 0.0, 0.0)
        self.distance = 20.0
        self.yaw = math.radians(-55.0)
        self.pitch = math.radians(28.0)
        self.radius = 10.0
        self._press: QtCore.QPointF | None = None
        self._last: QtCore.QPointF | None = None
        self._button = QtCore.Qt.MouseButton.NoButton

        # Eine Pause des Mauszeigers über einem Element zeigt seine Bezeichnung.
        self.setMouseTracking(True)
        self._names: dict[str, str] = {}
        self._hover_at: QtCore.QPointF | None = None
        self._hover = QtCore.QTimer(self)
        self._hover.setSingleShot(True)
        self._hover.setInterval(HOVER_MS)
        self._hover.timeout.connect(self._show_tip)

    # ── öffentlich ────────────────────────────────────────────────────────────

    def set_geometry(self, geometry: dict[str, Mesh]) -> None:
        """Ersetzt alle Netze.  Darf aufgerufen werden, bevor der Kontext existiert."""
        self.clear()
        self._pending = dict(geometry)
        self._order = list(geometry.keys())
        if self.gl is not None:
            self.makeCurrent()
            self._upload_pending()
            self.doneCurrent()
        self.frame_all()
        self.update()

    def clear(self) -> None:
        """Entfernt alle Netze, Farben und die Auswahl, auch auf der Grafikkarte."""
        if self.gl is not None and self._meshes:
            self.makeCurrent()
            for mesh in self._meshes.values():
                mesh.release()
            if self._grid is not None:
                self._grid.release()
                self._grid = None
            self.doneCurrent()
        self._meshes.clear()
        self._pending.clear()
        self._order = []
        self._colours.clear()
        self._highlight = None
        self._names = {}
        self.update()

    def set_names(self, names: dict[str, str]) -> None:
        """gid -> was eine Pause des Mauszeigers über dem Element zeigt: seine
        Bezeichnung, sonst nichts."""
        self._names = dict(names)

    def tip_for(self, gid: str | None) -> str:
        """Der Tooltip-Text für eine gid; leer, wenn keiner bekannt ist."""
        return self._names.get(gid or "", "")

    def paint(self, colours: dict[str, tuple[str, float]]) -> None:
        """gid -> (Farbe, Deckkraft), aus einer Linse."""
        self._colours = {}
        for gid, (colour, opacity) in colours.items():
            c = QtGui.QColor(colour)
            self._colours[gid] = QVector4D(c.redF(), c.greenF(), c.blueF(), float(opacity))
        self.update()

    def highlight(self, gid: str | None) -> None:
        """Hebt ein Element hervor; None hebt die Hervorhebung auf."""
        self._highlight = gid or None
        self.update()

    def frame_all(self) -> None:
        """Rückt das ganze Modell ins Bild und baut das Bodenraster passend neu."""
        boxes = [(m.lo, m.hi) for m in self._meshes.values()]
        if not boxes and self._pending:
            boxes = [(m.positions.min(axis=0), m.positions.max(axis=0))
                     for m in self._pending.values() if len(m.positions)]
        if not boxes:
            return
        lo = np.min([b[0] for b in boxes], axis=0)
        hi = np.max([b[1] for b in boxes], axis=0)
        centre = (lo + hi) / 2.0
        self.radius = float(np.linalg.norm(hi - lo) / 2.0) or 1.0
        self.target = QVector3D(float(centre[0]), float(centre[1]), float(centre[2]))
        self.distance = self.radius * 2.4
        self._ground = float(lo[2])
        self._rebuild_grid()
        self.update()

    def frame_element(self, gid: str | None) -> None:
        """Holt ein Element in die Mitte der Ansicht, aus der Nähe."""
        mesh = self._meshes.get(gid) if gid else None
        if mesh is None:
            return
        centre = (mesh.lo + mesh.hi) / 2.0
        size = float(np.linalg.norm(mesh.hi - mesh.lo)) or 1.0
        self.target = QVector3D(float(centre[0]), float(centre[1]), float(centre[2]))
        self.distance = max(size * 2.5, self.radius * 0.15)
        self.update()

    def snapshot(self) -> QtGui.QImage:
        """Die Ansicht, wie sie gerade gezeichnet ist, als Bild."""
        return self.grabFramebuffer()

    # ── OpenGL einrichten ─────────────────────────────────────────────────────

    def initializeGL(self) -> None:                       # noqa: N802
        self.gl = QOpenGLFunctions(self.context())
        self.gl.initializeOpenGLFunctions()
        self.program = QOpenGLShaderProgram()
        self.program.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Vertex, VERTEX_SHADER)
        self.program.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Fragment, FRAGMENT_SHADER)
        if not self.program.link():
            raise RuntimeError("Shader liess sich nicht binden: " + self.program.log())
        # Der Skalar geht per Location über glUniform1f: PySide6 hat keine eindeutige
        # Skalar-Überladung von setUniformValue; eine falsche Wahl lässt das Uniform
        # auf 0 und den ID-Puffer beleuchtet, das macht die Auswahl kaputt.
        self._flat = self.program.uniformLocation("flat_")
        self.gl.glEnable(GL_DEPTH_TEST)
        self.gl.glEnable(GL_MULTISAMPLE)
        self._upload_pending()
        self._rebuild_grid()

    def _upload(self, positions: np.ndarray, normals: np.ndarray, primitive: int) -> GpuMesh:
        """Lädt Positionen und Normalen in einen Puffer auf der Grafikkarte; misst die
        Hülle (lo, hi) für das Einpassen.
        """
        data = np.hstack([positions.astype(np.float32), normals.astype(np.float32)])
        data = np.ascontiguousarray(data, dtype=np.float32)
        vao = QOpenGLVertexArrayObject()
        vao.create()
        vao.bind()
        vbo = QOpenGLBuffer(QOpenGLBuffer.Type.VertexBuffer)
        vbo.create()
        vbo.bind()
        vbo.allocate(data.tobytes(), data.nbytes)
        self.program.bind()
        self.program.enableAttributeArray(0)
        self.program.setAttributeBuffer(0, GL_FLOAT, 0, 3, 24)
        self.program.enableAttributeArray(1)
        self.program.setAttributeBuffer(1, GL_FLOAT, 12, 3, 24)
        vao.release()
        vbo.release()
        lo = positions.min(axis=0) if len(positions) else np.zeros(3)
        hi = positions.max(axis=0) if len(positions) else np.zeros(3)
        return GpuMesh(vao, vbo, len(positions), primitive, lo, hi)

    def _upload_pending(self) -> None:
        """Lädt die Netze, die vor dem OpenGL-Kontext gesetzt wurden, auf die Grafikkarte."""
        for gid, mesh in self._pending.items():
            if len(mesh.positions):
                self._meshes[gid] = self._upload(mesh.positions, mesh.normals, GL_TRIANGLES)
        self._pending.clear()

    def _rebuild_grid(self) -> None:
        """Ein Bodenraster unter dem Modell, Abstand 1, 2, 5 oder 10 Meter."""
        if self.gl is None:
            return
        if self._grid is not None:
            self._grid.release()
            self._grid = None
        extent = self.radius * 1.6
        spacing = 1.0
        for candidate in (1.0, 2.0, 5.0, 10.0, 20.0, 50.0):
            spacing = candidate
            if extent / candidate <= 24:
                break
        z = self._ground - 0.01
        cx, cy = self.target.x(), self.target.y()
        x0 = math.floor((cx - extent) / spacing) * spacing
        x1 = math.ceil((cx + extent) / spacing) * spacing
        y0 = math.floor((cy - extent) / spacing) * spacing
        y1 = math.ceil((cy + extent) / spacing) * spacing
        lines = []
        x = x0
        while x <= x1 + 1e-6:
            lines += [[x, y0, z], [x, y1, z]]
            x += spacing
        y = y0
        while y <= y1 + 1e-6:
            lines += [[x0, y, z], [x1, y, z]]
            y += spacing
        positions = np.asarray(lines, dtype=np.float32)
        normals = np.zeros_like(positions)
        normals[:, 2] = 1.0
        self.makeCurrent()
        self._grid = self._upload(positions, normals, GL_LINES)
        self.doneCurrent()

    # ── Zeichnen ──────────────────────────────────────────────────────────────

    def _eye(self) -> QVector3D:
        """Die Kameraposition aus Ziel, Abstand, Drehwinkel (yaw) und Neigung (pitch)."""
        cp = math.cos(self.pitch)
        return self.target + QVector3D(self.distance * cp * math.cos(self.yaw),
                                       self.distance * cp * math.sin(self.yaw),
                                       self.distance * math.sin(self.pitch))

    def _mvp(self, width: int, height: int) -> QMatrix4x4:
        """Projektion mal Ansicht: die Matrix, die der Vertex-Shader bekommt."""
        projection = QMatrix4x4()
        near = max(self.distance * 0.01, 0.01)
        far = self.distance * 20.0 + self.radius * 4.0
        projection.perspective(45.0, max(width, 1) / max(height, 1), near, far)
        view = QMatrix4x4()
        view.lookAt(self._eye(), self.target, QVector3D(0.0, 0.0, 1.0))
        return projection * view

    def _is_translucent(self, gid: str) -> bool:
        """True, wenn das Element gerade durchscheinend gemalt wird (nie das hervorgehobene)."""
        colour = self._colours.get(gid)
        return colour is not None and colour.w() < OPAQUE and gid != self._highlight

    def paintGL(self) -> None:                            # noqa: N802
        """Zeichnet Raster, undurchsichtige Elemente und zuletzt die durchscheinenden
        ohne Tiefenschreiben, damit sie nichts dahinter verdecken.
        """
        gl = self.gl
        gl.glClearColor(self.background.redF(), self.background.greenF(),
                        self.background.blueF(), 1.0)
        gl.glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        if self.program is None:
            return
        self.program.bind()
        self.program.setUniformValue("mvp", self._mvp(self.width(), self.height()))
        self.program.setUniformValue("lightDir", QVector3D(0.35, -0.5, 1.0))
        self.program.setUniformValue("emissive", QVector3D(0.0, 0.0, 0.0))

        gl.glEnable(GL_BLEND)
        gl.glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        if self._grid is not None:
            self.gl.glUniform1f(self._flat, 1.0)
            grid = QtGui.QColor(COLOURS["border"])
            self.program.setUniformValue("colour", QVector4D(grid.redF(), grid.greenF(),
                                                             grid.blueF(), 0.6))
            self._draw(self._grid)

        self.gl.glUniform1f(self._flat, 0.0)
        accent = QtGui.QColor(COLOURS["accent"])
        transparent = []
        for gid in self._order:
            mesh = self._meshes.get(gid)
            if mesh is None:
                continue
            colour = self._colours.get(gid, QVector4D(0.55, 0.56, 0.58, 1.0))
            if self._is_translucent(gid):
                transparent.append((mesh, colour))
                continue
            self._draw_coloured(mesh, colour, gid == self._highlight, accent)
        if transparent:
            gl.glDepthMask(False)
            for mesh, colour in transparent:
                self._draw_coloured(mesh, colour, False, accent)
            gl.glDepthMask(True)
        gl.glDisable(GL_BLEND)
        self.program.release()

    def _draw_coloured(self, mesh: GpuMesh, colour: QVector4D, highlighted: bool,
                       accent: QtGui.QColor) -> None:
        """Zeichnet ein Netz in seiner Farbe; hervorgehoben leuchtet es in der Akzentfarbe."""
        if highlighted:
            self.program.setUniformValue("emissive", QVector3D(accent.redF() * 0.45,
                                                               accent.greenF() * 0.45,
                                                               accent.blueF() * 0.45))
            self.program.setUniformValue("colour", QVector4D(colour.x(), colour.y(), colour.z(), 1.0))
        else:
            self.program.setUniformValue("colour", colour)
        self._draw(mesh)
        if highlighted:
            self.program.setUniformValue("emissive", QVector3D(0.0, 0.0, 0.0))

    def _draw(self, mesh: GpuMesh) -> None:
        mesh.vao.bind()
        self.gl.glDrawArrays(mesh.primitive, 0, mesh.count)
        mesh.vao.release()

    # ── Auswahl per Klick ─────────────────────────────────────────────────────

    def _render_ids(self, w: int, h: int) -> None:
        """Jedes Element in einer Farbe, die seinen Index kodiert, durchscheinende
        zuerst und undurchsichtige darüber mit frischem Tiefenpuffer: Ein
        undurchsichtiges Element verdeckt ein durchscheinendes, egal welches näher ist."""
        gl = self.gl
        gl.glViewport(0, 0, w, h)
        gl.glDisable(GL_BLEND)
        gl.glEnable(GL_DEPTH_TEST)
        gl.glClearColor(0.0, 0.0, 0.0, 1.0)
        gl.glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        self.program.bind()
        self.program.setUniformValue("mvp", self._mvp(self.width(), self.height()))
        self.gl.glUniform1f(self._flat, 1.0)
        passes: tuple[list, list] = ([], [])             # durchscheinend, undurchsichtig
        for i, gid in enumerate(self._order, 1):
            mesh = self._meshes.get(gid)
            if mesh is not None:
                passes[0 if self._is_translucent(gid) else 1].append((i, mesh))
        for number, items in enumerate(passes):
            if number == 1:
                gl.glClear(GL_DEPTH_BUFFER_BIT)
            for i, mesh in items:
                self.program.setUniformValue("colour", QVector4D(
                    (i & 255) / 255.0, ((i >> 8) & 255) / 255.0, ((i >> 16) & 255) / 255.0, 1.0))
                self._draw(mesh)
        self.program.release()

    def _read_ids(self, x: int, y: int, w: int, h: int) -> np.ndarray:
        """Zeichnet den ID-Puffer und liest w x h Pixel ab (x, y), Ursprung unten links.
        Gibt Indizes zurück, 0 für nichts, Form (h, w), oberste Zeile zuerst."""
        dpr = self.devicePixelRatioF()
        full_w, full_h = max(int(self.width() * dpr), 1), max(int(self.height() * dpr), 1)
        self.makeCurrent()
        fmt = QOpenGLFramebufferObjectFormat()
        fmt.setAttachment(QOpenGLFramebufferObject.Attachment.CombinedDepthStencil)
        fmt.setSamples(0)
        fbo = QOpenGLFramebufferObject(full_w, full_h, fmt)
        fbo.bind()
        self._render_ids(full_w, full_h)
        buf = bytearray(w * h * 4)
        self.gl.glReadPixels(x, y, w, h, GL_RGBA, GL_UNSIGNED_BYTE, buf)
        fbo.release()
        self.gl.glBindFramebuffer(GL_FRAMEBUFFER, self.defaultFramebufferObject())
        self.gl.glViewport(0, 0, full_w, full_h)
        self.doneCurrent()
        pixels = np.frombuffer(bytes(buf), dtype=np.uint8).reshape(h, w, 4).astype(np.int64)
        ids = pixels[:, :, 0] | (pixels[:, :, 1] << 8) | (pixels[:, :, 2] << 16)
        return ids[::-1]

    def pick(self, pos: QtCore.QPointF) -> str | None:
        """Die gid unter einer Widget-Position, oder None."""
        if self.gl is None or not self._meshes:
            return None
        dpr = self.devicePixelRatioF()
        h = max(int(self.height() * dpr), 1)
        x = int(pos.x() * dpr)
        y = h - int(pos.y() * dpr) - 1
        index = int(self._read_ids(x, y, 1, 1)[0, 0])
        if 0 < index <= len(self._order):
            return self._order[index - 1]
        return None

    def id_map(self) -> dict[str, np.ndarray]:
        """Der ganze ID-Puffer als boolesche Maske pro gid, in Gerätepixeln, oberste
        Zeile zuerst.  Für Tests und für alle, die wissen wollen, was ein Klick
        irgendwo treffen würde."""
        if self.gl is None or not self._meshes:
            return {}
        dpr = self.devicePixelRatioF()
        w, h = max(int(self.width() * dpr), 1), max(int(self.height() * dpr), 1)
        ids = self._read_ids(0, 0, w, h)
        return {gid: ids == i for i, gid in enumerate(self._order, 1) if gid in self._meshes}

    # ── Maus ──────────────────────────────────────────────────────────────────

    def _show_tip(self) -> None:
        """Die Bezeichnung des Elements unter dem ruhenden Mauszeiger."""
        if self._hover_at is None:
            return
        text = self.tip_for(self.pick(self._hover_at))
        if text:
            QtWidgets.QToolTip.showText(self.mapToGlobal(self._hover_at.toPoint()), text, self)

    def leaveEvent(self, event: QtCore.QEvent) -> None:               # noqa: N802
        self._hover.stop()
        self._hover_at = None
        QtWidgets.QToolTip.hideText()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:      # noqa: N802
        self._hover.stop()
        QtWidgets.QToolTip.hideText()
        self._press = event.position()
        self._last = event.position()
        self._button = event.button()
        self.setFocus()

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:       # noqa: N802
        if self._last is None:                   # keine Taste gedrückt: nur darüberfahren
            self._hover_at = event.position()
            QtWidgets.QToolTip.hideText()
            self._hover.start()
            return
        # Linke Taste dreht um das Ziel, rechte oder mittlere verschiebt es
        delta = event.position() - self._last
        self._last = event.position()
        if self._button == QtCore.Qt.MouseButton.LeftButton:
            self.yaw -= delta.x() * 0.008
            self.pitch = max(-1.55, min(1.55, self.pitch + delta.y() * 0.008))
        elif self._button in (QtCore.Qt.MouseButton.RightButton,
                              QtCore.Qt.MouseButton.MiddleButton):
            scale = self.distance * 0.0016
            forward = (self.target - self._eye()).normalized()
            right = QVector3D.crossProduct(forward, QVector3D(0, 0, 1)).normalized()
            up = QVector3D.crossProduct(right, forward).normalized()
            self.target -= right * (delta.x() * scale)
            self.target += up * (delta.y() * scale)
        self.update()

    def mouseReleaseEvent(self, event: QtGui.QMouseEvent) -> None:    # noqa: N802
        # Ein Klick ohne nennenswerte Bewegung wählt das Element unter dem Zeiger
        moved = (self._press is not None
                 and (event.position() - self._press).manhattanLength() > 4)
        if event.button() == QtCore.Qt.MouseButton.LeftButton and not moved:
            gid = self.pick(event.position())
            self.picked.emit(gid or "")
        self._press = None
        self._last = None
        self._button = QtCore.Qt.MouseButton.NoButton

    def mouseDoubleClickEvent(self, event: QtGui.QMouseEvent) -> None:    # noqa: N802
        self.frame_all()

    def wheelEvent(self, event: QtGui.QWheelEvent) -> None:           # noqa: N802
        steps = event.angleDelta().y() / 120.0
        self.distance = max(self.radius * 0.05, self.distance * (0.88 ** steps))
        self.update()

    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:          # noqa: N802
        if event.key() in (QtCore.Qt.Key.Key_Home, QtCore.Qt.Key.Key_F):
            self.frame_all()
        else:
            super().keyPressEvent(event)
