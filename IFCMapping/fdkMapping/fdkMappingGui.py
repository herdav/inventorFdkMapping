#!/usr/bin/env python3
"""
fdkMappingGui.py — das eigenständige Fenster von fdkMapping.

    python fdkMapping/fdkMappingGui.py                # Datei wählen
    python fdkMapping/fdkMappingGui.py model.ifc      # vorgewählt
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fdkMapping.gui.window import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
