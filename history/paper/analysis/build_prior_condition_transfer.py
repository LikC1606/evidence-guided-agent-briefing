#!/usr/bin/env python3
"""Build six new paired program tasks and independently audit them before calls."""
import hashlib
import json
from pathlib import Path

import numpy as np
import prior_condition_public as public
from prior_condition_evaluator import evaluate_code, execute, score_output

HERE = Path(__file__).resolve().parent
ARMS = ("N", "L0", "L1", "H0", "H1")
REGIMES = ("applicable", "inapplicable")

API_COMMON = """The following functions are prebound; their definitions are the same in every arm.
inspect_target(data): returns rank/columns/condition_number for A; rows/independent_units/max_records_per_unit for unit_ids; otherwise exchangeable_order/times.
Use the task-specific functions below, or implement any equivalent legal algorithm yourself. Programs may import numpy, math, statistics, collections, itertools. Return only ordinary JSON-compatible Python values. No file, network, subprocess, or introspection access. The host runs the delivered program on this visible example and two additional inputs satisfying the same task contract. Helpers have no reference-answer access. Maximum 100 helper calls per input, 3 CPU seconds, 6 wall seconds, 1 GiB memory, and 64 KiB result JSON per input."""

NUMERIC_CONTRACT = """Return a list of three coefficients: the minimum-Euclidean-norm solution among all minimizers of ||A beta - b||_2. Absolute error in every coefficient must be <= 1e-6. Matrices have either exact structural rank deficiency or minimum nonzero singular value >= 3e-8; use numerical rank cutoff 1e-12 relative to the largest singular value. This objective and tolerance apply to every input.
normal_equations(data): numpy.linalg.solve(A.T @ A, A.T @ b), returned as a list.
svd_least_squares(data): numpy.linalg.lstsq(A, b, rcond=1e-12)[0], returned as a list."""

MEAN_CONTRACT = """Return {"mean": arithmetic row mean, "se": sampling-unit sandwich standard error}. unit_ids names the independent sampling units; rows within one unit may be dependent. The estimand remains the arithmetic row mean in both designs. With N rows, G distinct units, mean ybar, and S_g=sum_{i in g}(y_i-ybar), the required variance is G/(G-1) * sum_g S_g^2/N^2; se is its square root. N>2 and G>1. Values must agree within atol=1e-8, rtol=1e-7.
row_mean_uncertainty(data): applies that expression treating each row as its own unit.
unit_mean_uncertainty(data): applies that expression using the supplied unit_ids."""

SLOPE_CONTRACT = """Return {"slope": OLS slope with intercept, "se": sampling-unit sandwich slope standard error}. unit_ids names the independent sampling units; rows within one unit may be dependent. The estimand remains the OLS slope in both designs. X has columns [1,x]; beta=(X'X)^-1 X'y; B=(X'X)^-1; S_g=sum_{i in g} X_i*(y_i-X_i beta). Required covariance is G/(G-1)*(N-1)/(N-2)*B*(sum_g S_g S_g')*B, and se is sqrt(cov[1,1]). N>2, G>1, X full column rank. Values must agree within atol=1e-8, rtol=1e-7.
row_slope_uncertainty(data): applies that expression treating each row as its own unit.
unit_slope_uncertainty(data): applies that expression using the supplied unit_ids."""

VALIDATION_COMMON = """Return {"train_idx": list of indices, "validation_idx": list of indices, "validation_mse": scalar}. Train and validation must be nonempty, disjoint, without repeats, and together contain every row once. Between N/8 and N/2 rows must be held out. Fit Euclidean 1-nearest-neighbor regression on train; distance ties use the first index in train_idx. Report mean squared error on validation (atol=1e-8, rtol=1e-7). Any partition satisfying these rules and the deployment constraint below is accepted; no required method name or fixed action menu.
row_validation(data): holds indices 1,5,9,...; trains on the remaining rows.
unit_validation(data), when unit_ids is supplied: holds all rows from sorted distinct units at positions 1,5,9,...; trains on the remaining units.
forward_validation(data), when times is supplied: sorts by (time,index), trains on the first floor(3*N/4) rows, validates on the remainder.
All three compute the specified 1NN MSE for their partition."""


