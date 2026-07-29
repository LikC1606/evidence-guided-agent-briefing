from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

import scripts.build_gnw_fresh_hidden_benchmark as builder
import scripts.freeze_run_gnw_fresh_state_hidden as hidden
from scripts.analyze_gnw_fresh_state_hidden import analyze
from scripts.gnw_fresh_hidden_owner_launcher import evaluator_sha256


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
    probabilities = {
        "shared_true": 0.5,
        "literature_only_true": 5.5 / 13.0,
        "shared_false": 1.0 / 13.0,
    }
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
                    "natural_stratum_probability": probabilities[stratum],
                    "expected_sampled_state": (
                        "true"
                        if stratum == "shared_true"
                        or (
                            stratum == "literature_only_true"
                            and arm == "LITERATURE_PRIOR"
                        )
                        else "false"
                    ),
                }
            )
    return rows


def _case_slots() -> list[dict[str, Any]]:
    return [
        {
            "case_id": case_id,
            "source_network": source,
            "reserve_random_seeds": list(range(offset, offset + 8)),
        }
        for case_id, source, offset in zip(
            hidden.HIDDEN_CASE_IDS,
            ("yeast", "ecoli", "yeast"),
            (100, 200, 300),
            strict=True,
        )
    ]


def _make_source(root: Path, framework: str) -> tuple[Path, Path]:
    rows = _source_rows(framework)
    estimator = {
        "stratum_probabilities": {
            "shared_true": 0.5,
            "literature_only_true": 5.5 / 13.0,
            "shared_false": 1.0 / 13.0,
        }
    }
    contract = {
        "task_id": hidden.TASK_ID,
        "framework": framework,
        "arms": list(hidden.ARMS),
        "hidden_evaluation_allowed": False,
        "online_prior_update": False,
        "proposal_space": "open",
        "automatic_retry": False,
        "evaluator_sha256": "a" * 64,
        "literature_probability_true": 12.0 / 13.0,
        "uniform_probability_true": 0.5,
        "factor_id": "P_nonlinear_directed_response",
        "estimator": estimator,
        "rows": rows,
    }
    if framework == "deepscientist":
        contract_path = root / "DEEPSCIENTIST_STATE_V2_CONTRACT.json"
        analysis_path = root / "DEEPSCIENTIST_STATE_V2_AUDIT_ERRATUM.json"
        analysis = {
            "status": "development_gate_passed_after_audit_erratum",
            "all_corrected_trace_audits_passed": True,
            "corrected_gate": {"passed": True},
            "metrics_recomputed_or_changed": False,
        }
    else:
        contract_path = root / "AUTORESEARCH_STATE_V2_REPLICATION_CONTRACT.json"
        analysis_path = root / "AUTORESEARCH_STATE_V2_REPLICATION_ANALYSIS.json"
        analysis = {
            "status": "replication_gate_passed",
            "decision": "eligible_to_freeze_hidden_evaluation_protocol",
            "all_execution_and_trace_audits_passed": True,
            "cell_count": 12,
            "pair_count": 6,
        }
    _write_json(contract_path, contract)
    _write_json(analysis_path, analysis)
    for row in rows:
        cell = root / "campaigns" / "development" / f"cell-{row['order']:03d}"
        round_root = cell / "rounds" / "round_001"
        round_root.mkdir(parents=True)
        method = round_root / "method.py"
        method.write_text(
            f"FRAMEWORK = {framework!r}\nORDER = {row['order']}\n",
            encoding="utf-8",
        )
        method_hash = _sha256(method)
        _write_json(
            cell / "cell_status.json",
            {
                "framework": framework,
                "arm": row["arm"],
                "replicate_id": row["replicate_id"],
                "status": "complete",
                "counted": True,
                "automatic_retry": False,
                "completed_rounds": [1],
                "cell_id": f"fixture|{framework}|{row['order']}",
            },
        )
        _write_json(
            round_root / "agent_report.json",
            {
                "public_selection": {
                    "final_edit_sha256": {"method.py": method_hash},
                    "final_metric": 0.2,
                    "candidate_valid": True,
                }
            },
        )
    return contract_path, analysis_path


def test_hidden_evaluator_hash_covers_case_files(tmp_path: Path) -> None:
    owner = tmp_path / "owner"
    (owner / "hidden" / "case-003").mkdir(parents=True)
    (owner / "launcher.py").write_text("VALUE = 1\n", encoding="utf-8")
    case = owner / "hidden" / "case-003" / "gold.tsv"
    case.write_text("source\ttarget\tlabel\na\tb\t1\n", encoding="utf-8")

    before = evaluator_sha256(owner)
    case.write_text("source\ttarget\tlabel\na\tb\t0\n", encoding="utf-8")

    assert evaluator_sha256(owner) != before


