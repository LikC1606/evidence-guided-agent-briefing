from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from scripts.build_open_dynamics_benchmark import build_task
from scripts.open_dynamics_scorer import evaluate_expression, score_submission
from scripts.task_prior_contracts import validate_task_contract


def _write_source_pair(root: Path, stem: str, rows: int = 40) -> None:
    x = np.linspace(-2.0, 2.0, rows)
    y = np.linspace(1.5, -1.5, rows)
    first = pd.DataFrame({"target": x + y + x * y, "x": x, "y": y})
    second = pd.DataFrame({"target": x**2 - y, "x": x, "y": y})
    for suffix, frame in (("1", first), ("2", second)):
        directory = root / "datasets" / f"{stem}{suffix}"
        directory.mkdir(parents=True)
        frame.to_csv(directory / f"{stem}{suffix}.tsv.gz", sep="\t", index=False)


def test_expression_evaluator_accepts_open_compositions_and_rejects_code() -> None:
    x = np.array([0.5, 1.0, 2.0])
    y = np.array([1.0, 2.0, 3.0])

    values = evaluate_expression("sin(x) + x*y/(1 + abs(y))", x=x, y=y)

    assert values == pytest.approx(np.sin(x) + x * y / (1 + np.abs(y)))
    assert evaluate_expression("x**2 - y", x=x, y=y) == pytest.approx(x**2 - y)
    with pytest.raises(ValueError, match="disallowed"):
        evaluate_expression("__import__('os').system('dir')", x=x, y=y)
    with pytest.raises(ValueError, match="disallowed"):
        evaluate_expression("np.sin(x)", x=x, y=y)


def test_score_submission_reports_hidden_nmse_for_both_equations(tmp_path: Path) -> None:
    inputs = pd.DataFrame(
        {"row_id": [0, 1, 2, 3], "x": [0.0, 1.0, 2.0, 3.0], "y": [2.0, 1.0, 0.0, -1.0]}
    )
    labels = pd.DataFrame(
        {
            "row_id": [0, 1, 2, 3],
            "rate_x": inputs["x"] + inputs["y"],
            "rate_y": inputs["x"] * inputs["y"],
        }
    )
    input_path = tmp_path / "inputs.csv"
    label_path = tmp_path / "labels.csv"
    submission_path = tmp_path / "submission.json"
    inputs.to_csv(input_path, index=False)
    labels.to_csv(label_path, index=False)
    submission_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "expressions": {"rate_x": "x + y", "rate_y": "x*y"},
            }
        ),
        encoding="utf-8",
    )

    metrics = score_submission(input_path, label_path, submission_path)

    assert metrics["mean_nmse"] == pytest.approx(0.0)
    assert metrics["solved_count"] == 2
    assert metrics["invalid_count"] == 0


def test_builder_hides_source_identity_and_produces_runnable_baseline(tmp_path: Path) -> None:
    source = tmp_path / "pmlb"
    _write_source_pair(source, "strogatz_predprey")
    task_root = tmp_path / "task"

    manifest = build_task(source, task_root, "ecological_interaction")

    assert manifest["proposal_space"] == "open"
    assert len(manifest["public_evaluator_sha256"]) == 64
    assert manifest["public_evaluator_sha256"] != manifest["evaluator_sha256"]
    assert manifest["split_counts"] == {"train": 24, "validation": 8, "test": 8}
    assert manifest["source_datasets"] == ["strogatz_predprey1", "strogatz_predprey2"]
    prior_contract = json.loads(
        (task_root / "prior_task_contract.json").read_text(encoding="utf-8")
    )
    task_contract = json.loads(
        (task_root / "workspace_seed" / "task_contract.json").read_text(encoding="utf-8")
    )
    assert validate_task_contract(prior_contract) == []
    assert task_contract["metric_key"] == "mean_nmse"
    assert task_contract["round_budget"] == 1
    assert task_contract["public_validation_entrypoint"] == "validate_public.py"
    assert task_contract["agent_context_files"] == [
        "public/train.csv",
        "public/validation_inputs.csv",
    ]
    assert "hidden" not in prior_contract["task_visible_local_files"]
    assert "public/validation_labels.csv" not in prior_contract["task_visible_local_files"]
    assert "public/test_inputs.csv" not in prior_contract["task_visible_local_files"]
    program = (task_root / "workspace_seed" / "program.md").read_text(encoding="utf-8")
    assert "strogatz" not in program.lower()
    assert "x  * ( 4 - x" not in program
    assert "at most 128 Python AST nodes" in program
    assert "Prune numerically negligible fitted terms" in program
    assert "Validation labels are available only through" in program
    assert not (task_root / "workspace_seed" / "private").exists()
    owner_eval = task_root / "owner_eval"
    assert (owner_eval / "test_inputs.csv").is_file()
    assert (owner_eval / "test_labels.csv").is_file()
    assert (owner_eval / "launcher.py").is_file()
    assert not (task_root / "workspace_seed" / "public" / "test_inputs.csv").exists()
    validation = subprocess.run(
        [sys.executable, "validate_public.py"],
        cwd=task_root / "workspace_seed",
        check=False,
        capture_output=True,
        text=True,
    )
    assert validation.returncode == 0, validation.stderr
    validation_metrics = json.loads(
        (task_root / "workspace_seed" / "public_validation_metrics.json").read_text(
            encoding="utf-8"
        )
    )
    assert validation_metrics["invalid_count"] == 0

    owner_result = subprocess.run(
        [
            sys.executable,
            str(owner_eval / "launcher.py"),
            "--task-id",
            "ecological_interaction",
            "--phase",
            "smoke",
            "--experiment-root",
            str(tmp_path),
            "--owner-evaluator-root",
            str(owner_eval),
            "--workspace",
            str(task_root / "workspace_seed"),
            "--output-dir",
            str(task_root / "owner-baseline"),
        ],
        cwd=task_root,
        check=False,
        capture_output=True,
        text=True,
    )
    assert owner_result.returncode == 0, owner_result.stderr
    owner_metrics = json.loads(
        (task_root / "owner-baseline" / "metrics.json").read_text(encoding="utf-8")
    )
    assert owner_metrics["evaluator_sha256"] == manifest["evaluator_sha256"]

    workspace = task_root / "workspace_seed"
    submission = workspace / "submission.json"
    subprocess.run(
        [sys.executable, "method.py", "--data-dir", "public", "--out", str(submission)],
        cwd=workspace,
        check=True,
    )
    metrics = score_submission(
        workspace / "public" / "validation_inputs.csv",
        workspace / "public" / "validation_labels.csv",
        submission,
    )
    assert metrics["status"] == "ok"
    assert metrics["invalid_count"] == 0
    assert metrics["mean_nmse"] < 1e-16