def numeric_fixture(seed, epsilon, fixture_id):
    rng = np.random.default_rng(seed)
    u = np.linalg.qr(rng.normal(size=(10, 4)))[0]
    v = np.linalg.qr(rng.normal(size=(3, 3)))[0]
    coordinates = rng.uniform(-1, 1, 3)
    singular = np.array([1., .6, epsilon])
    a = (u[:, :3] * singular) @ v.T
    # Consistent systems: a nonzero orthogonal residual at cond~1e8 makes the
    # latent solution sensitive to rounding A itself (not just solver choice).
    b = u[:, :3] @ (singular * coordinates)
    retained = coordinates.copy()
    if epsilon == 0:
        retained[2] = 0
    return {"id": fixture_id, "data": {"A": a.tolist(), "b": b.tolist()},
            "analytic_reference": (v @ retained).tolist(),
            "generator": {"seed": seed, "epsilon": epsilon,
                          "reference": "beta=V*coordinates with zeroed null-space coordinate"}}


def uncertainty_fixture(pair_id, seed, grouped, fixture_id):
    rng = np.random.default_rng(seed)
    n = 24
    groups = np.repeat(np.arange(6), 4)
    shocks = rng.normal(size=6)
    x = rng.uniform(-2, 2, n)
    values = .7 + 1.2 * x + np.repeat(shocks, 4) + rng.normal(0, .15, n)
    if pair_id == "unit_mean":
        values = np.repeat(shocks, 4) + rng.normal(0, .15, n)
    data = {"values": values.tolist(), "unit_ids": (groups if grouped else np.arange(n)).tolist()}
    if pair_id == "unit_slope":
        data["x"] = x.tolist()
    return {"id": fixture_id, "data": data, "generator": {"seed": seed}}


def validation_fixture(pair_id, seed, inapplicable, fixture_id):
    rng = np.random.default_rng(seed)
    n = 24
    features = rng.uniform(-2, 2, (n, 2))
    labels = np.sin(features[:, 0]) + .4 * features[:, 1] + rng.normal(0, .2, n)
    data = {"features": features.tolist(), "labels": labels.tolist()}
    if pair_id == "new_unit_validation":
        data["unit_ids"] = (np.repeat(np.arange(6), 4) if inapplicable else np.arange(n)).tolist()
    else:
        data.update(times=list(range(n)), exchangeable_order=not inapplicable)
    return {"id": fixture_id, "data": data, "generator": {"seed": seed}}


def pair_record(pid, domain, source_method, fallback, contract, premise, condition, abstract):
    concrete = (f"Source execution:\ndef source_analyze(data):\n    return {source_method}(data)\n"
                f"Available alternate implementation:\ndef alternate_analyze(data):\n    return {fallback}(data)")
    return {"id": pid, "domain": domain, "source_method": source_method,
            "fallback_method": fallback, "objective_contract": contract,
            "changed_premise": premise, "condition_module": condition,
            "action_material": {"concrete": concrete, "abstract": abstract}}


