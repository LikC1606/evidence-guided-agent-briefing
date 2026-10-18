"""Audit delivery selection and planned-request loss without executing candidates."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "paper" / "analysis" / "results"
RAW = RESULTS / "prior_real_science_replication_raw"
OUTPUT = RESULTS / "prior_validity_selection.json"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def loss_contrast(prior: list, baseline: list) -> dict:
    """None denotes no delivered endpoint, not a numerical scientific loss."""
    if not prior or len(prior) != len(baseline):
        raise ValueError("A complete, nonempty matched planned set is required")
    for value in prior + baseline:
        if value is not None and (not math.isfinite(value) or value < 0):
            raise ValueError("Observed losses must be finite and nonnegative")
    n = len(prior)
    counts = {key: 0 for key in ("both_valid", "prior_only", "baseline_only", "neither_valid")}
    common_deltas = []
    common_sum = prior_only_sum = baseline_only_sum = 0.0
    for p, b in zip(prior, baseline):
        if p is not None and b is not None:
            counts["both_valid"] += 1
            common_deltas.append(p - b)
            common_sum += p - b
        elif p is not None:
            counts["prior_only"] += 1
            prior_only_sum += p
        elif b is not None:
            counts["baseline_only"] += 1
            baseline_only_sum += b
        else:
            counts["neither_valid"] += 1
    prior_values = [x for x in prior if x is not None]
    base_values = [x for x in baseline if x is not None]
    intercept = (sum(prior_values) - sum(base_values)) / n
    slope = (len(base_values) - len(prior_values)) / n
    contributions = {
        "both_valid_intercept": common_sum / n,
        "prior_only_intercept": prior_only_sum / n,
        "baseline_only_intercept": -baseline_only_sum / n,
        "neither_valid_intercept": 0.0,
        "prior_only_failure_cost_slope": -counts["prior_only"] / n,
        "baseline_only_failure_cost_slope": counts["baseline_only"] / n,
    }
    assert sum(counts.values()) == n
    assert math.isclose(intercept, (common_sum + prior_only_sum - baseline_only_sum) / n, abs_tol=1e-15)
    return {
        "planned_pairs": n,
        "validity_partition": counts,
        "prior_valid": len(prior_values),
        "baseline_valid": len(base_values),
        "prior_valid_loss_mean": sum(prior_values) / len(prior_values) if prior_values else None,
        "baseline_valid_loss_mean": sum(base_values) / len(base_values) if base_values else None,
        "common_valid_loss_delta_mean": sum(common_deltas) / len(common_deltas) if common_deltas else None,
        "policy_loss_delta_intercept": intercept,
        "policy_loss_delta_failure_cost_slope": slope,
        "policy_loss_delta_zero_crossing": -intercept / slope if slope else None,
        "contributions": contributions,
    }


def main() -> None:
    analysis = json.loads((RAW / "analysis.json").read_text())
    completion = json.loads((RAW / "completion_audit.json").read_text())
    manifests = [json.loads((RAW / name).read_text())
                 for name in ("initial_manifest.json", "revision_manifest.json")]
    runs = [json.loads(line) for line in (RAW / "runs.jsonl").read_text().splitlines() if line.strip()]
    starts = [json.loads(line) for line in (RAW / "started.jsonl").read_text().splitlines() if line.strip()]
    source_hashes = {f"paper/analysis/results/prior_real_science_replication_raw/{name}": digest(RAW / name)
                     for name in ("analysis.json", "completion_audit.json", "runs.jsonl", "started.jsonl",
                                  "initial_manifest.json", "revision_manifest.json")}
    for key, name in (("analysis_sha256", "analysis.json"), ("runs_sha256", "runs.jsonl"),
                      ("initial_manifest_sha256", "initial_manifest.json"),
                      ("revision_manifest_sha256", "revision_manifest.json")):
        assert completion[key] == digest(RAW / name), ("completion hash", key)
    assert completion["started"] == completion["recorded"] == 16
    assert completion["unresolved"] == []
    planned = {cell["cell_id"]: cell for manifest in manifests for cell in manifest["cells"]}
    outputs = {row["cell_id"]: row for row in analysis["outputs"]}
    by_id = {row["cell_id"]: row for row in runs}
    assert len(planned) == len(outputs) == len(runs) == len(by_id) == len(starts) == 16
    assert set(planned) == set(outputs) == set(by_id) == {row["cell_id"] for row in starts}
    for row in runs + starts:
        assert row["payload_sha256"] == planned[row["cell_id"]]["payload_sha256"]
    prediction_count = 0
    for cell_id, row in by_id.items():
        out = outputs[cell_id]
        execution = row["execution"]
        assert (out["arm"], out["draw"], out["status"]) == (row["arm"], row["draw"], row["status"])
        assert out["execution_valid"] == execution["execution_valid"]
        if execution["execution_valid"]:
            path = RAW / execution["prediction_file"]
            assert digest(path) == execution["prediction_sha256"]
            assert out["public"] == execution["public"]
            source_hashes[str(path.relative_to(ROOT))] = digest(path)
            prediction_count += 1
        else:
            assert "final" not in out
    assert prediction_count == analysis["valid_predictors"] == 9
    draws = sorted({cell["draw"] for cell in manifests[1]["cells"]})
    assert manifests[1]["draws"] == len(draws) == 4
    assert draws == list(range(4))
    baseline = [outputs[f"revision:N:{draw}"] for draw in draws]

    def values(rows):
        return [row["final"]["mae"] if row["execution_valid"] else None for row in rows]

    contrasts = []
    for arm in ("B", "M"):
        prior = [outputs[f"revision:{arm}:{draw}"] for draw in draws]
        p, b = values(prior), values(baseline)
        contrast = loss_contrast(p, b)
        assert contrast["common_valid_loss_delta_mean"] == analysis["aggregate"][arm]["paired_final_mae_delta_mean"]
        contrast["contrast"] = f"{arm}-N"
        contrast["draws"] = [
            {"draw": draw, "prior_valid": a["execution_valid"], "baseline_valid": n["execution_valid"],
             "prior_status": a["status"], "baseline_status": n["status"],
             "prior_final_mae": pv, "baseline_final_mae": bv}
            for draw, a, n, pv, bv in zip(draws, prior, baseline, p, b)
        ]
        contrast["failure_cost_sensitivity"] = []
        for cost in (0.0, analysis["reference"]["public"]["mae"], 1.0):
            direct = sum((pv if pv is not None else cost) - (bv if bv is not None else cost)
                         for pv, bv in zip(p, b)) / len(draws)
            affine = contrast["policy_loss_delta_intercept"] + contrast["policy_loss_delta_failure_cost_slope"] * cost
            assert math.isclose(direct, affine, abs_tol=1e-15)
            contrast["failure_cost_sensitivity"].append({"assumed_common_failure_cost": cost,
                                                       "planned_request_policy_loss_delta": direct})
        contrasts.append(contrast)

    # The two constructed witnesses differ only outside the common-valid set.
    witnesses = []
    for label, p_only, b_only in (("policy_harm", 0.9, 0.1), ("policy_benefit", 0.1, 0.9)):
        witness = loss_contrast([0.3, p_only, None, None], [0.4, None, b_only, None])
        witnesses.append({"kind": "constructed_analytic_witness_not_model_result", "label": label, **witness})
    assert witnesses[0]["policy_loss_delta_intercept"] > 0 > witnesses[1]["policy_loss_delta_intercept"]

    result = {
        "status": "passed_zero_model_calls_zero_fits_zero_candidate_execution",
        "analysis_scope": "Retrospective descriptive audit of one task, four matched revision draws; not a causal or cross-task effect",
        "score_provenance": "Saved scored final MAEs; raw prediction hashes verified; no rescoring or candidate execution",
        "model_calls": 0, "fits": 0, "candidate_executions": 0,
        "planned_initial_calls": 4, "planned_revision_calls": 12,
        "total_valid_predictions_verified": prediction_count,
        "source_hashes": source_hashes,
        "analyzer_sha256": digest(Path(__file__).resolve()),
        "contrasts": contrasts,
        "constructed_witnesses": witnesses,
        "scientific_completion_bound": "No finite assumption-free bound for raw MAE; invalid outputs have no recorded scientific endpoint",
        "interpretation": "Equal marginal delivery does not imply equal survivor membership. Shared failure costs cancel here; discordant-valid outputs still change the all-request policy contrast. Neither contrast establishes causal method selection.",
    }
    OUTPUT.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"status": result["status"], "valid_predictions_verified": prediction_count,
                      "contrasts": [{key: row[key] for key in ("contrast", "validity_partition",
                                      "common_valid_loss_delta_mean", "policy_loss_delta_intercept",
                                      "policy_loss_delta_failure_cost_slope")} for row in contrasts]}))


if __name__ == "__main__":
    main()