def test_public_validation_entrypoint_rejects_invalid_expressions(tmp_path: Path) -> None:
    source = tmp_path / "pmlb"
    _write_source_pair(source, "strogatz_predprey")
    task_root = tmp_path / "task"
    build_task(source, task_root, "ecological_interaction")
    workspace = task_root / "workspace_seed"
    oversized = " + ".join("x" for _ in range(80))
    invalid_payload = json.dumps(
        {"expressions": {"rate_x": oversized, "rate_y": oversized}}
    )
    (workspace / "method.py").write_text(
        "import argparse, json\n"
        "from pathlib import Path\n"
        "p=argparse.ArgumentParser(); p.add_argument('--data-dir'); p.add_argument('--out', type=Path); a=p.parse_args()\n"
        f"a.out.write_text({invalid_payload!r})\n",
        encoding="utf-8",
    )

    validation = subprocess.run(
        [sys.executable, "validate_public.py"],
        cwd=workspace,
        check=False,
        capture_output=True,
        text=True,
    )

    assert validation.returncode == 1
    metrics = json.loads(
        (workspace / "public_validation_metrics.json").read_text(encoding="utf-8")
    )
    assert metrics["invalid_count"] == 2


def test_builder_supports_a_mixed_glider_dynamics_task(tmp_path: Path) -> None:
    source = tmp_path / "pmlb"
    _write_source_pair(source, "strogatz_glider")

    manifest = build_task(source, tmp_path / "task", "glider_dynamics")

    assert manifest["source_datasets"] == ["strogatz_glider1", "strogatz_glider2"]
    program = (tmp_path / "task" / "workspace_seed" / "program.md").read_text(
        encoding="utf-8"
    )
    assert "glider" in program.lower()
    assert "strogatz" not in program.lower()


def test_builder_supports_a_biochemical_respiration_task(tmp_path: Path) -> None:
    source = tmp_path / "pmlb"
    _write_source_pair(source, "strogatz_bacres")

    manifest = build_task(source, tmp_path / "task", "bacterial_respiration")

    assert manifest["source_datasets"] == ["strogatz_bacres1", "strogatz_bacres2"]
    program = (tmp_path / "task" / "workspace_seed" / "program.md").read_text(
        encoding="utf-8"
    )
    assert "biochemical" in program.lower()
    assert "strogatz" not in program.lower()
    prior_contract = json.loads(
        (tmp_path / "task" / "prior_task_contract.json").read_text(encoding="utf-8")
    )
    assert "shared nonlinear flux" not in prior_contract["known_baseline"]


def test_builder_does_not_disclose_shear_flow_response_shape(tmp_path: Path) -> None:
    source = tmp_path / "pmlb"
    _write_source_pair(source, "strogatz_shearflow")

    build_task(source, tmp_path / "task", "shear_flow")

    prior_contract = json.loads(
        (tmp_path / "task" / "prior_task_contract.json").read_text(encoding="utf-8")
    )
    baseline = prior_contract["known_baseline"].lower()
    assert "bounded" not in baseline
    assert "non-monotone" not in baseline
    assert "period" not in baseline


def test_builder_does_not_disclose_glider_state_semantics(tmp_path: Path) -> None:
    source = tmp_path / "pmlb"
    _write_source_pair(source, "strogatz_glider")

    build_task(source, tmp_path / "task", "glider_dynamics")

    program = (tmp_path / "task" / "workspace_seed" / "program.md").read_text(
        encoding="utf-8"
    )
    assert "speed" not in program.lower()
    assert "orientation" not in program.lower()
