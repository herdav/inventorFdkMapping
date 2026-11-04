"""
Was die Tests der Oberfläche teilen: die eine QApplication, angelegt wie in
app/main.py, und ein Workspace ohne QSettings.

Die Plattform wählt dieses Modul nicht.  test_gui und die Tests, die wie es
laufen, setzen QT_QPA_PLATFORM=offscreen, bevor die Anwendung entsteht, so
läuft die Sammlung offscreen; test_help, test_preview_gl, test_look_native und
test_wheel laufen für sich allein nativ, mit derselben Anwendung.
"""

from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets


def application() -> QtWidgets.QApplication:
    """Die eine QApplication der Tests, beim ersten Aufruf angelegt wie in app/main.py:
    OpenGL 3.3 Core für die 3D-Ansicht, geteilte Kontexte für QtWebEngine (die
    Hilfe), das dunkle Theme; die gespeicherte Wahl des Benutzers zählt hier nicht."""
    app = QtWidgets.QApplication.instance()
    if app is None:
        fmt = QtGui.QSurfaceFormat()
        fmt.setVersion(3, 3)
        fmt.setProfile(QtGui.QSurfaceFormat.OpenGLContextProfile.CoreProfile)
        fmt.setDepthBufferSize(24)
        QtGui.QSurfaceFormat.setDefaultFormat(fmt)
        QtCore.QCoreApplication.setAttribute(QtCore.Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
        app = QtWidgets.QApplication([])
        from common.theme import apply_theme
        apply_theme(app, "dark")
    return app


class StubWorkspace:
    """Ein Workspace ohne QSettings: die Ordner, die er bekommt, sonst nichts."""

    def __init__(self, folders):
        self.folders = list(folders)

    def known_projects(self):
        return list(self.folders)

    def forget(self, folder):
        self.folders = [f for f in self.folders if f != folder]

    def remember(self, folder):
        self.folders = [folder] + [f for f in self.folders if f != folder]

    @staticmethod
    def is_scanned(folder):
        return False

    @staticmethod
    def geometry():
        return None

    def set_geometry(self, value):
        pass
