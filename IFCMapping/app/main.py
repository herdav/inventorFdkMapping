"""
Starts IFCMapping.

    python ifcmapping.py                         # the start page
    python ifcmapping.py projects/Testanlage-1   # opens this project as well
"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6 import QtGui, QtWidgets

from app.window import MainWindow
from app.workspace import Workspace
from common.theme import apply_dark_theme
from common.variant import VARIANTS_DIR, find_variants


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    fmt = QtGui.QSurfaceFormat()
    fmt.setVersion(3, 3)
    fmt.setProfile(QtGui.QSurfaceFormat.OpenGLContextProfile.CoreProfile)
    fmt.setDepthBufferSize(24)
    fmt.setSamples(4)
    QtGui.QSurfaceFormat.setDefaultFormat(fmt)

    app = QtWidgets.QApplication(argv)
    app.setApplicationName("IFCMapping")
    app.setOrganizationName("IFCMapping")
    apply_dark_theme(app)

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
