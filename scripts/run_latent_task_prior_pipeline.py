#!/usr/bin/env python3
"""Run the paper-mainline EGAB task prior without exposing legacy prior modes."""

from __future__ import annotations

import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.run_task_prior_pipeline import main as run_task_prior_pipeline


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if "--prior-mode" in arguments:
        print(
            "task-prior-v9 fixes --prior-mode to latent-scientific-prior",
            file=sys.stderr,
        )
        return 2
    return run_task_prior_pipeline(
        arguments,
        fixed_prior_mode="latent-scientific-prior",
    )


if __name__ == "__main__":
    raise SystemExit(main())
