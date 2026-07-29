#!/usr/bin/env python3
"""Build the owner-held ADBench fault native headroom canary."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_adbench_tabular_canary import (
    AdbenchTabularTaskSpec,
    build_adbench_tabular_canary,
)


TASK_ID = "adbench-fault-supervised-v0"
SPEC = AdbenchTabularTaskSpec(
    task_id=TASK_ID,
    dataset_name="fault",
    source_filename="12_fault.npz",
    source_blob_sha="4a6e7bf6fd753f4719dad820732a2e131a7ac9cf",
    source_sha256="ec27301f9a4cf7c5d8b22c360cf37ddb043b7fb062465723dfd8b34e2771e5dd",
    expected_shape=(1941, 27),
    expected_label_counts=(1268, 673),
    split_seed=20260720,
    feature_description="27 continuous inspection features",
    native_ceiling_threshold=0.95,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--launcher", type=Path, required=True)
    args = parser.parse_args(argv)
    report = build_adbench_tabular_canary(
        spec=SPEC,
        source=args.source,
        output=args.output,
        launcher=args.launcher,
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
