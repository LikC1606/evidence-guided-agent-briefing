from __future__ import annotations

import hashlib
import json
from pathlib import Path

from scripts.analyze_pmlb_gametes_v13_hidden import analyze
from scripts.freeze_pmlb_gametes_v13_hidden import METHOD_ROLES, freeze


TASKS = ("pmlb-anon-binary-a-v0", "pmlb-anon-binary-b-v0")
ARMS = ("NATIVE", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "LITERATURE_PRIOR")


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _build_public_fixture(root: Path) -> Path:
    protocol = "egab-pmlb-gametes-predictive-prior-v13"
    rows = []
    order = 0
    for replicate in (1, 2, 3):
        for arm in ARMS:
            for task_id in TASKS:
                order += 1
                rows.append(
                    {
                        "batch": order,
                        "task_id": task_id,
                        "arm": arm,
                        "replicate_id": replicate,
                    }
                )
    _write_json(root / "PUBLIC_PILOT_PLAN.json", {"rows": rows})
    _write_json(
        root / "execution_manifest.json",
        {
            "contract_version": "egab.pmlb_gametes_v13_execution.v1",
            "protocol_id": protocol,
            "task_ids": list(TASKS),
            "frameworks": ["autoresearch"],
            "arms": list(ARMS),
            "rounds_per_trajectory": 3,
            "trajectory_replicates_per_arm": 3,
            "hidden_evaluation_allowed": False,
            "treatment_outcomes_seen": False,
            "automatic_retry": False,
            "evaluator_sha256": {task_id: task_id[-4:] * 16 for task_id in TASKS},
            "remote_experiment_root": "/workspace/fixture",
        },
    )
    for task_id in TASKS:
        seed = root / "tasks" / task_id / "workspace_seed"
        (seed / "public").mkdir(parents=True)
        (seed / "method.py").write_text("BASELINE = True\n", encoding="utf-8")
        (seed / "public" / "train.csv").write_text(
            "row_id,f0,target\n0,0,0\n", encoding="utf-8"
        )
    for index, row in enumerate(rows, start=1):
        cell = root / "campaigns" / "development" / f"cell-{index:03d}"
        cell_id = (
            f"{protocol}|development|counted=true|{row['task_id']}|autoresearch|"
            f"{row['arm']}|replicate_id={row['replicate_id']}|rounds=3|attempt=1"
        )
        _write_json(
            cell / "cell_status.json",
            {
                "status": "complete",
                "cell_id": cell_id,
                "task_id": row["task_id"],
                "framework": "autoresearch",
                "arm": row["arm"],
                "replicate_id": row["replicate_id"],
                "round_budget": 3,
                "completed_rounds": [1, 2, 3],
                "counted": True,
                "automatic_retry": False,
            },
        )
        for round_index in (1, 2, 3):
            round_root = cell / "rounds" / f"round_{round_index:03d}"
            round_root.mkdir(parents=True)
            selected = round_root / "method.py"
            selected.write_text(
                f"SELECTED = ({index}, {round_index})\n", encoding="utf-8"
            )
            selection = {
                "final_edit_sha256": {"method.py": _sha256(selected)},
                "final_metric": 0.6 + round_index / 100,
                "candidate_valid": True,
            }
            if round_index == 1:
                candidate = round_root / "candidate_edit_surface" / "method.py"
                candidate.parent.mkdir()
                candidate.write_text(f"RAW = {index}\n", encoding="utf-8")
                selection.update(
                    {
                        "candidate_edit_sha256": {"method.py": _sha256(candidate)},
                        "candidate_metric": 0.61,
                    }
                )
                _write_json(
                    round_root / "scientific_hypothesis.json",
                    {
                        "hypothesis_id": f"hypothesis-{row['arm']}-{row['replicate_id']}",
                        "statement": "fixture hypothesis",
                    },
                )
                _write_json(
                    round_root / "evidence_use_trace.json",
                    {
                        "prior_decision": (
                            "used" if row["arm"] == "LITERATURE_PRIOR" else "rejected"
                        ),
                        "property_ids_used": (
                            ["P001"] if row["arm"] == "LITERATURE_PRIOR" else []
                        ),
                    },
                )
            _write_json(
                round_root / "agent_report.json",
                {"status": "ok", "public_selection": selection},
            )
    failed = root / "campaigns" / "development" / "cell-failed"
    _write_json(
        failed / "cell_status.json",
        {
            "status": "failed",
            "cell_id": (
                f"{protocol}|development|counted=true|{TASKS[0]}|autoresearch|"
                "NATIVE|replicate_id=1|rounds=3|attempt=2"
            ),
            "task_id": TASKS[0],
            "arm": "NATIVE",
            "replicate_id": 1,
            "completed_rounds": [1],
        },
    )
    return root


