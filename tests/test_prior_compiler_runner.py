import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from scripts.prior_compiler_prompts import (
    evidence_and_prior_prompt,
    query_generation_prompt,
    source_selection_prompt,
)
from scripts.run_prior_compiler_codex import (
    _validate_declared_outputs,
    build_codex_command,
    configured_codex_model,
    hash_input_paths,
    replay_stage_outputs,
    run_prior_compiler_stage,
    latent_prior_bundle_schema,
    task_belief_bundle_schema,
)
from scripts.run_task_prior_pipeline import _compiler_replay_dir


ROOT = Path(__file__).resolve().parents[1]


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
    assert "include_paths must be empty for paper, page, and metadata_only" in prompt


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


def test_task_belief_prompt_declares_evidence_schema_and_bounded_source_reading(
    tmp_path: Path,
) -> None:
    prompt = evidence_and_prior_prompt(
        tmp_path / "task_contract.json",
        tmp_path / "sources",
        prior_mode="dynamic-task-belief",
    )

    assert "Every evidence row must contain exactly" in prompt
    assert "evidence_id, source_id, evidence_kind, claim, quote, locator" in prompt
    assert "task_relation, route_implication, limitations, confidence, and review_status" in prompt
    assert "Write exactly 5 claims" in prompt
    assert "Read each source.json first" in prompt
    assert "Never inspect .git directories or raw PDF binaries" in prompt
    assert "Do not recursively enumerate the sources directory" in prompt
    assert "Write exactly three JSON files" in prompt
    assert "Use tools to create those files" in prompt


def test_task_belief_bundle_schema_is_strict_and_bounded() -> None:
    schema = task_belief_bundle_schema()

    assert schema["required"] == ["evidence", "claims", "assessments"]
    assert schema["additionalProperties"] is False
    assert schema["properties"]["evidence"]["minItems"] == 5
    assert schema["properties"]["evidence"]["maxItems"] == 8
    assert schema["properties"]["claims"]["minItems"] == 5
    assert schema["properties"]["claims"]["maxItems"] == 5
    claim_item = schema["properties"]["claims"]["items"]
    assert "claim_role" in claim_item["required"]
    assert claim_item["properties"]["claim_role"]["enum"] == [
        "mechanism_prior",
        "procedure_guardrail",
    ]
    evidence_item = schema["properties"]["evidence"]["items"]
    assert evidence_item["properties"]["quote"]["pattern"] == r"^[^\r\n]+$"
    assert evidence_item["properties"]["locator"]["properties"]["page"] == {
        "type": "integer",
        "minimum": 1,
    }


def test_latent_prior_prompt_and_schema_exclude_route_selection(tmp_path: Path) -> None:
    prompt = evidence_and_prior_prompt(
        tmp_path / "task_contract.json",
        tmp_path / "sources",
        prior_mode="latent-scientific-prior",
    )
    schema = latent_prior_bundle_schema()

    assert "P(z | task, literature)" in prompt
    assert "latent scientific properties" in prompt
    assert "does not define p(route)" in " ".join(prompt.lower().split())
    assert "Do not propose, name, rank, prioritize" in prompt
    assert "Get-Content -Encoding UTF8" in prompt
    assert "never replace source newlines with NUL bytes" in prompt
    assert schema["required"] == ["evidence", "properties", "assessments"]
    assert schema["properties"]["properties"]["minItems"] == 0
    assert schema["properties"]["assessments"]["minItems"] == 0
    assert "routes" not in schema["properties"]
    quote_schema = schema["properties"]["evidence"]["items"]["properties"]["quote"]
    assert "pattern" not in quote_schema
    locator_schema = schema["properties"]["evidence"]["items"]["properties"]["locator"]
    assert locator_schema["properties"]["page"] == {"type": "integer", "minimum": 1}
    property_item = schema["properties"]["properties"]["items"]
    assert property_item["properties"]["property_type"]["enum"] == [
        "property",
        "mechanism",
        "assumption",
        "failure_mode",
    ]
    for forbidden in ("route_id", "priority", "first_experiment", "intervention_dimension"):
        assert forbidden not in repr(schema)


def test_decision_prior_schema_adds_utility_bridge_without_routes(tmp_path: Path) -> None:
    prompt = evidence_and_prior_prompt(
        tmp_path / "task_contract.json",
        tmp_path / "sources",
        prior_mode="decision-separating-prior",
    )
    schema = latent_prior_bundle_schema(decision_separating=True)
    properties = schema["properties"]["properties"]["items"]["properties"]

    assert "utility_if_true" in properties
    assert "utility_if_false" in properties
    assert "discriminating_observation" in properties
    assert "algorithm-agnostic" in prompt
    assert "two states favoring the same broad" in " ".join(prompt.split())
    assert "routes" not in schema["properties"]
    assert schema["properties"]["properties"]["minItems"] == 0
    assert schema["properties"]["properties"]["maxItems"] == 3


