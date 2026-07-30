from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

import scripts.freeze_run_glider_dynamics_hidden as hidden
from scripts.analyze_glider_dynamics_hidden import analyze, hidden_gate, weighted_effect


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _source_rows(framework: str) -> list[dict[str, Any]]:
    strata = [
        "shared_true",
        "shared_true",
        "shared_true",
        "literature_only_true",
        "literature_only_true",
        "shared_false",
    ]
    rows = []
    order = 0
    for replicate_id, stratum in enumerate(strata, start=1):
        for arm in hidden.ARMS:
            order += 1
            rows.append(
                {
                    "order": order,
                    "framework": framework,
                    "arm": arm,
                    "replicate_id": replicate_id,
                    "pair_id": f"fixture|replicate_id={replicate_id}",
                    "stratum": stratum,
                }
            )
    return rows


def _make_source(root: Path, framework: str) -> None:
    rows = _source_rows(framework)
    contract = {
        "task_id": hidden.TASK_ID,
        "framework": framework,
        "proposal_space": "open",
        "online_prior_update": False,
        "automatic_retry": False,
        "hidden_evaluation_allowed": False,
        "rows": rows,
    }
    files = hidden.SOURCE_FILES[framework]
    _write_json(root / files["contract"], contract)
    if framework == "deepscientist":
        analysis = {
            "status": "development_gate_passed_after_audit_erratum",
            "corrected_gate": {"passed": True},
            "all_corrected_trace_audits_passed": True,
            "metrics_recomputed_or_changed": False,
            "hidden_evaluation_allowed": False,
        }
        _write_json(
            root / "PUBLIC_LABEL_ACCESS_AUDIT.json",
            {
                "audited_cells": 12,
                "audited_rollout_files": 24,
                "observed_agent_access": False,
                "metric_changes": False,
            },
        )
    else:
        analysis = {
            "status": "replication_gate_passed",
            "decision": "eligible_to_freeze_hidden_evaluation_protocol",
            "gate": {"passed": True},
            "all_audits_passed": True,
            "hidden_evaluation_allowed": False,
            "hidden_metrics_used": False,
        }
    _write_json(root / files["analysis"], analysis)
    train = root / "workspace_seed" / "public" / "train.csv"
    train.parent.mkdir(parents=True)
    train.write_text("x,y,rate_x,rate_y\n1,2,3,4\n", encoding="utf-8")
    for row in rows:
        cell = root / "campaigns" / "development" / f"cell-{row['order']:03d}"
        round_root = cell / "rounds" / "round_001"
        round_root.mkdir(parents=True)
        method = round_root / "method.py"
        method.write_text(
            f"FRAMEWORK = {framework!r}\nARM = {row['arm']!r}\n",
            encoding="utf-8",
        )
        method_hash = _sha256(method)
        _write_json(
            round_root / "agent_report.json",
            {
                "public_selection": {
                    "final_edit_sha256": {"method.py": method_hash},
                    "final_metric": 0.2,
                    "candidate_promoted": True,
                }
            },
        )
        _write_json(
            root / f"RUN_ORDER_{row['order']:02d}.json",
            {
                "order": row["order"],
                "arm": row["arm"],
                "pair_id": row["pair_id"],
                "status": {
                    "status": "complete",
                    "counted": True,
                    "automatic_retry": False,
                    "framework": framework,
                    "cell_root": str(cell),
                },
            },
        )


def _make_benchmark(root: Path) -> None:
    owner = root / "owner_eval"
    owner.mkdir(parents=True)
    for name, content in {
        "launcher.py": "VALUE = 1\n",
        "scorer.py": "VALUE = 2\n",
        "test_inputs.csv": "row_id,x,y\n1,1,2\n",
        "test_labels.csv": "row_id,rate_x,rate_y\n1,3,4\n",
    }.items():
        (owner / name).write_text(content, encoding="utf-8")
    _write_json(
        root / "build_manifest.json",
        {
            "task_id": hidden.TASK_ID,
            "evaluator_sha256": hidden.owner_evaluator_sha256(owner),
            "split_counts": {"train": 1, "validation": 1, "test": 80},
        },
    )


def _make_protocol(path: Path) -> None:
    _write_json(
        path,
        {
            "contract_version": hidden.PROTOCOL_CONTRACT,
            "protocol_id": "fixture-hidden",
            "status": "frozen_before_hidden_evaluation",
            "task_id": hidden.TASK_ID,
            "frameworks": list(hidden.FRAMEWORKS),
            "arms": list(hidden.ARMS),
            "stratum_probabilities": {
                "shared_true": 0.5,
                "literature_only_true": 0.25,
                "shared_false": 0.25,
            },
            "primary_gate": {},
            "execution": {
                "model_calls_allowed": False,
                "automatic_retry": False,
                "selective_rerun_allowed": False,
            },
        },
    )


