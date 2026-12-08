#!/usr/bin/env python3
"""Wrapper fino para editing.versions."""
from pathlib import Path
import sys

RAIZ = Path(__file__).resolve().parents[4]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from editing.versions import main


if __name__ == "__main__":
    main()
