#!/usr/bin/env python3
"""Run the locked EGAB V12 decision-separating prior package pipeline."""

from __future__ import annotations

import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.run_task_prior_pipeline import main as run_pipeline


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if "--prior-mode" in arguments:
        print(
            "task-prior-v12 fixes --prior-mode to decision-separating-prior",
            file=sys.stderr,
        )
        return 2
    return run_pipeline(
        arguments, fixed_prior_mode="decision-separating-prior"
    )


if __name__ == "__main__":
    raise SystemExit(main())
