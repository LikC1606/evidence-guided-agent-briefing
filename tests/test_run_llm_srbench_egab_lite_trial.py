from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.run_llm_srbench_egab_lite_trial import (
    MODEL,
    REASONING_EFFORT,
    prepare_anonymous_workspace,
    run_trial,
    verify_arm_bundle,
)


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, sort_keys=True) + "\n", encoding="utf-8")


def _sha256(path: Path) -> str:
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest()


def _arm_fixture(root: Path, arm: str, task_id: str = "anonymous-physics-v1") -> Path:
    arm_root = root / arm
    arm_root.mkdir(parents=True)
    evidence = arm != "NATIVE"
    prior = arm in {"UNIFORM_PRIOR", "LITERATURE_PRIOR"}
    if evidence:
        _write_json(arm_root / "evidence_store.json", {})
        _write_json(arm_root / "evidence_packet.json", {})
        _write_json(arm_root / "source_bundle_binding.json", {})
    if prior:
        _write_json(arm_root / "task_start_prior.json", {})
    files = [
        {
            "path": path.relative_to(arm_root).as_posix(),
            "bytes": path.stat().st_size,
            "sha256": _sha256(path),
        }
        for path in sorted(arm_root.rglob("*"))
        if path.is_file()
    ]
    role = {
        "NATIVE": "native_agent_reference",
        "EVIDENCE_ONLY": "raw_evidence_control",
        "UNIFORM_PRIOR": "neutral_property_prior_control",
        "LITERATURE_PRIOR": "reference_class_probability_treatment",
    }[arm]
    components = {
        "raw_evidence": evidence,
        "property_semantics": prior,
        "probability": arm == "LITERATURE_PRIOR",
    }
    manifest = {
        "contract_version": "egab.predictive_prior_arm.lite.v1",
        "arm": arm,
        "task_id": task_id,
        "proposal_space": "open",
        "prior_timing": "task_start_frozen" if prior else "none",
        "online_prior_update": False,
        "evidence_enabled": evidence,
        "prior_enabled": prior,
        "probability_mode": (
            "uniform"
            if arm == "UNIFORM_PRIOR"
            else "literature"
            if arm == "LITERATURE_PRIOR"
            else "none"
        ),
        "model_calls_per_round": 2,
        "prompt_profile": "egab_lite_open_property_prior",
        "scientific_hypothesis_contract": "egab.scientific_hypothesis.v2",
        "evidence_packet_sha256": "a" * 64 if evidence else None,
        "property_text_sha256": "b" * 64 if prior else None,
        "compiled_prior_sha256": "c" * 64,
        "reference_cases_sha256": "d" * 64,
        "calibration_report_sha256": "e" * 64,
        "controller_reference_case_count": 3,
        "controller_source_cluster_count": 3,
        "evidence_store_sha256": "f" * 64,
        "evidence_store_file_count": 3 if evidence else 0,
        "evidence_store_bytes": 9 if evidence else 0,
        "full_evidence_store": evidence,
        "control_role": role,
        "intervention_components": components,
        "agent_evidence_bytes": 9 if evidence else 0,
        "agent_prior_bytes": 3 if prior else 0,
        "independent_model_calls": True,
        "paired_model_seeds": False,
        "common_random_numbers": False,
        "files": files,
    }
    _write_json(arm_root / "arm_manifest.json", manifest)
    return arm_root


