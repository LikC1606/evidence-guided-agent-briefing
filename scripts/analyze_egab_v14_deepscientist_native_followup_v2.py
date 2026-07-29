#!/usr/bin/env python3
"""Analyze the fresh sandbox-repaired V14 DeepScientist Native baseline."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from scripts.analyze_egab_v14_deepscientist_native_followup import (
    _markdown as _base_markdown,
    analyze as analyze_compatibility,
)
from scripts.run_egab_v14_deepscientist_native_followup_v2 import (
    CODEX_SANDBOX_MODE,
    COMPATIBILITY_CONTRACT_NAME,
    CONTRACT_NAME,
    CONTRACT_VERSION,
    _load,
    _sha256,
)
from scripts.task_prior_contracts import atomic_write_json


OUTPUT_JSON = "DEEPSCIENTIST_NATIVE_FOLLOWUP_V2_ANALYSIS.json"
OUTPUT_MD = "DEEPSCIENTIST_NATIVE_FOLLOWUP_V2_ANALYSIS.md"


def analyze(experiment_root: Path) -> dict[str, Any]:
    root = experiment_root.expanduser().resolve()
    contract = _load(root / CONTRACT_NAME)
    if contract.get("contract_version") != CONTRACT_VERSION:
        raise ValueError("unsupported DeepScientist Native V2 contract")
    if contract.get("hidden_evaluation_allowed") is not False:
        raise ValueError("DeepScientist Native V2 must remain public-only")
    if contract.get("codex_sandbox_mode") != CODEX_SANDBOX_MODE:
        raise ValueError("DeepScientist Native V2 sandbox repair mismatch")
    if _sha256(Path(__file__)) != contract["analyzer_script_sha256"]:
        raise ValueError("DeepScientist Native V2 analyzer changed after freeze")
    runner = Path(__file__).with_name(
        "run_egab_v14_deepscientist_native_followup_v2.py"
    )
    if _sha256(runner) != contract["runner_script_sha256"]:
        raise ValueError("DeepScientist Native V2 runner changed after freeze")
    compatibility = root / COMPATIBILITY_CONTRACT_NAME
    if _sha256(compatibility) != contract["compatibility_contract_sha256"]:
        raise ValueError("DeepScientist Native V2 compatibility contract changed")

    report = analyze_compatibility(root)
    report.update(
        {
            "contract_version": (
                "egab.v14_deepscientist_native_followup_analysis.v2"
            ),
            "status": "deepscientist_native_followup_v2_complete",
            "analysis_type": (
                "supplementary_postoutcome_native_baseline_technical_repair"
            ),
            "codex_sandbox_mode": CODEX_SANDBOX_MODE,
            "fresh_v2_cells": report["cell_count"],
            "v1_outputs_reused": False,
            "v1_outcomes_seen_before_v2_freeze": True,
            "technical_repair": contract["supersedes_partial_v1"],
            "claim_boundary": contract["claim_boundary"],
        }
    )
    return report


def _markdown(report: dict[str, Any]) -> str:
    base = _base_markdown(report).replace(
        "# EGAB V14 DeepScientist Native Follow-Up",
        "# EGAB V14 DeepScientist Native Follow-Up V2",
        1,
    )
    incident = report["technical_repair"]
    return base + "\n".join(
        [
            "## Technical Repair",
            "",
            "- V1 outputs reused: `false`.",
            f"- V1 completed before failure: `{len(incident['completed_orders'])}/24`.",
            f"- V1 failed order: `{incident['failed_order']}`.",
            f"- V2 Codex sandbox mode: `{report['codex_sandbox_mode']}`.",
            "- All efficacy cells in this analysis are fresh V2 executions.",
            "",
        ]
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-root", type=Path, required=True)
    args = parser.parse_args(argv)
    root = args.experiment_root.expanduser().resolve()
    output_json = root / OUTPUT_JSON
    output_md = root / OUTPUT_MD
    if output_json.exists() or output_md.exists():
        raise FileExistsError(output_json if output_json.exists() else output_md)
    report = analyze(root)
    atomic_write_json(output_json, report)
    output_md.write_text(_markdown(report), encoding="utf-8", newline="\n")
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
