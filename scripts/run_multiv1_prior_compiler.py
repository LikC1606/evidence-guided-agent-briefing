#!/usr/bin/env python3
"""Run the Prior Compiler's MULTIV1 candidate-portfolio stage."""

from __future__ import annotations

import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.run_prior_compiler_codex import main as run_stage


def main(argv: list[str] | None = None) -> int:
    values = list(sys.argv[1:] if argv is None else argv)
    if "--stage" in values:
        raise SystemExit("MULTIV1 compiler fixes --stage=evidence-multiv1")
    return run_stage(values, fixed_stage="evidence-multiv1")


if __name__ == "__main__":
    raise SystemExit(main())
