#!/usr/bin/env python3
"""
ifcSimulationGui.py — the standalone window of ifcSimulation.

    python ifcSimulation/ifcSimulationGui.py                    # newest enriched IFC under projects/
    python ifcSimulation/ifcSimulationGui.py model_fdk.ifc
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ifcSimulation.gui.window import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
