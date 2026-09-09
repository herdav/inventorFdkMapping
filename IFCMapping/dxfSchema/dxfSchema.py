#!/usr/bin/env python3
"""
dxfSchema.py — command line launcher, runnable from anywhere.

    python dxfSchema/dxfSchema.py input/plan.dxf
    python dxfSchema/dxfSchema.py --help

Same as `python -m dxfSchema` from the IFCMapping folder.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dxfSchema.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
