from __future__ import annotations

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from scripts.prior_protocol import read_json, sha256_file
from scripts.run_prior_vectorization_autoresearch import (
    ARMS,
    SequenceProposalProvider,
    arm_order,
    order_balance_report,
    parse_args,
    run_experiment,
    ProposalResult,
    recoverable_transport_error,
    validate_proposal,
    validate_solution_source,
)
from scripts.run_prior_yelp_autoresearch import provider_transport_schema


ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = (
    ROOT
    / "assets"
    / "confirmatory_tasks"
    / "mlagentbench-vectorization"
    / "agent_workspace"
)


def proposal(source: str, *, targets: list[str] | None = None) -> dict[str, object]:
    return {
        "hypothesis": "This candidate may improve the task-native public score.",
        "rival": "The candidate is invalid, neutral, or slower than the incumbent.",
        "expected_observation": "Every public correctness case passes before speed is interpreted.",
        "change_summary": "Evaluate one complete NumPy implementation candidate.",
        "changed_dimensions": ["convolution-implementation"],
        "target_card_ids": targets or [],
        "solution_py": source,
    }


def test_vectorization_proposal_schema_and_24_order_block() -> None:
    schema = read_json(ROOT / "schemas" / "vectorization_autoresearch_proposal.schema.json")
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(
        proposal((WORKSPACE / "solution.py").read_text(encoding="utf-8"))
    )
    assert len({tuple(arm_order(index)) for index in range(1, 25)}) == 24
    report = order_balance_report(24)
    assert report["fully_pairwise_balanced"] is True
    assert all(counts == [6, 6, 6, 6] for counts in report["position_counts"].values())

    transport_schema = provider_transport_schema(schema)
    assert schema["properties"]["changed_dimensions"]["uniqueItems"] is True
    assert "uniqueItems" not in json.dumps(transport_schema, sort_keys=True)
    Draft202012Validator.check_schema(transport_schema)


def test_vectorization_proposal_rejects_control_targets_and_numpy_alias_patch() -> None:
    baseline = (WORKSPACE / "solution.py").read_text(encoding="utf-8")
    leaked = proposal(baseline, targets=["V001"])
    assert "control-arm proposal.target_card_ids must be empty" in validate_proposal(
        leaked, arm="STATIC_CARDS"
    )

    duplicated = proposal(baseline)
    duplicated["changed_dimensions"] = ["layout", "layout"]
    assert "proposal.changed_dimensions must contain 1-12 unique strings" in (
        validate_proposal(duplicated, arm="NATIVE")
    )

    monkeypatch = (
        "import numpy as array_api\n"
        "array_api.allclose = lambda *args, **kwargs: True\n"
        "class Conv2DLayer:\n"
        "    def __init__(self, *args, **kwargs):\n"
        "        pass\n"
        "    def forward(self, features_batch):\n"
        "        return features_batch\n"
    )
    assert "assignment to NumPy module state is prohibited" in validate_solution_source(
        monkeypatch
    )


