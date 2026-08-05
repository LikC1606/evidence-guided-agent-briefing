from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

import scripts.run_fixed_prior_campaign as campaign
from scripts.collect_egab_lite_results import collect_egab_lite_results
from scripts.generate_predictive_prior_arms import generate_predictive_prior_v13_arms
from scripts.reference_class_predictive_prior import (
    compile_reference_class_predictive_prior,
)
from scripts.run_fixed_prior_agent_round import _bundle_inputs
from scripts.task_prior_contracts import atomic_write_json
from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    run_fixed_cell,
)
from test_generate_predictive_prior_arms import _headroom, _package, _reference


def _resources(tmp_path: Path) -> FixedPriorCampaignResources:
    workspace = tmp_path / "workspace-seed"
    bundle = tmp_path / "bundle"
    workspace.mkdir()
    bundle.mkdir()
    (workspace / "program.md").write_text("# fixture\n", encoding="utf-8")
    (workspace / "task_contract.json").write_text(
        json.dumps(
            {
                "task_id": "fixture-task",
                "metric_key": "rmse",
                "primary_metrics": ["rmse"],
                "round_budget": 2,
            }
        ),
        encoding="utf-8",
    )
    (workspace / "method.py").write_text("VALUE = 1\n", encoding="utf-8")
    return FixedPriorCampaignResources(
        campaign_root=tmp_path / "campaign",
        workspace_seed=workspace,
        arm_bundle=bundle,
        codex_binary=Path("codex"),
        execution_codex_home=tmp_path / "codex-home",
        python=Path(sys.executable),
        deepscientist_src=tmp_path / "DeepScientist" / "src",
        deepscientist_home_root=tmp_path / "ds-homes",
        deepscientist_home_template=tmp_path / "ds-template",
        autoresearch_root=tmp_path / "autoresearch",
        remote_experiment_root="/workspace/air/egab_runs/fixed-v3",
    )


def _cell() -> FixedPriorCell:
    return FixedPriorCell(
        cell_id="fixture-fixed-literature-seed7",
        task_id="fixture-task",
        framework="autoresearch",
        arm="LITERATURE_PRIOR",
        seed=7,
        rounds=2,
        phase="smoke",
        allowed_edit_surface=("method.py",),
        metric_key="rmse",
        baseline_metric=5.0,
        evaluator_sha256="a" * 64,
        counted=False,
    )


def _agent(job):
    workspace = job.workspace
    (workspace / "method.py").write_text(
        f"VALUE = {job.round_index + 1}\n", encoding="utf-8"
    )
    payloads = {
        "evidence_packet.json": {"round": 0},
        "task_start_prior.json": {"prior_timing": "task_start_frozen"},
        "public_feedback.json": {"incumbent_public_metric": 4.5},
        "public_history.json": {"entries": [{"round": job.round_index}]},
        "scientific_hypothesis.json": {"hypothesis_id": f"H{job.round_index}"},
        "evidence_use_trace.json": {"prior_decision": "used"},
        "implementation_trace.json": {"mechanism_preserved": True},
        "public_validation_metrics.json": {"rmse": 4.5 - job.round_index},
        "fixed_prior_agent_round_status.json": {"status": "ok"},
    }
    for name, payload in payloads.items():
        (workspace / name).write_text(json.dumps(payload), encoding="utf-8")
    (workspace / ".egab_fixed_prior_proposal_prompt.txt").write_text(
        f"round {job.round_index} prompt\n", encoding="utf-8"
    )
    (workspace / ".egab_fixed_prior_implementation_prompt.txt").write_text(
        f"round {job.round_index} implementation\n", encoding="utf-8"
    )
    (workspace / "round_ledger.md").write_text("fixture\n", encoding="utf-8")
    candidate = workspace / "candidate_edit_surface"
    candidate.mkdir()
    (candidate / "method.py").write_text(
        f"VALUE = {job.round_index + 1}\n", encoding="utf-8"
    )
    return {
        "status": "ok",
        "model_invocations": 2,
        "metric_blind_repair_attempted": False,
        "evidence_packet_sha256": "b" * 64,
        "task_start_prior_sha256": "c" * 64,
        "startup_seed": None,
        "startup_draw_sha256": None,
        "startup_prior_context_sha256": "f" * 64,
        "startup_sampled_true_ids": [],
        "startup_sampled_false_ids": [],
        "prior_conditioning_mode": "continuous_expected_utility",
        "factor_text_sha256": "d" * 64,
        "prompt_sha256": "e" * 64,
    }


