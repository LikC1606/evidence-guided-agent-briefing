from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.five_paper_prompt_adapter import answer_hash, evaluate, normalize_answer, normalize_label, write_json
from scripts.materialize_five_paper_prompt_pilots import iris_splits, stratified_select


def make_task(root: Path) -> None:
    spec = {
        "task_id": "test_qa",
        "task_kind": "qa",
        "metric": "exact_match",
        "metric_direction": "higher_is_better",
        "agent_seed": 7,
        "max_evaluations": 3,
        "actor_model": "fixed-test-model",
        "answer_hash_salt": "test_qa-7",
    }
    initial = {"instruction": "Answer concisely.", "parser": "Return one phrase."}
    examples = [
        {
            "id": "q1",
            "question": "Capital of France?",
            "answer_hashes": [answer_hash("Paris", "test_qa-7")],
        }
    ]
    write_json(root / "task_spec.json", spec)
    write_json(root / "initial_candidate.json", initial)
    write_json(root / "candidate.json", initial)
    write_json(root / "public_examples.json", examples)


def test_answer_normalization_and_label_aliases() -> None:
    assert normalize_answer(" The, Paris! ") == "paris"
    assert normalize_label("Yes") == "1"
    assert normalize_label("not a lie") == "0"


def test_evaluate_enforces_baseline_then_atomic_unique_candidate(tmp_path: Path, monkeypatch) -> None:
    make_task(tmp_path)

    def fake_actor(*, log_dir: Path, **kwargs):
        log_dir.mkdir(parents=True)
        return {"q1": "Paris"}, {"actor_model": "fixed-test-model", "prediction_count": 1}

    monkeypatch.setattr("scripts.five_paper_prompt_adapter.run_actor", fake_actor)

    baseline = evaluate(tmp_path)
    assert baseline["kind"] == "baseline"
    assert baseline["score"] == 1.0

    candidate = json.loads((tmp_path / "candidate.json").read_text(encoding="utf-8"))
    candidate["instruction"] = "Find the answer and be concise."
    write_json(tmp_path / "candidate.json", candidate)
    second = evaluate(tmp_path)
    assert second["evaluation_index"] == 1

    with pytest.raises(ValueError, match="exactly one field"):
        evaluate(tmp_path)


def test_stratified_selection_is_deterministic_and_balanced() -> None:
    rows = [{"id": f"{label}-{index}", "label": label} for label in ["0", "1"] for index in range(20)]
    first = stratified_select(rows, 10, 23)
    second = stratified_select(rows, 10, 23)

    assert first == second
    assert sum(row["label"] == "0" for row in first) == 5
    assert sum(row["label"] == "1" for row in first) == 5


def test_iris_split_reuses_75_train_75_test_without_overlap() -> None:
    demos, public, endpoint = iris_splits(230824)
    train_ids = {row["id"] for row in demos + public}
    endpoint_ids = {row["id"] for row in endpoint}

    assert len(demos) == 50
    assert len(public) == 25
    assert len(endpoint) == 75
    assert len(train_ids) == 75
    assert train_ids.isdisjoint(endpoint_ids)


def test_iris_answer_hash_uses_task_spec_salt() -> None:
    _, public, _ = iris_splits(230824)

    assert public[0]["answer_hashes"] == [answer_hash("setosa", "mipro_iris-230824")]
