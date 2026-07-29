from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts import build_mlgym_satlib_canary as builder
from scripts import mlgym_satlib_owner_launcher as launcher
from scripts.mlgym_satlib_owner_launcher import (
    TASK_ID,
    audit_candidate_source,
    evaluator_sha256,
    main as launcher_main,
    paired_call_order,
)


ROOT = Path(__file__).resolve().parents[1]


def _write_dimacs(path: Path, literal: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"c fixture\np cnf 20 1\n{literal} 0\n%\n", encoding="ascii")


def _visible_workspace(root: Path) -> Path:
    root.mkdir()
    for name in builder.AGENT_FILES:
        if name == "task_contract.json":
            payload = {
                "contract_version": "egab.mlgym_satlib_task.v1",
                "task_id": TASK_ID,
                "condition": "condition_agnostic",
                "allowed_edit_surface": ["heuristic.py"],
                "metric_key": "correctness_conditioned_mean_speedup",
                "metric_direction": "increase",
            }
            (root / name).write_text(json.dumps(payload), encoding="utf-8")
        else:
            (root / name).write_text(f"fixture:{name}\n", encoding="utf-8")
    (root / "ignored.txt").write_text("must not be exposed\n", encoding="utf-8")
    cache = root / "__pycache__"
    cache.mkdir()
    (cache / "heuristic.pyc").write_bytes(b"not a real pyc")
    return root