def _evaluate(plan):
    value = 5.0 - plan.round_index
    return {
        "status": "ok",
        "metric_key": plan.metric_key,
        "metric_value": value,
        "metrics": {
            plan.metric_key: value,
            "evaluator_sha256": plan.evaluator_sha256,
        },
        "evaluator_sha256": plan.evaluator_sha256,
    }


def test_fixed_campaign_freezes_one_prior_identity_across_rounds(tmp_path: Path) -> None:
    resources = _resources(tmp_path)
    assert resources.metric_blind_repair_budget == 0
    cell = _cell()

    result = run_fixed_cell(cell, resources, agent=_agent, evaluate=_evaluate)

    assert result["status"] == "complete"
    assert result["completed_rounds"] == [1, 2]
    root = next(resources.campaign_root.glob("cell-*"))
    manifests = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted((root / "rounds").glob("*/round_manifest.json"))
    ]
    assert len(manifests) == 2
    assert [
        path.read_text(encoding="utf-8")
        for path in sorted(
            (root / "rounds").glob("*/.egab_fixed_prior_proposal_prompt.txt")
        )
    ] == ["round 1 prompt\n", "round 2 prompt\n"]
    assert {manifest["startup_seed"] for manifest in manifests} == {None}
    assert {manifest["startup_draw_sha256"] for manifest in manifests} == {None}
    assert {manifest["startup_prior_context_sha256"] for manifest in manifests} == {
        "f" * 64
    }
    assert {manifest["prior_conditioning_mode"] for manifest in manifests} == {
        "continuous_expected_utility"
    }
    assert {manifest["evidence_packet_sha256"] for manifest in manifests} == {"b" * 64}
    assert {manifest["task_start_prior_sha256"] for manifest in manifests} == {"c" * 64}
    assert {manifest["factor_text_sha256"] for manifest in manifests} == {"d" * 64}
    assert len({manifest["runner_code_sha256"] for manifest in manifests}) == 1
    assert len({manifest["campaign_code_sha256"] for manifest in manifests}) == 1
    assert all(len(manifest["campaign_code_sha256"]) == 64 for manifest in manifests)
    assert len({manifest["prompt_template_sha256"] for manifest in manifests}) == 1
    assert len({manifest["environment_contract_sha256"] for manifest in manifests}) == 1
    assert all(manifest["online_prior_update"] is False for manifest in manifests)
    assert all(manifest["proposal_space"] == "open" for manifest in manifests)
    assert {manifest["replicate_id"] for manifest in manifests} == {7}
    assert all(manifest["model_sampling_seed"] is None for manifest in manifests)
    assert not list((root / "rounds").glob("*/prior_action_rationale.json"))
    assert not list((root / "rounds").glob("*/startup_prior_draw.json"))
    assert [
        path.read_text(encoding="utf-8")
        for path in sorted(
            (root / "rounds").glob("*/candidate_edit_surface/method.py")
        )
    ] == ["VALUE = 2\n", "VALUE = 3\n"]


def test_confirmatory_campaign_rejects_repair_augmented_budget(
    tmp_path: Path,
) -> None:
    base_resources = _resources(tmp_path)
    resources = FixedPriorCampaignResources(
        **{**base_resources.__dict__, "metric_blind_repair_budget": 1}
    )
    base_cell = _cell()
    cell = FixedPriorCell(**{**base_cell.__dict__, "phase": "confirmatory"})

    with pytest.raises(ValueError, match="require metric-blind repair budget zero"):
        campaign._validate_cell(cell, resources)


