from __future__ import annotations

import json
import subprocess
from argparse import Namespace
from pathlib import Path

import pytest

pytest.importorskip("sklearn")
pd = pytest.importorskip("pandas")

from scripts.pmlbmini_deepscientist_adapter import (
    evaluate,
    materialize,
    score_endpoint,
    stable_row_ids,
)


def write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def make_source_repo(tmp_path: Path) -> tuple[Path, str]:
    repo = tmp_path / "source"
    data = repo / "plotting" / "data" / "1" / "fixture"
    data.mkdir(parents=True)
    rows = []
    labels = []
    for index in range(36):
        label = index % 2
        rows.append({"x1": float(index) + label * 0.25, "x2": float((index * 7) % 11)})
        labels.append(label)
    pd.DataFrame(rows).to_csv(data / "X.csv", index=False)
    pd.DataFrame({"target": labels}).to_csv(data / "y.csv", index=False)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@example.invalid"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test"], check=True)
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-qm", "fixture"], check=True)
    commit = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    return repo, commit


def materialized_fixture(tmp_path: Path) -> Path:
    repo, commit = make_source_repo(tmp_path)
    output = tmp_path / "materialized"
    result = materialize(
        Namespace(
            source_repo=repo,
            source_commit=commit,
            dataset_id="fixture",
            output_dir=output,
            outer_fold=0,
            outer_folds=3,
            inner_folds=3,
            split_seed=17,
            agent_seed=23,
            max_evaluations=3,
            max_decisions=6,
            overwrite=False,
        )
    )
    assert result["status"] == "ok"
    return output


def test_stable_row_ids_distinguish_duplicate_rows() -> None:
    x = pd.DataFrame({"a": [1.0, 1.0, 2.0], "b": [3.0, 3.0, 4.0]})
    y = pd.Series([0, 0, 1])
    first = stable_row_ids("fixture", x, y)
    second = stable_row_ids("fixture", x, y)
    assert first == second
    assert len(set(first)) == 3


def test_materialization_physically_separates_outer_test(tmp_path: Path) -> None:
    output = materialized_fixture(tmp_path)
    search = output / "search_task"
    endpoint = output / "sealed_endpoint"
    assert not (search / "outer_test.csv").exists()
    assert (endpoint / "outer_test.csv").is_file()
    wrapper = (search / "evaluate.py").read_text(encoding="utf-8")
    contract = json.loads((search / "evaluation_contract.json").read_text(encoding="utf-8"))
    assert contract["benchmark_python"] in wrapper
    assert "os.execv" in wrapper
    train_ids = set(pd.read_csv(search / "public_outer_train.csv")["row_id"])
    test_ids = set(pd.read_csv(endpoint / "outer_test.csv")["row_id"])
    assert train_ids.isdisjoint(test_ids)
    manifest = json.loads((search / "split_manifest.json").read_text(encoding="utf-8"))
    assert len(manifest["inner_folds"]) == 3
    assert manifest["inner_fold_exception"] is False


def test_evaluator_enforces_baseline_atomic_actions_and_budget(tmp_path: Path) -> None:
    task = materialized_fixture(tmp_path) / "search_task"
    baseline = evaluate(Namespace(task_root=task))
    assert baseline["kind"] == "baseline"
    initial = json.loads((task / "initial_candidate.json").read_text(encoding="utf-8"))

    invalid = dict(initial, C=2.0, scaler="standard")
    write_json(task / "candidate.json", invalid)
    rejected = evaluate(Namespace(task_root=task))
    assert rejected["status"] == "rejected"
    assert rejected["changed_fields"] == ["scaler", "C"]
    assert len((task / "evaluation_history.jsonl").read_text(encoding="utf-8").splitlines()) == 1

    write_json(task / "candidate.json", dict(initial, C=2.0))
    candidate = evaluate(Namespace(task_root=task))
    assert candidate["kind"] == "candidate"
    assert candidate["changed_fields"] == ["C"]
    write_json(task / "candidate.json", dict(initial, C=10.0))
    evaluate(Namespace(task_root=task))
    write_json(task / "candidate.json", dict(initial, C=0.01))
    exhausted = evaluate(Namespace(task_root=task))
    assert exhausted["status"] == "rejected"
    assert "maximum evaluator-call budget exhausted" in exhausted["errors"]


def test_endpoint_can_only_be_opened_once_per_output(tmp_path: Path) -> None:
    output = materialized_fixture(tmp_path)
    task = output / "search_task"
    result_path = output / "endpoint-results" / "NO_BRIEF.json"
    args = Namespace(
        task_root=task,
        endpoint_root=output / "sealed_endpoint",
        incumbent=task / "initial_candidate.json",
        arm="NO_BRIEF",
        output=result_path,
    )
    result = score_endpoint(args)
    assert 0.0 <= result["outer_test_roc_auc"] <= 1.0
    with pytest.raises(FileExistsError, match="refusing a second open"):
        score_endpoint(args)
