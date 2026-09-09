#!/usr/bin/env python3
"""
railbim.py — command line launcher, runnable from anywhere.

    python railbim/railbim.py model_fdk.ifc --ids rules.ids

Same as `python -m railbim` from the IFCMapping folder.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from railbim.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