def _snapshot(root: Path) -> Path:
    snapshot = root / "snapshot"
    agent = snapshot / "agent_seed"
    owner = snapshot / "owner_eval"
    agent.mkdir(parents=True)
    owner.mkdir()
    _write_json(
        agent / "task.json",
        {
            "contract_version": "old",
            "task_id": "real-II.36.38_1_0",
            "benchmark_problem_name": "II.36.38_1_0",
            "benchmark_subset": "LSR-Transform",
            "output_symbol": "H",
            "input_symbols": ["f", "mom"],
            "symbols": ["H", "f", "mom"],
            "symbol_descriptions": ["field", "coefficient", "momentum"],
            "symbol_properties": ["O", "V", "V"],
            "train_rows": 4,
            "input_count": 2,
            "target_expression_available": False,
        },
    )
    _write_json(
        agent / "task_contract.json",
        {
            "contract_version": "old",
            "task_id": "real-II.36.38_1_0",
            "benchmark": "LLM-SRBench",
            "source_commit": "a" * 40,
            "dataset_revision": "b" * 40,
            "allowed_edit_surface": ["solution.py"],
            "proposal_space": "open_equation_program",
            "primary_metric": "nmse",
            "primary_metric_direction": "decrease",
            "round_budget": 2,
        },
    )
    (agent / "program.md").write_text("II.36.38_1_0 old program\n", encoding="utf-8")
    (agent / "solution.py").write_text(
        "import numpy as np\n\ndef predict(X):\n    return np.zeros(len(X))\n",
        encoding="utf-8",
    )
    (agent / "train_data.npz").write_bytes(b"fixture-binary")
    (agent / "feedback_history.json").write_text("[]\n", encoding="utf-8")
    (agent / "round_ledger.md").write_text("# Round 0\n", encoding="utf-8")
    _write_json(agent / "run_contract.json", {"task_id": "real-II.36.38_1_0"})
    starter = _sha256(agent / "solution.py")
    _write_json(
        snapshot / "build_manifest.json",
        {
            "task_id": "real-II.36.38_1_0",
            "problem_name": "II.36.38_1_0",
            "starter_sha256": starter,
        },
    )
    return snapshot


def test_prepares_anonymous_literature_workspace(tmp_path: Path) -> None:
    snapshot = _snapshot(tmp_path)
    arm = _arm_fixture(tmp_path / "arms", "LITERATURE_PRIOR")
    workspace = tmp_path / "workspace"

    report = prepare_anonymous_workspace(
        snapshot=snapshot,
        arm_root=arm,
        workspace=workspace,
        arm="LITERATURE_PRIOR",
    )

    assert report["agent_identity_anonymized"] is True
    assert report["task_id"] == "anonymous-physics-v1"
    assert (workspace / "egab_prior" / "task_start_prior.json").is_file()
    assert not (workspace / "egab_prior" / "arm_manifest.json").exists()
    text = b"\n".join(
        path.read_bytes()
        for path in workspace.rglob("*")
        if path.is_file() and path.suffix in {".json", ".md", ".py"}
    )
    assert b"II.36.38_1_0" not in text
    assert b"LLM-SRBench" not in text


def test_anonymous_workspace_preserves_future_support_objective(tmp_path: Path) -> None:
    snapshot = _snapshot(tmp_path)
    task_path = snapshot / "agent_seed" / "task.json"
    task = json.loads(task_path.read_text())
    task.update(
        {
            "evaluation_regime": "future_support_extrapolation",
            "ordering_input": "f",
            "required_validation_kind": "support_edge",
        }
    )
    _write_json(task_path, task)
    contract_path = snapshot / "agent_seed" / "task_contract.json"
    contract = json.loads(contract_path.read_text())
    contract.update(
        {
            "evaluation_regime": "future_support_extrapolation",
            "ordering_input": "f",
            "required_validation_kind": "support_edge",
        }
    )
    _write_json(contract_path, contract)
    arm = _arm_fixture(tmp_path / "arms", "NATIVE")
    workspace = tmp_path / "workspace"

    prepare_anonymous_workspace(
        snapshot=snapshot,
        arm_root=arm,
        workspace=workspace,
        arm="NATIVE",
    )

    anonymous_contract = json.loads((workspace / "task_contract.json").read_text())
    program = (workspace / "program.md").read_text()
    assert anonymous_contract["evaluation_regime"] == "future_support_extrapolation"
    assert anonymous_contract["required_validation_kind"] == "support_edge"
    assert "earliest 80 percent" in program
    assert 'validation_kind="support_edge"' in program


def test_rejects_problem_identity_in_agent_workspace_path(tmp_path: Path) -> None:
    snapshot = _snapshot(tmp_path)
    arm = _arm_fixture(tmp_path / "arms", "NATIVE")

    with pytest.raises(ValueError, match="identity appears in the agent workspace path"):
        prepare_anonymous_workspace(
            snapshot=snapshot,
            arm_root=arm,
            workspace=tmp_path / "II.36.38_1_0-results" / "workspace",
            arm="NATIVE",
        )


