#!/usr/bin/env python3
"""
ifcmapping.py — starts the IFCMapping desktop application.

    python ifcmapping.py
    python ifcmapping.py projects/Testanlage-1
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.main import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
