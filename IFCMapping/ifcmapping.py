#!/usr/bin/env python3
"""
ifcmapping.py — startet die Desktop-Anwendung IFCMapping.

    python ifcmapping.py
    python ifcmapping.py projects/Testanlage-1
"""

import sys
from pathlib import Path

# Der Ordner IFCMapping in den Suchpfad, damit app, common und die drei Pakete importierbar sind
sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.main import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
