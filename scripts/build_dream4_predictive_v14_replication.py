#!/usr/bin/env python3
"""Build the untouched DREAM4 Networks 4/5 V14 replication suite."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_dream4_predictive_v14_suite import build


REPLICATION_TASKS = (
    ("anon-directed-c-v0", 4, "confirmatory"),
    ("anon-directed-d-v0", 5, "confirmatory"),
)
EXCLUDED_DEVELOPMENT_TASK_ID = "anon-directed-dev-v0"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expression-root", required=True, type=Path)
    parser.add_argument("--gold-root", required=True, type=Path)
    parser.add_argument("--size10-root", required=True, type=Path)
    parser.add_argument("--official-description-pdf", required=True, type=Path)
    parser.add_argument("--output-root", required=True, type=Path)
    args = parser.parse_args(argv)
    report = build(
        expression_root=args.expression_root,
        gold_root=args.gold_root,
        size10_root=args.size10_root,
        official_description_pdf=args.official_description_pdf,
        output_root=args.output_root,
        tasks=REPLICATION_TASKS,
        development_task_id=EXCLUDED_DEVELOPMENT_TASK_ID,
        reserved_source_networks=(),
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
