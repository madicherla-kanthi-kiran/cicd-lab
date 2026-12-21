#!/usr/bin/env python3
"""Run the guided demo without installing the package."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cicdlab.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["demo"]))
