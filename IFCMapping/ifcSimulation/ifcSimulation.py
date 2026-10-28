#!/usr/bin/env python3
"""
ifcSimulation.py — Starter für die Kommandozeile, von überall aufrufbar.

    python ifcSimulation/ifcSimulation.py model_fdk.ifc --ids rules.ids

Dasselbe wie `python -m ifcSimulation` aus dem Ordner ifcMapping.
"""

import sys
from pathlib import Path

# Der Ordner ifcMapping kommt zuerst in den Suchpfad, damit «ifcSimulation» das
# Paket meint und nicht diese Datei.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ifcSimulation.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
