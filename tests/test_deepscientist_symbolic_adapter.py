import hashlib
import json
from types import SimpleNamespace
from pathlib import Path

import scripts.run_deepscientist_symbolic_round as adapter_module
from scripts.run_deepscientist_symbolic_round import (
    DeepScientistRound,
    build_command,
    install_skill,
    run_deepscientist_round,
    validate_round_outputs,
)
from scripts.symbolic_strategy_contract import fallback_strategy


ROOT = Path(__file__).resolve().parents[1]
SKILL_SOURCE = ROOT / "templates" / "deepscientist_skills" / "egab-symbolic-experiment" / "SKILL.md"


def make_job(tmp_path: Path) -> DeepScientistRound:
    return DeepScientistRound(
        python=Path("python.exe"),
        deepscientist_src=Path("DeepScientist/src"),
        ds_home=tmp_path / "ds_home",
        quest_id="symbolic-ds-policy-seed0",
        execution_codex_home=tmp_path / "codex_gpt54",
        workspace=tmp_path / "workspace",
        arm="VERIFIED_POLICY_BRIEF",
        round_index=1,
    )


def test_skill_forbids_hidden_scoring_and_native_passthrough() -> None:
    skill = SKILL_SOURCE.read_text(encoding="utf-8")

    assert "skill_role: custom" in skill
    assert "strategy.json" in skill
    assert "Do not run the hidden scorer" in skill
    assert "native-command-passthrough" not in skill


def test_adapter_invokes_real_deepscientist_cli_with_gpt54_home(tmp_path: Path) -> None:
    job = make_job(tmp_path)

    command, env = build_command(job)

    assert command[1:4] == ["-m", "deepscientist.cli", "--home"]
    assert "egab-symbolic-experiment" in command
    assert "--runner" in command and "codex" in command
    assert "--model" in command and "gpt-5.4" in command
    assert env["CODEX_HOME"] == str(job.execution_codex_home)
    assert str(job.deepscientist_src) in env["PYTHONPATH"]
    assert all("native-command-passthrough" not in part for part in command)


def test_install_skill_hash_matches_versioned_template(tmp_path: Path) -> None:
    deepscientist_src = tmp_path / "DeepScientist" / "src"

    report = install_skill(deepscientist_src)

    installed = deepscientist_src / "skills" / "egab-symbolic-experiment" / "SKILL.md"
    expected_hash = hashlib.sha256(SKILL_SOURCE.read_bytes()).hexdigest()
    assert installed.is_file()
    assert report == {"path": str(installed), "sha256": expected_hash, "status": "ok"}


def test_validate_round_outputs_requires_exact_model_and_complete_strategy(tmp_path: Path) -> None:
    job = make_job(tmp_path)
    job.workspace.mkdir(parents=True)
    public = job.workspace / "public"
    public.mkdir()
    (public / "manifest.json").write_text(
        json.dumps({"problems": [{"formula_id": "p000"}, {"formula_id": "p001"}]}),
        encoding="utf-8",
    )
    (job.workspace / "run_contract.json").write_text(
        json.dumps(
            {
                "arm": "VERIFIED_POLICY_BRIEF",
                "round": 1,
                "public_manifest": "public/manifest.json",
            }
        ),
        encoding="utf-8",
    )
    (job.workspace / "strategy.json").write_text(
        json.dumps(fallback_strategy(["p000", "p001"], 1)), encoding="utf-8"
    )
    (job.workspace / "round_ledger.md").write_text("Round 1 complete.\n", encoding="utf-8")
    stdout = json.dumps({"ok": True, "runner": "codex", "model": "gpt-5.4", "exit_code": 0})

    report = validate_round_outputs(job, return_code=0, stdout=stdout, stderr="")

    assert report["status"] == "ok"
    assert report["strategy_errors"] == []
    assert report["model"] == "gpt-5.4"


def test_validate_round_outputs_blocks_fallback_metadata(tmp_path: Path) -> None:
    job = make_job(tmp_path)
    job.workspace.mkdir(parents=True)
    (job.workspace / "run_contract.json").write_text(
        json.dumps({"arm": job.arm, "round": 1, "public_manifest": "public/manifest.json"}),
        encoding="utf-8",
    )

    report = validate_round_outputs(
        job,
        return_code=0,
        stdout=json.dumps({"ok": True, "runner": "codex", "model": "gpt-5.4", "exit_code": 0}),
        stderr="Defaulting to fallback metadata",
    )

    assert report["status"] == "failed"
    assert report["model_violations"] == ["fallback_model_metadata"]


def test_run_records_wall_time_and_token_usage(tmp_path: Path, monkeypatch) -> None:
    job = make_job(tmp_path)
    job = DeepScientistRound(
        **{**job.__dict__, "deepscientist_src": tmp_path / "DeepScientist" / "src"}
    )
    (job.deepscientist_src / "deepscientist").mkdir(parents=True)
    (job.deepscientist_src / "deepscientist" / "cli.py").write_text("", encoding="utf-8")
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
        "inspect_model_home",
        lambda home, model, reasoning: {"status": "ok", "config_sha256": "b" * 64},
    )
    monkeypatch.setattr(adapter_module, "_prepare_quest", lambda current_job, env: None)

    def fake_run(*args, **kwargs):
        (job.workspace / "strategy.json").write_text(
            json.dumps(fallback_strategy(["p000"], 1)), encoding="utf-8"
        )
        (job.workspace / "round_ledger.md").write_text("complete\n", encoding="utf-8")
        stdout = json.dumps(
            {
                "ok": True,
                "model": "gpt-5.4",
                "exit_code": 0,
                "token_usage": {"input_tokens": 80, "output_tokens": 20},
            }
        )
        return SimpleNamespace(returncode=0, stdout=stdout, stderr="")

    monkeypatch.setattr(adapter_module.subprocess, "run", fake_run)
    ticks = iter([20.0, 24.0])
    monkeypatch.setattr(adapter_module.time, "perf_counter", lambda: next(ticks))

    report = run_deepscientist_round(job)

    assert report["status"] == "ok"
    assert report["wall_time_seconds"] == 4.0
    assert report["usage"] == {"input_tokens": 80, "output_tokens": 20}