def test_native_workspace_has_no_prior_mount(tmp_path: Path) -> None:
    snapshot = _snapshot(tmp_path)
    arm = _arm_fixture(tmp_path / "arms", "NATIVE")
    workspace = tmp_path / "workspace"

    prepare_anonymous_workspace(
        snapshot=snapshot, arm_root=arm, workspace=workspace, arm="NATIVE"
    )

    assert not (workspace / "egab_prior").exists()


def test_arm_verifier_rejects_tampering(tmp_path: Path) -> None:
    arm = _arm_fixture(tmp_path / "arms", "LITERATURE_PRIOR")
    (arm / "task_start_prior.json").write_text("tampered\n", encoding="utf-8")

    try:
        verify_arm_bundle(arm, "LITERATURE_PRIOR")
    except ValueError as exc:
        assert "hash mismatch" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("tampered arm was accepted")


def test_two_round_trial_never_returns_hidden_shadow_to_agent(tmp_path: Path) -> None:
    snapshot = _snapshot(tmp_path)
    arms = tmp_path / "arms"
    _arm_fixture(arms, "LITERATURE_PRIOR")
    histories: list[list[dict]] = []
    round_contracts: list[dict] = []

    def fake_agent(job):
        histories.append(
            json.loads((job.workspace / "feedback_history.json").read_text())
        )
        contract = json.loads((job.workspace / "run_contract.json").read_text())
        round_contracts.append(contract)
        (job.workspace / "solution.py").write_text(
            "import numpy as np\n\ndef predict(X):\n    return np.ones(len(X))\n",
            encoding="utf-8",
        )
        (job.workspace / "round_ledger.md").write_text(
            f"# Round {job.round_index}\n", encoding="utf-8"
        )
        _write_json(
            job.workspace / "prior_use_trace.json",
            {
                "contract_version": "egab.prior_use_trace.v2",
                "task_id": job.task_id,
                "arm": "BLINDED",
                "round": job.round_index,
                "artifact_bundle_sha256": contract["artifact_bundle_sha256"],
                "prior_read": True,
                "initial_route_id": "open-equation",
                "decision": "modified",
                "evidence_ids_used": ["RAW001"],
                "deviation_reason": None,
                "route_switch_after_feedback": job.round_index > 1,
            },
        )
        _write_json(
            job.workspace / "scientific_hypothesis.json",
            {"round": job.round_index, "hypothesis_id": f"H{job.round_index}"},
        )
        return {"status": "ok"}

    calls = 0
    freeze = tmp_path / "CAMPAIGN_FREEZE.json"
    _write_json(
        freeze,
        {
            "status": "frozen_before_any_confirmatory_agent_call",
            "target_outcomes_seen": False,
            "treatment_outputs_seen": False,
        },
    )

    def fake_owner(*, output, phase, **kwargs):
        nonlocal calls
        calls += 1
        value = {1: 0.2, 2: 0.01, 3: 0.005}[calls]
        report = {"status": "ok", "phase": phase, "metrics": {"nmse": value}}
        _write_json(output, report)
        return report

    report = run_trial(
        run_root=tmp_path / "run",
        snapshot=snapshot,
        arms_root=arms,
        arm="LITERATURE_PRIOR",
        replicate_id="r01",
        codex_binary=Path("codex.exe"),
        execution_codex_home=tmp_path / "codex-home",
        python=Path("python.exe"),
        deepscientist_src=tmp_path / "deepscientist",
        deepscientist_home_template=tmp_path / "template",
        deepscientist_home_root=tmp_path / "homes",
        round_budget=2,
        protocol_phase="confirmatory",
        campaign_freeze=freeze,
        agent_runner=fake_agent,
        owner_runner=fake_owner,
    )

    assert MODEL == "gpt-5.6-terra"
    assert REASONING_EFFORT == "medium"
    assert report["status"] == "complete"
    assert report["protocol_phase"] == "confirmatory"
    assert report["counted"] is True
    assert report["paper_endpoint_counted"] is True
    assert report["paper_protocol_eligible"] is True
    assert report["campaign_freeze_sha256"] == _sha256(freeze)
    assert report["hidden_feedback_revealed_to_agent"] is False
    assert histories[0] == []
    assert histories[1][0]["metrics"]["nmse"] == 0.2
    assert histories[1][0]["task_id"] == "anonymous-physics-v1"
    assert report["round1_hidden_endpoint"]["metrics"]["nmse"] == 0.01
    assert report["round1_hidden_endpoint"]["revealed_to_agent"] is False
    assert report["final_hidden_endpoint"]["metrics"]["nmse"] == 0.005
    assert report["exploratory_command_budget"] == 1
    assert report["repair_command_budget"] == 1
    assert report["successful_method_binding_required"] is True
    assert all(contract["exploratory_command_budget"] == 1 for contract in round_contracts)
    assert all(contract["repair_command_budget"] == 1 for contract in round_contracts)
    assert all(
        contract["repair_scope"] == "correct_failed_command_only"
        and contract["scientific_hypothesis_change_during_repair"] is False
        and contract["successful_method_binding_required"] is True
        for contract in round_contracts
    )
    trial = tmp_path / "run" / "trials" / report["trial_id"]
    round1_hypothesis = json.loads(
        (trial / "turns" / "round-001" / "agent" / "scientific_hypothesis.json").read_text()
    )
    round2_hypothesis = json.loads(
        (trial / "turns" / "round-002" / "agent" / "scientific_hypothesis.json").read_text()
    )
    assert round1_hypothesis["round"] == 1
    assert round2_hypothesis["round"] == 2


