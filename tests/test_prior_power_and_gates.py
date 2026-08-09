#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from scripts.prior_protocol import write_json
from scripts.prior_statistics import load_paired_rows, probability_mean_above, summarize_paired_rows


ROOT = Path(__file__).resolve().parents[1]


def paired_fixture(path: Path, *, harmful: bool = False) -> None:
    deltas = [0.24, 0.2, 0.22, 0.18, 0.21, 0.19]
    if harmful:
        deltas[-2:] = [-0.2, -0.18]
    pairs = []
    for index, delta in enumerate(deltas):
        family_index = index // 2 + 1
        comparison = 0.1 + index * 0.01
        pairs.append(
            {
                "task_id": f"task-{family_index}",
                "task_family": f"family-{family_index}",
                "seed": str(index % 2 + 1),
                "primary": comparison + delta,
                "comparison": comparison,
                "delta": delta,
            }
        )
    write_json(path, {"contract_version": "egab.paired_deltas.v1", "pairs": pairs})


def audit_fixture(path: Path, *, contract_pass: bool = True, development_pass: bool = True) -> None:
    write_json(
        path,
        {
            "status": "ok",
            "contract_gate_pass": contract_pass,
            "workspace_gate_pass": contract_pass,
            "development_gate_pass": development_pass,
        },
    )


def confirmatory_fixture(path: Path) -> None:
    deltas = [0.18, 0.2, 0.22, 0.19, 0.21, 0.23]
    pairs = [
        {
            "task_id": f"task-{index + 1}",
            "task_family": f"family-{index // 2 + 1}",
            "seed": "1",
            "primary": 0.1 + delta,
            "comparison": 0.1,
            "delta": delta,
        }
        for index, delta in enumerate(deltas)
    ]
    write_json(path, {"contract_version": "egab.paired_deltas.v1", "pairs": pairs})


def test_paired_statistics_estimate_variance_heterogeneity_and_probability(tmp_path: Path) -> None:
    path = tmp_path / "pairs.json"
    paired_fixture(path)

    summary = summarize_paired_rows(load_paired_rows(path))

    assert summary["pair_count"] == 6
    assert summary["task_count"] == 3
    assert summary["task_family_count"] == 3
    assert summary["paired_sd"] is not None
    assert summary["task_heterogeneity_sd"] is not None
    assert summary["wins"] == 6
    assert probability_mean_above(summary, 0.1) is not None
    assert probability_mean_above(summary, 0.1) > 0.99


def test_power_plan_matches_protocol_reference_values(tmp_path: Path) -> None:
    pairs = tmp_path / "pairs.json"
    paired_fixture(pairs)
    output = tmp_path / "power.json"

    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "egab.py"),
            "prior-power",
            "--pilot-deltas",
            str(pairs),
            "--design-effect-size",
            "0.4",
            "--practical-effect",
            "0.1",
            "--harm-threshold",
            "0.05",
            "--output",
            str(output),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )

    assert result.returncode == 0, result.stderr or result.stdout
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert [row["required_pairs"] for row in payload["reference_table"]] == [32, 49, 88]
    assert payload["recommendation"]["formula_pairs"] == 49
    assert payload["recommendation"]["recommended_pairs"] == 49
    assert payload["pilot_summary"]["task_count"] == 3
    assert "Do not rewrite prior cards" in " ".join(payload["guardrails"]["forbidden_adaptation"])
    assert output.with_suffix(".md").is_file()


def test_pilot_gate_go_requires_contract_development_probability_and_family_spread(tmp_path: Path) -> None:
    pairs = tmp_path / "pairs.json"
    audit = tmp_path / "audit.json"
    output = tmp_path / "gate.json"
    paired_fixture(pairs)
    audit_fixture(audit)

    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "egab.py"),
            "prior-gate",
            "--stage",
            "pilot",
            "--paired-deltas",
            str(pairs),
            "--contract-report",
            str(audit),
            "--practical-effect",
            "0.1",
            "--harm-threshold",
            "0.05",
            "--output",
            str(output),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )

    assert result.returncode == 0, result.stderr or result.stdout
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["recommendation"] == "GO"
    assert [gate["status"] for gate in payload["gates"]] == ["pass", "pass", "pass"]
    assert payload["predictive_probability_above_practical_effect"] > 0.99


def test_pilot_gate_fails_closed_on_harm_or_contract_failure(tmp_path: Path) -> None:
    pairs = tmp_path / "pairs.json"
    audit = tmp_path / "audit.json"
    paired_fixture(pairs, harmful=True)
    audit_fixture(audit, contract_pass=False)

    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "egab.py"),
            "prior-gate",
            "--stage",
            "pilot",
            "--paired-deltas",
            str(pairs),
            "--contract-report",
            str(audit),
            "--practical-effect",
            "0.1",
            "--harm-threshold",
            "0.05",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )

    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert payload["recommendation"] == "NO_GO"
    assert "family-3" in payload["harmful_families"]
    assert payload["gates"][0]["status"] == "fail"
    assert payload["gates"][2]["status"] == "fail"