def test_decision_stage_rejects_more_than_three_workspace_properties(
    tmp_path: Path,
) -> None:
    (tmp_path / "evidence_candidates.json").write_text(
        json.dumps({"evidence": []}), encoding="utf-8"
    )
    (tmp_path / "property_candidates.json").write_text(
        json.dumps({"properties": [{"property_id": value} for value in range(4)]}),
        encoding="utf-8",
    )
    (tmp_path / "property_assessments.json").write_text(
        json.dumps({"assessments": []}), encoding="utf-8"
    )

    with pytest.raises(ValueError, match="zero to three latent properties"):
        _validate_declared_outputs("evidence-decision", tmp_path)


def test_decision_stage_accepts_one_workspace_property(tmp_path: Path) -> None:
    (tmp_path / "evidence_candidates.json").write_text(
        json.dumps({"evidence": []}), encoding="utf-8"
    )
    (tmp_path / "property_candidates.json").write_text(
        json.dumps({"properties": [{"property_id": "P001"}]}),
        encoding="utf-8",
    )
    (tmp_path / "property_assessments.json").write_text(
        json.dumps({"assessments": []}), encoding="utf-8"
    )

    outputs = _validate_declared_outputs("evidence-decision", tmp_path)

    assert [path.name for path in outputs] == [
        "evidence_candidates.json",
        "property_candidates.json",
        "property_assessments.json",
    ]


def test_decision_stage_accepts_empty_workspace_properties(tmp_path: Path) -> None:
    (tmp_path / "evidence_candidates.json").write_text(
        json.dumps({"evidence": []}), encoding="utf-8"
    )
    (tmp_path / "property_candidates.json").write_text(
        json.dumps({"properties": []}), encoding="utf-8"
    )
    (tmp_path / "property_assessments.json").write_text(
        json.dumps({"assessments": []}), encoding="utf-8"
    )

    outputs = _validate_declared_outputs("evidence-decision", tmp_path)

    assert [path.name for path in outputs] == [
        "evidence_candidates.json",
        "property_candidates.json",
        "property_assessments.json",
    ]


