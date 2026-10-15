"""Reconstruct finite rotation masks and diagnostic endpoints without fits."""

import json
from pathlib import Path

import numpy as np

import run_prior_sensor_rotation_ablation as diagnostic
import run_prior_sensor_facts_construction as shared


def main():
    manifest = diagnostic.verify()
    execution = shared.read(diagnostic.OUT / "execution.json")
    analysis = shared.read(diagnostic.OUT / "analysis.json")
    assert analysis["manifest_sha256"] == shared.sha(diagnostic.OUT / "manifest.json")
    assert analysis["execution_sha256"] == shared.sha(diagnostic.OUT / "execution.json")
    assert len(execution["records"]) == len(analysis["outputs"]) == len(manifest["cells"]) == 20
    records = {r["cell_id"]: r for r in execution["records"]}
    outputs = {r["cell_id"]: r for r in analysis["outputs"]}
    assert len(records) == len(outputs) == 20
    assert execution["ended_at"] < analysis["analyzed_at"]
    supporting = shared.read(shared.OUT / "manifest.json")
    for module in (Path(shared.__file__), Path(shared.motion.__file__)):
        assert shared.sha(module) == supporting["source_hashes"][str(module.relative_to(shared.ROOT))]
    truth, dev_truth = {}, {}
    for dataset, base in shared.DATASETS.items():
        arrays = np.load(base / "assets.npz", allow_pickle=False)
        dev_truth[dataset] = arrays["query_y"]
        if dataset == "har":
            final = np.load(base / "holdout/truth.npz", allow_pickle=False)
            truth[dataset] = final["test_y"]
        else:
            truth[dataset] = arrays["query_y"]
    sets, probes, identity, skipped = 0, 0, 0, 0
    for cell in manifest["cells"]:
        record, row = records[cell["cell_id"]], outputs[cell["cell_id"]]
        assert shared.read(diagnostic.OUT / "records" / (cell["cell_id"].replace(":", "_") + ".json")) == record
        for key, value in {**cell, **record}.items():
            assert row[key] == value
        assert manifest["frozen_at"] <= record["began_at"] <= record["ended_at"] <= execution["ended_at"]
        if not cell["original_valid"]:
            assert record["status"] == "original_unavailable" and record["fits"] == 0
            skipped += 1
        if record.get("probe_path"):
            assert shared.sha(diagnostic.OUT / record["probe_path"]) == record["probe_sha256"]
            probe = np.load(diagnostic.OUT / record["probe_path"], allow_pickle=False)
            workers = np.load(diagnostic.OUT / (cell["dataset"] + "_inputs.npz"), allow_pickle=False)
            assert "query_y" not in workers.files and "final_y" not in workers.files
            selected = np.linspace(0, len(workers["train_x"]) - 1, 96, dtype=np.int64)
            assert np.array_equal(probe["source_indices"], selected)
            mask = np.logical_and.reduce([np.all(np.isclose(probe["native"], probe["rotated_" + str(i)],
                     rtol=1e-7, atol=1e-8), axis=0) for i in range(2)])
            assert np.array_equal(mask, probe["invariant_mask"])
            assert np.isfinite(probe["native"]).all() and np.isfinite(probe["rotated_0"]).all() and np.isfinite(probe["rotated_1"]).all()
            if record["execution_valid"]:
                assert record["empirical_invariant_columns"] == int(mask.sum())
                assert record["empirical_sensitive_columns"] == int((~mask).sum())
                assert record["feature_count"] == len(mask)
            probes += 1
        for name, expected in record.get("prediction_files", {}).items():
            path = diagnostic.OUT / name
            assert shared.sha(path) == expected
            sets += 1
            if name.endswith("full_query.npy") and record["execution_valid"]:
                saved = np.load(shared.ROOT / cell["development_prediction"], allow_pickle=False)
                assert np.array_equal(np.load(path, allow_pickle=False), saved)
                assert record["development_prediction_identical"]
                identity += 1
        if row["execution_valid"]:
            assert row["fits"] == 3
            for policy in diagnostic.POLICIES:
                name = "predictions/" + cell["cell_id"].replace(":", "_") + "_" + policy + "_final.npy"
                predicted = np.load(diagnostic.OUT / name, allow_pickle=False)
                assert row["endpoints"][policy] == shared.har.score(truth[cell["dataset"]], predicted)
        else:
            assert "endpoints" not in row
    assert skipped == 2 and analysis["known_fits"] == sum(r["fits"] for r in execution["records"])
    assert len(analysis["contrasts"]) == 10
    for row in analysis["contrasts"]:
        prefix = f"{row['dataset']}:revision:deepseek-flash:{row['regime']}:{row['draw']}:"
        n, m = [outputs[prefix + arm] for arm in ("N", "M")]
        complete = n["execution_valid"] and m["execution_valid"]
        assert row["complete"] == complete
        assert row["deltas"] == ({p: m["endpoints"][p]["macro_f1"] - n["endpoints"][p]["macro_f1"] for p in diagnostic.POLICIES} if complete else None)
    result = dict(passed=True, model_calls=0, fits=0, candidate_executions=0,
                  planned_slots=20, original_unavailable=skipped,
                  valid_programs=sum(r["execution_valid"] for r in analysis["outputs"]),
                  probe_masks_verified=probes, development_identity_checks=identity, prediction_sets=sets,
                  analysis_sha256=shared.sha(diagnostic.OUT / "analysis.json"),
                  source_hashes=manifest["source_hashes"],
                  supporting_source_hashes={str(p.relative_to(shared.ROOT)): shared.sha(p) for p in (Path(shared.__file__), Path(shared.motion.__file__))},
                  audit_script_sha256=shared.sha(Path(__file__)))
    shared.write(diagnostic.OUT / "independent_audit.json", result)
    print(json.dumps({k: v for k, v in result.items() if k not in ("source_hashes", "supporting_source_hashes")}))


if __name__ == "__main__":
    main()