def test_confirmatory_trial_rejects_one_round_or_missing_owner(tmp_path: Path) -> None:
    snapshot = _snapshot(tmp_path)
    arms = tmp_path / "arms"
    _arm_fixture(arms, "NATIVE")
    freeze = tmp_path / "CAMPAIGN_FREEZE.json"
    _write_json(
        freeze,
        {
            "status": "frozen_before_any_confirmatory_agent_call",
            "target_outcomes_seen": False,
            "treatment_outputs_seen": False,
        },
    )
    common = {
        "run_root": tmp_path / "run",
        "snapshot": snapshot,
        "arms_root": arms,
        "arm": "NATIVE",
        "replicate_id": "formal-r01",
        "codex_binary": Path("codex.exe"),
        "execution_codex_home": tmp_path / "codex-home",
        "python": Path("python.exe"),
        "deepscientist_src": tmp_path / "deepscientist",
        "deepscientist_home_template": tmp_path / "template",
        "deepscientist_home_root": tmp_path / "homes",
        "protocol_phase": "confirmatory",
        "campaign_freeze": freeze,
    }

    try:
        run_trial(**common, round_budget=1)
    except ValueError as exc:
        assert "require two rounds and owner evaluation" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("one-round confirmatory cell was accepted")

    try:
        run_trial(**common, round_budget=2, evaluate_owner=False)
    except ValueError as exc:
        assert "owner-free action audit" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("owner-free confirmatory cell was accepted")


def test_confirmatory_trial_requires_clean_campaign_freeze(tmp_path: Path) -> None:
    snapshot = _snapshot(tmp_path)
    arms = tmp_path / "arms"
    _arm_fixture(arms, "NATIVE")
    common = {
        "run_root": tmp_path / "run",
        "snapshot": snapshot,
        "arms_root": arms,
        "arm": "NATIVE",
        "replicate_id": "formal-r01",
        "codex_binary": Path("codex.exe"),
        "execution_codex_home": tmp_path / "codex-home",
        "python": Path("python.exe"),
        "deepscientist_src": tmp_path / "deepscientist",
        "deepscientist_home_template": tmp_path / "template",
        "deepscientist_home_root": tmp_path / "homes",
        "protocol_phase": "confirmatory",
        "round_budget": 2,
    }

    try:
        run_trial(**common)
    except ValueError as exc:
        assert "require a campaign freeze" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("confirmatory cell without a freeze was accepted")

    freeze = tmp_path / "CAMPAIGN_FREEZE.json"
    _write_json(
        freeze,
        {
            "status": "frozen_before_any_confirmatory_agent_call",
            "target_outcomes_seen": True,
            "treatment_outputs_seen": False,
        },
    )
    try:
        run_trial(**common, campaign_freeze=freeze)
    except ValueError as exc:
        assert "seen current-task outcomes" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("contaminated confirmatory freeze was accepted")

    _write_json(
        freeze,
        {
            "status": "frozen_before_confirmatory_block_execution",
            "prior_task_outcomes_seen": True,
            "current_task_outcomes_seen": False,
            "current_task_treatment_outputs_seen": False,
        },
    )

    def fake_agent(job):
        return {"status": "failed", "errors": ["fixture-stop"]}

    report = run_trial(**common, campaign_freeze=freeze, agent_runner=fake_agent)
    assert report["campaign_freeze_sha256"] == _sha256(freeze)
    assert report["status"] == "failed"