def _small_sources(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    uf_root = tmp_path / "uf"
    uuf_root = tmp_path / "uuf"
    for index in range(1, 9):
        _write_dimacs(uf_root / f"uf-{index:02d}.cnf", index)
        _write_dimacs(uuf_root / f"uuf-{index:02d}.cnf", -index)
    uf_archive = tmp_path / "uf.tar.gz"
    uuf_archive = tmp_path / "uuf.tar.gz"
    uf_archive.write_bytes(b"uf fixture")
    uuf_archive.write_bytes(b"uuf fixture")
    monkeypatch.setattr(builder, "SOURCE_COUNT_PER_CLASS", 8)
    monkeypatch.setattr(builder, "PUBLIC_COUNT_PER_CLASS", 2)
    monkeypatch.setattr(builder, "HIDDEN_COUNT_PER_CLASS", 3)
    monkeypatch.setattr(
        builder, "UF50_SHA256", hashlib.sha256(uf_archive.read_bytes()).hexdigest()
    )
    monkeypatch.setattr(
        builder, "UUF50_SHA256", hashlib.sha256(uuf_archive.read_bytes()).hexdigest()
    )
    return {
        "uf_root": uf_root,
        "uuf_root": uuf_root,
        "uf_archive": uf_archive,
        "uuf_archive": uuf_archive,
    }


def _build_small(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str) -> Path:
    sources = _small_sources(tmp_path, monkeypatch)
    output = tmp_path / name
    builder.build(
        output=output,
        launcher=ROOT / "scripts" / "mlgym_satlib_owner_launcher.py",
        visible_workspace=_visible_workspace(tmp_path / f"visible-{name}"),
        **sources,
    )
    return output


def test_parse_dimacs_supports_wrapped_clauses_and_rejects_bad_input(
    tmp_path: Path,
) -> None:
    valid = tmp_path / "valid.cnf"
    valid.write_text("p cnf 3 2\n1 -2\n3 0\n-1 0\n", encoding="ascii")
    assert builder.parse_dimacs(valid) == [[1, -2, 3], [-1]]

    invalid = tmp_path / "invalid.cnf"
    invalid.write_text("p cnf 2 1\n3 0\n", encoding="ascii")
    with pytest.raises(ValueError, match="variable range"):
        builder.parse_dimacs(invalid)


def test_builder_freezes_deterministic_disjoint_splits_and_declared_files_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = _build_small(tmp_path, monkeypatch, "first")
    first_config = json.loads(
        (first / "owner_eval" / "owner_config.json").read_text(encoding="utf-8")
    )
    first_manifest = json.loads(
        (first / "build_manifest.json").read_text(encoding="utf-8")
    )

    second = _build_small(tmp_path, monkeypatch, "second")
    second_config = json.loads(
        (second / "owner_eval" / "owner_config.json").read_text(encoding="utf-8")
    )
    public = {json.dumps(row["clauses"]) for row in first_config["public"]}
    hidden = {json.dumps(row["clauses"]) for row in first_config["hidden"]}
    warmup = json.dumps(first_config["warmup"]["clauses"])

    assert first_config == second_config
    assert len(public) == 4
    assert len(hidden) == 6
    assert public.isdisjoint(hidden)
    assert warmup not in public | hidden
    assert {path.name for path in (first / "agent_seed").iterdir()} == set(
        builder.AGENT_FILES
    )
    assert first_manifest["condition"] == "condition_agnostic"
    assert first_manifest["selection_status"] == "frozen_before_native_or_treatment"
    assert first_manifest["owner_config_sha256"] == hashlib.sha256(
        (first / "owner_eval" / "owner_config.json").read_bytes()
    ).hexdigest()
    assert first_manifest["evaluator_sha256"] == evaluator_sha256(first / "owner_eval")


def test_candidate_audit_and_pairing_order() -> None:
    valid = (
        "def heuristic_fn(clauses, assignments, conflicts, history, level):\n"
        "    return None, True\n"
    )
    assert audit_candidate_source(valid) == []
    assert "forbidden_import:os" in audit_candidate_source(
        "import os\n" + valid
    )
    assert "forbidden_name:open" in audit_candidate_source(
        valid.replace("return None, True", "open('x')\n    return None, True")
    )
    assert "forbidden_attribute:_os" in audit_candidate_source(
        "import random\n"
        + valid.replace("return None, True", "return random._os.getcwd(), True")
    )
    labels = [
        paired_call_order(rep, index)[0]
        for rep in range(3)
        for index in range(50)
    ]
    assert labels.count("candidate") == labels.count("baseline") == 75


def test_invalid_submission_is_counted_without_starting_worker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    package = _build_small(tmp_path, monkeypatch, "invalid-package")
    workspace = package / "agent_seed"
    (workspace / "heuristic.py").write_text(
        "import os\n\ndef heuristic_fn(a, b, c, d, e):\n    return os.getcwd(), True\n",
        encoding="utf-8",
    )
    output = tmp_path / "round-001"

    assert launcher_main(
        [
            "--task-id",
            TASK_ID,
            "--phase",
            "smoke",
            "--experiment-root",
            str(tmp_path),
            "--owner-evaluator-root",
            str(package / "owner_eval"),
            "--workspace",
            str(workspace),
            "--output-dir",
            str(output),
        ]
    ) == 0
    metrics = json.loads((output / "metrics.json").read_text(encoding="utf-8"))

    assert metrics["status"] == "invalid_submission"
    assert metrics["problem_count"] == 4
    assert metrics["valid_count"] == 0
    assert metrics["invalid_count"] == 4
    assert metrics["invalid_submission_rate"] == 1.0
    assert metrics["correctness_conditioned_mean_speedup"] == 0.0
    assert metrics["audit_error_count"] >= 1


@pytest.mark.parametrize(
    ("failed_role", "expected_status"),
    [("candidate", "invalid_submission"), ("baseline", "evaluation_error")],
)
def test_warmup_failure_is_attributed_to_the_correct_layer(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failed_role: str,
    expected_status: str,
) -> None:
    class Worker:
        def __init__(self, role: str) -> None:
            self.role = role

    def fake_start(
        heuristic_path: Path, solver_path: Path, owner_root: Path, cpu_index: int
    ) -> Worker:
        del solver_path, owner_root, cpu_index
        role = "baseline" if heuristic_path.name.startswith("baseline") else "candidate"
        return Worker(role)

    def fake_call(
        worker: Worker, clauses: list[list[int]], timeout_seconds: float
    ) -> dict[str, object]:
        del clauses, timeout_seconds
        if worker.role == failed_role:
            return {"status": "error", "error": "fixture_failure"}
        return {"status": "ok", "value": True, "decisions": 1, "elapsed_ns": 100}

    monkeypatch.setattr(launcher, "_start_worker", fake_start)
    monkeypatch.setattr(launcher, "_worker_call", fake_call)
    monkeypatch.setattr(launcher, "_stop_worker", lambda worker: None)
    monkeypatch.setattr(
        launcher.os, "sched_getaffinity", lambda pid: {0}, raising=False
    )
    candidate = tmp_path / "candidate.py"
    baseline = tmp_path / "baseline.py"
    solver = tmp_path / "solver.py"
    owner = tmp_path / "owner"
    owner.mkdir()
    for path in (candidate, baseline, solver):
        path.write_text("fixture\n", encoding="utf-8")

    metrics = launcher.evaluate_candidate(
        candidate_path=candidate,
        baseline_path=baseline,
        solver_path=solver,
        owner_root=owner,
        config={
            "timing_repetitions": 1,
            "instance_timeout_seconds": 1.0,
            "warmup": {"clauses": [[1]]},
            "public": [{"id": "public-001", "clauses": [[1]], "expected": True}],
        },
        split="public",
    )

    assert metrics["status"] == expected_status
    assert metrics["valid_count"] == 0
    assert metrics["invalid_count"] == 1
    assert metrics["correctness_rate"] == 0.0
