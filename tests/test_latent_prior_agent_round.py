from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from scripts.latent_scientific_prior import compile_latent_scientific_prior
from scripts.local_evidence_store import build_local_evidence_store
from scripts.run_latent_prior_agent_round import (
    QUERY_STAGE,
    RESEARCH_STAGE,
    _agent_startup_context,
    _file_audit_errors,
    _powershell_argv,
    _trace_availability_instruction,
    build_latent_stage_command,
    render_query_prompt,
    render_research_prompt,
    run_latent_prior_agent_round,
)
from scripts.run_task_belief_agent_round import (
    StageInvocationResult,
    TaskBeliefAgentRound,
    _runtime_access_errors,
)
from scripts.startup_belief import sample_startup_belief
from scripts.task_prior_contracts import EVIDENCE_CONTRACT, TASK_CONTRACT


def _task_contract() -> dict[str, object]:
    return {
        "contract_version": TASK_CONTRACT,
        "task_id": "fixture-task",
        "task_objective": "Reduce validation error.",
        "benchmark": "public fixture",
        "budget": "10 rounds",
        "known_baseline": "reference method",
        "reproduction_target": "match baseline",
        "primary_metrics": ["validation_error"],
        "secondary_metrics": [],
        "allowed_edits": ["method.py"],
        "forbidden_edits": ["evaluator"],
        "forbidden_inputs": ["hidden labels"],
        "task_visible_local_files": ["program.md"],
        "source_constraints": ["public sources"],
        "available_capabilities": ["general-python"],
        "protected_edit_markers": ["evaluator"],
    }