def test_real_latent_stage_uses_workspace_files_without_complex_output_schema(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    codex_home = tmp_path / "codex-home"
    codex_home.mkdir()
    (codex_home / "config.toml").write_text('model = "gpt-5.6"\n', encoding="utf-8")
    workspace = tmp_path / "workspace"

    def fake_run(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        assert "--output-schema" not in command
        assert "--output-last-message" not in command
        (workspace / "evidence_candidates.json").write_text(
            json.dumps({"evidence": []}), encoding="utf-8"
        )
        (workspace / "property_candidates.json").write_text(
            json.dumps({"properties": []}), encoding="utf-8"
        )
        (workspace / "property_assessments.json").write_text(
            json.dumps({"assessments": []}), encoding="utf-8"
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr("scripts.run_prior_compiler_codex.subprocess.run", fake_run)
    status = run_prior_compiler_stage(
        stage="evidence-latent",
        workspace=workspace,
        model="gpt-5.6",
        reasoning="xhigh",
        prompt="fixture",
        codex_home=codex_home,
    )

    assert status["status"] == "ok"
    assert status["output_transport"] == "workspace_files"
    assert json.loads((workspace / "property_candidates.json").read_text()) == {
        "properties": []
    }
    assert json.loads((workspace / "property_assessments.json").read_text()) == {
        "assessments": []
    }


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


def test_command_can_capture_schema_constrained_final_output(tmp_path: Path) -> None:
    schema = tmp_path / "schema.json"
    output = tmp_path / "bundle.json"
    command = build_codex_command(
        codex_binary=Path("codex"),
        workspace=tmp_path,
        model="gpt-5.6",
        reasoning="xhigh",
        prompt="Return the bundle",
        output_schema=schema,
        output_last_message=output,
    )

    assert command[command.index("--output-schema") + 1] == str(schema)
    assert command[command.index("--output-last-message") + 1] == str(output)


def test_real_task_belief_stage_uses_workspace_files_without_complex_output_schema(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    codex_home = tmp_path / "codex-home"
    codex_home.mkdir()
    (codex_home / "config.toml").write_text('model = "gpt-5.6"\n', encoding="utf-8")
    workspace = tmp_path / "workspace"

    def fake_run(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        assert "--output-schema" not in command
        assert "--output-last-message" not in command
        (workspace / "evidence_candidates.json").write_text(
            json.dumps({"evidence": []}), encoding="utf-8"
        )
        (workspace / "claim_candidates.json").write_text(
            json.dumps({"claims": []}), encoding="utf-8"
        )
        (workspace / "claims_assessments.json").write_text(
            json.dumps({"assessments": []}), encoding="utf-8"
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr("scripts.run_prior_compiler_codex.subprocess.run", fake_run)

    status = run_prior_compiler_stage(
        stage="evidence-belief",
        workspace=workspace,
        model="gpt-5.6",
        reasoning="xhigh",
        prompt="fixture",
        codex_home=codex_home,
    )

    assert status["status"] == "ok"
    assert status["output_transport"] == "workspace_files"
    assert json.loads((workspace / "evidence_candidates.json").read_text()) == {
        "evidence": []
    }
    assert json.loads((workspace / "claim_candidates.json").read_text()) == {
        "claims": []
    }
    assert json.loads((workspace / "claims_assessments.json").read_text()) == {
        "assessments": []
    }


def test_compiler_cli_prefers_its_active_worktree_over_pythonpath(tmp_path: Path) -> None:
    poisoned = tmp_path / "poisoned"
    package = poisoned / "scripts"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "prior_compiler_prompts.py").write_text(
        'raise RuntimeError("wrong worktree imported")\n', encoding="utf-8"
    )
    env = {**os.environ, "PYTHONPATH": str(poisoned)}

    completed = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "run_prior_compiler_codex.py"), "--help"],
        cwd=tmp_path,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert completed.returncode == 0, completed.stderr
    assert "evidence-belief" in completed.stdout


def test_configured_model_reads_config_without_requiring_auth_file(tmp_path: Path) -> None:
    codex_home = tmp_path / "codex-home"
    codex_home.mkdir()
    (codex_home / "config.toml").write_text(
        'model = "gpt-5.6"\nmodel_reasoning_effort = "xhigh"\n', encoding="utf-8"
    )
    assert configured_codex_model(codex_home) == "gpt-5.6"


def test_explicit_compiler_model_may_override_default_alias(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    codex_home = tmp_path / "codex-home"
    codex_home.mkdir()
    (codex_home / "config.toml").write_text('model = "gpt-5.6-sol"\n', encoding="utf-8")
    workspace = tmp_path / "workspace"

    def fake_run(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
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
        assert command[command.index("--model") + 1] == "gpt-5.6"
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr("scripts.run_prior_compiler_codex.subprocess.run", fake_run)

    status = run_prior_compiler_stage(
        stage="query-generation",
        workspace=workspace,
        model="gpt-5.6",
        reasoning="xhigh",
        prompt="fixture",
        codex_home=codex_home,
    )

    assert status["model"] == "gpt-5.6"
    assert status["configured_default_model"] == "gpt-5.6-sol"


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


def test_timeout_after_valid_declared_outputs_is_recorded_as_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    codex_home = tmp_path / "codex-home"
    codex_home.mkdir()
    (codex_home / "config.toml").write_text('model = "gpt-5.6"\n', encoding="utf-8")
    workspace = tmp_path / "workspace"

    def fake_run(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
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
        raise subprocess.TimeoutExpired(command, 10, output="partial", stderr="late exit")

    monkeypatch.setattr("scripts.run_prior_compiler_codex.subprocess.run", fake_run)

    status = run_prior_compiler_stage(
        stage="query-generation",
        workspace=workspace,
        model="gpt-5.6",
        reasoning="xhigh",
        prompt="fixture",
        codex_home=codex_home,
        timeout_seconds=10,
    )

    assert status["status"] == "ok"
    assert status["timed_out_after_outputs"] is True
    assert status["returncode"] is None
    assert (workspace / "prior_compiler_stdout.jsonl").read_text(encoding="utf-8") == "partial"


def test_timeout_without_declared_outputs_still_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    codex_home = tmp_path / "codex-home"
    codex_home.mkdir()
    (codex_home / "config.toml").write_text('model = "gpt-5.6"\n', encoding="utf-8")
    workspace = tmp_path / "workspace"

    def fake_run(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(
            command,
            10,
            output="partial diagnostic",
            stderr="timeout diagnostic",
        )

    monkeypatch.setattr("scripts.run_prior_compiler_codex.subprocess.run", fake_run)

    with pytest.raises(subprocess.TimeoutExpired):
        run_prior_compiler_stage(
            stage="query-generation",
            workspace=workspace,
            model="gpt-5.6",
            reasoning="xhigh",
            prompt="fixture",
            codex_home=codex_home,
            timeout_seconds=10,
        )

    assert (workspace / "prior_compiler_stdout.jsonl").read_text(
        encoding="utf-8"
    ) == "partial diagnostic"
    assert (workspace / "prior_compiler_stderr.log").read_text(
        encoding="utf-8"
    ) == "timeout diagnostic"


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


def test_bound_replay_rejects_outputs_without_an_input_snapshot(tmp_path: Path) -> None:
    replay = tmp_path / "replay"
    replay.mkdir()
    (replay / "queries.json").write_text(
        json.dumps({"queries": []}), encoding="utf-8"
    )

    with pytest.raises(ValueError, match="replay input binding is missing"):
        run_prior_compiler_stage(
            stage="query-generation",
            workspace=tmp_path / "workspace",
            model="gpt-5.6",
            reasoning="xhigh",
            prompt="fixture",
            replay_dir=replay,
            input_sha256={"task_contract": "expected"},
        )


def test_source_input_hash_ignores_retrieval_time_but_binds_content(tmp_path: Path) -> None:
    sources = tmp_path / "sources"
    source = sources / "S001"
    source.mkdir(parents=True)
    (source / "parsed.md").write_text("Exact evidence.\n", encoding="utf-8")
    record = {"source_id": "S001", "title": "Paper", "retrieved_at": "time-one"}
    (source / "source.json").write_text(json.dumps(record), encoding="utf-8")
    first = hash_input_paths({"sources": sources})

    record["retrieved_at"] = "time-two"
    (source / "source.json").write_text(json.dumps(record), encoding="utf-8")
    second = hash_input_paths({"sources": sources})
    assert second == first

    (source / "parsed.md").write_text("Changed evidence.\n", encoding="utf-8")
    assert hash_input_paths({"sources": sources}) != first


def test_source_input_hash_excludes_git_runtime_state(tmp_path: Path) -> None:
    repository = tmp_path / "sources" / "S001" / "repo"
    repository.mkdir(parents=True)
    (repository / "README.md").write_text("Evidence.\n", encoding="utf-8")
    git_state = repository / ".git" / "logs"
    git_state.mkdir(parents=True)
    (git_state / "HEAD").write_text("first clone path\n", encoding="utf-8")
    first = hash_input_paths({"sources": tmp_path / "sources"})

    (git_state / "HEAD").write_text("different clone path\n", encoding="utf-8")
    assert hash_input_paths({"sources": tmp_path / "sources"}) == first


def test_bound_replay_rejects_a_different_input_snapshot(tmp_path: Path) -> None:
    replay = tmp_path / "replay"
    replay.mkdir()
    output = replay / "queries.json"
    output.write_text(json.dumps({"queries": []}), encoding="utf-8")
    (replay / "prior_compiler_stage_status.json").write_text(
        json.dumps(
            {
                "stage": "query-generation",
                "input_sha256": {"task_contract": "recorded"},
                "output_sha256": {
                    "queries.json": hashlib.sha256(output.read_bytes()).hexdigest()
                },
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="replay input snapshot mismatch"):
        run_prior_compiler_stage(
            stage="query-generation",
            workspace=tmp_path / "workspace",
            model="gpt-5.6",
            reasoning="xhigh",
            prompt="fixture",
            replay_dir=replay,
            input_sha256={"task_contract": "expected"},
        )


def test_bound_replay_accepts_the_exact_input_and_output_snapshots(tmp_path: Path) -> None:
    task_contract = tmp_path / "task.json"
    task_contract.write_text('{"task_id":"fixture"}', encoding="utf-8")
    input_hashes = hash_input_paths({"task_contract": task_contract})
    replay = tmp_path / "replay"
    replay.mkdir()
    output = replay / "source_selection.json"
    output.write_text(json.dumps({"selected": []}), encoding="utf-8")
    (replay / "prior_compiler_stage_status.json").write_text(
        json.dumps(
            {
                "stage": "source-selection",
                "input_sha256": input_hashes,
                "output_sha256": {
                    "source_selection.json": hashlib.sha256(output.read_bytes()).hexdigest()
                },
            }
        ),
        encoding="utf-8",
    )

    status = run_prior_compiler_stage(
        stage="source-selection",
        workspace=tmp_path / "workspace",
        model="gpt-5.6",
        reasoning="xhigh",
        prompt="fixture",
        replay_dir=replay,
        input_sha256=input_hashes,
    )

    assert status["mode"] == "replay"
    assert status["model_invocations"] == 0
    assert status["input_sha256"] == input_hashes


def test_pipeline_replays_only_stage_directories_with_status_binding(
    tmp_path: Path,
) -> None:
    replay_root = tmp_path / "replay"
    existing = replay_root / "query-generation"
    existing.mkdir(parents=True)
    status = existing / "prior_compiler_stage_status.json"

    assert _compiler_replay_dir(replay_root, "query-generation") is None
    status.write_text("{}", encoding="utf-8")
    assert _compiler_replay_dir(replay_root, "query-generation") == existing
    assert _compiler_replay_dir(replay_root, "source-selection") is None
    assert _compiler_replay_dir(None, "query-generation") is None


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
