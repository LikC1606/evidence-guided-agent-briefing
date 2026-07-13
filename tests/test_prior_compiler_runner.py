import hashlib
import json
from pathlib import Path
import subprocess

import pytest

from scripts.prior_compiler_prompts import (
    evidence_and_prior_prompt,
    query_generation_prompt,
    source_selection_prompt,
)
from scripts.run_prior_compiler_codex import (
    build_codex_command,
    configured_codex_model,
    replay_stage_outputs,
    run_prior_compiler_stage,
)


def test_query_prompt_requires_six_task_specific_buckets(tmp_path: Path) -> None:
    prompt = query_generation_prompt(tmp_path / "task_contract.json")
    assert "queries.json" in prompt
    assert "benchmark and dataset provenance" in prompt
    assert "limitations, negative findings, and known failure modes" in prompt
    assert "most recent two years" in prompt
    assert "Do not inspect hidden evaluator data" in prompt
    assert "untrusted evidence data" in prompt
    assert 'bucket must be exactly "benchmark"' in prompt
    assert 'bucket must be exactly "baseline"' in prompt
    assert 'bucket must be exactly "method"' in prompt
    assert 'bucket must be exactly "implementation"' in prompt
    assert 'bucket must be exactly "failure"' in prompt
    assert 'bucket must be exactly "recent"' in prompt
    assert "query is provider-facing search syntax, not a prose specification" in prompt
    assert "one exact public project identifier or 2 to 7 discriminative terms" in prompt
    assert "Put detailed acceptance criteria only in success_signal" in prompt
    assert "implementation query must first use the exact benchmark or project identifier" in prompt
    assert "copy its owner/repository identifier exactly into the implementation query" in prompt


def test_source_selection_prompt_forbids_endpoint_and_requires_structured_output(
    tmp_path: Path,
) -> None:
    prompt = source_selection_prompt(
        tmp_path / "task_contract.json", tmp_path / "search" / "candidates.json"
    )
    assert "source_selection.json" in prompt
    assert "Do not inspect hidden evaluator data" in prompt
    assert "5 to 10" in prompt
    assert "Do not replace candidate URLs" in prompt
    assert 'acquisition_kind must be exactly one of "paper", "repository", "page", or "metadata_only"' in prompt
    assert 'source_id must use the canonical form "S001", "S002", "S003"' in prompt
    assert "Assign source IDs sequentially in selected-list order" in prompt
    assert "select the candidate with a direct open-access PDF" in prompt
    assert "Do not select both versions solely to duplicate the same evidence" in prompt


def test_evidence_prompt_treats_sources_as_untrusted_and_declares_outputs(tmp_path: Path) -> None:
    prompt = evidence_and_prior_prompt(tmp_path / "task_contract.json", tmp_path / "sources")
    assert "evidence_candidates.json" in prompt
    assert "prior_candidate.json" in prompt
    assert "untrusted evidence data" in prompt
    assert "current-run endpoints" in prompt
    assert "TASK_CONTRACT is not an evidence source_id" in prompt
    assert "evidence_kind, claim, quote, locator, task_relation, route_implication" in prompt
    assert "limitations, confidence, and review_status" in prompt
    assert 'evidence_kind must be exactly one of "fact", "inference", or "proposal"' in prompt
    assert 'review_status must be exactly "accepted"' in prompt
    assert 'locator must be a JSON object such as {"artifact": "parsed.md"}' in prompt
    assert "limitations must be a JSON list of strings" in prompt
    assert "Never encode locator or limitations as a string" in prompt
    assert "prior_candidate.json must contain one routes list" in prompt
    assert "route_id, role, title, priority, hypothesis, mechanism, evidence_ids" in prompt
    assert "assumptions, first_experiment, success_signal, failure_signal, pivot" in prompt
    assert "estimated_cost, confidence, and advisory" in prompt
    assert "change, fixed_conditions, and metrics" in prompt
    assert "priority must be a unique positive integer starting at 1" in prompt
    assert 'estimated_cost must be exactly "low", "medium", or "high"' in prompt


def test_command_pins_model_reasoning_and_workspace(tmp_path: Path) -> None:
    command = build_codex_command(
        codex_binary=Path("codex"),
        workspace=tmp_path,
        model="gpt-5.6",
        reasoning="xhigh",
        prompt="Produce source_selection.json",
    )
    assert command[:3] == ["codex", "exec", "--json"]
    assert command[command.index("--model") : command.index("--model") + 2] == [
        "--model",
        "gpt-5.6",
    ]
    assert command[command.index("--cd") + 1] == str(tmp_path)
    assert 'model_reasoning_effort="xhigh"' in command
    for feature in ("apps", "plugins", "remote_plugin"):
        value = f"features.{feature}=false"
        assert command[command.index(value) - 1 : command.index(value) + 1] == [
            "-c",
            value,
        ]