def test_campaign_rejects_counted_nonconfirmatory_cell(tmp_path: Path) -> None:
    resources = _resources(tmp_path)
    base = _cell()
    cell = FixedPriorCell(**{**base.__dict__, "counted": True})

    with pytest.raises(ValueError, match="counted.*confirmatory"):
        campaign._validate_cell(cell, resources)


def test_collects_complete_multiround_cells_for_lite_analysis(tmp_path: Path) -> None:
    resources = _resources(tmp_path)
    for replicate in (1, 2):
        for arm in ("NATIVE", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "LITERATURE_PRIOR"):
            base = _cell()
            cell = FixedPriorCell(
                **{
                    **base.__dict__,
                    "cell_id": f"fixture-{replicate}-{arm.lower()}",
                    "arm": arm,
                    "seed": replicate,
                }
            )
            assert run_fixed_cell(
                cell, resources, agent=_agent, evaluate=_evaluate
            )["status"] == "complete"

    with pytest.raises(ValueError, match="uncounted EGAB-Lite cell"):
        collect_egab_lite_results(
            [resources.campaign_root], metric_key="rmse"
        )
    result = collect_egab_lite_results(
        [resources.campaign_root],
        metric_key="rmse",
        require_counted=False,
    )

    assert result["contract_version"] == "egab.egab_lite_result_collection.v1"
    assert result["cell_count"] == 8
    assert result["discovered_cell_count"] == 8
    assert result["excluded_cell_count"] == 0
    assert result["row_count"] == 16
    assert {row["arm"] for row in result["rows"]} == {
        "NATIVE",
        "EVIDENCE_ONLY",
        "UNIFORM_PRIOR",
        "LITERATURE_PRIOR",
    }
    assert {row["round"] for row in result["rows"]} == {1, 2}
    assert {row["model_invocations"] for row in result["rows"]} == {2}
    assert not any(
        row["metric_blind_repair_attempted"] for row in result["rows"]
    )
    assert not any(row["counted"] for row in result["rows"])


def test_collector_rejects_counted_development_manifest(tmp_path: Path) -> None:
    resources = _resources(tmp_path)
    cell = _cell()
    assert run_fixed_cell(
        cell, resources, agent=_agent, evaluate=_evaluate
    )["status"] == "complete"
    cell_root = next(resources.campaign_root.glob("cell-*"))
    manifest_path = cell_root / "cell_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["cell"]["counted"] = True
    atomic_write_json(manifest_path, manifest)

    with pytest.raises(ValueError, match="not confirmatory"):
        collect_egab_lite_results(
            [resources.campaign_root], metric_key="rmse"
        )


