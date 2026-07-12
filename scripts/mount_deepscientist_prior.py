#!/usr/bin/env python3
"""Mount one verified EGAB arm for a DeepScientist quest workspace."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

if __package__ in {None, ""}:
    from task_prior_adapters import mount_prior_arm
else:
    from scripts.task_prior_adapters import mount_prior_arm


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm-root", required=True, type=Path)
    parser.add_argument("--workspace", required=True, type=Path)
    args = parser.parse_args(argv)
    result = mount_prior_arm(args.arm_root, args.workspace, framework="deepscientist")
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