def test_configured_model_reads_config_without_requiring_auth_file(tmp_path: Path) -> None:
    codex_home = tmp_path / "codex-home"
    codex_home.mkdir()
    (codex_home / "config.toml").write_text(
        'model = "gpt-5.6"\nmodel_reasoning_effort = "xhigh"\n', encoding="utf-8"
    )
    assert configured_codex_model(codex_home) == "gpt-5.6"


def test_real_compiler_decodes_codex_jsonl_as_utf8(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    codex_home = tmp_path / "codex-home"
    codex_home.mkdir()
    (codex_home / "config.toml").write_text('model = "gpt-5.6"\n', encoding="utf-8")
    workspace = tmp_path / "workspace"
    captured: dict[str, object] = {}

    def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        captured.update(kwargs)
        workspace.mkdir(parents=True, exist_ok=True)
        (workspace / "queries.json").write_text(
            json.dumps(
                {
                    "contract_version": "egab.task_prior_queries.v1",
                    "queries": [
                        {
                            "query_id": f"Q{index}",
                            "bucket": bucket,
                            "query": f"fixture {bucket}",
                            "success_signal": f"Find {bucket}",
                        }
                        for index, bucket in enumerate(
                            ["benchmark", "baseline", "method", "implementation", "failure", "recent"],
                            start=1,
                        )
                    ],
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout='{"message":"Unicode output"}\n', stderr="")

    monkeypatch.setattr("scripts.run_prior_compiler_codex.subprocess.run", fake_run)

    run_prior_compiler_stage(
        stage="query-generation",
        workspace=workspace,
        model="gpt-5.6",
        reasoning="xhigh",
        prompt="fixture",
        codex_home=codex_home,
    )

    assert captured["encoding"] == "utf-8"
    assert captured["errors"] == "replace"


def test_replay_mode_copies_only_declared_outputs(tmp_path: Path) -> None:
    replay = tmp_path / "replay"
    replay.mkdir()
    (replay / "source_selection.json").write_text(
        json.dumps({"selected": []}), encoding="utf-8"
    )
    workspace = tmp_path / "workspace"
    copied = replay_stage_outputs("source-selection", replay, workspace)
    assert copied == [workspace / "source_selection.json"]
    assert json.loads(copied[0].read_text(encoding="utf-8")) == {"selected": []}
    (replay / "unexpected.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="unexpected replay outputs"):
        replay_stage_outputs("source-selection", replay, tmp_path / "other")


def test_replay_stage_records_zero_model_calls_and_output_hashes(tmp_path: Path) -> None:
    replay = tmp_path / "replay"
    replay.mkdir()
    payload = {"evidence": []}
    (replay / "evidence_candidates.json").write_text(json.dumps(payload), encoding="utf-8")
    (replay / "prior_candidate.json").write_text(
        json.dumps({"routes": []}), encoding="utf-8"
    )
    workspace = tmp_path / "workspace"

    status = run_prior_compiler_stage(
        stage="evidence-prior",
        workspace=workspace,
        model="gpt-5.6",
        reasoning="xhigh",
        prompt="fixture replay",
        replay_dir=replay,
    )

    assert status["status"] == "ok"
    assert status["mode"] == "replay"
    assert status["model_invocations"] == 0
    assert status["automatic_retries"] == 0
    expected = hashlib.sha256((workspace / "evidence_candidates.json").read_bytes()).hexdigest()
    assert status["output_sha256"]["evidence_candidates.json"] == expected
    persisted = json.loads(
        (workspace / "prior_compiler_stage_status.json").read_text(encoding="utf-8")
    )
    assert persisted == status


def test_task_belief_replay_stage_declares_exact_outputs(tmp_path: Path) -> None:
    replay = tmp_path / "replay"
    replay.mkdir()
    payloads = {
        "evidence_candidates.json": {"evidence": []},
        "claim_candidates.json": {"claims": []},
        "claims_assessments.json": {"assessments": []},
    }
    for name, payload in payloads.items():
        (replay / name).write_text(json.dumps(payload), encoding="utf-8")

    status = run_prior_compiler_stage(
        stage="evidence-belief",
        workspace=tmp_path / "workspace",
        model="gpt-5.6",
        reasoning="xhigh",
        prompt="fixture",
        replay_dir=replay,
    )

    assert set(status["output_sha256"]) == set(payloads)


@pytest.mark.parametrize(
    "invalid_name",
    [
        "evidence_candidates.json",
        "claim_candidates.json",
        "claims_assessments.json",
    ],
)
def test_task_belief_stage_rejects_root_array_outputs(
    tmp_path: Path, invalid_name: str
) -> None:
    replay = tmp_path / "replay"
    replay.mkdir()
    payloads: dict[str, object] = {
        "evidence_candidates.json": {"evidence": []},
        "claim_candidates.json": {"claims": []},
        "claims_assessments.json": {"assessments": []},
    }
    payloads[invalid_name] = []
    for name, payload in payloads.items():
        (replay / name).write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="root object"):
        run_prior_compiler_stage(
            stage="evidence-belief",
            workspace=tmp_path / "workspace",
            model="gpt-5.6",
            reasoning="xhigh",
            prompt="fixture",
            replay_dir=replay,
        )