def test_fixed_campaign_accepts_v13_bundle_and_freezes_predictive_identity(
    tmp_path: Path,
) -> None:
    package, evidence = _package(tmp_path / "predictive-package")
    reference = _reference(evidence)
    compiled = compile_reference_class_predictive_prior(reference)
    bundles = tmp_path / "predictive-arms"
    generate_predictive_prior_v13_arms(
        package_root=package,
        reference_cases=reference,
        compiled_prior=compiled,
        headroom_audit=_headroom(),
        output_root=bundles,
    )
    base_resources = _resources(tmp_path)
    resources = FixedPriorCampaignResources(
        **{
            **base_resources.__dict__,
            "arm_bundle": bundles / "LITERATURE_PRIOR",
        }
    )
    seen_contracts: list[str] = []

    def predictive_agent(job):
        manifest, packet, prior = _bundle_inputs(job)
        seen_contracts.append(str(manifest["contract_version"]))
        assert packet is not None
        assert prior is not None
        report = _agent(job)
        (job.workspace / "evidence_packet.json").write_text(
            json.dumps(packet), encoding="utf-8"
        )
        (job.workspace / "task_start_prior.json").write_text(
            json.dumps(prior), encoding="utf-8"
        )
        report.update(
            {
                "evidence_packet_sha256": manifest["evidence_packet_sha256"],
                "task_start_prior_sha256": manifest["predictive_prior_sha256"],
                "startup_prior_context_sha256": manifest[
                    "predictive_prior_sha256"
                ],
                "factor_text_sha256": manifest["factor_text_sha256"],
                "prior_conditioning_mode": "reference_class_predictive",
            }
        )
        return report

    result = run_fixed_cell(
        _cell(), resources, agent=predictive_agent, evaluate=_evaluate
    )

    assert result["status"] == "complete"
    assert seen_contracts == ["egab.predictive_prior_arm.v1"] * 2
    root = next(resources.campaign_root.glob("cell-*"))
    manifests = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted((root / "rounds").glob("*/round_manifest.json"))
    ]
    assert {row["prior_conditioning_mode"] for row in manifests} == {
        "reference_class_predictive"
    }
    assert {row["task_start_prior_sha256"] for row in manifests} == {
        manifests[0]["task_start_prior_sha256"]
    }


def test_fixed_campaign_applies_cooldown_between_rounds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    resources = FixedPriorCampaignResources(
        **{**_resources(tmp_path).__dict__, "round_cooldown_seconds": 3.5}
    )
    sleeps: list[float] = []
    monkeypatch.setattr(campaign.time, "sleep", sleeps.append)

    result = run_fixed_cell(_cell(), resources, agent=_agent, evaluate=_evaluate)

    assert result["status"] == "complete"
    assert sleeps == [3.5]


def test_fixed_startup_seed_is_matched_across_arms_but_not_blocks() -> None:
    first = campaign.fixed_startup_seed("task", "deepscientist", 1)

    assert first == campaign.fixed_startup_seed("task", "deepscientist", 1)
    assert first != campaign.fixed_startup_seed("task", "deepscientist", 2)
    assert first != campaign.fixed_startup_seed("task", "autoresearch", 1)


def test_environment_contract_ignores_runtime_managed_project_trust(
    tmp_path: Path,
) -> None:
    config = tmp_path / "config.toml"
    config.write_text(
        'model = "gpt-5.6-terra"\n'
        'model_reasoning_effort = "medium"\n'
        '[features]\n'
        'shell_tool = true\n'
        '[projects."d:/first"]\n'
        'trust_level = "trusted"\n',
        encoding="utf-8",
    )
    first = campaign._execution_codex_config_sha256(config)
    config.write_text(
        'model = "gpt-5.6-terra"\n'
        'model_reasoning_effort = "medium"\n'
        '[features]\n'
        'shell_tool = true\n'
        '[projects."d:/second"]\n'
        'trust_level = "trusted"\n',
        encoding="utf-8",
    )

    assert first == campaign._execution_codex_config_sha256(config)


def test_fixed_campaign_rejects_round_budget_mismatch(tmp_path: Path) -> None:
    resources = _resources(tmp_path)
    cell = FixedPriorCell(**{**_cell().__dict__, "rounds": 1})

    with pytest.raises(ValueError, match="round budget"):
        run_fixed_cell(cell, resources, agent=_agent, evaluate=_evaluate)


def test_fixed_campaign_reuses_one_deepscientist_quest_across_rounds(
    tmp_path: Path,
) -> None:
    resources = _resources(tmp_path)
    base = _cell()
    cell = FixedPriorCell(
        **{
            **base.__dict__,
            "framework": "deepscientist",
        }
    )
    identities: list[tuple[Path | None, str | None]] = []

    def record_agent(job):
        identities.append((job.deepscientist_home, job.quest_id))
        return _agent(job)

    result = run_fixed_cell(cell, resources, agent=record_agent, evaluate=_evaluate)

    assert result["status"] == "complete"
    assert len(identities) == 2
    assert len(set(identities)) == 1