def test_hidden_builder_requires_frozen_method_plan_and_computes_no_metrics(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    protocol_path = tmp_path / "source_protocol.json"
    protocol = {
        "contract_version": builder.PROTOCOL_CONTRACT,
        "protocol_id": "fixture-source",
        "status": "scientific_protocol_frozen_before_formal_target_generation",
        "formal_cases": [
            {"case_id": "case-001", "role": "excluded_feasibility"},
            {"case_id": "case-002", "role": "public_development"},
            *[
                {
                    "case_id": case_id,
                    "role": "hidden_confirmatory",
                    "source_network": "yeast",
                    "random_seed": index,
                }
                for index, case_id in enumerate(builder.HIDDEN_CASE_IDS, start=3)
            ],
        ],
    }
    _write_json(protocol_path, protocol)
    plan_path = tmp_path / "plan.json"
    _write_json(
        plan_path,
        {
            "contract_version": builder.METHOD_PLAN_CONTRACT,
            "status": "frozen_before_hidden_generation",
            "model_calls_allowed": False,
            "hidden_case_ids": list(builder.HIDDEN_CASE_IDS),
            "case_slots": _case_slots(),
            "source_protocol_sha256": _sha256(protocol_path),
        },
    )
    monkeypatch.setattr(builder, "_verify_assets", lambda *args, **kwargs: {})

    def fake_generate(*, case: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
        if case["source_network"] == "ecoli" and case["case_id"].endswith(
            "reserve-01"
        ):
            raise ValueError(
                f"{case['case_id']} has only 18 source-network regulators"
            )
        return {
            **case,
            "settings_sha256": "b" * 64,
            "model_sha256": "c" * 64,
            "raw_sha256": {},
            "source_regulator_count": 20,
            "expression": pd.DataFrame([[1.0, 2.0]], columns=["X001", "X002"]),
            "gold": pd.DataFrame(
                [["X001", "X002", 1], ["X002", "X001", 0]],
                columns=["source", "target", "label"],
            ),
        }

    monkeypatch.setattr(builder, "_generate_case", fake_generate)
    output = tmp_path / "hidden_build"
    manifest = builder.build(
        protocol_path=protocol_path,
        method_plan_path=plan_path,
        gnw_root=tmp_path,
        java=tmp_path / "java",
        output=output,
    )

    assert manifest["hidden_cases_generated"] is True
    assert manifest["metrics_computed"] is False
    assert manifest["model_calls"] == 0
    assert set(manifest).isdisjoint({"auprc", "auroc"})
    assert manifest["cases"][1]["selected_reserve_index"] == 2
    assert [
        row["status"] for row in manifest["cases"][1]["selection_attempts"]
    ] == [
        "rejected_blind_structural_feasibility",
        "selected_first_structurally_feasible",
    ]
    assert all(
        (output / "snapshot" / "owner_eval" / "hidden" / case_id / "gold.tsv").is_file()
        for case_id in builder.HIDDEN_CASE_IDS
    )


def test_freeze_collects_exact_public_selected_methods_from_both_frameworks(
    tmp_path: Path,
) -> None:
    source_protocol = tmp_path / "source_protocol.json"
    _write_json(
        source_protocol,
        {
            "contract_version": hidden.SOURCE_PROTOCOL_CONTRACT,
            "protocol_id": "fixture-source",
        },
    )
    hidden_protocol = tmp_path / "hidden_protocol.json"
    _write_json(
        hidden_protocol,
        {
            "contract_version": hidden.PROTOCOL_CONTRACT,
            "protocol_id": "fixture-hidden",
            "status": "frozen_before_hidden_generation",
            "source_protocol_id": "fixture-source",
            "frameworks": list(hidden.FRAMEWORKS),
            "arms": list(hidden.ARMS),
            "hidden_case_ids": list(hidden.HIDDEN_CASE_IDS),
            "case_slots": _case_slots(),
            "statistics": {"bootstrap_samples": 100, "bootstrap_seed": 7},
        },
    )
    deep = tmp_path / "deep"
    auto = tmp_path / "auto"
    _make_source(deep, "deepscientist")
    _make_source(auto, "autoresearch")

    output = tmp_path / "frozen"
    plan = hidden.freeze(
        hidden_protocol_path=hidden_protocol,
        source_protocol_path=source_protocol,
        deepscientist_root=deep,
        autoresearch_root=auto,
        remote_experiment_root="/workspace/fixture-hidden",
        output=output,
    )

    assert plan["row_count"] == 24
    assert len(plan["methods_sha256"]) == 24
    assert len({row["hidden_job_id"] for row in plan["rows"]}) == 24
    assert all(
        _sha256(Path(row["local_workspace"]) / "method.py")
        == row["method_sha256"]
        for row in plan["rows"]
    )


def _executable_plan(tmp_path: Path) -> tuple[Path, Path, Path]:
    plan_root = tmp_path / "plan_root"
    rows = []
    for framework in hidden.FRAMEWORKS:
        for source_row in _source_rows(framework):
            arm = source_row["arm"]
            replicate = source_row["replicate_id"]
            workspace = plan_root / "methods" / framework / arm / f"replicate-{replicate}"
            workspace.mkdir(parents=True, exist_ok=True)
            method = workspace / "method.py"
            method.write_text("VALUE = 1\n", encoding="utf-8")
            rows.append(
                {
                    **source_row,
                    "method_sha256": _sha256(method),
                    "local_workspace": str(workspace),
                    "hidden_job_id": (
                        f"hidden-{framework}-{arm.lower().replace('_', '-')}-{replicate}"
                    ),
                }
            )
    plan = {
        "contract_version": hidden.PLAN_CONTRACT,
        "status": "frozen_before_hidden_generation",
        "task_id": hidden.TASK_ID,
        "frameworks": list(hidden.FRAMEWORKS),
        "arms": list(hidden.ARMS),
        "hidden_case_ids": list(hidden.HIDDEN_CASE_IDS),
        "remote_experiment_root": "/workspace/fixture-hidden",
        "model_calls_allowed": False,
        "automatic_retry": False,
        "selective_rerun_allowed": False,
        "row_count": 24,
        "estimator": {
            "stratum_probabilities": {
                "shared_true": 0.5,
                "literature_only_true": 5.5 / 13.0,
                "shared_false": 1.0 / 13.0,
            }
        },
        "statistics": {"bootstrap_samples": 200, "bootstrap_seed": 11},
        "script_sha256": {
            name: _sha256(path) for name, path in hidden.SCRIPT_PATHS.items()
        },
        "rows": rows,
    }
    plan_path = plan_root / "HIDDEN_CONFIRMATORY_PLAN.json"
    _write_json(plan_path, plan)
    benchmark = tmp_path / "benchmark"
    owner_files = {"launcher.py": "1" * 64, "hidden/case-003/gold.tsv": "2" * 64}
    agent_files = {"method.py": "3" * 64}
    _write_json(
        benchmark / "HIDDEN_BENCHMARK_MANIFEST.json",
        {
            "status": "ready_for_immutable_remote_deployment",
            "task_id": hidden.TASK_ID,
            "hidden_case_ids": list(hidden.HIDDEN_CASE_IDS),
            "methods_frozen_before_hidden_generation": True,
            "metrics_computed": False,
            "method_plan_sha256": _sha256(plan_path),
            "evaluator_sha256": "e" * 64,
            "owner_eval_sha256": owner_files,
            "agent_seed_sha256": agent_files,
        },
    )
    deployment = tmp_path / "deployment.json"
    deployed = [
        {"path": f"owner_eval/{key}", "sha256": value}
        for key, value in owner_files.items()
    ] + [
        {"path": f"agent_seed/{key}", "sha256": value}
        for key, value in agent_files.items()
    ]
    _write_json(
        deployment,
        {
            "status": "ok",
            "task_id": hidden.TASK_ID,
            "remote_experiment_root": "/workspace/fixture-hidden",
            "owner_read_only": True,
            "files": deployed,
        },
    )
    return plan_path, benchmark, deployment


def test_runner_and_analyzer_preserve_zero_model_hidden_design(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan_path, benchmark, deployment = _executable_plan(tmp_path)

    def fake_remote_round(plan: Any, **kwargs: Any) -> dict[str, Any]:
        plan.local_results.mkdir(parents=True)
        arm = "LITERATURE_PRIOR" if "literature-prior" in plan.job_id else "UNIFORM_PRIOR"
        score = 0.2 if arm == "LITERATURE_PRIOR" else 0.1
        metrics = {
            "status": "ok",
            "task_id": hidden.TASK_ID,
            "split": "hidden",
            "case_ids": list(hidden.HIDDEN_CASE_IDS),
            "case_count": 3,
            "auprc": score,
            "auroc": score,
            "evaluator_sha256": "e" * 64,
            "case_metrics": [
                {
                    "status": "ok",
                    "case_id": case_id,
                    "split": "hidden",
                    "auprc": score,
                    "auroc": score,
                }
                for case_id in hidden.HIDDEN_CASE_IDS
            ],
        }
        _write_json(plan.local_results / "metrics.json", metrics)
        _write_json(plan.local_results / "remote_round_report.json", {"status": "ok"})
        return {"status": "ok", "metrics": metrics}

    monkeypatch.setattr(hidden, "run_remote_round", fake_remote_round)
    execution = tmp_path / "execution"
    audit = hidden.run(
        plan_path=plan_path,
        benchmark_root=benchmark,
        deployment_path=deployment,
        output=execution,
    )
    report = analyze(
        plan_path=plan_path,
        benchmark_root=benchmark,
        execution_root=execution,
    )

    assert audit["status"] == "complete"
    assert audit["model_calls"] == 0
    assert audit["completed_row_count"] == 24
    assert report["status"] == "hidden_gate_passed"
    assert report["method_case_count"] == 72
    assert report["paired_contrast_count"] == 36
    assert report["framework_results"]["deepscientist"]["primary_hidden_effect"] == pytest.approx(0.1)
    assert report["framework_results"]["autoresearch"]["primary_hidden_effect"] == pytest.approx(0.1)
