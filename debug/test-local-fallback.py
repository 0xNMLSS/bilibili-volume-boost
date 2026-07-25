"""Deprecated: local GainNode fallback removed in v0.3.3 — runs silent-open test instead."""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

if __name__ == "__main__":
    path = Path(__file__).with_name("test-silent-fx-open.py")
    try:
        runpy.run_path(str(path), run_name="__main__")
    except SystemExit as e:
        raise SystemExit(e.code if e.code is not None else 0) from None
    raise SystemExit(0)