def test_trial_forwards_autoresearch_framework_and_checkout(tmp_path: Path) -> None:
    snapshot = _snapshot(tmp_path)
    arms = tmp_path / "arms"
    _arm_fixture(arms, "NATIVE")
    checkout = tmp_path / "autoresearch"
    checkout.mkdir()
    jobs = []

    def fake_agent(job):
        jobs.append(job)
        return {"status": "ok"}

    report = run_trial(
        run_root=tmp_path / "run",
        snapshot=snapshot,
        arms_root=arms,
        arm="NATIVE",
        replicate_id="ar-dev-r01",
        codex_binary=Path("codex.exe"),
        execution_codex_home=tmp_path / "codex-home",
        python=Path("python.exe"),
        deepscientist_src=tmp_path / "deepscientist",
        deepscientist_home_template=tmp_path / "template",
        deepscientist_home_root=tmp_path / "homes",
        framework="autoresearch",
        autoresearch_root=checkout,
        round_budget=1,
        evaluate_owner=False,
        agent_runner=fake_agent,
    )

    assert report["framework"] == "autoresearch"
    assert report["status"] == "legacy_mechanism_trace_complete"
    assert len(jobs) == 1
    assert jobs[0].framework == "autoresearch"
    assert jobs[0].autoresearch_root == checkout


def test_owner_free_legacy_runner_does_not_claim_open_action_audit(
    tmp_path: Path,
) -> None:
    snapshot = _snapshot(tmp_path)
    arms = tmp_path / "arms"
    _arm_fixture(arms, "UNIFORM_PRIOR")

    def fake_agent(job):
        contract = json.loads((job.workspace / "run_contract.json").read_text())
        (job.workspace / "round_ledger.md").write_text(
            "# Legacy mechanism diagnostic\n", encoding="utf-8"
        )
        _write_json(
            job.workspace / "prior_use_trace.json",
            {
                "contract_version": "egab.prior_use_trace.v2",
                "task_id": job.task_id,
                "arm": "BLINDED",
                "round": job.round_index,
                "artifact_bundle_sha256": contract["artifact_bundle_sha256"],
                "prior_read": True,
                "initial_route_id": "open-equation",
                "decision": "adopted",
                "evidence_ids_used": [],
                "deviation_reason": None,
                "route_switch_after_feedback": False,
            },
        )
        return {"status": "ok"}

    report = run_trial(
        run_root=tmp_path / "run",
        snapshot=snapshot,
        arms_root=arms,
        arm="UNIFORM_PRIOR",
        replicate_id="audit-r01",
        codex_binary=Path("codex.exe"),
        execution_codex_home=tmp_path / "codex-home",
        python=Path("python.exe"),
        deepscientist_src=tmp_path / "deepscientist",
        deepscientist_home_template=tmp_path / "template",
        deepscientist_home_root=tmp_path / "homes",
        round_budget=1,
        evaluate_owner=False,
        agent_runner=fake_agent,
    )

    assert report["status"] == "legacy_mechanism_trace_complete"
    assert report["mechanism_trace_contract"] == "egab.prior_use_trace.v2"
    assert report["strict_open_action_shift_measured"] is False
    assert report["paper_protocol_eligible"] is False
    assert report["turns"][0]["owner_status"] == "not_called"
