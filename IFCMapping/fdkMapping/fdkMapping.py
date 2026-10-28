#!/usr/bin/env python3
"""
fdkMapping.py — Starter für die Kommandozeile, von überall aufrufbar.

    python fdkMapping/fdkMapping.py model.ifc --plant plant.yaml --dry-run

Dasselbe wie `python -m fdkMapping` aus dem Ordner ifcMapping.
"""

import sys
from pathlib import Path

# Der Ordner ifcMapping kommt zuerst in den Suchpfad, damit «fdkMapping» das
# Paket meint und nicht diese Datei.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fdkMapping.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