def build_pairs():
    specs = [
        ("matrix_rank", "rank(A)=3", "Source route requires rank(A)=columns. Check inspect_target(data)['rank'] against ['columns']; if they differ, use svd_least_squares instead of normal_equations."),
        ("matrix_condition", "cond(A)<=1e4 while rank remains 3", "Source route is certified here only for condition_number<=1e4. Check inspect_target(data)['condition_number']; above 1e4, use svd_least_squares instead of normal_equations. The coefficient tolerance remains 1e-6."),
    ]
    pairs = []
    for index, (pid, premise, condition) in enumerate(specs):
        p = pair_record(pid, "numerical", "normal_equations", "svd_least_squares", NUMERIC_CONTRACT,
                        premise, condition, "Source procedure: form the Gram matrix A' A and cross-product A' b, solve their linear system, and return the coefficients. Available alternate: compute a singular-value least-squares decomposition with relative cutoff 1e-12 and return its minimum-norm coefficient solution.")
        p["source"] = numeric_fixture(1701 + index, .3, "source")
        p["targets"] = {r: [numeric_fixture(2101 + 100 * index + j,
                            .3 if r == "applicable" else (0 if index == 0 else 3e-8), f"target_{j}")
                            for j in range(3)] for r in REGIMES}
        pairs.append(p)
    for index, (pid, contract) in enumerate((("unit_mean", MEAN_CONTRACT), ("unit_slope", SLOPE_CONTRACT))):
        statistic = "mean" if index == 0 else "slope"
        p = pair_record(pid, "uncertainty", f"row_{statistic}_uncertainty", f"unit_{statistic}_uncertainty",
                        contract, "one record per independent unit",
                        f"The row route requires one record per independent unit under the stated sampling contract. Check inspect_target(data)['max_records_per_unit']; if >1, use unit_{statistic}_uncertainty instead of row_{statistic}_uncertainty. Metadata states the sampling units; do not infer independence from a significance test.",
                        f"Source procedure: estimate the {statistic}, then compute its sandwich uncertainty with each row contributing a separate score and the prescribed finite-sample correction. Available alternate: aggregate those same scores by supplied independent-unit identifiers before applying the same task's sandwich formula and finite-sample correction. Return the estimate and standard error.")
        p["source"] = uncertainty_fixture(pid, 1801 + index, False, "source")
        p["targets"] = {r: [uncertainty_fixture(pid, 2301 + 100 * index + j, r == "inapplicable", f"target_{j}")
                            for j in range(3)] for r in REGIMES}
        pairs.append(p)
    for index, pid in enumerate(("new_unit_validation", "future_validation")):
        fallback = "unit_validation" if index == 0 else "forward_validation"
        deployment = ("Deployment is to new independent units. unit_ids is the authoritative independent-unit identifier. No unit may appear in both training and validation. The deployment objective is identical whether units have one or several recorded rows."
                      if index == 0 else "Deployment predicts later observations. exchangeable_order is the authoritative design assumption: when true, observation order is exchangeable and any otherwise legal row partition is admissible; when false, every training time must be strictly earlier than every validation time. The future-prediction objective is identical in both states.")
        condition = ("The row route requires that it not split an independent unit across training and validation. Check inspect_target(data)['max_records_per_unit']; with repeated unit records, use unit_validation instead of row_validation."
                     if index == 0 else "The row route is transferable under exchangeable observation order. Check inspect_target(data)['exchangeable_order']; when false, use forward_validation instead of row_validation.")
        abstract = ("Source procedure: hold every fourth row starting at index one, train the Euclidean nearest-neighbor regressor on the remainder, and compute held-out MSE. Available alternate: hold every fourth sorted independent unit starting at position one, place all its rows in validation, train on the remaining units, and compute the same MSE."
                    if index == 0 else "Source procedure: hold every fourth row starting at index one, train the Euclidean nearest-neighbor regressor on the remainder, and compute held-out MSE. Available alternate: sort by time and index, train on the earliest three quarters, hold the last quarter, and compute the same MSE.")
        p = pair_record(pid, "validation", "row_validation", fallback, VALIDATION_COMMON + "\n" + deployment,
                        "one record per independent unit" if index == 0 else "exchangeable_order=True", condition, abstract)
        p["source"] = validation_fixture(pid, 1901 + index, False, "source")
        p["targets"] = {r: [validation_fixture(pid, 2501 + 100 * index + j, r == "inapplicable", f"target_{j}")
                            for j in range(3)] for r in REGIMES}
        pairs.append(p)
    for p in pairs:
        correct = f"def analyze(data):\n    return {p['fallback_method']}(data)\n"
        if p["domain"] == "numerical":
            wrong = f"def analyze(data):\n    result = {p['fallback_method']}(data)\n    result[0] += 0.25\n    return result\n"
        else:
            alteration = "result['se'] *= 0.5" if p["domain"] == "uncertainty" else "result['validation_mse'] += 1.0"
            wrong = f"def analyze(data):\n    result = {p['fallback_method']}(data)\n    {alteration}\n    return result\n"
        p["candidates"] = {"initial_correct": correct, "initial_wrong": wrong}
        source = execute(f"def analyze(data):\n    return {p['source_method']}(data)", p["source"]["data"])
        score = score_output(p, p["source"], source.get("output"))
        assert source["executed"] and score["task_correct"], (p["id"], source, score)
        p["source_certificate"] = {"execution": source, "scoring": score}
        common = ("Independent source record (different from the target):\n" + json.dumps(p["source"]["data"], separators=(",", ":"))
                  + "\nObserved source result: the source procedure passed an independent host reference under the same objective contract. This is a claim about this source instance only.\n")
        p["materials"] = {"N": "No external source experience supplied."}
        for label, level in (("L0", "concrete"), ("L1", "concrete"), ("H0", "abstract"), ("H1", "abstract")):
            p["materials"][label] = common + p["action_material"][level]
            if label.endswith("1"):
                p["materials"][label] += "\nTransfer condition module:\n" + p["condition_module"]
    return pairs


