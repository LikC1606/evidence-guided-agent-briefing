from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "make_stage_artifact_manifest.py"
ARMS = ("NATIVE", "DIRECT_CONTENT", "EGAB_STATIC", "EGAB_GENERIC_UPDATE", "EGAB_DYNAMIC")
TASKS = ("vectorization", "yelp", "whoandwhen")
BRIEF_ARM = {"DIRECT_CONTENT": "direct_brief.md", "EGAB_STATIC": "agent_brief.md",
             "EGAB_GENERIC_UPDATE": "agent_brief.md", "EGAB_DYNAMIC": "agent_brief.md"}


def _make_brief_text(task: str, arm: str) -> str:
    return f"frozen brief task={task} arm={arm}"


def _make_valid_slot(ws: Path, task: str, arm: str, valid: bool = True) -> None:
    norm = ws / "normalized"
    norm.mkdir(parents=True, exist_ok=True)
    # The mounted brief is a byte-copy of the frozen task input brief (real behavior),
    # so its hash must equal the input brief hash recorded in the manifest.
    input_brief = (ws.parents[2] / "input" / f"agent_brief_{task}.md")
    outcome = {"valid": valid, "best_score": 0.5 if valid else None, "baseline_score": 0.4,
               "evaluation_count": 3, "runner_contract": {"model": "glm-flash", "runner": "codex",
               "max_evaluations": 3}, "mounted_artifacts": [BRIEF_ARM[arm]] if arm in BRIEF_ARM else [],
               "source_valid": True}
    (norm / "outcome_result.json").write_text(json.dumps(outcome))
    (norm / "evaluation_history.jsonl").write_text("{}")
    audit = {"status": "ok", "budget_audit": {"status": "ok", "evaluation_count": 3},
             "model_audit": {"status": "ok", "model": "glm-flash"},
             "immutable_file_audit": {"status": "ok"}}
    (norm / "post_run_audit.json").write_text(json.dumps(audit))
    if arm in BRIEF_ARM:
        (ws / BRIEF_ARM[arm]).write_text(input_brief.read_text())


def _run(run_root, extra=None, env_add=None):
    cmd = [sys.executable, str(SCRIPT), str(run_root), "--stage", "stage-b"] + (extra or [])
    env = None
    if env_add:
        env = dict(__import__("os").environ)
        env.update(env_add)
    return subprocess.run(cmd, capture_output=True, text=True, env=env)


def _make_inputs(ws_root: Path) -> None:
    (ws_root / "input").mkdir(parents=True)
    for task in TASKS:
        (ws_root / "input" / f"agent_brief_{task}.md").write_text(_make_brief_text(task, "input"))
        for rep in (0, 1):
            for arm in ARMS:
                _make_valid_slot(ws_root / task / f"rep{rep}" / f"{arm}_ws", task, arm)


def test_manifest_full_coverage_and_atomic_write(tmp_path: Path) -> None:
    ws_root = tmp_path / "stage-b"
    _make_inputs(ws_root)

    completed = _run(ws_root)
    assert completed.returncode == 0, completed.stderr
    manifest_path = ws_root / "stage_b_manifest.json"
    assert manifest_path.is_file()
    manifest = json.loads(manifest_path.read_text())
    assert manifest["coverage"] == {"valid": 30, "invalid": 0, "missing": 0}
    assert manifest["manifest_ok"] is True
    # Brief hash must match frozen input brief (end-to-end consumption link).
    egab = manifest["slots"]["vectorization/rep0/EGAB_STATIC"]
    assert egab["brief_artifact"]["sha256"] == manifest["input_briefs"]["vectorization"]["sha256"]
    # Atomic sidecar present and matches manifest bytes.
    sha = (ws_root / "stage_b_manifest.json.sha256").read_text().split()[0]
    import hashlib
    assert hashlib.sha256(manifest_path.read_bytes()).hexdigest() == sha


def test_manifest_detects_nfs_loss_and_does_not_overwrite(tmp_path: Path) -> None:
    ws_root = tmp_path / "stage-b"
    _make_inputs(ws_root)
    # Simulate NFS loss: a slot claims valid but its mounted brief file is gone.
    lost = ws_root / "vectorization" / "rep0" / "EGAB_STATIC_ws"
    (lost / BRIEF_ARM["EGAB_STATIC"]).unlink()

    # Place a sentinel manifest that must NOT be overwritten on failure.
    manifest_path = ws_root / "stage_b_manifest.json"
    manifest_path.write_text("SENTINEL-MUST-SURVIVE")
    completed = _run(ws_root)
    assert completed.returncode == 1, completed.stderr
    assert "NFS loss" in completed.stdout
    # The prior manifest is preserved on failure (no silent overwrite).
    assert manifest_path.read_text() == "SENTINEL-MUST-SURVIVE"