def test_v13_freeze_keeps_raw_candidates_separate_from_selected_methods(
    tmp_path: Path,
) -> None:
    public = _build_public_fixture(tmp_path / "public")
    output = tmp_path / "hidden-freeze"

    plan = freeze(public_root=public, output=output)

    assert plan["public_cell_count"] == 24
    assert plan["failed_attempt_count"] == 1
    assert plan["row_count"] == 98
    assert plan["method_roles"] == list(METHOD_ROLES)
    trajectory_rows = [row for row in plan["rows"] if row["kind"] == "trajectory"]
    assert len(trajectory_rows) == 96
    assert len({row["hidden_job_id"] for row in plan["rows"]}) == 98
    raw = next(row for row in trajectory_rows if row["method_role"] == "raw_round1_candidate")
    selected = next(
        row
        for row in trajectory_rows
        if row["task_id"] == raw["task_id"]
        and row["arm"] == raw["arm"]
        and row["replicate_id"] == raw["replicate_id"]
        and row["method_role"] == "selected_round1"
    )
    assert raw["method_sha256"] != selected["method_sha256"]
    assert Path(raw["local_workspace"], "public", "train.csv").is_file()


def test_v13_analysis_applies_paired_raw_gate_and_keeps_fallback_secondary(
    tmp_path: Path,
) -> None:
    public = _build_public_fixture(tmp_path / "public")
    frozen = tmp_path / "hidden-freeze"
    plan = freeze(public_root=public, output=frozen)
    execution = tmp_path / "hidden-execution"
    audit_rows = []
    raw_scores = {
        "NATIVE": 0.60,
        "EVIDENCE_ONLY": 0.67,
        "UNIFORM_PRIOR": 0.63,
        "LITERATURE_PRIOR": 0.76,
    }
    for row in plan["rows"]:
        metrics_path = execution / "metrics" / f"{row['order']:03d}.json"
        if row["kind"] == "baseline":
            score = 0.50
        elif row["method_role"] == "raw_round1_candidate":
            score = raw_scores[row["arm"]] + int(row["replicate_id"]) / 1000
        elif row["method_role"] == "selected_round3":
            score = 0.79 if row["arm"] == "LITERATURE_PRIOR" else 0.70
        elif row["method_role"] == "selected_round2":
            score = 0.72 if row["arm"] == "LITERATURE_PRIOR" else 0.67
        else:
            score = 0.55
        _write_json(
            metrics_path,
            {
                "status": "ok",
                "submission_valid": True,
                "roc_auc": score,
            },
        )
        audit_rows.append(
            {
                "hidden_job_id": row["hidden_job_id"],
                "metrics_path": str(metrics_path),
            }
        )
    _write_json(
        execution / "HIDDEN_EXECUTION_AUDIT.json",
        {
            "status": "complete",
            "model_calls": 0,
            "row_count": len(audit_rows),
            "rows": audit_rows,
        },
    )

    result = analyze(
        freeze_root=frozen,
        execution_root=execution,
        output=tmp_path / "analysis.json",
    )

    assert result["pilot_pass"] is True
    assert result["decision"] == "pass_v13_zero_to_one_and_prepare_independent_replication"
    for task_id in TASKS:
        assert result["task_gates"][task_id]["pass"] is True
        comparison = result["paired_primary_comparisons"][
            f"{task_id}:LITERATURE_PRIOR_minus_UNIFORM_PRIOR"
        ]
        assert comparison["wins"] == 3
        assert (
            result["primary_raw_summary"][task_id]["LITERATURE_PRIOR"][
                "mean_hidden_roc_auc"
            ]
            > result["secondary_fallback_summary"][task_id]["LITERATURE_PRIOR"][
                "mean_hidden_roc_auc"
            ]
        )