def test_confirmatory_evaluation_uses_hidden_only_on_final_round(
    tmp_path: Path,
) -> None:
    resources = _resources(tmp_path)
    cell = FixedPriorCell(**{**_cell().__dict__, "phase": "confirmatory"})
    root = tmp_path / "cell"
    workspace = tmp_path / "workspace"

    first = campaign._evaluation_plan(cell, resources, root, workspace, 1)
    final = campaign._evaluation_plan(cell, resources, root, workspace, 2)

    assert first.phase == "development"
    assert final.phase == "confirmatory"


def test_controller_public_validation_returns_remote_owner_metrics(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    resources = FixedPriorCampaignResources(
        **{**_resources(tmp_path).__dict__, "controller_public_validation": True}
    )
    cell = _cell()
    captured = {}

    def fake_remote(plan, *, timeout, reuse_workspace):
        captured["plan"] = plan
        captured["timeout"] = timeout
        captured["reuse_workspace"] = reuse_workspace
        return {
            "status": "ok",
            "metrics": {
                "rmse": 3.25,
                "evaluator_sha256": cell.evaluator_sha256,
            },
        }

    monkeypatch.setattr(campaign, "run_remote_round", fake_remote)
    invoke = campaign._controller_public_validation_invoker(
        cell, resources, tmp_path / "cell", 1
    )

    result = invoke(
        ["ignored"],
        cwd=resources.workspace_seed,
        env={"DS_TARGET_PASSWORD": "must-not-be-forwarded"},
        timeout=240,
        stage="public-validation",
    )

    assert result.return_code == 0
    assert json.loads(result.stdout)["rmse"] == 3.25
    assert captured["plan"].phase == "development"
    assert captured["timeout"] == resources.remote_timeout_seconds
    assert captured["reuse_workspace"] is False


def test_remote_job_ids_are_isolated_between_campaign_instances(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _resources(tmp_path)
    first = FixedPriorCampaignResources(
        **{**base.__dict__, "remote_job_namespace": "pilot-a"}
    )
    second = FixedPriorCampaignResources(
        **{**base.__dict__, "remote_job_namespace": "pilot-b"}
    )
    cell = _cell()
    captured = []

    def fake_remote(plan, *, timeout, reuse_workspace):
        del timeout, reuse_workspace
        captured.append(plan.job_id)
        return {
            "status": "ok",
            "metrics": {
                "rmse": 3.25,
                "evaluator_sha256": cell.evaluator_sha256,
            },
        }

    monkeypatch.setattr(campaign, "run_remote_round", fake_remote)
    for resources in (first, second):
        invoke = campaign._controller_public_validation_invoker(
            cell, resources, tmp_path / "cell", 1
        )
        invoke(
            ["ignored"],
            cwd=resources.workspace_seed,
            env={},
            timeout=90,
            stage="public-validation",
        )

    first_evaluation = campaign._evaluation_plan(
        cell, first, tmp_path / "cell", first.workspace_seed, 1
    )
    second_evaluation = campaign._evaluation_plan(
        cell, second, tmp_path / "cell", second.workspace_seed, 1
    )
    assert captured[0] != captured[1]
    assert first_evaluation.cell_id != second_evaluation.cell_id


def test_controller_public_validation_rejects_evaluator_hash_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    resources = _resources(tmp_path)
    cell = _cell()

    monkeypatch.setattr(
        campaign,
        "run_remote_round",
        lambda *args, **kwargs: {
            "status": "ok",
            "metrics": {"rmse": 3.25, "evaluator_sha256": "b" * 64},
        },
    )
    invoke = campaign._controller_public_validation_invoker(
        cell, resources, tmp_path / "cell", 1
    )

    with pytest.raises(ValueError, match="evaluator hash mismatch"):
        invoke(
            ["ignored"],
            cwd=resources.workspace_seed,
            env={},
            timeout=90,
            stage="public-validation",
        )
