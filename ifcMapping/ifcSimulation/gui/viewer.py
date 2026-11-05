"""
Viewer3D: die 3D-Ansicht der Simulation, ein QOpenGLWidget mit einem kleinen
Shader.  Alles oberhalb dieser Datei spricht Elemente über die gid an und
verlangt eine Farbe: set_geometry() nimmt die Netze, paint() die Farben,
highlight() die Auswahl, und ein Klick meldet die gid unter dem Mauszeiger.

Die Szene steht wie das IFC in Metern mit Z nach oben.  Drehen mit der linken
Maustaste, verschieben mit der rechten oder mittleren, zoomen mit dem Rad,
Pos1, F oder ein Doppelklick zeigt alles.  Die Neigung reicht von senkrecht
unten bis senkrecht oben; die Kamera rechnet camera.py.

Oben rechts steht der ViewCube und dreht sich mit der Kamera.  Ein Klick auf
eine Fläche, eine Kante oder eine Ecke dreht die Ansicht dorthin, Ziehen auf
dem Würfel dreht wie die linke Maustaste.  Der erste Klick auf Oben (oder
Unten) gibt die Draufsicht (Untersicht) mit dem bisherigen Drehwinkel, der
zweite dreht sie um die Hochachse, bis die Anlage waagrecht liegt: ihre
Hauptrichtung von links nach rechts.  Ein Rechtsklick auf den Würfel bietet
die Projektion an, perspektivisch oder orthogonal; die Taste P wechselt sie
auch.  Unten links zeigt ein Achsenkreuz, wohin x, y und z gerade weisen.
Würfel und Achsenkreuz wählen nie ein Element und zeigen keine Bezeichnung; wo sie liegen und wie sie aussehen, steht in navigation.py, die
Rechnung des Würfels in viewcube.py.

Die Auswahl zeichnet die IDs in einen unsichtbaren Puffer und liest ein Pixel
zurück; undurchsichtige Elemente gewinnen gegen durchscheinende, so geht ein
Klick durch einen durchsichtigen Mast hindurch auf den Schalter dahinter.
render_preview() zeichnet das ganze Modell ohne Raster und Navigation auf
durchsichtigem Grund, als Vorschaubild.  Die Farben kommen beim Zeichnen aus
common.theme, so folgt die Ansicht einem Wechsel des Themes.
"""

from __future__ import annotations

import math
import time

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtGui import QMatrix4x4, QOpenGLFunctions, QSurfaceFormat, QVector3D, QVector4D
from PySide6.QtOpenGL import (QOpenGLBuffer, QOpenGLFramebufferObject,
                              QOpenGLFramebufferObjectFormat, QOpenGLPaintDevice, QOpenGLShader,
                              QOpenGLShaderProgram, QOpenGLVertexArrayObject)
from PySide6.QtOpenGLWidgets import QOpenGLWidget

from common.theme import COLOURS
from ifcSimulation.gui import camera
from ifcSimulation.gui.navigation import CUBE_TIP, Navigation, TriadGlide
from ifcSimulation.gui.viewcube import Region, view_of
from ifcSimulation.model import Mesh

# Die wenigen OpenGL-Konstanten, die hier gebraucht werden
GL_LINES, GL_TRIANGLES = 0x0001, 0x0004
GL_FLOAT, GL_UNSIGNED_BYTE, GL_RGBA = 0x1406, 0x1401, 0x1908
GL_DEPTH_TEST, GL_BLEND, GL_MULTISAMPLE = 0x0B71, 0x0BE2, 0x809D
GL_ONE, GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA = 0x0001, 0x0302, 0x0303
GL_COLOR_BUFFER_BIT, GL_DEPTH_BUFFER_BIT = 0x4000, 0x0100
GL_FRAMEBUFFER = 0x8D40