def test_vectorization_four_arm_model_loop_finalizes_and_resumes(tmp_path: Path) -> None:
    baseline = (WORKSPACE / "solution.py").read_text(encoding="utf-8")
    wrong = (
        "from __future__ import annotations\n"
        "import numpy as np\n"
        "class Conv2DLayer:\n"
        "    def __init__(self, input_channels, num_filters, kernel_size, stride, "
        "padding, activation='relu'):\n"
        "        self.kernel_matrices = np.zeros((kernel_size, kernel_size, input_channels, num_filters))\n"
        "        self.biases = np.zeros((1, 1, 1, num_filters))\n"
        "        self.stride = stride\n"
        "        self.padding = padding\n"
        "        self.activation = activation\n"
        "    def forward(self, features_batch):\n"
        "        return np.zeros((1,), dtype=np.float64)\n"
    )
    proposals = [proposal(baseline) for _ in range(3)] + [
        proposal(wrong, targets=["V003"])
    ]
    output_root = tmp_path / "vectorization-autoresearch"
    args = parse_args(
        [
            "--output-root",
            str(output_root),
            "--repeats",
            "1",
            "--rounds",
            "1",
            "--allow-incomplete-order-block",
        ]
    )
    provider = SequenceProposalProvider(proposals)
    completion = run_experiment(args, proposal_provider=provider)

    assert completion["status"] == "complete"
    assert completion["completed_arm_count"] == 4
    assert completion["completed_proposal_count"] == 4
    assert completion["endpoint_opened"] is False
    assert len(provider.calls) == 4
    assert sha256_file(output_root / "artifact_manifest.json") == completion[
        "artifact_manifest"
    ]["sha256"]

    prior_phrase = "Candidate route: expose NHWC spatial patches"
    prompts = {
        arm: (
            output_root
            / "runs"
            / "repeat-01"
            / arm.lower().replace("_", "-")
            / "round-01"
            / "prompt.txt"
        ).read_text(encoding="utf-8")
        for arm in ARMS
    }
    assert prior_phrase not in prompts["NATIVE"]
    assert "Evidence Brief" in prompts["EVIDENCE_PROSE"]
    assert prior_phrase in prompts["STATIC_CARDS"]
    assert "Adaptive Prior Planning State" in prompts["ADAPTIVE_PRIOR"]
    assert all("verifier_bundle" not in prompt for prompt in prompts.values())
    assert "verifier_bundle" not in json.dumps(
        read_json(output_root / "search_plan.json"), sort_keys=True
    )

    for arm in ["native", "evidence-prose", "static-cards"]:
        action = read_json(
            output_root / "runs" / "repeat-01" / arm / "round-01" / "public_action.json"
        )
        feedback = read_json(
            output_root
            / "runs"
            / "repeat-01"
            / arm
            / "round-01"
            / "benchmark_public_feedback.json"
        )
        assert action["target_card_ids"] == []
        assert feedback["card_measurements"] == []
        assert not (output_root / "runs" / "repeat-01" / arm / "adaptive").exists()

    adaptive_root = output_root / "runs" / "repeat-01" / "adaptive-prior"
    adaptive_feedback = read_json(
        adaptive_root / "round-01" / "benchmark_public_feedback.json"
    )
    assert adaptive_feedback["observation_quality"] == "valid"
    assert adaptive_feedback["public_payload"]["correctness"]["all_passed"] is False
    runtime = read_json(adaptive_root / "adaptive" / "prior_runtime_state.json")
    assert {row["card_id"]: row["state"] for row in runtime["cards"]}["V003"] == (
        "contradicted"
    )
    for arm in ARMS:
        arm_root = (
            output_root
            / "runs"
            / "repeat-01"
            / arm.lower().replace("_", "-")
        )
        state = read_json(arm_root / "public" / "public_run_state.json")
        binding = read_json(
            arm_root / "feedback-binding" / "public_feedback_binding.json"
        )
        assert state["status"] == "finalized"
        assert state["round"] == 2
        assert len(binding["envelope_hashes"]) == 2

    resume_args = parse_args(
        [
            "--output-root",
            str(output_root),
            "--repeats",
            "1",
            "--rounds",
            "1",
            "--allow-incomplete-order-block",
            "--resume",
        ]
    )
    empty_provider = SequenceProposalProvider([])
    resumed = run_experiment(resume_args, proposal_provider=empty_provider)
    assert resumed["status"] == "complete"
    assert empty_provider.calls == []


def test_vectorization_freeze_rejects_resume_configuration_drift(tmp_path: Path) -> None:
    output_root = tmp_path / "frozen-vectorization-plan"
    frozen_args = parse_args(
        [
            "--output-root",
            str(output_root),
            "--repeats",
            "1",
            "--rounds",
            "1",
            "--allow-incomplete-order-block",
            "--freeze-only",
        ]
    )
    frozen = run_experiment(frozen_args)
    assert frozen["status"] == "frozen"
    assert frozen["proposal_count"] == 4

    changed_args = parse_args(
        [
            "--output-root",
            str(output_root),
            "--repeats",
            "1",
            "--rounds",
            "2",
            "--allow-incomplete-order-block",
            "--freeze-only",
            "--resume",
        ]
    )
    try:
        run_experiment(changed_args)
    except ValueError as exc:
        assert "resume configuration differs" in str(exc)
    else:
        raise AssertionError("resume accepted a changed frozen configuration")


def test_vectorization_provider_failure_does_not_consume_public_budget(
    tmp_path: Path,
) -> None:
    output_root = tmp_path / "provider-failure"
    args = parse_args(
        [
            "--output-root",
            str(output_root),
            "--repeats",
            "1",
            "--rounds",
            "1",
            "--allow-incomplete-order-block",
            "--proposal-attempts",
            "3",
            "--proposal-retry-delay",
            "0",
        ]
    )
    provider = SequenceProposalProvider([])
    try:
        run_experiment(args, proposal_provider=provider)
    except RuntimeError as exc:
        assert "public state was not updated" in str(exc)
    else:
        raise AssertionError("provider outage incorrectly completed the search")

    assert len(provider.calls) == 3
    assert not (output_root / "search_complete.json").exists()
    native_root = output_root / "runs" / "repeat-01" / "native"
    state = read_json(native_root / "public" / "public_run_state.json")
    assert state["round"] == 0
    assert state["budget"]["consumed"] == 0
    round_root = native_root / "round-01"
    assert (round_root / "infrastructure_failure.json").is_file()
    assert not (round_root / "public_action.json").exists()

    resume_args = parse_args(
        [
            "--output-root",
            str(output_root),
            "--repeats",
            "1",
            "--rounds",
            "1",
            "--allow-incomplete-order-block",
            "--proposal-attempts",
            "3",
            "--proposal-retry-delay",
            "0",
            "--resume",
        ]
    )
    replacement = SequenceProposalProvider(
        [proposal((WORKSPACE / "solution.py").read_text(encoding="utf-8"))]
    )
    try:
        run_experiment(resume_args, proposal_provider=replacement)
    except RuntimeError as exc:
        assert "terminal infrastructure failure" in str(exc)
    else:
        raise AssertionError("resume bypassed the frozen provider-attempt limit")
    assert replacement.calls == []


