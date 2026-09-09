#!/usr/bin/env python3
"""
railbimGui.py — the standalone window of railbim.

    python railbim/railbimGui.py                    # newest enriched IFC under projects/
    python railbim/railbimGui.py model_fdk.ifc
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from railbim.gui.window import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