def test_weighted_effect_uses_frozen_natural_strata() -> None:
    pairs = [
        {"stratum": "shared_true", "delta_mean_nmse": value}
        for value in (1.0, 2.0, 3.0)
    ] + [
        {"stratum": "literature_only_true", "delta_mean_nmse": value}
        for value in (4.0, 6.0)
    ] + [{"stratum": "shared_false", "delta_mean_nmse": -2.0}]

    means, effect = weighted_effect(
        pairs,
        {"shared_true": 0.5, "literature_only_true": 0.25, "shared_false": 0.25},
    )

    assert means == {
        "shared_true": pytest.approx(2.0),
        "literature_only_true": pytest.approx(5.0),
        "shared_false": pytest.approx(-2.0),
    }
    assert effect == pytest.approx(1.75)


def test_hidden_gate_requires_positive_effect_in_both_frameworks() -> None:
    audit = {
        "completed_row_count": 24,
        "all_methods_evaluated_exactly_once": True,
        "model_calls": 0,
        "automatic_retry": False,
        "selective_rerun": False,
    }
    passed = hidden_gate(
        framework_effects={"deepscientist": 0.1, "autoresearch": 0.2},
        all_methods_valid=True,
        audit=audit,
    )
    failed = hidden_gate(
        framework_effects={"deepscientist": 0.1, "autoresearch": -0.01},
        all_methods_valid=True,
        audit=audit,
    )

    assert passed["passed"] is True
    assert failed["passed"] is False


def test_owner_evaluator_hash_covers_hidden_labels(tmp_path: Path) -> None:
    _make_benchmark(tmp_path)
    owner = tmp_path / "owner_eval"
    before = hidden.owner_evaluator_sha256(owner)
    (owner / "test_labels.csv").write_text(
        "row_id,rate_x,rate_y\n1,9,9\n", encoding="utf-8"
    )

    assert hidden.owner_evaluator_sha256(owner) != before


def test_freeze_run_and_analyze_preserve_one_shot_design(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    protocol = tmp_path / "protocol.json"
    _make_protocol(protocol)
    deep = tmp_path / "deep"
    auto = tmp_path / "auto"
    benchmark = tmp_path / "benchmark"
    _make_source(deep, "deepscientist")
    _make_source(auto, "autoresearch")
    _make_benchmark(benchmark)
    frozen = tmp_path / "frozen"
    plan = hidden.freeze(
        protocol_path=protocol,
        deepscientist_root=deep,
        autoresearch_root=auto,
        benchmark_root=benchmark,
        output=frozen,
    )

    calls: list[list[str]] = []

    def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        calls.append(command)
        workspace = Path(command[command.index("--workspace") + 1])
        output = Path(command[command.index("--output-dir") + 1])
        output.mkdir(parents=True)
        method = (workspace / "method.py").read_text(encoding="utf-8")
        score = 0.1 if "LITERATURE_PRIOR" in method else 0.2
        _write_json(
            output / "metrics.json",
            {
                "status": "ok",
                "mean_nmse": score,
                "solved_count": 0,
                "success_rate": 0.0,
                "evaluator_sha256": hidden.owner_evaluator_sha256(
                    benchmark / "owner_eval"
                ),
            },
        )
        return subprocess.CompletedProcess(command, 0, "ok", "")

    monkeypatch.setattr(hidden.subprocess, "run", fake_run)
    execution = tmp_path / "execution"
    audit = hidden.run(
        plan_path=frozen / hidden.PLAN_NAME,
        benchmark_root=benchmark,
        output=execution,
    )
    report = analyze(
        plan_path=frozen / hidden.PLAN_NAME,
        benchmark_root=benchmark,
        execution_root=execution,
    )

    assert plan["row_count"] == 24
    assert len(calls) == 24
    assert audit["model_calls"] == 0
    assert audit["all_methods_evaluated_exactly_once"] is True
    assert (frozen / hidden.LOCK_NAME).is_file()
    assert report["status"] == "hidden_gate_passed"
    assert report["framework_results"]["deepscientist"][
        "primary_hidden_effect"
    ] == pytest.approx(0.1)
    assert report["framework_results"]["autoresearch"][
        "primary_hidden_effect"
    ] == pytest.approx(0.1)
    with pytest.raises(FileExistsError, match="already consumed"):
        hidden.run(
            plan_path=frozen / hidden.PLAN_NAME,
            benchmark_root=benchmark,
            output=tmp_path / "second-execution",
        )
