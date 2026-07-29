#!/usr/bin/env python3
"""Build the owner-held ADBench Wilt native headroom canary."""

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


TASK_ID = "adbench-wilt-supervised-v0"
SPEC = AdbenchTabularTaskSpec(
    task_id=TASK_ID,
    dataset_name="Wilt",
    source_filename="44_Wilt.npz",
    source_blob_sha="e1353a1658dca23ba1d4f27403818b34207f8edf",
    source_sha256="c70b72aa611ec87b20efb400943ef3ce4f8bf7aa58fcef825fbd28cc5cee3cc9",
    expected_shape=(4819, 5),
    expected_label_counts=(4562, 257),
    split_seed=20260720,
    feature_description="5 continuous remote-sensing summary features",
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
