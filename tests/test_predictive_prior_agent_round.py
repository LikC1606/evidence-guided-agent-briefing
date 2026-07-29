from __future__ import annotations

import hashlib
import json
from pathlib import Path

from scripts.generate_predictive_prior_arms import generate_predictive_prior_v13_arms
from scripts.reference_class_predictive_prior import (
    build_headroom_audit,
    compile_reference_class_predictive_prior,
)
from scripts.run_fixed_prior_agent_round import (
    IMPLEMENTATION_STAGE,
    IMPLEMENTATION_TRACE_CONTRACT,
    IMPLEMENTATION_TRACE_NAME,
    PROPOSAL_STAGE,
    StageInvocationResult,
    _agent_prior_context,
    _trace_example,
    render_fixed_prior_prompt,
    run_fixed_prior_agent_round,
)
from scripts.task_prior_contracts import atomic_write_json
from test_fixed_prior_agent_round import _job
from test_generate_predictive_prior_arms import _headroom, _package, _reference


def _bundles(root: Path) -> Path:
    package, evidence = _package(root / "predictive-package")
    reference = _reference(evidence)
    compiled = compile_reference_class_predictive_prior(reference)
    output = root / "predictive-arms"
    generate_predictive_prior_v13_arms(
        package_root=package,
        reference_cases=reference,
        compiled_prior=compiled,
        headroom_audit=_headroom(),
        output_root=output,
    )
    return output


def test_v13_prompt_uses_full_distribution_expected_utility_without_reranking(
    tmp_path: Path,
) -> None:
    bundles = _bundles(tmp_path)
    job = _job(tmp_path, "LITERATURE_PRIOR", bundles)
    prior = json.loads(
        (bundles / "LITERATURE_PRIOR" / "task_start_prior.json").read_text()
    )

    context = _agent_prior_context(prior)
    trace = json.loads(_trace_example(job))
    prompt = render_fixed_prior_prompt(job)

    assert context == prior
    assert trace["contract_version"] == "egab.evidence_use_trace.v3"
    assert trace["predictive_rationale"]
    assert trace["falsifying_observation"]
    assert "expected_utility_rationale" not in trace
    assert "native_default_contrast" not in trace
    assert "reference class" in prompt
    assert "one concrete observation that would falsify" in prompt
    assert "do not compare against a controller-provided Native proposal" in prompt
    assert "complete marginal probability distribution for each factor" in prompt
    assert "invent a joint distribution" in prompt
    assert "do not sample them" in prompt
    assert "logically nested" in prompt
    assert "compatible states" in prompt
    assert "posterior expected utility" in prompt
    assert "do not sample" in prompt
    assert "credible interval crossing 0.5 is weak directional information" in prompt
    assert "atomic knowledge card" in prompt
    assert "Do not collapse a broad property into a narrower mechanism" in prompt
    assert "different structural resolutions" in prompt
    assert "factor_type=property card as a target regularity" in prompt
    assert "not as a complete scientific backbone or an implementation recipe" in prompt
    assert "without requiring a particular estimator" in prompt
    assert "inside its listed `scope_conditions`" in prompt
    assert "Do not use every factor by default" in prompt
    assert "cannot distinguish its true and false observables" in prompt
    assert "retain the incumbent" in prompt
    assert "Do not construct a candidate slate" in prompt
    assert "representation, estimator or algorithm" in prompt
    assert "Use `prior_decision=used` only" in prompt
    assert "rerank candidates" in prompt
    assert "Native default" not in prompt


def _write_v13_stage(workspace: Path, arm: str) -> None:
    if (workspace / IMPLEMENTATION_TRACE_NAME).is_file():
        hypothesis_path = workspace / "scientific_hypothesis.json"
        hypothesis = json.loads(hypothesis_path.read_text())
        atomic_write_json(
            workspace / IMPLEMENTATION_TRACE_NAME,
            {
                "contract_version": IMPLEMENTATION_TRACE_CONTRACT,
                "task_id": "fixture-task",
                "round": hypothesis["round"],
                "hypothesis_id": hypothesis["hypothesis_id"],
                "hypothesis_sha256": hashlib.sha256(
                    hypothesis_path.read_bytes()
                ).hexdigest(),
                "mechanism_preserved": True,
                "implementation_summary": "Implemented the frozen hypothesis.",
            },
        )
        (workspace / "method.py").write_text("VALUE = 2\n", encoding="utf-8")
        (workspace / "round_ledger.md").write_text("# V13 round\n", encoding="utf-8")
        return
    prior = json.loads((workspace / "task_start_prior.json").read_text())
    packet = json.loads((workspace / "evidence_packet.json").read_text())
    feedback = json.loads((workspace / "public_feedback.json").read_text())
    result = packet["results"][0]
    hit = result["hits"][0]
    hypothesis = {
        "contract_version": "egab.scientific_hypothesis.v1",
        "task_id": "fixture-task",
        "round": feedback["round"],
        "hypothesis_id": "H-V13-001",
        "statement": "A falsifiable mechanism reduces validation error.",
        "mechanism": "The reference-class prediction changes the representation.",
        "predicted_direction": "decrease",
        "metric_key": "validation_error",
        "falsification_threshold": 0.01,
        "normalization_scale": 0.1,
        "reference_kind": "incumbent",
        "allowed_edit_surface": ["method.py"],
        "isolation_reason": "Only the predicted mechanism changes.",
    }
    trace = {
        "contract_version": "egab.evidence_use_trace.v3",
        "task_id": "fixture-task",
        "round": feedback["round"],
        "arm": arm,
        "proposal_space": "open",
        "prior_available": True,
        "prior_read": True,
        "retrieval_available": True,
        "retrieval_read": True,
        "prior_decision": "modified",
        "retrieval_decision": "used",
        "property_ids_used": [prior["factors"][0]["factor_id"]],
        "citations": [
            {
                "query_id": result["query_id"],
                "document_id": hit["document_id"],
                "source_id": hit["source_id"],
                "path": hit["path"],
                "locator": hit["locator"],
                "usage": "supported",
                "influence": "The excerpt grounded the predictive factor.",
            }
        ],
        "generated_hypothesis_id": "H-V13-001",
        "predictive_rationale": "The factor predicts a measurable representation effect.",
        "falsifying_observation": "No improvement and no predicted residual change.",
    }
    atomic_write_json(workspace / "scientific_hypothesis.json", hypothesis)
    atomic_write_json(workspace / "evidence_use_trace.json", trace)


def test_v13_round_runs_with_predictive_trace_and_raw_candidate_record(
    tmp_path: Path,
) -> None:
    bundles = _bundles(tmp_path)
    job = _job(tmp_path, "LITERATURE_PRIOR", bundles)

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        assert stage in {PROPOSAL_STAGE, IMPLEMENTATION_STAGE}
        _write_v13_stage(cwd, "LITERATURE_PRIOR")
        return StageInvocationResult(0, "", "", False)

    def validate(command, *, cwd, env, timeout, stage):
        del command, cwd, env, timeout, stage
        return StageInvocationResult(
            0, json.dumps({"validation_error": 1.0}), "", False
        )

    report = run_fixed_prior_agent_round(job, invoke=invoke, validate=validate)

    assert report["status"] == "ok", report
    assert report["prior_conditioning_mode"] == "reference_class_predictive"
    assert report["prior_decision"] == "modified"
    assert report["prior_factor_count_used"] == 1
    assert report["public_selection"]["candidate_metric"] == 1.0
    assert report["public_selection"]["candidate_valid"] is True
    assert not (job.workspace / "prior_curation_audit.json").exists()