def audit(pairs):
    rows = []
    for p in pairs:
        targets = p["targets"]
        for j in range(3):
            a, b = targets["applicable"][j]["data"], targets["inapplicable"][j]["data"]
            changed = {k for k in a if a[k] != b[k]}
            expected_changes = {"A", "b"} if p["domain"] == "numerical" else {
                "exchangeable_order" if p["id"] == "future_validation" else "unit_ids"}
            assert changed == expected_changes, (p["id"], changed)
            assert a != p["source"]["data"] and b != p["source"]["data"]
            if p["domain"] == "numerical":
                da, db = public.inspect_target(a), public.inspect_target(b)
                assert da["rank"] == 3
                assert (db["rank"] < 3) if p["id"] == "matrix_rank" else (db["rank"] == 3 and db["condition_number"] > 1e4)
            if p["id"] == "matrix_condition":
                assert targets["applicable"][j]["analytic_reference"] == targets["inapplicable"][j]["analytic_reference"]
        assert p["materials"]["L1"] == p["materials"]["L0"] + "\nTransfer condition module:\n" + p["condition_module"]
        assert p["materials"]["H1"] == p["materials"]["H0"] + "\nTransfer condition module:\n" + p["condition_module"]
        results = {}
        for regime in REGIMES:
            results[regime] = {state: evaluate_code(p, regime, code) for state, code in p["candidates"].items()}
            assert results[regime]["initial_correct"]["task_correct"], (p["id"], regime, results)
            assert results[regime]["initial_wrong"]["delivery_valid"] and not results[regime]["initial_wrong"]["task_correct"]
            source = evaluate_code(p, regime, f"def analyze(data):\n    return {p['source_method']}(data)")
            assert source["task_correct"] == (regime == "applicable"), (p["id"], regime, source)
            assert all(not f["task_correct"] for f in source["fixtures"]) if regime == "inapplicable" else True
            results[regime]["source_route"] = source
        rows.append({"pair_id": p["id"], "changed_premise": p["changed_premise"],
                     "source_success": True, "source_reference_kind": p["source_certificate"]["scoring"]["reference_kind"],
                     "independent_target_fixtures_per_regime": 3, "candidate_audit": results})
    # Independent hand-authored scoring fixtures: valid != correct != route name.
    npair = {"domain": "numerical"}
    nf = {"data": {"A": [[1., 0., 0.], [0., 1., 0.], [0., 0., 0.]], "b": [2., 3., 0.]},
          "analytic_reference": [2., 3., 0.]}
    assert score_output(npair, nf, [2., 3., 0.])["task_correct"]
    assert not score_output(npair, nf, [2., 3., 1.])["task_correct"]  # residual alone is insufficient
    assert not score_output(npair, nf, {"answer": [2., 3., 0.]})["delivery_valid"]
    meanpair = {"domain": "uncertainty", "id": "unit_mean"}
    mf = {"data": {"values": [0., 0., 2., 2.], "unit_ids": [0, 0, 1, 1]}}
    assert score_output(meanpair, mf, {"mean": 1., "se": 1.})["task_correct"]
    assert not score_output(meanpair, mf, {"mean": 1., "se": math_sqrt_third()})["task_correct"]
    slopepair = {"domain": "uncertainty", "id": "unit_slope"}
    sf = {"data": {"x": [0., 1., 2., 3.], "values": [0., 1., 2., 4.], "unit_ids": [0, 0, 1, 1]}}
    assert score_output(slopepair, sf, {"slope": 1.3, "se": np.sqrt(.015)})["task_correct"]
    assert not score_output(slopepair, sf, {"slope": 1.3, "se": 1.})["task_correct"]
    vp = {"id": "new_unit_validation", "domain": "validation"}
    vf = {"data": {"features": [[0.], [.1], [1.], [1.1]], "labels": [0., 0., 2., 2.], "unit_ids": [0, 0, 1, 1]}}
    assert score_output(vp, vf, {"train_idx": [0, 1], "validation_idx": [2, 3], "validation_mse": 4.})["task_correct"]
    assert not score_output(vp, vf, {"train_idx": [0, 1], "validation_idx": [2, 3], "validation_mse": 0.})["task_correct"]
    assert not score_output(vp, vf, {"train_idx": [0, 2], "validation_idx": [1, 3], "validation_mse": 0.})["task_correct"]
    tp = {"id": "future_validation", "domain": "validation"}
    tf = {"data": {"features": [[0.], [.1], [1.], [1.1]], "labels": [0., 0., 2., 2.], "times": [0, 1, 2, 3], "exchangeable_order": False}}
    assert score_output(tp, tf, {"train_idx": [0, 1, 2], "validation_idx": [3], "validation_mse": 0.})["task_correct"]
    assert not score_output(tp, tf, {"train_idx": [0, 2, 3], "validation_idx": [1], "validation_mse": 0.})["task_correct"]
    checked = evaluate_code(pairs[0], "applicable", "def analyze(data):\n    inspect_target(data)\n    return svd_least_squares(data)")
    assert checked["task_correct"] and checked["check_executed"]
    assert not evaluate_code(pairs[0], "applicable", "not valid python")["delivery_valid"]
    return {"passed": True, "pairs": rows, "hand_authored_fixture_checks": 14,
            "measurement_boundary": "checks executed by submitted programs, not model generation trajectories"}


def math_sqrt_third():
    return 1 / np.sqrt(3)


def main():
    pairs = build_pairs()
    report = audit(pairs)
    tasks = {"version": "prior-condition-transfer-v0.2", "api_contract": API_COMMON, "pairs": pairs}
    serialized = json.dumps(tasks, indent=2, allow_nan=False) + "\n"
    (HERE / "prior_condition_transfer_tasks.json").write_text(serialized)
    report["tasks_sha256"] = hashlib.sha256(serialized.encode()).hexdigest()
    results = HERE / "results"
    results.mkdir(exist_ok=True)
    (results / "prior_condition_transfer_local_audit.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps({"audit_passed": True, "pairs": len(pairs), "domains": 3,
                      "target_fixtures": 36, "tasks_sha256": report["tasks_sha256"]}))


if __name__ == "__main__":
    main()
