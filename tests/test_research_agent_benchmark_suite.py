#!/usr/bin/env python3

from __future__ import annotations

import sys
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "egab.py"


def test_cli_benchmarks_writes_external_research_agent_suite(tmp_path: Path) -> None:
    output_dir = tmp_path / "benchmarks"

    completed = subprocess.run(
        [sys.executable, str(CLI), "benchmarks", "--output-dir", str(output_dir)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["status"] == "ok"
    assert payload["benchmark_count"] >= 6
    assert Path(payload["benchmark_suite_json"]).is_file()
    assert Path(payload["benchmark_suite_md"]).is_file()

    suite = json.loads((output_dir / "research_agent_benchmarks.json").read_text(encoding="utf-8"))
    assert suite["contract_version"] == "egab.research_agent_benchmark_suite.v1"
    assert suite["recommended_stack"] == ["MLAgentBench", "MLE-bench", "ScienceAgentBench"]
    assert suite["minimum_paper_facing_arms"] == ["NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"]
    assert "SEARCH_ONLY" in suite["diagnostic_arms"]
    assert "IRRELEVANT_BRIEF" in suite["diagnostic_arms"]
    assert "benchmark_native_endpoint" in suite["evaluation_surfaces"]
    assert "egab_mechanism_metrics" in suite["evaluation_surfaces"]

    benchmark_ids = {benchmark["benchmark_id"] for benchmark in suite["benchmarks"]}
    assert {"mlagentbench", "mle_bench", "scienceagentbench"}.issubset(benchmark_ids)
    mla = next(benchmark for benchmark in suite["benchmarks"] if benchmark["benchmark_id"] == "mlagentbench")
    assert mla["priority"] == 1
    assert mla["implementation_role"] == "immediate_external_pilot"
    assert "task_specific_validation_or_test_metric" in mla["endpoint_metrics"]

    md = (output_dir / "research_agent_benchmarks.md").read_text(encoding="utf-8")
    assert "## Recommended Execution Order" in md
    assert "MLAgentBench" in md
    assert "NO_BRIEF vs FREE_TEXT_BRIEF vs VERIFIED_POLICY_BRIEF" in md
