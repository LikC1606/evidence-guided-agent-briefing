import json
import subprocess
from types import SimpleNamespace
from pathlib import Path

import pytest
import scripts.run_autoresearch_symbolic_round as adapter_module

from scripts.run_autoresearch_symbolic_round import (
    AutoResearchRound,
    build_codex_command,
    inspect_autoresearch_checkout,
    render_prompt,
    run_autoresearch_round,
    validate_round_outputs,
)
from scripts.symbolic_strategy_contract import fallback_strategy


def make_job(tmp_path: Path) -> AutoResearchRound:
    return AutoResearchRound(
        codex_binary=Path("codex.exe"),
        execution_codex_home=tmp_path / "codex_gpt54",
        autoresearch_root=tmp_path / "autoresearch",
        workspace=tmp_path / "workspace",
        arm="NO_BRIEF",
        round_index=1,
    )


def test_autoresearch_prompt_limits_agent_to_strategy() -> None:
    prompt = render_prompt(Path("workspace"), "FREE_TEXT_BRIEF", 2)

    assert "program.md" in prompt
    assert "strategy.json" in prompt
    assert "Do not run the hidden scorer" in prompt
    assert "private/answer_key.json" in prompt
    assert "do not read" in prompt.lower()
    assert "one bounded round" in prompt.lower()


def test_autoresearch_uses_gpt54_execution_home(tmp_path: Path) -> None:
    job = make_job(tmp_path)

    command, env = build_codex_command(job)

    assert "exec" in command
    assert "--ephemeral" in command
    assert "--ignore-rules" in command
    assert "--skip-git-repo-check" in command
    assert "--model" in command and "gpt-5.4" in command
    assert env["CODEX_HOME"] == str(job.execution_codex_home)
    assert str(job.workspace) in command


def test_checkout_provenance_requires_official_clean_git_checkout(tmp_path: Path) -> None:
    root = tmp_path / "autoresearch"
    root.mkdir()
    subprocess.run(["git", "init"], cwd=root, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True)
    subprocess.run(
        ["git", "remote", "add", "origin", "https://github.com/karpathy/autoresearch.git"],
        cwd=root,
        check=True,
    )
    (root / "program.md").write_text("test\n", encoding="utf-8")
    subprocess.run(["git", "add", "program.md"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-m", "test"], cwd=root, check=True, capture_output=True)

    report = inspect_autoresearch_checkout(root)

    assert report["status"] == "ok"
    assert report["remote"] == "https://github.com/karpathy/autoresearch.git"
    assert len(report["commit_sha"]) == 40
    (root / "dirty.txt").write_text("dirty\n", encoding="utf-8")
    with pytest.raises(ValueError, match="dirty"):
        inspect_autoresearch_checkout(root)


def test_validate_outputs_requires_complete_strategy_and_no_model_warning(tmp_path: Path) -> None:
    job = make_job(tmp_path)
    job.workspace.mkdir(parents=True)
    public = job.workspace / "public"
    public.mkdir()
    (public / "manifest.json").write_text(
        json.dumps({"problems": [{"formula_id": "p000"}]}), encoding="utf-8"
    )
    (job.workspace / "run_contract.json").write_text(
        json.dumps({"arm": "NO_BRIEF", "round": 1, "public_manifest": "public/manifest.json"}),
        encoding="utf-8",
    )
    (job.workspace / "strategy.json").write_text(
        json.dumps(fallback_strategy(["p000"], 1)), encoding="utf-8"
    )
    (job.workspace / "round_ledger.md").write_text("Round complete.\n", encoding="utf-8")

    report = validate_round_outputs(job, return_code=0, stdout="{}", stderr="")

    assert report["status"] == "ok"
    assert report["strategy_errors"] == []
    blocked = validate_round_outputs(
        job, return_code=0, stdout="{}", stderr="Defaulting to fallback metadata"
    )
    assert blocked["status"] == "failed"
    assert blocked["model_violations"] == ["fallback_model_metadata"]


def test_run_records_wall_time_and_token_usage(tmp_path: Path, monkeypatch) -> None:
    job = make_job(tmp_path)
    job.workspace.mkdir(parents=True)
    public = job.workspace / "public"
    public.mkdir()
    (public / "manifest.json").write_text(
        json.dumps({"problems": [{"formula_id": "p000"}]}), encoding="utf-8"
    )
    (job.workspace / "run_contract.json").write_text(
        json.dumps({"arm": job.arm, "round": 1, "public_manifest": "public/manifest.json"}),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        adapter_module,
        "inspect_autoresearch_checkout",
        lambda root: {"status": "ok", "remote": "https://github.com/karpathy/autoresearch.git", "commit_sha": "a" * 40},
    )
    monkeypatch.setattr(
        adapter_module,
        "inspect_model_home",
        lambda home, model, reasoning: {"status": "ok", "config_sha256": "b" * 64},
    )

    def fake_run(*args, **kwargs):
        (job.workspace / "strategy.json").write_text(
            json.dumps(fallback_strategy(["p000"], 1)), encoding="utf-8"
        )
        (job.workspace / "round_ledger.md").write_text("complete\n", encoding="utf-8")
        stdout = json.dumps(
            {"type": "turn.completed", "usage": {"input_tokens": 120, "output_tokens": 30}}
        )
        return SimpleNamespace(returncode=0, stdout=stdout, stderr="")

    monkeypatch.setattr(adapter_module.subprocess, "run", fake_run)
    ticks = iter([10.0, 12.5])
    monkeypatch.setattr(adapter_module.time, "perf_counter", lambda: next(ticks))

    report = run_autoresearch_round(job)

    assert report["status"] == "ok"
    assert report["wall_time_seconds"] == 2.5
    assert report["usage"] == {"input_tokens": 120, "output_tokens": 30}
