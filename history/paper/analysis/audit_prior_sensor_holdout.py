"""Reconstruct fixed-program holdout results without fits or candidate execution."""

import io
import json
from pathlib import Path
from statistics import mean

import numpy as np

import prior_sensor_invariance as sensor


ROOT = sensor.REPO
BASE = sensor.OUT
OUT = BASE / "holdout"


def read(path):
    return json.loads(Path(path).read_text())


def main():
    design = read(OUT / "design.json")
    inputs = read(OUT / "input_manifest.json")
    execution = read(OUT / "execution.json")
    analysis = read(OUT / "analysis.json")
    for name, expected in design["source_sha256"].items():
        assert sensor.sha(ROOT / name) == expected, name
    assert inputs["design_sha256"] == analysis["design_sha256"] == sensor.sha(OUT / "design.json")
    assert inputs["worker_inputs_sha256"] == sensor.sha(OUT / "worker_inputs.npz")
    assert inputs["truth_sha256"] == sensor.sha(OUT / "truth.npz")
    assert analysis["execution_sha256"] == sensor.sha(OUT / "execution.json")
    assert design["frozen_at"] < inputs["prepared_at"] < execution["ended_at"] < analysis["analyzed_at"]
    data = np.load(OUT / "worker_inputs.npz", allow_pickle=False)
    truth = np.load(OUT / "truth.npz", allow_pickle=False)
    dev = np.load(BASE / "assets.npz", allow_pickle=False)
    assert set(data.files) == {"train_x", "train_y", "query_x", "query_rotated_x", "test_x", "test_rotated_x"}
    assert not {"test_y", "query_y", "test_subject"} & set(data.files)
    for name in ("train_x", "train_y", "query_x", "query_rotated_x"):
        assert np.array_equal(data[name], dev[name]), name
    with sensor.dataset_archive() as handle:
        def array(name, dtype=float):
            return np.loadtxt(io.BytesIO(handle.read("UCI HAR Dataset/test/" + name)), dtype=dtype)
        official_y = array("y_test.txt", np.int64)
        official_subjects = array("subject_test.txt", np.int64)
        for k, channel in enumerate(sensor.CHANNELS):
            assert np.array_equal(data["test_x"][:, :, k], array("Inertial Signals/" + channel + "_test.txt"))
    y, subjects = truth["test_y"], truth["test_subject"]
    assert np.array_equal(y, official_y) and np.array_equal(subjects, official_subjects)
    assert len(y) == inputs["test_rows"] == analysis["test_rows"] == 2947
    assert sorted(set(subjects)) == inputs["test_subjects"] == analysis["test_subjects"]
    assert not set(subjects) & set(sum(sensor.PARTICIPANTS.values(), []))
    rotated, matrices = sensor.rotate(data["test_x"], design["rotation_seed"])
    assert np.array_equal(rotated, data["test_rotated_x"])
    assert np.array_equal(matrices, truth["test_rotation"])
    records = {r["cell_id"]: r for r in execution["records"]}
    outputs = {r["cell_id"]: r for r in analysis["outputs"]}
    cells = {c["cell_id"]: c for c in design["cells"]}
    assert len(records) == len(outputs) == len(cells) == 44
    assert set(records) == set(outputs) == set(cells)
    original = {r["cell_id"]: r for r in read(BASE / "agent/analysis.json")["outputs"]}
    agent_valid, references_valid, identical, skipped, prediction_sets = 0, 0, 0, 0, 0
    for key, cell in cells.items():
        record, row = records[key], outputs[key]
        terminal_path = OUT / "executions" / (key.replace(":", "_") + ".json")
        assert read(terminal_path) == record
        for name, value in {**cell, **record}.items():
            assert row[name] == value
        assert inputs["prepared_at"] <= record["started_at"] <= record["ended_at"] <= execution["ended_at"]
        if cell["kind"] == "agent":
            assert cell["original_execution_valid"] == original[key]["execution_valid"]
            if not cell["original_execution_valid"]:
                assert record["status"] == "original_unavailable" and not record["execution_valid"]
                assert record["classifier_fits"] == 0 and "holdout" not in row
                skipped += 1
        for name, expected in record.get("prediction_files", {}).items():
            assert sensor.sha(OUT / name) == expected
            p = np.load(OUT / name, allow_pickle=False)
            expected_length = len(y) if "_test_" in name else len(dev["query_y"])
            assert p.shape == (expected_length,) and np.isin(p, range(1, 7)).all()
            prediction_sets += 1
        if not record["execution_valid"]:
            assert "holdout" not in row
            continue
        assert record["classifier_fits"] == 1 and record["status"] == "completed"
        if cell["kind"] == "agent":
            agent_valid += 1
            name = "predictions/" + key.replace(":", "_") + "_query_" + cell["regime"] + ".npy"
            saved = np.load(ROOT / cell["development_prediction"], allow_pickle=False)
            assert record["development_prediction_identical"] and np.array_equal(saved, np.load(OUT / name))
            identical += 1
        else:
            references_valid += 1
        for regime, scores in row["holdout"].items():
            name = "predictions/" + key.replace(":", "_") + "_test_" + regime + ".npy"
            pred = np.load(OUT / name, allow_pickle=False)
            metrics = sensor.score(y, pred)
            for metric, expected in metrics.items():
                assert scores[metric] == expected
            participant_metrics = {str(int(s)): sensor.score(y[subjects == s], pred[subjects == s])["macro_f1"]
                                   for s in sorted(set(subjects))}
            assert scores["participants"] == participant_metrics
    assert skipped == 10 and identical == agent_valid
    assert analysis["known_fits"] == sum(r["classifier_fits"] for r in records.values())
    for row in analysis["contrasts"]:
        prefix = f"revision:{row['model']}:{row['regime']}:{row['draw']}:"
        left, right = [outputs[prefix + a] for a in row["contrast"].split("-")]
        complete = left["execution_valid"] and right["execution_valid"]
        assert row["complete"] == complete
        if not complete:
            assert row["macro_f1_delta"] is None
            continue
        a, b = left["holdout"][row["regime"]], right["holdout"][row["regime"]]
        assert row["macro_f1_delta"] == a["macro_f1"] - b["macro_f1"]
        deltas = {s: a["participants"][s] - b["participants"][s] for s in a["participants"]}
        assert row["participant_deltas"] == deltas
        assert row["participant_equal_mean_delta"] == mean(deltas.values())
        assert row["participant_wins"] == sum(d > 1e-12 for d in deltas.values())
        assert row["participant_ties"] == sum(abs(d) <= 1e-12 for d in deltas.values())
        assert row["participant_losses"] == sum(d < -1e-12 for d in deltas.values())
    assert len(analysis["contrasts"]) == 32 and len(analysis["summaries"]) == 16
    for row in analysis["summaries"]:
        selected = [r for r in analysis["contrasts"]
                    if all(r[k] == row[k] for k in ("model", "regime", "contrast"))]
        assert len(selected) == row["planned"] == 2
        deltas = [r["macro_f1_delta"] for r in selected if r["complete"]]
        assert row["complete"] == len(deltas)
        assert row["mean_delta"] == (mean(deltas) if deltas else None)
    result = {"passed": True, "model_calls": 0, "fits": 0, "candidate_executions": 0,
              "agent_slots": 40, "original_unavailable": skipped, "holdout_agent_valid": agent_valid,
              "reference_valid": references_valid, "development_prediction_identity_checks": identical,
              "prediction_sets": prediction_sets, "official_test_rows": len(y), "participant_disjoint": True,
              "all_predictions_before_scoring": True, "worker_query_and_test_labels_absent": True,
              "design_sha256": sensor.sha(OUT / "design.json"),
              "analysis_sha256": sensor.sha(OUT / "analysis.json"),
              "audit_script_sha256": sensor.sha(Path(__file__)),
              "source_sha256": design["source_sha256"]}
    sensor.write_json(OUT / "independent_audit.json", result)
    print(json.dumps({k: v for k, v in result.items() if k != "source_sha256"}))


if __name__ == "__main__":
    main()