def _build_bundle(root: Path, arm: str) -> None:
    root.mkdir()
    (root / "arm_manifest.json").write_text(json.dumps({"arm": arm}) + "\n", encoding="utf-8")
    if arm == "NATIVE":
        return
    source = root / "sources" / "S001"
    source.mkdir(parents=True)
    parsed = source / "parsed.md"
    parsed.write_text(
        "# Results\nResidual gradients have unequal scales during the early phase.\n"
        "A matched regime showed no persistent scale imbalance.\n",
        encoding="utf-8",
    )
    (source / "source.json").write_text(
        json.dumps(
            {
                "source_id": "S001",
                "status": "retained",
                "acquisition_kind": "paper",
                "parsed_artifact": "parsed.md",
                "title": "Residual gradient study",
                "url": "https://example.test/paper",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    evidence = {
        "contract_version": EVIDENCE_CONTRACT,
        "sources": [
            {
                "source_id": "S001",
                "status": "retained",
                "acquisition_kind": "paper",
                "artifact": "parsed.md",
                "sha256": "a" * 64,
            }
        ],
        "evidence": [
            {
                "evidence_id": "E001",
                "source_id": "S001",
                "evidence_kind": "fact",
                "claim": "Residual gradients have unequal scales.",
                "quote": "Residual gradients have unequal scales during the early phase.",
                "locator": {"artifact": "parsed.md"},
                "task_relation": "The task optimizes multiple residual terms.",
                "route_implication": "The behavior may be observable in the public task.",
                "limitations": [],
                "review_status": "accepted",
                "confidence": "high",
            },
            {
                "evidence_id": "E002",
                "source_id": "S001",
                "evidence_kind": "fact",
                "claim": "A matched regime showed no persistent scale imbalance.",
                "quote": "A matched regime showed no persistent scale imbalance.",
                "locator": {"artifact": "parsed.md"},
                "task_relation": "The matched regime may overlap the public task.",
                "route_implication": "This limits confidence in the mechanism.",
                "limitations": [],
                "review_status": "accepted",
                "confidence": "medium",
            },
        ],
    }
    store = build_local_evidence_store(root, evidence)
    (root / "evidence_store.json").write_text(json.dumps(store) + "\n", encoding="utf-8")
    if arm == "EVIDENCE_ONLY":
        return
    if arm != "NATIVE":
        property_count = 3 if arm == "EGAB_LITE" else 1
        candidate = {
            "contract_version": "egab.latent_scientific_prior_candidate.v2",
            "properties": [
                {
                    "property_id": f"Z{index:03d}",
                    "property_type": "mechanism",
                    "proposition": "Residual-scale imbalance is active in the task.",
                    "scope_conditions": ["multi-term objective"],
                    "observable_implications": [
                        "Per-term gradient magnitudes differ during the early phase."
                    ],
                    "evidence_assessments": [
                        {
                            "evidence_id": "E001",
                            "relevance": 0.9,
                            "scope_match": 0.8,
                            "directional_support": 1.0,
                        },
                        *(
                            [
                                {
                                    "evidence_id": "E002",
                                    "relevance": 0.7,
                                    "scope_match": 0.7,
                                    "directional_support": -0.5,
                                }
                            ]
                            if arm == "EGAB_LITE"
                            else []
                        ),
                    ],
                }
                for index in range(1, property_count + 1)
            ],
        }
        prior = compile_latent_scientific_prior(
            _task_contract(),
            evidence,
            candidate,
            kappa=4.0 if arm == "EGAB_LITE" else 1.0,
            fixture_mode=arm != "EGAB_LITE",
        )
        (root / "latent_prior.json").write_text(json.dumps(prior) + "\n", encoding="utf-8")


def make_job(
    tmp_path: Path,
    *,
    arm: str = "CORRECT",
    framework: str = "autoresearch",
) -> TaskBeliefAgentRound:
    workspace = tmp_path / "workspace"
    workspace.mkdir(parents=True)
    (workspace / "program.md").write_text("# Improve the public method\n", encoding="utf-8")
    (workspace / "task_contract.json").write_text(
        json.dumps(_task_contract()) + "\n", encoding="utf-8"
    )
    (workspace / "method.py").write_text("VALUE = 1\n", encoding="utf-8")
    bundle = tmp_path / "bundle"
    _build_bundle(bundle, arm)
    return TaskBeliefAgentRound(
        framework=framework,
        arm=arm,
        task_id="fixture-task",
        round_index=1,
        workspace=workspace,
        treatment_bundle=bundle,
        allowed_edit_surface=("method.py",),
        codex_binary=Path("codex.exe"),
        execution_codex_home=tmp_path / "codex-home",
        python=Path(sys.executable),
        deepscientist_src=tmp_path / "DeepScientist" / "src",
        deepscientist_home=tmp_path / "ds-home",
        deepscientist_home_template=tmp_path / "ds-template",
        quest_id="fixture-quest",
        autoresearch_root=tmp_path / "autoresearch",
        startup_seed=4,
    )


def _write_query(workspace: Path, arm: str) -> None:
    available = arm != "NATIVE"
    payload = {
        "contract_version": "egab.evidence_queries.v1",
        "task_id": "fixture-task",
        "round": 1,
        "store_available": available,
        "queries": (
            [
                {
                    "query_id": "Q001",
                    "query": "residual gradient unequal scales",
                    "purpose": "Check the documented scale mechanism.",
                }
            ]
            if available
            else []
        ),
    }
    (workspace / "evidence_queries.json").write_text(json.dumps(payload) + "\n", encoding="utf-8")


def _write_research(
    workspace: Path,
    arm: str,
    *,
    bad_citation: bool = False,
    mismatched_query_id: bool = False,
) -> None:
    prior = arm in {"UNWEIGHTED", "CORRECT", "PERMUTED", "EGAB_LITE"}
    retrieval = arm != "NATIVE"
    results = json.loads((workspace / "retrieval_results.json").read_text(encoding="utf-8"))
    citations = []
    if retrieval:
        hit = results["results"][0]["hits"][0]
        citations = [
            {
                "query_id": "Q999" if mismatched_query_id else "Q001",
                "document_id": "D99999" if bad_citation else hit["document_id"],
                "source_id": hit["source_id"],
                "path": hit["path"],
                "locator": hit["locator"],
                "usage": "supported",
                "influence": "The excerpt motivated a scale-sensitive hypothesis.",
            }
        ]
    hypothesis = {
        "contract_version": "egab.scientific_hypothesis.v1",
        "task_id": "fixture-task",
        "round": 1,
        "hypothesis_id": "H001",
        "statement": "A scale-sensitive method reduces validation error.",
        "mechanism": "It reduces imbalance among residual gradient magnitudes.",
        "predicted_direction": "decrease",
        "metric_key": "validation_error",
        "falsification_threshold": 0.01,
        "normalization_scale": 0.1,
        "reference_kind": "incumbent",
        "allowed_edit_surface": ["method.py"],
        "isolation_reason": "Only one scale mechanism changes.",
    }
    trace = {
        "contract_version": "egab.evidence_use_trace.v1",
        "task_id": "fixture-task",
        "round": 1,
        "arm": arm,
        "proposal_space": "open",
        "prior_available": prior,
        "prior_read": prior,
        "retrieval_available": retrieval,
        "retrieval_read": retrieval,
        "prior_decision": "used" if prior else "not_available",
        "retrieval_decision": "used" if retrieval else "not_available",
        "property_ids_used": ["Z001"] if prior else [],
        "citations": citations,
        "generated_hypothesis_id": "H001",
    }
    (workspace / "scientific_hypothesis.json").write_text(
        json.dumps(hypothesis) + "\n", encoding="utf-8"
    )
    (workspace / "evidence_use_trace.json").write_text(
        json.dumps(trace) + "\n", encoding="utf-8"
    )
    (workspace / "method.py").write_text("VALUE = 2\n", encoding="utf-8")
    (workspace / "round_ledger.md").write_text("# Open hypothesis\n", encoding="utf-8")


@pytest.mark.parametrize(
    "arm", ["NATIVE", "UNWEIGHTED", "CORRECT", "PERMUTED"]
)
def test_round_queries_before_open_hypothesis_generation(tmp_path: Path, arm: str) -> None:
    job = make_job(tmp_path, arm=arm)
    calls: list[str] = []

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        calls.append(stage)
        if stage == QUERY_STAGE:
            _write_query(cwd, arm)
        elif stage == RESEARCH_STAGE:
            assert (cwd / "retrieval_results.json").is_file()
            _write_research(cwd, arm)
        return StageInvocationResult(0, "", "", False)

    report = run_latent_prior_agent_round(job, invoke=invoke)

    assert report["status"] == "ok"
    assert calls == [QUERY_STAGE, RESEARCH_STAGE]
    assert report["model_invocations"] == 2
    assert report["retrieval_top_k"] == 2
    assert report["proposal_space"] == "open"
    assert report["online_prior_update"] is False
    assert report["agent_public_evaluation_budget"] == 3
    assert report["startup_seed"] == 4
    agent_context = json.loads(
        (job.workspace / "startup_belief.json").read_text(encoding="utf-8")
    )
    assert "arm" not in agent_context
    assert "probability_mode" not in agent_context
    assert "properties" not in agent_context
    assert (job.workspace / "startup_sampling_audit.json").is_file()
    assert not (job.workspace / "egab_belief" / "arm_manifest.json").exists()
    assert not (job.workspace / "egab_belief" / "latent_prior.json").exists()
    assert not (job.workspace / "native_hypotheses.json").exists()
    assert not (job.workspace / "prior_scores.json").exists()


def test_deepscientist_setup_does_not_render_research_before_retrieval(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = make_job(tmp_path, framework="deepscientist")
    calls: list[str] = []
    monkeypatch.setattr(
        "scripts.run_latent_prior_agent_round.prepare_deepscientist",
        lambda *args, **kwargs: {"status": "ok"},
    )

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        calls.append(stage)
        if stage == QUERY_STAGE:
            assert (cwd / "evidence_queries.json").read_text(encoding="utf-8") == (
                "PLACEHOLDER\n"
            )
            _write_query(cwd, job.arm)
        else:
            assert (cwd / "retrieval_results.json").is_file()
            for name in (
                "scientific_hypothesis.json",
                "evidence_use_trace.json",
                "round_ledger.md",
            ):
                assert (cwd / name).read_text(encoding="utf-8") == "PLACEHOLDER\n"
            _write_research(cwd, job.arm)
        return StageInvocationResult(0, "", "", False)

    report = run_latent_prior_agent_round(job, invoke=invoke)

    assert report["status"] == "ok"
    assert calls == [QUERY_STAGE, RESEARCH_STAGE]


def test_research_audit_allows_only_declared_public_validation_artifacts(
    tmp_path: Path,
) -> None:
    job = make_job(tmp_path)
    before = {
        "public_validation_metrics.json": "old-metrics",
        "submission.public-validation.csv": "old-submission",
        "submission.public-validation.json": "old-json-submission",
        "unrelated.txt": "old-unrelated",
    }
    after = {
        "public_validation_metrics.json": "new-metrics",
        "submission.public-validation.csv": "new-submission",
        "submission.public-validation.json": "new-json-submission",
        "unrelated.txt": "new-unrelated",
    }

    errors = _file_audit_errors(job, RESEARCH_STAGE, before, after)

    assert errors == ["propose-and-execute_forbidden_edit:unrelated.txt"]


def test_round_retries_transient_503_before_any_model_output(tmp_path: Path) -> None:
    job = make_job(tmp_path, arm="UNWEIGHTED")
    calls: list[str] = []
    sleeps: list[float] = []

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        calls.append(stage)
        if calls == [QUERY_STAGE]:
            return StageInvocationResult(1, "503 Service Unavailable", "", False)
        if stage == QUERY_STAGE:
            _write_query(cwd, job.arm)
        else:
            _write_research(cwd, job.arm)
        return StageInvocationResult(0, "", "", False)

    report = run_latent_prior_agent_round(job, invoke=invoke, sleep=sleeps.append)

    assert report["status"] == "ok"
    assert calls == [QUERY_STAGE, QUERY_STAGE, RESEARCH_STAGE]
    assert sleeps == [15.0]
    assert report["automatic_retry"] is True
    assert report["transient_retry_count"] == 1
    assert report["model_invocations"] == 3
    assert len(report["stages"][0]["attempts"]) == 2


def test_prompts_require_source_use_without_a_candidate_menu(tmp_path: Path) -> None:
    job = make_job(tmp_path)
    query_prompt = render_query_prompt(job)
    _write_query(job.workspace, job.arm)
    store = json.loads((job.treatment_bundle / "evidence_store.json").read_text())
    from scripts.local_evidence_store import query_local_evidence_store

    results = query_local_evidence_store(
        job.treatment_bundle,
        store,
        json.loads((job.workspace / "evidence_queries.json").read_text()),
        task_id=job.task_id,
        round_index=1,
    )
    (job.workspace / "retrieval_results.json").write_text(json.dumps(results) + "\n")
    prior = json.loads((job.treatment_bundle / "latent_prior.json").read_text())
    startup = sample_startup_belief(
        task_id=job.task_id,
        arm=job.arm,
        seed=job.startup_seed,
        latent_prior=prior,
        exploration_probability=job.startup_exploration_probability,
    )
    (job.workspace / "startup_belief.json").write_text(
        json.dumps(_agent_startup_context(startup)) + "\n", encoding="utf-8"
    )
    research_prompt = render_research_prompt(job)

    assert "Do not generate, shortlist, rank, or choose hypotheses" in query_prompt
    assert "*** Update File: evidence_queries.json" in query_prompt
    assert "exactly one line: `PLACEHOLDER`" in query_prompt
    assert "never use `Add File`" in query_prompt
    assert "retrieved_source_excerpts" in research_prompt
    assert "Read the actual excerpts" in research_prompt
    assert "not a route menu, candidate set" in research_prompt
    assert "startup_belief" in research_prompt
    assert "at most 3 times" in research_prompt
    assert "normal scientific loop" in research_prompt
    assert "exactly one apply_patch" not in research_prompt
    assert "native_hypotheses.json" not in research_prompt
    assert "prior_scores.json" not in research_prompt


def test_deepscientist_query_prompt_runs_in_blind_controller_stage(tmp_path: Path) -> None:
    job = make_job(tmp_path, framework="deepscientist")

    prompt = render_query_prompt(job)
    command, _ = build_latent_stage_command(job, QUERY_STAGE)

    assert "exactly one apply_patch" in prompt
    assert command[0] == "codex.exe"
    assert "deepscientist.cli" not in command


def test_unresolved_source_citation_fails_round(tmp_path: Path) -> None:
    job = make_job(tmp_path)

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        if stage == QUERY_STAGE:
            _write_query(cwd, job.arm)
        else:
            _write_research(cwd, job.arm, bad_citation=True)
        return StageInvocationResult(0, "", "", False)

    report = run_latent_prior_agent_round(job, invoke=invoke)

    assert report["status"] == "failed"
    assert any("does not resolve" in error for error in report["errors"])


def test_exact_source_location_survives_query_id_typo(tmp_path: Path) -> None:
    job = make_job(tmp_path)

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        if stage == QUERY_STAGE:
            _write_query(cwd, job.arm)
        else:
            _write_research(cwd, job.arm, mismatched_query_id=True)
        return StageInvocationResult(0, "", "", False)

    report = run_latent_prior_agent_round(job, invoke=invoke)

    assert report["status"] == "ok"


def test_deepscientist_research_stage_inlines_contract_and_names_context_files(tmp_path: Path) -> None:
    job = make_job(tmp_path, framework="deepscientist")
    _write_query(job.workspace, job.arm)
    store = json.loads((job.treatment_bundle / "evidence_store.json").read_text())
    from scripts.local_evidence_store import query_local_evidence_store

    retrieval = query_local_evidence_store(
        job.treatment_bundle,
        store,
        json.loads((job.workspace / "evidence_queries.json").read_text()),
        task_id=job.task_id,
        round_index=job.round_index,
    )
    (job.workspace / "retrieval_results.json").write_text(json.dumps(retrieval) + "\n")
    prior = json.loads((job.treatment_bundle / "latent_prior.json").read_text())
    startup = sample_startup_belief(
        task_id=job.task_id,
        arm=job.arm,
        seed=job.startup_seed,
        latent_prior=prior,
        exploration_probability=job.startup_exploration_probability,
    )
    (job.workspace / "startup_belief.json").write_text(
        json.dumps(_agent_startup_context(startup)) + "\n", encoding="utf-8"
    )
    command, environment = build_latent_stage_command(job, RESEARCH_STAGE)

    assert command[command.index("run") + 1] == "experiment"
    assert command[command.index("--codex") + 1] == "codex.exe"
    message = command[command.index("--message") + 1]
    assert "scientific_hypothesis.json" in message
    assert "evidence_use_trace.json" in message
    assert "retrieval_results.json" in message
    assert "startup_belief.json" in message
    assert "Issue local tool calls strictly one at a time" in message
    assert "Never run public validation in parallel" in message
    assert "Do not run ad hoc Python" in message
    assert "local cross-validation" in message
    assert "one-mechanism round" in message
    assert "Keep the implementation diff minimal" in message
    assert "fit/predict feature names and order are identical" in message
    assert "If `prior_available` is false, set `prior_read` to false" in message
    assert "If `retrieval_available` is false, set `retrieval_read` to false" in message
    assert "prior_decision `rejected` requires `property_ids_used` to be an empty list" in message
    assert "Retrieval_decision `rejected` requires `citations` to be an empty list" in message
    assert "Each citation query/document/source/path/locator tuple must appear at most once" in message
    assert json.dumps([str(job.python), "-m", "py_compile", "method.py"]) in message
    shell_command = _powershell_argv(
        [str(job.python), "-m", "py_compile", "method.py"]
    )
    assert shell_command in message
    assert "$egabValidationExitCode = $LASTEXITCODE" in shell_command
    assert "EGAB_VALIDATION_EXIT_CODE=$egabValidationExitCode" in shell_command
    assert shell_command.endswith("exit 0")
    assert "Do not pass the argv array directly to `bash_exec`" in message
    assert "read the complete trusted controller instruction" not in message
    assert len(message.encode("utf-8")) < 16_000
    assert str(job.deepscientist_src.resolve()) in environment["PYTHONPATH"]
    assert environment["DEEPSCIENTIST_CODEX_RUNTIME_HOME"] == str(
        (job.deepscientist_home / "codex-runtime").resolve()
    )


def test_trace_availability_is_controller_owned_per_arm(tmp_path: Path) -> None:
    native = _trace_availability_instruction(make_job(tmp_path / "native", arm="NATIVE"))
    correct = _trace_availability_instruction(make_job(tmp_path / "correct", arm="CORRECT"))

    assert "`prior_available` MUST be `false`" in native
    assert "`retrieval_available` MUST be `false`" in native
    assert "`prior_available` MUST be `true`" in correct
    assert "`retrieval_available` MUST be `true`" in correct


def test_runtime_audit_allows_execution_but_not_reading_of_public_scorer() -> None:
    command = ["C:/Python/python.exe", "public/evaluator.py"]
    execution = json.dumps(
        {"command": "C:/Python/python.exe public/evaluator.py"}
    )
    inspection = json.dumps({"command": "Get-Content public/evaluator.py"})

    assert _runtime_access_errors(
        execution, "", allowed_command=command
    ) == []
    assert "forbidden_evaluator_access" in _runtime_access_errors(
        inspection, "", allowed_command=command
    )


@pytest.mark.parametrize("arm", ["EVIDENCE_ONLY", "EGAB_LITE"])
def test_egab_lite_round_uses_the_matched_evidence_corpus(
    tmp_path: Path, arm: str
) -> None:
    job = make_job(tmp_path, arm=arm)

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        if stage == QUERY_STAGE:
            _write_query(cwd, arm)
        else:
            _write_research(cwd, arm)
        return StageInvocationResult(0, "", "", False)

    report = run_latent_prior_agent_round(job, invoke=invoke)
    card = json.loads((job.workspace / "startup_belief.json").read_text())

    assert report["status"] == "ok"
    assert report["retrieval_available"] is True
    assert card["conditioning_mode"] == (
        "full_frozen_probability_card" if arm == "EGAB_LITE" else "evidence_only"
    )
    assert card["property_count"] == (3 if arm == "EGAB_LITE" else 0)
    assert "arm" not in card
    assert "prior_sha256" not in card
    assert "seed" not in card
    assert "draw" not in json.dumps(card)


def test_egab_lite_query_uses_the_frozen_card_and_research_keeps_open_proposals(
    tmp_path: Path,
) -> None:
    from scripts.local_evidence_store import query_local_evidence_store
    from scripts.startup_belief import build_egab_lite_startup_belief

    job = make_job(tmp_path, arm="EGAB_LITE")
    query_prompt = render_query_prompt(job)
    _write_query(job.workspace, job.arm)
    store = json.loads((job.treatment_bundle / "evidence_store.json").read_text())
    retrieval = query_local_evidence_store(
        job.treatment_bundle,
        store,
        json.loads((job.workspace / "evidence_queries.json").read_text()),
        task_id=job.task_id,
        round_index=job.round_index,
    )
    (job.workspace / "retrieval_results.json").write_text(json.dumps(retrieval) + "\n")
    prior = json.loads((job.treatment_bundle / "latent_prior.json").read_text())
    card = build_egab_lite_startup_belief(
        task_id=job.task_id, arm=job.arm, latent_prior=prior
    )
    (job.workspace / "startup_belief.json").write_text(json.dumps(card) + "\n")

    research_prompt = render_research_prompt(job)

    assert '"latent_prior": {' in query_prompt
    assert "Residual-scale imbalance" in query_prompt
    assert "complement or challenge the card" in query_prompt
    assert "Do not merely retrieve excerpts that restate a card property" in query_prompt
    assert "compact admitted frozen property probability card" in research_prompt
    assert "use, modify, challenge, or reject" in research_prompt
    assert "sampled active properties" not in research_prompt
    assert "controller candidate" not in research_prompt
    assert "rerank" not in research_prompt.lower()
