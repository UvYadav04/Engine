"""Ensure the engine root and server package are importable."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SERVER_ROOT = ROOT.parent / "server"


def ensure_paths() -> None:
    for path in (ROOT, SERVER_ROOT):
        entry = str(path)
        if entry not in sys.path:
            sys.path.insert(0, entry)
