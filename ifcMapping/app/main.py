"""
Startet ifcMapping.

    python main.py                         # die Startseite
    python main.py projects/Testanlage-1   # öffnet zusätzlich dieses Projekt
"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from app.window import MainWindow
from app.workspace import Workspace
from common.theme import apply_theme
from common.translation import install_translations
from common.variant import VARIANTS_DIR, find_variants


def main(argv: list[str] | None = None) -> int:
    """Startet die Anwendung; jeder Ordner in argv wird als Projekt geöffnet."""
    argv = list(sys.argv if argv is None else argv)
    # OpenGL 3.3 Core für die 3D-Ansicht von Schritt 3, gesetzt bevor die Anwendung entsteht
    fmt = QtGui.QSurfaceFormat()
    fmt.setVersion(3, 3)
    fmt.setProfile(QtGui.QSurfaceFormat.OpenGLContextProfile.CoreProfile)
    fmt.setDepthBufferSize(24)
    fmt.setSamples(4)
    QtGui.QSurfaceFormat.setDefaultFormat(fmt)
    # QtWebEngine (die Hilfe) teilt die OpenGL-Kontexte; es muss vor der Anwendung stehen
    QtCore.QCoreApplication.setAttribute(QtCore.Qt.ApplicationAttribute.AA_ShareOpenGLContexts)

    app = QtWidgets.QApplication(argv)
    app.setApplicationName("ifcMapping")
    app.setOrganizationName("ifcMapping")
    install_translations(app)            # Qt selbst auf Deutsch: Ja, Abbrechen, Kopieren
    apply_theme(app)

    if not find_variants():
        QtWidgets.QMessageBox.critical(
            None, "Keine Vorgabe",
            f"Unter {VARIANTS_DIR} gibt es keinen Ordner mit einer variant.yaml.")
        return 1

    window = MainWindow(Workspace())
    window.show()
    for arg in argv[1:]:
        path = Path(arg)
        if path.is_dir():
            window.open_project(path)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