OPAQUE = 0.999                       # Deckkraft ab diesem Wert gilt als undurchsichtig
HOVER_MS = 400                       # Pause des Mauszeigers, bevor die Bezeichnung erscheint
SLOP = 4                             # so weit darf die Maus bei einem Klick wandern, in Pixeln
TURN_MS = 250                        # so lange dreht ein Klick auf den Würfel die Ansicht
FRAMED = ("framed", None)            # wem die Taste nach einem Doppelklick in die Szene gehört: niemandem mehr
LIGHT = (0.35, -0.5, 1.0)            # Richtung des Lichts in der Welt
GREY = (0.55, 0.56, 0.58, 1.0)       # ein Element ohne Farbe

PREVIEW_SAMPLES = 4                  # Multisampling des Vorschaubilds ...
PREVIEW_SCALE = 2                    # ... das ausserdem doppelt so gross gezeichnet und verkleinert wird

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

    def __init__(self, vao, vbo, count: int, primitive: int) -> None:
        self.vao = vao
        self.vbo = vbo
        self.count = count
        self.primitive = primitive

    def release(self) -> None:
        """Gibt Puffer und Vertex Array auf der Grafikkarte frei."""
        self.vbo.destroy()
        self.vao.destroy()


class Viewer3D(QOpenGLWidget):
    """Die 3D-Ansicht; meldet picked(gid) bei einem Klick in die Szene."""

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
        self._grid_box: tuple[np.ndarray, np.ndarray] | None = None
        self._ground = 0.0
        self._positions: dict[str, np.ndarray] = {}     # gid -> Eckpunkte seines Netzes
        self._bounds: tuple[np.ndarray, np.ndarray] | None = None   # die Hülle des Modells
        self._aligned: float | None = None         # Drehwinkel der waagrechten Draufsicht

        self.target = np.zeros(3)
        self.distance = 20.0
        self.yaw = math.radians(-55.0)
        self.pitch = math.radians(28.0)
        self.radius = 10.0
        self.ortho = False                          # True: orthogonal statt perspektivisch
        self._bare = False                          # True: ohne Würfel, Umschalter und Achsenkreuz
        self._press: QtCore.QPointF | None = None
        self._last: QtCore.QPointF | None = None
        self._button = QtCore.Qt.MouseButton.NoButton
        self._owner: tuple | None = None            # wem die gedrückte Taste gehört, None: der Szene
        self._clicked: tuple | None = None          # wem der letzte Klick auf die Navigation galt
        self._dragged = False                       # das Ziehen auf dem Würfel ist kein Klick mehr
        self._lit: tuple | None = None              # das Stück Navigation unter dem Mauszeiger
        self._triad: dict = {}                      # wo die Namen am Achsenkreuz zuletzt standen
        self._glide = TriadGlide()                  # und wie sie gezeigt werden, wenn sie gleiten

        # Ein Klick auf den Würfel dreht die Ansicht in TURN_MS dorthin, sanft an
        # und sanft aus
        self._turn = QtCore.QVariantAnimation(self)
        self._turn.setDuration(TURN_MS)
        self._turn.setStartValue(0.0)
        self._turn.setEndValue(1.0)
        self._turn.setEasingCurve(QtCore.QEasingCurve.Type.InOutCubic)
        self._turn.valueChanged.connect(self._turn_step)
        self._turn_from = self._turn_to = (self.yaw, self.pitch)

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
        self._positions = {gid: m.positions for gid, m in geometry.items() if len(m.positions)}
        if self._positions:
            points = list(self._positions.values())
            self._bounds = (np.min([p.min(axis=0) for p in points], axis=0).astype(float),
                            np.max([p.max(axis=0) for p in points], axis=0).astype(float))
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
                self._grid_box = None
            self.doneCurrent()
        self._meshes.clear()
        self._pending.clear()
        self._order = []
        self._colours.clear()
        self._highlight = None
        self._names = {}
        self._positions = {}
        self._bounds = None
        self._aligned = None
        self.update()

    def set_names(self, names: dict[str, str]) -> None:
        """gid -> was eine Pause des Mauszeigers über dem Element zeigt: seine
        Bezeichnung, sonst nichts."""
        self._names = dict(names)

    def tip_for(self, gid: str | None) -> str:
        """Der Tooltip-Text für eine gid; leer, wenn keiner bekannt ist."""
        return self._names.get(gid or "", "")

    def tip_at(self, pos: QtCore.QPointF) -> str:
        """Was eine Pause des Mauszeigers an dieser Stelle zeigt: über dem Würfel,
        dass ein Rechtsklick die Projektion wählt, über dem Achsenkreuz nichts,
        sonst die Bezeichnung des Elements darunter."""
        item = self.navigation().item_at(pos)
        if item is None:
            return self.tip_for(self.pick(pos))
        return CUBE_TIP if item[0] == "cube" else ""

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
        if self._bounds is None:
            return
        lo, hi = self._bounds
        self.radius = float(np.linalg.norm(hi - lo) / 2.0) or 1.0
        self.target = (lo + hi) / 2.0
        self.distance = self.radius * 2.4
        self._ground = float(lo[2])
        self._rebuild_grid()
        self.update()

    def frame_element(self, gid: str | None) -> None:
        """Holt ein Element in die Mitte der Ansicht, aus der Nähe."""
        positions = self._positions.get(gid) if gid else None
        if positions is None:
            return
        lo, hi = positions.min(axis=0).astype(float), positions.max(axis=0).astype(float)
        size = float(np.linalg.norm(hi - lo)) or 1.0
        self.target = (lo + hi) / 2.0
        self.distance = max(size * 2.5, self.radius * 0.15)
        self.update()

    def set_projection(self, ortho: bool) -> None:
        """Orthogonal (True) oder perspektivisch (False).  Ziel und Abstand bleiben,
        so behält die Ebene des Ziels ihre Grösse."""
        self.ortho = bool(ortho)
        self.update()

    def toggle_projection(self) -> None:
        """Wechselt zwischen perspektivischer und orthogonaler Projektion."""
        self.set_projection(not self.ortho)

    def projection_menu(self) -> QtWidgets.QMenu:
        """Das Menü eines Rechtsklicks auf den Würfel: die beiden Projektionen, die
        geltende abgehakt; eine Wahl stellt sie ein."""
        menu = QtWidgets.QMenu(self)
        group = QtGui.QActionGroup(menu)
        for text, ortho in (("Perspektivisch", False), ("Orthogonal", True)):
            action = menu.addAction(text)
            action.setCheckable(True)
            action.setChecked(self.ortho == ortho)
            action.triggered.connect(lambda _checked=False, ortho=ortho: self.set_projection(ortho))
            group.addAction(action)
        return menu

    def show_projection_menu(self, at: QtCore.QPoint) -> None:
        """Zeigt das Menü der Projektion an dieser Stelle des Bildschirms und wartet
        auf die Wahl."""
        menu = self.projection_menu()
        menu.exec(at)
        menu.deleteLater()

    def look_from(self, region: Region, animate: bool = True) -> None:
        """Dreht die Ansicht wie ein Klick auf dieses Feld des Würfels, siehe
        viewcube.view_of; Ziel, Abstand und Projektion bleiben.  Dreht die Ansicht
        gerade, zählt, wohin sie dreht."""
        running = self._turn.state() == QtCore.QAbstractAnimation.State.Running
        yaw, pitch = self._turn_to if running else (self.yaw, self.pitch)
        yaw, pitch = view_of(region, yaw, pitch, self._aligned_yaw())
        self._turn.stop()
        self._turn_from = (self.yaw, self.pitch)
        self._turn_to = (camera.shortest(self.yaw, yaw), pitch)
        if animate:
            self._turn.start()
        else:
            self._turn_step(1.0)

    def navigation(self) -> Navigation:
        """Würfel, Umschalter und Achsenkreuz, wie sie gerade liegen: wo, und was
        ein Klick an einer Stelle trifft."""
        return Navigation(self.width(), self.height(), self.yaw, self.pitch, self.ortho, self._triad)

    def snapshot(self) -> QtGui.QImage:
        """Die Ansicht, wie sie gerade gezeichnet ist, als Bild, ohne Würfel,
        Umschalter und Achsenkreuz; deckend in jedem Pixel (siehe paintGL)."""
        self._bare = True
        try:
            image = self.grabFramebuffer()
        finally:
            self._bare = False
            self.update()
        return image

    def render_preview(self, width: int, height: int) -> QtGui.QImage:
        """Das ganze Modell als Bild von width x height Pixeln, für den Drehwinkel,
        die Neigung und die Projektion, die gerade gelten, eng eingepasst; in den
        Farben, mit denen es gemalt ist, ohne Hervorhebung, ohne Raster, Würfel,
        Umschalter und Achsenkreuz, auf durchsichtigem Grund (vormultipliziertes
        Alpha).  Gezeichnet wird doppelt so gross mit Multisampling, dann
        verkleinert; Kamera und OpenGL bleiben, wie sie waren.  Ein leeres QImage,
        solange das Widget keinen OpenGL-Kontext hat (es war noch nie zu sehen)
        oder keine Geometrie."""
        if self.gl is None or self.program is None or not self._meshes or width < 1 or height < 1:
            return QtGui.QImage()
        aspect = width / height
        target, distance = camera.fit(np.vstack(list(self._positions.values())), self.yaw, self.pitch,
                                      aspect, self.ortho)
        scale = PREVIEW_SCALE if max(width, height) * PREVIEW_SCALE <= 8192 else 1
        gl = self.gl
        self.makeCurrent()
        fmt = QOpenGLFramebufferObjectFormat()
        fmt.setAttachment(QOpenGLFramebufferObject.Attachment.CombinedDepthStencil)
        fmt.setSamples(PREVIEW_SAMPLES)
        fbo = QOpenGLFramebufferObject(width * scale, height * scale, fmt)
        fbo.bind()
        gl.glViewport(0, 0, width * scale, height * scale)
        gl.glClearColor(0.0, 0.0, 0.0, 0.0)
        gl.glDepthMask(True)
        gl.glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        gl.glEnable(GL_DEPTH_TEST)
        gl.glEnable(GL_BLEND)
        # Farbe wie üblich, Deckkraft aber aufaddiert: So bleibt das Bild
        # vormultipliziert, auch wo sich durchscheinende Elemente überlagern
        gl.glBlendFuncSeparate(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA, GL_ONE, GL_ONE_MINUS_SRC_ALPHA)
        self.program.bind()
        self.program.setUniformValue("mvp", self._matrix(aspect, target, distance, self._bounds))
        self.program.setUniformValue("lightDir", QVector3D(*LIGHT))
        self.program.setUniformValue("emissive", QVector3D(0.0, 0.0, 0.0))
        self._draw_elements(None)
        self.program.release()
        gl.glDisable(GL_BLEND)
        image = fbo.toImage()
        fbo.release()
        del fbo                                   # freigeben, solange der Kontext gilt
        dpr = self.devicePixelRatioF()
        gl.glBindFramebuffer(GL_FRAMEBUFFER, self.defaultFramebufferObject())
        gl.glViewport(0, 0, round(self.width() * dpr), round(self.height() * dpr))
        self.doneCurrent()
        image = image.convertToFormat(QtGui.QImage.Format.Format_ARGB32_Premultiplied)
        if scale > 1:
            image = image.scaled(width, height, QtCore.Qt.AspectRatioMode.IgnoreAspectRatio,
                                 QtCore.Qt.TransformationMode.SmoothTransformation)
        return image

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
        """Lädt Positionen und Normalen in einen Puffer auf der Grafikkarte."""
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
        return GpuMesh(vao, vbo, len(positions), primitive)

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
        cx, cy = float(self.target[0]), float(self.target[1])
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
        self._grid_box = (positions.min(axis=0).astype(float), positions.max(axis=0).astype(float))
        self.makeCurrent()
        self._grid = self._upload(positions, normals, GL_LINES)
        self.doneCurrent()

    # ── Kamera ────────────────────────────────────────────────────────────────

    def _scene_box(self) -> tuple[np.ndarray, np.ndarray]:
        """Der Quader um alles, was gezeichnet wird: Modell und Bodenraster."""
        boxes = [box for box in (self._bounds, self._grid_box) if box is not None]
        if not boxes:
            return self.target - self.radius, self.target + self.radius
        return np.min([b[0] for b in boxes], axis=0), np.max([b[1] for b in boxes], axis=0)

    def _matrix(self, aspect: float, target, distance: float, box) -> QMatrix4x4:
        """Projektion mal Ansicht für den Drehwinkel, die Neigung und die Projektion,
        die gelten, mit Nah- und Fernebene um den Quader box (lo, hi)."""
        nearest, farthest = camera.depth_range(box[0], box[1], target, distance, self.yaw, self.pitch)
        near, far = camera.clip_planes(nearest, farthest, distance, self.ortho)
        matrix = (camera.projection_matrix(aspect, distance, self.ortho, near, far)
                  @ camera.view_matrix(target, distance, self.yaw, self.pitch))
        return QMatrix4x4(*matrix.ravel().tolist())

    def _mvp(self, width: int, height: int) -> QMatrix4x4:
        """Projektion mal Ansicht: die Matrix, die der Vertex-Shader bekommt."""
        return self._matrix(max(width, 1) / max(height, 1), self.target, self.distance,
                            self._scene_box())

    def _aligned_yaw(self) -> float:
        """Der Drehwinkel der Draufsicht, in der die Anlage waagrecht liegt; einmal
        pro Modell gerechnet."""
        if self._aligned is None:
            main = (camera.main_direction(np.vstack([p[:, :2] for p in self._positions.values()]))
                    if self._positions else np.array([1.0, 0.0]))
            self._aligned = camera.align_yaw(main)
        return self._aligned

    def _turn_step(self, value) -> None:
        """Ein Schritt der Drehung, die ein Klick auf den Würfel ausgelöst hat."""
        t = float(value)
        (yaw0, pitch0), (yaw1, pitch1) = self._turn_from, self._turn_to
        self.yaw = yaw0 + (yaw1 - yaw0) * t
        self.pitch = pitch0 + (pitch1 - pitch0) * t
        if self._last is None and self._hover_at is not None:
            self._lit = self.navigation().item_at(self._hover_at)     # der Würfel dreht sich unter der Maus
        self.update()

    # ── Zeichnen ──────────────────────────────────────────────────────────────

    def _is_translucent(self, gid: str, highlight: str | None) -> bool:
        """True, wenn das Element gerade durchscheinend gemalt wird (nie das hervorgehobene)."""
        colour = self._colours.get(gid)
        return colour is not None and colour.w() < OPAQUE and gid != highlight

    def paintGL(self) -> None:                            # noqa: N802
        """Zeichnet Raster, undurchsichtige Elemente und zuletzt die durchscheinenden
        ohne Tiefenschreiben, damit sie nichts dahinter verdecken; darüber Würfel,
        Umschalter und Achsenkreuz.
        """
        gl = self.gl
        canvas = QtGui.QColor(COLOURS["canvas"])
        gl.glClearColor(canvas.redF(), canvas.greenF(), canvas.blueF(), 1.0)
        gl.glDepthMask(True)
        gl.glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        if self.program is None:
            return
        gl.glEnable(GL_DEPTH_TEST)                         # QPainter schaltet es wieder ab
        gl.glEnable(GL_MULTISAMPLE)
        self.program.bind()
        self.program.setUniformValue("mvp", self._mvp(self.width(), self.height()))
        self.program.setUniformValue("lightDir", QVector3D(*LIGHT))
        self.program.setUniformValue("emissive", QVector3D(0.0, 0.0, 0.0))

        gl.glEnable(GL_BLEND)
        # Farbe wie üblich, die Deckkraft aber bleibt 1: So ist das Bild auch unter dem
        # Raster und durchscheinenden Teilen deckend, für snapshot() und grab()
        gl.glBlendFuncSeparate(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA, GL_ONE, GL_ONE_MINUS_SRC_ALPHA)
        if self._grid is not None:
            self.gl.glUniform1f(self._flat, 1.0)
            grid = QtGui.QColor(COLOURS["border"])
            self.program.setUniformValue("colour", QVector4D(grid.redF(), grid.greenF(),
                                                             grid.blueF(), 0.6))
            self._draw(self._grid)
        self._draw_elements(self._highlight)
        gl.glDisable(GL_BLEND)
        self.program.release()
        if not self._bare:
            self._paint_navigation()

    def _draw_elements(self, highlight: str | None) -> None:
        """Die Elemente in ihren Farben, die undurchsichtigen zuerst, dann die
        durchscheinenden ohne Tiefenschreiben; highlight leuchtet in der Akzentfarbe."""
        self.gl.glUniform1f(self._flat, 0.0)
        accent = QtGui.QColor(COLOURS["accent"])
        transparent = []
        for gid in self._order:
            mesh = self._meshes.get(gid)
            if mesh is None:
                continue
            colour = self._colours.get(gid, QVector4D(*GREY))
            if self._is_translucent(gid, highlight):
                transparent.append((mesh, colour))
                continue
            self._draw_coloured(mesh, colour, gid == highlight, accent)
        if transparent:
            self.gl.glDepthMask(False)
            for mesh, colour in transparent:
                self._draw_coloured(mesh, colour, False, accent)
            self.gl.glDepthMask(True)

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

    # ── Würfel, Umschalter, Achsenkreuz ───────────────────────────────────────

    def _set_lit(self, item: tuple | None) -> None:
        """Merkt sich, was unter dem Mauszeiger hervorgehoben wird, und zeichnet neu,
        wenn es wechselt."""
        if item != self._lit:
            self._lit = item
            self.update()

    def _paint_navigation(self) -> None:
        """Würfel, Umschalter und Achsenkreuz mit QPainter über das Bild der Szene.
        QPainter malt über ein QOpenGLPaintDevice in den Framebuffer des Widgets, so
        zeigt grab() dasselbe wie der Bildschirm."""
        dpr = self.devicePixelRatioF()
        device = QOpenGLPaintDevice(QtCore.QSize(round(self.width() * dpr), round(self.height() * dpr)))
        device.setDevicePixelRatio(dpr)
        painter = QtGui.QPainter(device)
        painter.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing
                               | QtGui.QPainter.RenderHint.TextAntialiasing)
        try:
            navigation, flips = self.navigation(), set()
            gliding = self._glide.update(navigation.triad_offsets(flips), flips, time.monotonic())
            navigation.paint(painter, self.font(), self._lit, self._glide.shown)
        finally:
            painter.end()
        if gliding:
            QtCore.QTimer.singleShot(15, self.update)    # das nächste Bild, bis die Namen stehen

    # ── Auswahl per Klick ─────────────────────────────────────────────────────

    def _render_ids(self, w: int, h: int) -> None:
        """Jedes Element in einer Farbe, die seinen Index kodiert, durchscheinende
        zuerst und undurchsichtige darüber mit frischem Tiefenpuffer: Ein
        undurchsichtiges Element verdeckt ein durchscheinendes, egal welches näher ist."""
        gl = self.gl
        gl.glViewport(0, 0, w, h)
        gl.glDisable(GL_BLEND)
        gl.glEnable(GL_DEPTH_TEST)
        gl.glDepthMask(True)
        gl.glClearColor(0.0, 0.0, 0.0, 1.0)
        gl.glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        self.program.bind()
        self.program.setUniformValue("mvp", self._mvp(self.width(), self.height()))
        self.gl.glUniform1f(self._flat, 1.0)
        passes: tuple[list, list] = ([], [])             # durchscheinend, undurchsichtig
        for i, gid in enumerate(self._order, 1):
            mesh = self._meshes.get(gid)
            if mesh is not None:
                passes[0 if self._is_translucent(gid, self._highlight) else 1].append((i, mesh))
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
        """Die Bezeichnung des Elements unter dem ruhenden Mauszeiger, über dem
        Umschalter, was er tut."""
        if self._hover_at is None:
            return
        text = self.tip_at(self._hover_at)
        if text:
            QtWidgets.QToolTip.showText(self.mapToGlobal(self._hover_at.toPoint()), text, self)

    def leaveEvent(self, event: QtCore.QEvent) -> None:               # noqa: N802
        self._hover.stop()
        self._hover_at = None
        self._set_lit(None)
        QtWidgets.QToolTip.hideText()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:      # noqa: N802
        self._hover.stop()
        QtWidgets.QToolTip.hideText()
        self._press = event.position()
        self._last = event.position()
        self._button = event.button()
        self._owner = self.navigation().item_at(event.position())
        self._dragged = False
        self.setFocus()

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:       # noqa: N802
        pos = event.position()
        if self._last is None:                   # keine Taste gedrückt: nur darüberfahren
            self._hover_at = pos
            self._set_lit(self.navigation().item_at(pos))
            QtWidgets.QToolTip.hideText()
            self._hover.start()
            return
        if self._owner is not None:
            # Auf der Navigation dreht nur die linke Taste auf dem Würfel, und erst,
            # wenn es kein Klick mehr sein kann
            if self._owner[0] != "cube" or self._button != QtCore.Qt.MouseButton.LeftButton:
                return
            if not self._dragged and (pos - self._press).manhattanLength() <= SLOP:
                return
            self._dragged = True
            self._set_lit(None)
        # Linke Taste dreht um das Ziel, rechte oder mittlere verschiebt es
        delta = pos - self._last
        self._last = pos
        if self._button == QtCore.Qt.MouseButton.LeftButton:
            self._turn.stop()
            self.yaw -= delta.x() * 0.008
            self.pitch = max(-math.pi / 2, min(math.pi / 2, self.pitch + delta.y() * 0.008))
        elif self._button in (QtCore.Qt.MouseButton.RightButton,
                              QtCore.Qt.MouseButton.MiddleButton):
            right, up, _ = camera.basis(self.yaw, self.pitch)
            scale = self.distance * 0.0016
            self.target = self.target - right * (delta.x() * scale) + up * (delta.y() * scale)
        self.update()

    def mouseReleaseEvent(self, event: QtGui.QMouseEvent) -> None:    # noqa: N802
        # Ein Klick ohne nennenswerte Bewegung wählt das Element unter dem Zeiger, auf
        # dem Würfel dreht er die Ansicht; ein Rechtsklick dort bietet die Projektion an
        pos = event.position()
        moved = self._press is not None and (pos - self._press).manhattanLength() > SLOP
        owner = self._owner
        clicked = event.button() == QtCore.Qt.MouseButton.LeftButton and not moved and not self._dragged
        if clicked:
            if owner is None:
                gid = self.pick(pos)
                self.picked.emit(gid or "")
            elif owner[0] == "cube":
                self.look_from(owner[1])
        offer = (event.button() == QtCore.Qt.MouseButton.RightButton and not moved
                 and owner is not None and owner[0] == "cube")
        self._clicked = owner if clicked else None
        self._press = None
        self._last = None
        self._button = QtCore.Qt.MouseButton.NoButton
        self._owner = None
        self._dragged = False
        self._hover_at = pos
        self._set_lit(self.navigation().item_at(pos))
        if offer:
            self.show_projection_menu(event.globalPosition().toPoint())

    def mouseDoubleClickEvent(self, event: QtGui.QMouseEvent) -> None:    # noqa: N802
        clicked = self._clicked
        self.mousePressEvent(event)
        if clicked is not None:
            # Auf der Navigation ist der zweite Klick ein Klick, und er gilt demselben
            # Feld wie der erste, auch wenn sich der Würfel darunter schon dreht
            self._owner = clicked
        elif self._owner is None:
            # In der Szene zeigt ein Doppelklick alles; gewählt hat der erste Klick, das
            # Loslassen danach wählt im neuen Bild nichts mehr
            self._owner = FRAMED
            self.frame_all()
        # Liegt der zweite Druck auf der Navigation, gilt er dort als eigener Klick

    def wheelEvent(self, event: QtGui.QWheelEvent) -> None:           # noqa: N802
        steps = event.angleDelta().y() / 120.0
        self.distance = max(self.radius * 0.05, self.distance * (0.88 ** steps))
        self.update()

    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:          # noqa: N802
        if event.key() in (QtCore.Qt.Key.Key_Home, QtCore.Qt.Key.Key_F):
            self.frame_all()
        elif event.key() == QtCore.Qt.Key.Key_P:
            self.toggle_projection()
        else:
            super().keyPressEvent(event)
