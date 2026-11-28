#!/usr/bin/env python3
"""Freeze calibration-selected Open3D configurations for SLAM-ABC v10."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.v10_common import entry, open3d_freeze_main


if __name__ == "__main__":
    entry(open3d_freeze_main)
