#!/usr/bin/env python3
"""
fdkMapping.py — command line launcher, runnable from anywhere.

    python fdkMapping/fdkMapping.py model.ifc --plant plant.yaml --dry-run

Same as `python -m fdkMapping` from the IFCMapping folder.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fdkMapping.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
