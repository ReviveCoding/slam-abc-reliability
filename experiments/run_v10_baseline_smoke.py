#!/usr/bin/env python3
"""SLAM-ABC v10 baseline smoke entry point."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.v10_common import entry, smoke_main


if __name__ == "__main__":
    entry(smoke_main)