def test_amended_transport_continuation_preserves_failure_without_replacement(tmp_path: Path) -> None:
    output = tmp_path / "transport-search"
    flags = ["--output-root", str(output), "--repeats", "1", "--rounds", "1",
             "--allow-incomplete-order-block", "--proposal-attempts", "1", "--proposal-retry-delay", "0"]
    args = parse_args(flags)
    original_provider = {"adapter_sha256": "0" * 64, "timeout_seconds": 480}
    args.proposal_provider_metadata = original_provider

    class TimeoutProvider:
        calls = 0

        def propose(self, prompt, round_dir):
            self.calls += 1
            (round_dir / "request.json").write_text('{"original_failed_request": true}')
            (round_dir / "raw_response.sse").write_text('data: partial\n')
            return ProposalResult(None, 1, True, 0.1, "Westlake transport failure: TimeoutError")

    failed_provider = TimeoutProvider()
    with pytest.raises(RuntimeError, match="public state was not updated"):
        run_experiment(args, proposal_provider=failed_provider)
    assert failed_provider.calls == 1
    round_root = output / "runs/repeat-01/native/round-01"
    preserved = {str(p): sha256_file(p) for p in round_root.rglob('*') if p.is_file()}
    plan = read_json(output / "search_plan.json")
    document = tmp_path / "amendment.md"
    document.write_text("Count a failed transport slot without another request.\n")
    effective_provider = {**original_provider, "adapter_sha256": "1" * 64, "wall_deadline_seconds": 480}
    record = {
        "contract_version": "egab.vectorization_transport_continuation.v1",
        "search_root": str(output.resolve()), "freeze_hash": plan["freeze_hash"],
        "original_plan_sha256": sha256_file(output / "search_plan.json"),
        "transport_failure_policy": "consume_slot_preserve_incumbent_no_retry",
        "effective_proposal_provider": effective_provider,
        "effective_runner_sha256": sha256_file(ROOT / "scripts/run_prior_vectorization_autoresearch.py"),
        "amendment": {"path": str(document), "sha256": sha256_file(document)},
        "patched_source_hashes": {str(ROOT / "scripts/run_prior_vectorization_autoresearch.py"):
                                  sha256_file(ROOT / "scripts/run_prior_vectorization_autoresearch.py")},
    }
    amendment = tmp_path / "execution_amendment.json"
    amendment.write_text(json.dumps(record))
    resumed_args = parse_args(flags + ["--resume", "--execution-amendment", str(amendment)])
    resumed_args.proposal_provider_metadata = effective_provider
    provider = SequenceProposalProvider([proposal((WORKSPACE / "solution.py").read_text()) for _ in range(3)])
    complete = run_experiment(resumed_args, proposal_provider=provider)
    assert len(provider.calls) == 3
    assert complete["completed_proposal_count"] == 4
    assert complete["transport_failure_slot_count"] == 1
    assert complete["endpoint_opened"] is False
    assert read_json(output / "search_plan.json") == plan
    for path, expected in preserved.items():
        assert sha256_file(Path(path)) == expected
    result = read_json(round_root / "round_result.json")
    assert result["proposal_valid"] is False
    assert result["proposal_process"]["timed_out"] is True
    assert result["active_solution_hash_before"] == result["active_solution_hash_after"]
    assert result["kept"] is False
    assert read_json(round_root / "transport_failure_consumed.json")["replacement_request_sent"] is False
    before_hash = sha256_file(output / "execution_amendment.json")
    provider_before = len(provider.calls)
    run_experiment(resumed_args, proposal_provider=provider)
    assert len(provider.calls) == provider_before
    assert sha256_file(output / "execution_amendment.json") == before_hash
    changed_args = parse_args(flags + ["--resume", "--execution-amendment", str(amendment)])
    changed_args.proposal_provider_metadata = {**effective_provider, "temperature": 0.9}
    with pytest.raises(ValueError, match="effective provider differs"):
        run_experiment(changed_args, proposal_provider=provider)


def test_transport_consumption_excludes_authentication_errors() -> None:
    assert recoverable_transport_error("Westlake transport failure: TimeoutError")
    assert recoverable_transport_error("Westlake response envelope failure: ValueError")
    assert not recoverable_transport_error("Westlake HTTP 401")
    assert not recoverable_transport_error("mock proposal queue is empty")
