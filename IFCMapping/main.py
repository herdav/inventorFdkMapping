#!/usr/bin/env python3
"""
main.py — startet die Desktop-Anwendung ifcMapping.

    python main.py
    python main.py projects/Testanlage-1
"""

import sys
from pathlib import Path

# Der Ordner ifcMapping in den Suchpfad, damit app, common und die drei Pakete importierbar sind
sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.main import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
