#!/usr/bin/env python3
"""Preserve the CLI path embedded in existing instructions and automation."""

import runpy
from pathlib import Path

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).with_name("brain_army.py")), run_name="__main__")
