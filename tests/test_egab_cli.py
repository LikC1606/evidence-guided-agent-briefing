#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
import tempfile

import egab


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "egab.py"


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def evidence_mechanism_card(evidence_id: str) -> dict[str, object]:
    return {
        "contract_version": "egab.evidence_mechanism_card.v1",
        "evidence_id": evidence_id,
        "evidence_type": "support",
        "source": "arxiv",
        "title": "route evidence",
        "source_kind": "scholarly",
        "route_families": ["route_family"],
        "mechanisms": ["algorithm_or_heuristic"],
        "mechanism_evidence": [
            {
                "mechanism": "algorithm_or_heuristic",
                "support_level": "explicit_route_family_spec",
                "evidence": ["route family represents an algorithmic benchmark-change mechanism"],
            }
        ],
        "applicability_conditions": ["Metric, budget, and edit surface match the task contract."],
        "metric_hypothesis": "Test whether algorithm_or_heuristic changes the declared metric under the task contract.",
        "edit_surface_hint": "the explicitly allowed local edit surface",
        "failure_conditions": ["Pivot if equal-budget feedback is invalid, neutral, or negative."],
        "claim_boundary": "Mechanism card is route-fit evidence, not endpoint evidence.",
    }


def route_evidence_mechanism_binding(evidence_id: str) -> dict[str, object]:
    return {
        "contract_version": "egab.route_evidence_mechanism_binding.v1",
        "route_id": "route_family_0",
        "rank": 1,
        "family": "route_family",
        "label": "Route family",
        "supporting_evidence_ids": [evidence_id],
        "route_mechanisms": ["algorithm_or_heuristic"],
        "linked_mechanisms": ["algorithm_or_heuristic"],
        "evidence_links": [
            {
                "evidence_id": evidence_id,
                "status": "linked",
                "mechanisms": ["algorithm_or_heuristic"],
                "matched_route_mechanisms": ["algorithm_or_heuristic"],
                "metric_hypothesis": "Test whether algorithm_or_heuristic changes the declared metric under the task contract.",
                "failure_conditions": ["Pivot if equal-budget feedback is invalid, neutral, or negative."],
            }
        ],
        "status": "ok",
        "claim_boundary": "Route-evidence mechanism bindings explain route-fit priors, not endpoint superiority.",
    }


