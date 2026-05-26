#!/usr/bin/env python3

from __future__ import annotations

import csv
import json
import subprocess
import tempfile
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
ANALYZE_SCRIPT = SKILL_ROOT / "scripts" / "analyze_route_trajectory.py"
CURATE_SCRIPT = SKILL_ROOT / "scripts" / "curate_valid_runs.py"


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_results(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = ["round", "condition", "candidate_slug", "status", "description", "score", "best_score_so_far", "error"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fields})


def make_run(root: Path) -> Path:
    run_dir = root / "treatment_seed1"
    write_json(
        run_dir / "state.json",
        {"arm": "EGAB", "seed_base": 1, "policy_ir_path": str((run_dir / "policy_ir.json").resolve())},
    )
    write_json(
        run_dir / "policy_ir.json",
        {
            "contract_version": "egab.policy_ir.v1",
            "route_clusters": [
                {"family": "attention_kv", "supporting_evidence_ids": ["E1"]},
                {"family": "optimization_schedule", "supporting_evidence_ids": ["E2"]},
            ],
        },
    )
    proposals = [
        {"slug": "gqa_half_kv", "description": "Use grouped-query attention with fewer KV heads.", "context_use": "follows policy"},
        {"slug": "gqa_retry", "description": "Retry grouped-query attention after shape crash.", "context_use": "same route"},
        {"slug": "warmup_light", "description": "Add learning rate warmup and warmdown schedule.", "context_use": "pivot"},
    ]
    for index, proposal in enumerate(proposals, start=1):
        write_json(run_dir / "proposals" / f"round_{index:03d}" / "proposal.json", proposal)
    write_results(
        run_dir / "results.tsv",
        [
            {"round": "1", "condition": "EGAB", "candidate_slug": "gqa_half_kv", "status": "crash", "description": "Use grouped-query attention with fewer KV heads.", "error": "shape mismatch"},
            {"round": "2", "condition": "EGAB", "candidate_slug": "gqa_retry", "status": "discard", "description": "Retry grouped-query attention after shape crash.", "score": "0.90", "best_score_so_far": "0.80"},
            {"round": "3", "condition": "EGAB", "candidate_slug": "warmup_light", "status": "keep", "description": "Add learning rate warmup.", "score": "0.70", "best_score_so_far": "0.70"},
        ],
    )
    return run_dir


def test_analyze_route_trajectory_writes_mechanism_artifacts() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        base = Path(tmpdir)
        run_dir = make_run(base)
        output_dir = base / "analysis"

        subprocess.run(
            ["python3", str(ANALYZE_SCRIPT), str(run_dir), "--output-dir", str(output_dir)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        summary = json.loads((output_dir / "route_trajectory_summary.json").read_text(encoding="utf-8"))
        assert summary["contract_version"] == "egab.route_trajectory.v1"
        run_summary = summary["runs"][0]
        assert run_summary["arm"] == "EGAB"
        assert run_summary["rounds"] == 3
        assert run_summary["frontier_route_count"] == 2
        assert run_summary["frontier_adoption_rate"] == 1.0
        assert run_summary["invalid_proposal_rate"] == 1 / 3
        assert run_summary["repeat_failure_rate"] == 1 / 3
        assert (output_dir / "route_trajectory_rounds.csv").is_file()
        assert "frontier adoption" in (output_dir / "route_trajectory_summary.md").read_text(encoding="utf-8").lower()


def write_integrated_summary(path: Path) -> None:
    fields = [
        "run_root",
        "run_dir",
        "arm",
        "seed_base",
        "status",
        "candidate_runs",
        "max_runs",
        "context_contract_ok",
        "policy_ir_verified",
        "route_rounds",
        "best_score",
        "route_invalid_proposal_rate",
        "route_repeat_failure_rate",
        "route_entropy",
    ]
    rows = [
        {"run_root": "/x/formal_main", "run_dir": "/x/control_seed1", "arm": "CONTROL", "seed_base": "1", "status": "complete", "candidate_runs": "10", "max_runs": "10", "context_contract_ok": "true", "policy_ir_verified": "", "route_rounds": "10", "best_score": "0.70", "route_invalid_proposal_rate": "0.2", "route_repeat_failure_rate": "0.1", "route_entropy": "1.2"},
        {"run_root": "/x/formal_main", "run_dir": "/x/egab_seed1", "arm": "EGAB", "seed_base": "1", "status": "complete", "candidate_runs": "10", "max_runs": "10", "context_contract_ok": "true", "policy_ir_verified": "true", "route_rounds": "10", "best_score": "0.80", "route_invalid_proposal_rate": "0.0", "route_repeat_failure_rate": "0.0", "route_entropy": "0.8"},
        {"run_root": "/x/formal_main", "run_dir": "/x/control_seed2", "arm": "CONTROL", "seed_base": "2", "status": "complete", "candidate_runs": "10", "max_runs": "10", "context_contract_ok": "true", "policy_ir_verified": "", "route_rounds": "10", "best_score": "0.60"},
        {"run_root": "/x/formal_main", "run_dir": "/x/egab_seed2", "arm": "EGAB", "seed_base": "2", "status": "partial", "candidate_runs": "8", "max_runs": "10", "context_contract_ok": "true", "policy_ir_verified": "true", "route_rounds": "8", "best_score": "0.90"},
        {"run_root": "/x/debug_main", "run_dir": "/x/control_seed3", "arm": "CONTROL", "seed_base": "3", "status": "complete", "candidate_runs": "10", "max_runs": "10", "context_contract_ok": "true", "policy_ir_verified": "", "route_rounds": "10", "best_score": "0.95"},
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def test_curate_valid_runs_writes_inclusion_and_exclusion_tables() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        base = Path(tmpdir)
        input_csv = base / "integrated.csv"
        output_dir = base / "curated"
        write_integrated_summary(input_csv)

        subprocess.run(
            [
                "python3",
                str(CURATE_SCRIPT),
                "--input-csv",
                str(input_csv),
                "--output-dir",
                str(output_dir),
                "--table-name",
                "main",
                "--allowed-root",
                "formal_main",
                "--arms",
                "CONTROL,EGAB",
                "--claim-tier",
                "primary_matched",
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        valid_rows = list(csv.DictReader((output_dir / "main_valid_runs.csv").open(encoding="utf-8")))
        excluded_rows = list(csv.DictReader((output_dir / "excluded_runs_audit.csv").open(encoding="utf-8")))
        summary = json.loads((output_dir / "valid_run_summary.json").read_text(encoding="utf-8"))
        assert len(valid_rows) == 2
        assert {row["arm"] for row in valid_rows} == {"CONTROL", "EGAB"}
        assert {row["seed_base"] for row in valid_rows} == {"1"}
        assert summary["contract_version"] == "egab.valid_run_curation.v1"
        assert summary["tables"]["main"]["arm_summary"]["EGAB"]["n"] == 1
        assert any("not_complete" in row["exclude_reason"] for row in excluded_rows)
        assert any("root_not_allowed" in row["exclude_reason"] for row in excluded_rows)
        assert "Claim Boundary" in (output_dir / "valid_run_summary.md").read_text(encoding="utf-8")