def test_contract_gate_rejects_missing_workspace_visibility_evidence(tmp_path: Path) -> None:
    pairs = tmp_path / "pairs.json"
    audit = tmp_path / "audit.json"
    paired_fixture(pairs)
    write_json(
        audit,
        {
            "status": "ok",
            "contract_gate_pass": True,
            "development_gate_pass": True,
        },
    )

    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "egab.py"),
            "prior-gate",
            "--stage",
            "pilot",
            "--paired-deltas",
            str(pairs),
            "--contract-report",
            str(audit),
            "--practical-effect",
            "0.1",
            "--harm-threshold",
            "0.05",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )

    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert payload["gates"][0]["status"] == "fail"
    assert "workspace visibility audit" in " ".join(payload["gates"][0]["reasons"])


def test_replication_gate_requires_declared_heldout_scope(tmp_path: Path) -> None:
    pairs = tmp_path / "pairs.json"
    audit = tmp_path / "audit.json"
    paired_fixture(pairs)
    audit_fixture(audit)

    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "egab.py"),
            "prior-gate",
            "--stage",
            "replication",
            "--paired-deltas",
            str(pairs),
            "--contract-report",
            str(audit),
            "--practical-effect",
            "0.1",
            "--harm-threshold",
            "0.05",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )

    assert result.returncode == 1
    assert "--replication-scope is required" in result.stdout


def test_confirmatory_analysis_uses_tasks_as_clusters_and_feeds_gate(tmp_path: Path) -> None:
    pairs = tmp_path / "confirmatory_pairs.json"
    audit = tmp_path / "audit.json"
    analysis = tmp_path / "confirmatory_analysis.json"
    gate = tmp_path / "confirmatory_gate.json"
    confirmatory_fixture(pairs)
    audit_fixture(audit)

    analyze = subprocess.run(
        [
            sys.executable,
            str(ROOT / "egab.py"),
            "prior-confirmatory",
            "--paired-deltas",
            str(pairs),
            "--practical-effect",
            "0.1",
            "--harm-threshold",
            "0.05",
            "--bootstrap-reps",
            "1000",
            "--output",
            str(analysis),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert analyze.returncode == 0, analyze.stderr or analyze.stdout
    analysis_payload = json.loads(analysis.read_text(encoding="utf-8"))
    assert analysis_payload["task_count"] == 6
    assert analysis_payload["task_blocked_randomization"]["method"] == "exact_task_cluster_sign_flip"
    assert analysis_payload["task_blocked_randomization"]["p_value"] == 0.03125
    assert analysis_payload["task_cluster_bootstrap"]["interval"][0] > 0

    evaluate = subprocess.run(
        [
            sys.executable,
            str(ROOT / "egab.py"),
            "prior-gate",
            "--stage",
            "confirmatory",
            "--paired-deltas",
            str(pairs),
            "--contract-report",
            str(audit),
            "--analysis-report",
            str(analysis),
            "--practical-effect",
            "0.1",
            "--harm-threshold",
            "0.05",
            "--output",
            str(gate),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert evaluate.returncode == 0, evaluate.stderr or evaluate.stdout
    gate_payload = json.loads(gate.read_text(encoding="utf-8"))
    assert gate_payload["recommendation"] == "GO"
    assert gate_payload["claim_scope"] == "process_only"


def test_confirmatory_gate_upgrades_claim_scope_only_with_supported_endpoint_report(tmp_path: Path) -> None:
    pairs = tmp_path / "confirmatory_pairs.json"
    audit = tmp_path / "audit.json"
    analysis = tmp_path / "confirmatory_analysis.json"
    endpoint = tmp_path / "endpoint_analysis.json"
    gate = tmp_path / "confirmatory_gate.json"
    confirmatory_fixture(pairs)
    audit_fixture(audit)
    analyze = subprocess.run(
        [
            sys.executable,
            str(ROOT / "egab.py"),
            "prior-confirmatory",
            "--paired-deltas",
            str(pairs),
            "--practical-effect",
            "0.1",
            "--harm-threshold",
            "0.05",
            "--bootstrap-reps",
            "1000",
            "--output",
            str(analysis),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert analyze.returncode == 0, analyze.stderr or analyze.stdout
    write_json(
        endpoint,
        {
            "contract_version": "egab.prior_endpoint_analysis.v1",
            "status": "ok",
            "claim_recommendation": "ENDPOINT_SUPPORTED",
            "claim_reasons": [],
        },
    )

    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "egab.py"),
            "prior-gate",
            "--stage",
            "confirmatory",
            "--paired-deltas",
            str(pairs),
            "--contract-report",
            str(audit),
            "--analysis-report",
            str(analysis),
            "--endpoint-report",
            str(endpoint),
            "--practical-effect",
            "0.1",
            "--harm-threshold",
            "0.05",
            "--output",
            str(gate),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )

    assert result.returncode == 0, result.stderr or result.stdout
    payload = json.loads(gate.read_text(encoding="utf-8"))
    assert payload["recommendation"] == "GO"
    assert payload["claim_scope"] == "process_and_endpoint"
    assert payload["endpoint_claim"]["status"] == "supported"