def write_verified_policy_bundle(task_root: Path) -> None:
    task_root.mkdir(parents=True, exist_ok=True)
    (task_root / "agent_brief.md").write_text(
        "# Agent Brief\n\n"
        "Machine-readable route policy: `policy_ir.json`.\n\n"
        "## Strong route plan\n\n"
        "### Primary route\n\n"
        "Evidence IDs: E_ROUTE\n",
        encoding="utf-8",
    )
    (task_root / "evidence_registry.json").write_text(
        json.dumps(
            [{"evidence_id": "E_ROUTE", "title": "route evidence", "source": "arxiv"}],
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (task_root / "policy_ir.json").write_text(
        json.dumps(
            {
                "contract_version": "egab.policy_ir.v1",
                "task": "Improve benchmark under equal budget.",
                "evidence_cards": [{"evidence_id": "E_ROUTE"}],
                "evidence_mechanism_cards": [evidence_mechanism_card("E_ROUTE")],
                "route_evidence_mechanism_bindings": [route_evidence_mechanism_binding("E_ROUTE")],
                "route_clusters": [
                    {
                        "family": "route_family",
                        "supporting_evidence_ids": ["E_ROUTE"],
                        "mechanisms": ["algorithm_or_heuristic"],
                        "mechanism_evidence": [
                            {
                                "mechanism": "algorithm_or_heuristic",
                                "support_level": "explicit_route_family_spec",
                                "evidence": ["route family represents an algorithmic benchmark-change mechanism"],
                            }
                        ],
                    }
                ],
                "review_actions": {},
                "route_taxonomy": {
                    "mode": "dynamic_task_derived",
                    "lm_domain_pack_used": False,
                    "route_families": {"route_family": "Route family"},
                },
                "pivot_rules": ["pivot after invalid route"],
                "avoid_list": ["do not change evaluator"],
                "claim_boundaries": ["Evidence supports route priority only, not endpoint superiority."],
                "abstention": {"no_strong_route_available": False, "reason": ""},
                "generated_artifacts": {"agent_brief": "agent_brief.md", "evidence_mechanism_cards": "evidence_mechanism_cards.json"},
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def test_cli_version() -> None:
    completed = run_cli("--version")

    assert completed.returncode == 0
    assert "egab 0.1.0" in completed.stdout


def test_cli_lists_commands() -> None:
    completed = run_cli("doctor")

    assert completed.returncode == 0
    payload = json.loads(completed.stdout)
    assert payload["status"] == "ok"
    assert payload["commands"]["validate"] == "scripts/validate_egab_contracts.py"
    assert payload["commands"]["safety"] == "scripts/check_release_safety.py"
    assert payload["commands"]["process-metrics"] == "scripts/aggregate_process_metrics.py"
    assert payload["commands"]["endpoint-metrics"] == "scripts/aggregate_endpoint_metrics.py"
    assert payload["commands"]["target-lock"] == "scripts/build_target_lock.py"
    assert payload["commands"]["target-metrics"] == "scripts/aggregate_target_metrics.py"
    assert payload["commands"]["compare"] == "scripts/compare_matched_arms.py"
    assert payload["commands"]["report"] == "scripts/generate_experiment_report.py"
    assert payload["commands"]["diagnose"] == "scripts/diagnose_egab_failures.py"
    assert payload["commands"]["protocol"] == "scripts/generate_experiment_protocol.py"
    assert payload["commands"]["arm-artifacts"] == "scripts/generate_arm_artifacts.py"
    assert payload["commands"]["artifact-contract"] == "scripts/check_artifact_contract.py"
    assert payload["commands"]["benchmarks"] == "scripts/plan_research_agent_benchmarks.py"
    assert payload["commands"]["benchmark-matrix"] == "scripts/generate_benchmark_run_matrix.py"
    assert payload["commands"]["benchmark-mounts"] == "scripts/prepare_benchmark_arm_mounts.py"
    assert payload["commands"]["benchmark-launch"] == "scripts/generate_benchmark_launch_plan.py"
    assert payload["commands"]["patch-mlagentbench"] == "scripts/patch_mlagentbench_for_egab.py"
    assert payload["commands"]["minimal-loop"] == "scripts/run_minimal_controller.py"
    assert payload["commands"]["experiment"] == "scripts/run_egab_experiment.py"
    assert payload["commands"]["mlagentbench-trace-audit"] == "scripts/audit_mlagentbench_traces.py"
    assert payload["commands"]["trace-replay"] == "scripts/replay_trace_brief_compiler.py"
    assert payload["commands"]["policy-bundle"] == "scripts/score_and_balance_evidence.py"
    assert payload["commands"]["prior-render"] == "scripts/render_prior_bundle.py"
    assert payload["commands"]["prior-compile"] == "scripts/compile_prior_advice_decision.py"
    assert payload["commands"]["prior-free-text"] == "scripts/render_free_text_prior.py"
    assert payload["commands"]["prior-feedback"] == "scripts/build_public_feedback_envelope.py"
    assert payload["commands"]["prior-validate"] == "scripts/validate_prior_bundle.py"
    assert payload["commands"]["prior-ledger"] == "scripts/update_belief_ledger.py"
    assert payload["commands"]["prior-runtime"] == "scripts/update_adaptive_prior.py"
    assert payload["commands"]["prior-study"] == "scripts/update_prior_study.py"
    assert payload["commands"]["prior-metrics"] == "scripts/aggregate_information_efficiency.py"
    assert payload["commands"]["prior-pilot"] == "scripts/run_prior_protocol_pilot.py"
    assert payload["commands"]["prior-power"] == "scripts/plan_prior_power.py"
    assert payload["commands"]["prior-task-vectorization"] == "scripts/materialize_prior_vectorization_task.py"
    assert payload["commands"]["prior-study-vectorization-smoke"] == "scripts/smoke_prior_vectorization_study.py"
    assert payload["commands"]["prior-vectorization-autoresearch"] == "scripts/run_prior_vectorization_autoresearch.py"
    assert payload["commands"]["prior-vectorization-autoresearch-v2"] == "scripts/run_prior_vectorization_autoresearch_v2.py"
    assert payload["commands"]["prior-vectorization-autoresearch-v3"] == "scripts/run_prior_vectorization_autoresearch_v3.py"
    assert payload["commands"]["prior-vectorization-autoresearch-v4"] == "scripts/run_prior_vectorization_autoresearch_v4.py"
    assert payload["commands"]["agenthpobench-tabmini-v3-materialize"] == "scripts/eval_agenthpobench_tabmini_v3.py"
    assert payload["commands"]["agenthpobench-tabmini-v3-run"] == "scripts/run_agenthpobench_tabmini_protocol_v3.py"
    assert payload["commands"]["agenthpobench-tabmini-v3-score"] == "scripts/score_agenthpobench_tabmini_protocol_v3.py"
    assert payload["commands"]["agenthpobench-v3-audit"] == "scripts/audit_agenthpobench_protocol_v3.py"
    assert payload["commands"]["discoveryworld-reactor-development"] == "scripts/run_discoveryworld_reactor_development.py"
    assert payload["commands"]["discoveryworld-reactor-audit"] == "scripts/audit_discoveryworld_reactor_development.py"
    assert payload["commands"]["biodiscoveryagent-development"] == "scripts/run_biodiscoveryagent_development.py"
    assert payload["commands"]["biodiscoveryagent-study-plan"] == "scripts/plan_biodiscoveryagent_study.py"
    assert payload["commands"]["biodiscoveryagent-study-launch"] == "scripts/launch_biodiscoveryagent_study.py"
    assert payload["commands"]["biodiscoveryagent-study-gate"] == "scripts/gate_biodiscoveryagent_study.py"
    assert payload["commands"]["biodiscoveryagent-study-score"] == "scripts/score_biodiscoveryagent_study.py"
    assert payload["commands"]["biodiscoveryagent-study-analyze"] == "scripts/analyze_biodiscoveryagent_study.py"
    assert payload["commands"]["biodiscoveryagent-score"] == "scripts/score_biodiscoveryagent_development.py"
    assert payload["commands"]["biodiscoveryagent-audit"] == "scripts/audit_biodiscoveryagent_development.py"
    assert payload["commands"]["biodiscoveryagent-uptake"] == "scripts/analyze_biodiscoveryagent_uptake.py"
    assert payload["commands"]["biodiscoveryagent-advisor-v2"] == "scripts/run_biodiscoveryagent_advisor_v2.py"
    assert payload["commands"]["biodiscoveryagent-advisor-v2-audit"] == "scripts/audit_biodiscoveryagent_advisor_v2.py"
    assert payload["commands"]["biodiscoveryagent-advisor-v2-plan"] == "scripts/plan_biodiscoveryagent_advisor_v2.py"
    assert payload["commands"]["biodiscoveryagent-advisor-v2-study"] == "scripts/biodiscoveryagent_advisor_v2_study.py"
    assert payload["commands"]["prior-vectorization-autoresearch-score"] == "scripts/score_prior_vectorization_autoresearch.py"
    assert payload["commands"]["prior-task-whoandwhen"] == "scripts/materialize_prior_whoandwhen_task.py"
    assert payload["commands"]["prior-task-cifar10"] == "scripts/materialize_prior_cifar10_task.py"
    assert payload["commands"]["prior-task-yelp"] == "scripts/materialize_prior_yelp_task.py"
    assert payload["commands"]["prior-yelp-autoresearch"] == "scripts/run_prior_yelp_autoresearch.py"
    assert payload["commands"]["prior-yelp-autoresearch-score"] == "scripts/score_prior_yelp_autoresearch.py"
    assert payload["commands"]["prior-cohort"] == "scripts/curate_prior_task_cohort.py"
    assert payload["commands"]["prior-freeze"] == "scripts/freeze_prior_confirmatory.py"
    assert payload["commands"]["prior-workspace-audit"] == "scripts/audit_prior_workspace.py"
    assert payload["commands"]["prior-confirmatory"] == "scripts/analyze_prior_confirmatory.py"
    assert payload["commands"]["prior-endpoints"] == "scripts/analyze_prior_endpoints.py"
    assert payload["commands"]["prior-gate"] == "scripts/evaluate_prior_go_no_go.py"
    assert payload["commands"]["outcome-memory"] == "scripts/build_route_outcome_memory.py"
    assert payload["commands"]["memory-bank"] == "scripts/build_route_outcome_memory_bank.py"
    assert payload["commands"]["outcome-bank-from-runs"] == "scripts/build_route_outcome_memory_bank_from_runs.py"
    assert payload["commands"]["task-catalog"] == "scripts/build_task_catalog.py"
    assert payload["commands"]["task-root-hygiene"] == "scripts/audit_task_root_hygiene.py"
    assert payload["commands"]["task-root-stage-clean"] == "scripts/stage_clean_task_root.py"
    assert payload["commands"]["task-catalog-apply-repairs"] == "scripts/apply_task_catalog_repairs.py"
    assert payload["commands"]["profile-quality"] == "scripts/evaluate_task_profile_quality.py"
    assert payload["commands"]["brief-quality"] == "scripts/evaluate_agent_brief_quality.py"
    assert payload["commands"]["generalization-suite"] == "scripts/evaluate_generalization_suite.py"
    assert payload["commands"]["effect-probability"] == "scripts/evaluate_positive_effect_probability.py"
    assert payload["commands"]["outcome-plan"] == "scripts/plan_outcome_collection.py"
    assert payload["commands"]["outcome-binding-candidates"] == "scripts/generate_outcome_binding_candidates.py"
    assert payload["commands"]["outcome-bindings-promote-candidates"] == "scripts/promote_outcome_candidate_bindings.py"
    assert payload["commands"]["outcome-bindings-validate"] == "scripts/validate_outcome_task_bindings.py"
    assert payload["commands"]["outcome-bound-matrix"] == "scripts/build_outcome_bound_run_matrix.py"
    assert payload["commands"]["outcome-arm-sources"] == "scripts/bootstrap_outcome_arm_sources.py"
    assert payload["commands"]["outcome-arm-artifacts"] == "scripts/materialize_outcome_arm_artifacts.py"
    assert payload["commands"]["outcome-smoke-matrix"] == "scripts/select_outcome_smoke_matrix.py"
    assert payload["commands"]["outcome-deepscientist-run"] == "scripts/run_deepscientist_outcome_run.py"
    assert payload["commands"]["outcome-bound-launch"] == "scripts/generate_outcome_bound_launch_plan.py"
    assert payload["commands"]["outcome-readiness"] == "scripts/evaluate_outcome_readiness.py"
    assert payload["commands"]["retrieval-quality"] == "scripts/evaluate_retrieval_quality_gate.py"
    assert payload["commands"]["resolve-resource-prior-sources"] == "scripts/resolve_resource_prior_sources.py"
    assert payload["commands"]["evaluate-resource-source-resolution"] == "scripts/evaluate_resource_source_resolution.py"
    assert payload["commands"]["extract-resource-prior-facts"] == "scripts/extract_resource_prior_facts.py"
    assert payload["commands"]["pipeline-gate"] == "scripts/run_pipeline_gate.py"
    assert payload["commands"]["batch-gate"] == "scripts/run_batch_pipeline_gate.py"
    assert payload["config"]["repair_templates"]["status"] == "ok"
    assert payload["config"]["repair_templates"]["path"].replace("\\", "/").endswith("configs/repair_templates.json")
    assert payload["config"]["repair_templates"]["template_count"] == 23
    assert payload["config"]["repair_templates"]["warnings"] == []
    assert payload["config"]["missing_check_registry"]["status"] == "ok"
    assert payload["config"]["missing_check_registry"]["path"].replace("\\", "/").endswith("configs/missing_check_registry.json")
    assert payload["config"]["missing_check_registry"]["recommended_key_count"] == 23
    assert payload["environment"]["module_path"].endswith("egab.py")
    assert payload["environment"]["console_command"] in {"available", "not_on_path"}
    assert payload["environment"]["console_root_match"] in {True, False, None}


def test_missing_check_registry_status_rejects_empty_and_duplicate_keys(tmp_path: Path) -> None:
    registry = tmp_path / "missing_check_registry.json"
    registry.write_text(
        json.dumps({"recommended_repair_template_keys": ["good_rounds", "", "good_rounds"]}),
        encoding="utf-8",
    )

    payload = egab.missing_check_registry_status(registry)

    assert payload["status"] == "invalid_schema"
    assert payload["recommended_key_count"] == 3
    assert "empty recommended repair template key" in payload["findings"]
    assert "duplicate recommended repair template key: good_rounds" in payload["findings"]


def test_cli_datasets_writes_dataset_suite() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        output_dir = Path(tmpdir) / "suite"

        completed = run_cli("datasets", "--output-dir", str(output_dir))

        assert completed.returncode == 0, completed.stderr
        payload = json.loads(completed.stdout)
        assert payload["status"] == "ok"
        assert Path(payload["dataset_suite_json"]).is_file()
        assert Path(payload["dataset_suite_md"]).is_file()

        suite = json.loads((output_dir / "dataset_suite.json").read_text(encoding="utf-8"))
        cards = {card["dataset_id"]: card for card in suite["datasets"]}
        assert set(cards) == {
            "internal_traces",
            "qasper",
            "scitldr",
            "litqa2",
            "autoresearchbench",
            "autosdt5k",
            "autosota_transfer",
        }
        assert cards["internal_traces"]["role"] == "project_native_trace"
        assert cards["qasper"]["role"] == "evidence_grounded_qa"
        assert cards["scitldr"]["role"] == "scientific_compression"
        assert cards["autosota_transfer"]["role"] == "downstream_transfer"


def test_cli_forwards_validate_help() -> None:
    completed = run_cli("validate", "--help")

    assert completed.returncode == 0
    assert "Validate EGAB versioned artifact contracts." in completed.stdout
    assert "--policy-ir" in completed.stdout


def test_cli_compiles_advice_without_changing_semantics(tmp_path: Path) -> None:
    raw = {
        "contract_version": "egab.prior_advice_decision.v1",
        "decision": "ADVISE",
        "gates": {
            gate: {
                "status": "PASS",
                "rationale": (
                    "The inputs exclude sibling-arm outputs."
                    if gate == "endpoint_isolation"
                    else f"The visible inputs satisfy {gate}."
                ),
                "evidence_refs": ["S001"],
            }
            for gate in [
                "task_fit",
                "evidence_independence",
                "actionability",
                "transfer_fit",
                "falsifiability",
                "opportunity_cost",
                "endpoint_isolation",
            ]
        },
        "value_assessment": {
            "upside": "HIGH",
            "downside": "LOW",
            "opportunity_cost": "LOW",
            "rationale": "The frozen comparison favors the prior test.",
        },
        "eligible_card_ids": ["C001"],
        "reason_codes": [],
        "summary": "Expose the eligible card.",
    }
    bundle = {
        "sources": [{"source_id": "S001"}],
        "cards": [{"card_id": "C001"}],
    }
    raw_path = tmp_path / "raw.json"
    bundle_path = tmp_path / "bundle.json"
    compiled_path = tmp_path / "compiled.json"
    record_path = tmp_path / "compilation.json"
    raw_path.write_text(json.dumps(raw), encoding="utf-8")
    bundle_path.write_text(json.dumps(bundle), encoding="utf-8")

    completed = run_cli(
        "prior-compile",
        str(raw_path),
        "--bundle",
        str(bundle_path),
        "--compiled-output",
        str(compiled_path),
        "--record-output",
        str(record_path),
    )

    assert completed.returncode == 0, completed.stderr
    compiled = json.loads(compiled_path.read_text(encoding="utf-8"))
    record = json.loads(record_path.read_text(encoding="utf-8"))
    assert record["status"] == "ok"
    assert record["semantics_preserved"] is True
    assert compiled["decision"] == raw["decision"]
    assert compiled["eligible_card_ids"] == raw["eligible_card_ids"]
    assert {
        gate: payload["status"] for gate, payload in compiled["gates"].items()
    } == {gate: payload["status"] for gate, payload in raw["gates"].items()}
    assert "sibling-arm" not in json.dumps(compiled)


def test_cli_forwards_safety_check() -> None:
    completed = run_cli("safety")

    assert completed.returncode == 0
    assert "Release safety check passed" in completed.stdout


def test_cli_init_creates_task_template() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_root = Path(tmpdir) / "demo-task"
        completed = run_cli(
            "init",
            str(task_root),
            "--objective",
            "Improve a synthetic benchmark.",
            "--decision",
            "Choose evidence-grounded route priors.",
            "--benchmark",
            "SyntheticBench",
            "--metric",
            "score",
            "--budget",
            "5 rounds",
            "--allowed-edit",
            "model.py",
            "--forbidden-edit",
            "evaluator.py",
        )

        assert completed.returncode == 0, completed.stderr
        payload = json.loads(completed.stdout)
        assert payload["status"] == "initialized"
        assert (task_root / "task_context.json").is_file()
        assert (task_root / "project_context.md").is_file()
        assert (task_root / "memo_for_review.md").is_file()
        task_context = json.loads((task_root / "task_context.json").read_text(encoding="utf-8"))
        assert task_context["task_objective"] == "Improve a synthetic benchmark."
        assert task_context["decision"] == "Choose evidence-grounded route priors."
        assert task_context["benchmark"] == "SyntheticBench"
        assert task_context["metric"] == "score"
        assert task_context["budget"] == "5 rounds"
    assert task_context["allowed_edits"] == ["model.py"]
    assert task_context["forbidden_edits"] == ["evaluator.py"]


def test_cli_verify_checks_policy_bundle() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_root = Path(tmpdir) / "treatment"
        write_verified_policy_bundle(task_root)

        completed = run_cli("verify", str(task_root))

        assert completed.returncode == 0, completed.stderr
        payload = json.loads(completed.stdout)
        assert payload["status"] == "ok"
        assert payload["route_cluster_count"] == 1


def test_cli_preflight_accepts_isolated_control_and_verified_treatment() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        control = root / "control"
        treatment = root / "treatment"
        control.mkdir()
        write_verified_policy_bundle(treatment)

        completed = run_cli("preflight", "--control", str(control), "--treatment", str(treatment))

        assert completed.returncode == 0, completed.stderr
        payload = json.loads(completed.stdout)
        assert payload["status"] == "ok"
        assert payload["control"]["status"] == "ok"
        assert payload["treatment"]["status"] == "ok"


def test_cli_preflight_writes_output_report() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        control = root / "control"
        treatment = root / "treatment"
        output = root / "preflight_report.json"
        control.mkdir()
        write_verified_policy_bundle(treatment)

        completed = run_cli(
            "preflight",
            "--control",
            str(control),
            "--treatment",
            str(treatment),
            "--output",
            str(output),
        )

        assert completed.returncode == 0, completed.stderr
        assert output.is_file()
        stdout_payload = json.loads(completed.stdout)
        file_payload = json.loads(output.read_text(encoding="utf-8"))
        assert stdout_payload == file_payload
        assert file_payload["status"] == "ok"
        assert file_payload["report_path"] == str(output.resolve())
        assert file_payload["command"]["control"] == str(control.resolve())
        assert file_payload["command"]["treatment"] == str(treatment.resolve())


def test_cli_preflight_rejects_control_with_egab_artifacts() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        control = root / "control"
        treatment = root / "treatment"
        write_verified_policy_bundle(control)
        write_verified_policy_bundle(treatment)

        completed = run_cli("preflight", "--control", str(control), "--treatment", str(treatment))

        assert completed.returncode == 1
        payload = json.loads(completed.stdout)
        assert payload["status"] == "failed"
        assert any("control arm must not contain EGAB artifact" in error for error in payload["errors"])
