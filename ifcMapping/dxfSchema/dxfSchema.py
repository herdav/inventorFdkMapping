#!/usr/bin/env python3
"""
dxfSchema.py — Starter für die Kommandozeile, von überall aufrufbar.

    python dxfSchema/dxfSchema.py input/plan.dxf
    python dxfSchema/dxfSchema.py --help

Dasselbe wie `python -m dxfSchema` aus dem Ordner ifcMapping.
"""

import sys
from pathlib import Path

# Der Ordner ifcMapping kommt zuerst in den Suchpfad, damit «dxfSchema» das
# Paket meint und nicht diese Datei.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dxfSchema.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
