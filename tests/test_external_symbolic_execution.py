import csv
import json
from pathlib import Path

import numpy as np
import pytest

from scripts.build_external_symbolic_suite import build_suites
from scripts.build_symbolic_public_feedback import assert_no_forbidden_content, build_public_feedback
from scripts.external_symbolic_executor import (
    PublicFrame,
    _fit_family,
    ast_complexity,
    evaluate_expression,
    execute_strategy,
    normalized_mse,
    prune_expression,
)
from scripts.external_symbolic_scorer import INVALID_NMSE_PENALTY, score_submission
from scripts.symbolic_strategy_contract import fallback_strategy


CATALOG = Path(__file__).parent / "fixtures" / "external_symbolic_source_catalog.json"


def build_pilot(tmp_path: Path) -> tuple[Path, Path, list[str]]:
    build_suites(CATALOG, tmp_path / "suites", pilot_count=3, paper_count=6, seed=20260711)
    public = tmp_path / "suites" / "pilot" / "public"
    private = tmp_path / "suites" / "pilot" / "private"
    manifest = json.loads((public / "manifest.json").read_text(encoding="utf-8"))
    formula_ids = [row["formula_id"] for row in manifest["problems"]]
    return public, private, formula_ids


def write_single_problem_public(
    public: Path,
    variables: list[str],
    inputs: np.ndarray,
    labels: np.ndarray,
    validation_inputs: np.ndarray | None = None,
    validation_labels: np.ndarray | None = None,
) -> None:
    problem = public / "problems" / "p000"
    problem.mkdir(parents=True)
    (public / "manifest.json").write_text(
        json.dumps(
            {
                "contract_version": "egab.symbolic_public_suite.v1",
                "suite": "unit",
                "problem_count": 1,
                "problems": [{"formula_id": "p000", "variables": variables}],
            }
        ),
        encoding="utf-8",
    )
    for split in ["train", "validation"]:
        split_inputs = validation_inputs if split == "validation" and validation_inputs is not None else inputs
        split_labels = validation_labels if split == "validation" and validation_labels is not None else labels
        with (problem / f"{split}.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=["row_id", *variables, "y"], lineterminator="\n")
            writer.writeheader()
            for index, row in enumerate(split_inputs):
                payload = {"row_id": f"p000-{split}-{index:03d}", "y": split_labels[index]}
                payload.update({name: row[column] for column, name in enumerate(variables)})
                writer.writerow(payload)


def test_fallback_stack_always_produces_complete_valid_metrics(tmp_path: Path) -> None:
    public, private, formula_ids = build_pilot(tmp_path)
    strategy = fallback_strategy(formula_ids, round_index=1)

    submission = execute_strategy(public, strategy)
    feedback = build_public_feedback(public, strategy, submission)
    metrics = score_submission(public, private / "answer_key.json", submission)

    assert submission["contract_version"] == "egab.symbolic_submission.v1"
    assert metrics["contract_version"] == "egab.symbolic_metrics.v1"
    assert metrics["formula_count"] == 3
    assert metrics["invalid_count"] == 0
    assert len(metrics["per_problem"]) == 3
    assert all(row["complexity"] <= 120 for row in metrics["per_problem"])
    assert feedback["formula_count"] == 3
    assert all("expression" not in row for row in feedback["per_problem"])
    serialized_feedback = json.dumps(feedback).lower()
    for forbidden in ["hidden", "answer_key", "true_expression", "source_id", "source_url"]:
        assert forbidden not in serialized_feedback


def test_exact_private_answers_score_as_solved_and_symbolically_equivalent(tmp_path: Path) -> None:
    public, private, formula_ids = build_pilot(tmp_path)
    candidates = []
    for formula_id in formula_ids:
        metadata = json.loads(
            (private / "problems" / formula_id / "source_metadata.json").read_text(encoding="utf-8")
        )
        candidates.append({"formula_id": formula_id, "expression": metadata["true_expression"]})

    metrics = score_submission(
        public,
        private / "answer_key.json",
        {"contract_version": "egab.symbolic_submission.v1", "round": 1, "candidates": candidates},
    )

    assert metrics["solved_count"] == 3
    assert metrics["exact_symbolic_equiv_count"] == 3
    assert metrics["invalid_count"] == 0
    assert metrics["mean_hidden_nmse"] < 1e-12


def test_scorer_penalizes_unsafe_missing_and_over_complex_candidates(tmp_path: Path) -> None:
    public, private, formula_ids = build_pilot(tmp_path)
    over_complex = " + ".join(f"({index})*x0" for index in range(80))
    submission = {
        "contract_version": "egab.symbolic_submission.v1",
        "round": 1,
        "candidates": [
            {
                "formula_id": formula_ids[0],
                "expression": "__import__('os').system('echo forbidden')",
                "complexity": 1,
            },
            {"formula_id": formula_ids[2], "expression": over_complex, "complexity": 1},
        ],
    }

    metrics = score_submission(public, private / "answer_key.json", submission)

    assert metrics["invalid_count"] == 3
    assert metrics["solved_count"] == 0
    assert metrics["mean_hidden_nmse"] == INVALID_NMSE_PENALTY
    assert {row["status"] for row in metrics["per_problem"]} == {
        "invalid_expression",
        "missing_candidate",
    }


def test_public_feedback_forbidden_content_check_is_recursive() -> None:
    assert_no_forbidden_content({"per_problem": [{"public_validation_nmse": 0.1}]})

    with pytest.raises(ValueError, match="forbidden public feedback key"):
        assert_no_forbidden_content({"per_problem": [{"hidden_nmse": 0.0}]})
    with pytest.raises(ValueError, match="forbidden public feedback value"):
        assert_no_forbidden_content({"message": "read answer_key.json"})


def test_executor_prunes_before_complexity_limit() -> None:
    expression = " + ".join(f"({index})*x0" for index in range(80))

    pruned = prune_expression(expression, max_complexity=120)

    assert pruned.complexity <= 120
    assert pruned.pruned is True
    assert ast_complexity(pruned.expression) == pruned.complexity


def test_executor_uses_structure_to_open_interaction_basis(tmp_path: Path) -> None:
    values = np.asarray([-2.0, -1.0, 1.0, 2.0])
    inputs = np.asarray([(left, right) for left in values for right in values], dtype=float)
    labels = inputs[:, 0] * inputs[:, 1]
    public = tmp_path / "public"
    write_single_problem_public(public, ["x0", "x1"], inputs, labels)

    additive = fallback_strategy(["p000"], round_index=1)
    additive["formula_strategies"][0].update(
        {"family": "linear", "structure": "additive", "max_terms": 1, "interactions": [["x0", "x1"]]}
    )
    multiplicative = json.loads(json.dumps(additive))
    multiplicative["formula_strategies"][0]["structure"] = "multiplicative"

    additive_feedback = build_public_feedback(public, additive, execute_strategy(public, additive))
    multiplicative_feedback = build_public_feedback(
        public, multiplicative, execute_strategy(public, multiplicative)
    )

    assert additive_feedback["per_problem"][0]["public_validation_nmse"] > 0.1
    assert multiplicative_feedback["per_problem"][0]["public_validation_nmse"] < 1e-12


def test_executor_recovers_sparse_polynomial_on_shifted_domain(tmp_path: Path) -> None:
    train_rng = np.random.default_rng(10819290132731433815)
    validation_rng = np.random.default_rng(27780329720797947)
    inputs = np.column_stack(
        [
            train_rng.uniform(0.6010149088004969, 2.404003727200121, 96),
            train_rng.uniform(0.5134664176882765, 2.0532623255158176, 96),
        ]
    )
    validation_inputs = np.column_stack(
        [
            validation_rng.uniform(0.3005167724005595, 2.704501863600058, 96),
            validation_rng.uniform(0.2568337663836864, 2.3098949768204076, 96),
        ]
    )
    labels = inputs[:, 0] * (-inputs[:, 0] - 2.0 * inputs[:, 1] + 3.0)
    validation_labels = validation_inputs[:, 0] * (
        -validation_inputs[:, 0] - 2.0 * validation_inputs[:, 1] + 3.0
    )
    public = tmp_path / "public"
    write_single_problem_public(
        public,
        ["x0", "x1"],
        inputs,
        labels,
        validation_inputs,
        validation_labels,
    )
    strategy = fallback_strategy(["p000"], round_index=1)
    strategy["formula_strategies"][0].update(
        {
            "family": "polynomial",
            "structure": "additive",
            "max_terms": 8,
        }
    )

    feedback = build_public_feedback(public, strategy, execute_strategy(public, strategy))

    assert feedback["per_problem"][0]["public_validation_nmse"] < 1e-12


def frame(prefix: str, variables: list[str], inputs: np.ndarray, labels: np.ndarray) -> PublicFrame:
    return PublicFrame(
        row_ids=[f"{prefix}{index:03d}" for index in range(len(inputs))],
        variables=variables,
        inputs=inputs,
        labels=labels,
    )


def test_rational_family_fits_one_bounded_denominator() -> None:
    variables = ["x0", "x1"]
    expression = "(-0.5*x0**3 + 10*x0**2 - x0*x1 - x0 + 20)/(1 + 0.5*x0**2)"
    train_inputs = np.random.default_rng(11).uniform([0.5, 0.2], [3.0, 2.5], size=(96, 2))
    validation_inputs = np.random.default_rng(12).uniform([0.2, 0.1], [3.5, 3.0], size=(96, 2))
    train_labels = evaluate_expression(expression, variables, train_inputs)
    validation_labels = evaluate_expression(expression, variables, validation_inputs)
    strategy = {
        "family": "rational",
        "structure": "separable_ratio",
        "unary_transforms": ["identity"],
        "interactions": [],
        "max_terms": 8,
        "fit_constants": True,
    }

    fitted, score = _fit_family(
        frame("t", variables, train_inputs, train_labels),
        frame("v", variables, validation_inputs, validation_labels),
        strategy,
        "rational",
    )

    assert score < 1e-12
    assert normalized_mse(validation_labels, evaluate_expression(fitted, variables, validation_inputs)) < 1e-12


def test_sparse_fit_removes_negligible_terms_that_explode_out_of_domain() -> None:
    variables = ["x0", "x1"]
    expression = "-(0.05*x0**2 + sin(x1))"
    domains = {
        "train": ([1.240470267275304, 5.4422844649931825], [4.322873149501437, 22.637547243410175]),
        "validation": ([0.7267364535709486, 2.5764073352570147], [4.836606963205793, 25.503424373146345]),
        "hidden": ([0.2130026398665928, -0.28946979447914956], [5.350340776910149, 28.369301502882507]),
    }
    seeds = {"train": 1523765243218421872, "validation": 12388806440793963977, "hidden": 9326652988939268482}
    inputs = {}
    for split, (low, high) in domains.items():
        rng = np.random.default_rng(seeds[split])
        count = 96 if split != "hidden" else 192
        inputs[split] = np.column_stack(
            [rng.uniform(low[index], high[index], size=count) for index in range(len(variables))]
        )
    labels = {split: evaluate_expression(expression, variables, values) for split, values in inputs.items()}
    strategy = {
        "family": "separable",
        "structure": "separable_product",
        "unary_transforms": ["sqrt", "log", "sin", "cos"],
        "interactions": [],
        "max_terms": 8,
        "fit_constants": True,
    }

    fitted, _ = _fit_family(
        frame("t", variables, inputs["train"], labels["train"]),
        frame("v", variables, inputs["validation"], labels["validation"]),
        strategy,
        "separable",
    )

    hidden_predictions = evaluate_expression(fitted, variables, inputs["hidden"])
    assert normalized_mse(labels["hidden"], hidden_predictions) < 1e-6


def test_executor_respects_disabled_constant_fitting(tmp_path: Path) -> None:
    inputs = np.asarray([[-2.0], [-1.0], [1.0], [2.0]])
    labels = 2.0 * inputs[:, 0]
    public = tmp_path / "public"
    write_single_problem_public(public, ["x0"], inputs, labels)

    fitted = fallback_strategy(["p000"], round_index=1)
    fitted["formula_strategies"][0]["max_terms"] = 1
    fixed = json.loads(json.dumps(fitted))
    fixed["formula_strategies"][0]["fit_constants"] = False

    fitted_feedback = build_public_feedback(public, fitted, execute_strategy(public, fitted))
    fixed_feedback = build_public_feedback(public, fixed, execute_strategy(public, fixed))

    assert fitted_feedback["per_problem"][0]["public_validation_nmse"] < 1e-12
    assert fixed_feedback["per_problem"][0]["public_validation_nmse"] > 0.1


def test_metrics_schema_requires_hidden_aggregate_and_per_problem_fields() -> None:
    schema = json.loads(
        (Path(__file__).parents[1] / "schemas" / "symbolic_metrics.schema.json").read_text(encoding="utf-8")
    )

    assert schema["properties"]["contract_version"]["const"] == "egab.symbolic_metrics.v1"
    assert {
        "formula_count",
        "solved_count",
        "success_rate",
        "exact_symbolic_equiv_count",
        "invalid_count",
        "mean_hidden_nmse",
        "median_hidden_nmse",
        "mean_complexity",
        "per_problem",
    }.issubset(schema["required"])
