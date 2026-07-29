#!/usr/bin/env python3
"""Controller-only owner launcher compatibility shim for PriorBench-v4."""

from __future__ import annotations

import re
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import pmlb_gametes_owner_launcher as owner_launcher


owner_launcher.PRIORBENCH_DYNAMIC_TASK_ID_PATTERN = re.compile(
    r"priorbench-(?:(?:heldout-(?:sequence|rule)|c0-rule|budget-rule)-[0-9]{2})-v1"
)


if __name__ == "__main__":
    raise SystemExit(owner_launcher.main())
