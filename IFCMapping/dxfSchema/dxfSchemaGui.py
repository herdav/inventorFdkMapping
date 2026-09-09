#!/usr/bin/env python3
"""
dxfSchemaGui.py — the standalone window of dxfSchema.

    python dxfSchema/dxfSchemaGui.py                    # newest DXF under projects/
    python dxfSchema/dxfSchemaGui.py input/plan.dxf
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dxfSchema.gui.window import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
