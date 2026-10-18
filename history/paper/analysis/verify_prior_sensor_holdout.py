"""Freeze and evaluate every saved sensor program on unused HAR participants."""

import argparse
import io
import json
import os
from pathlib import Path
from statistics import mean
import subprocess
import sys
import tempfile
import time

import numpy as np

import prior_sensor_invariance as sensor
import run_prior_sensor_agent as agent


ROOT = sensor.REPO
BASE = sensor.OUT
OUT = BASE / "holdout"
PROTOCOL = ROOT / "docs/prior-sensor-invariance-holdout-protocol.md"
SEED = 611301


def read(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    sensor.write_json(path, value)


def local(path):
    return ROOT / path


def freeze():
    sensor.verify()
    agent.validate_sources()
    assert not OUT.exists(), "Never replace an existing holdout freeze"
    audit = read(BASE / "independent_agent_audit.json")
    analysis = read(agent.OUT / "analysis.json")
    assert audit["passed"] and audit["reserved_test_subjects_unused"]
    assert audit["agent_analysis_sha256"] == sensor.sha(agent.OUT / "analysis.json")
    assert len(analysis["outputs"]) == 40 and analysis["valid_programs"] == 30
    paths = [Path(__file__), PROTOCOL, agent.OUT / "analysis.json",
             agent.OUT / "runs.jsonl", BASE / "independent_agent_audit.json",
             BASE / "assets.npz", BASE / "uci_har.zip", BASE / "input_manifest.json",
             BASE / "admission_design.json", agent.OUT / "initial_manifest.json",
             agent.OUT / "revision_manifest.json"]
    paths.extend(local(p) for p in agent.sources())
    raw = {r["cell_id"]: r for r in agent.rows(agent.OUT / "runs.jsonl")}
    assert len(raw) == 40
    cells = []
    for row in sorted(analysis["outputs"], key=lambda r: r["cell_id"]):
        record = raw[row["cell_id"]]
        cell = {k: row[k] for k in ("cell_id", "stage", "model", "regime", "draw", "arm")}
        cell["kind"] = "agent"
        cell["original_execution_valid"] = row["execution_valid"]
        cell["original_finish_reason"] = row["finish_reason"]
        if record["code"]:
            program = agent.OUT / "programs" / (row["cell_id"].replace(":", "_") + ".py")
            assert program.read_text() == record["code"]
            paths.append(program)
            cell["program"] = str(program.relative_to(ROOT))
        if row["execution_valid"]:
            prediction = agent.OUT / record["evaluation"]["query_prediction_path"]
            assert sensor.sha(prediction) == record["evaluation"]["query_prediction_sha256"]
            paths.append(prediction)
            cell["development_prediction"] = str(prediction.relative_to(ROOT))
        else:
            cell["original_error"] = record["evaluation"].get("error")
        cells.append(cell)
    for policy in sensor.POLICIES:
        cells.append({"cell_id": "reference:" + policy, "kind": "reference", "policy": policy})
    manifest = {
        "frozen_at": time.time(), "protocol": str(PROTOCOL.relative_to(ROOT)),
        "source_sha256": {str(p.relative_to(ROOT)): sensor.sha(p) for p in set(paths)},
        "cells": cells, "classifier": sensor.CLASSIFIER, "rotation_seed": SEED,
        "test_sampling": "all official test windows", "model_calls": 0,
        "planned_agent_slots": 40, "planned_agent_fits": 30, "planned_reference_fits": 4,
        "interpretation": "Unused-participant verification of fixed programs on one selected dataset",
    }
    OUT.mkdir()
    write(OUT / "design.json", manifest)
    print(json.dumps({"stage": "frozen", "agent_slots": 40, "model_calls": 0}), flush=True)


def verify():
    design = read(OUT / "design.json")
    for name, expected in design["source_sha256"].items():
        assert sensor.sha(local(name)) == expected, "Frozen evidence changed: " + name
    return design


def prepare():
    verify()
    assert not (OUT / "input_manifest.json").exists(), "Never replace holdout inputs"
    with sensor.dataset_archive() as handle:
        def array(name, dtype=float):
            return np.loadtxt(io.BytesIO(handle.read("UCI HAR Dataset/test/" + name)), dtype=dtype)
        x = np.stack([array("Inertial Signals/" + c + "_test.txt") for c in sensor.CHANNELS], axis=-1)
        y = array("y_test.txt", np.int64)
        subjects = array("subject_test.txt", np.int64)
    assert x.shape == (2947, 128, 9) and np.isfinite(x).all()
    assert set(subjects) == {2, 4, 9, 10, 12, 13, 18, 20, 24}
    assert not set(subjects) & set(sum(sensor.PARTICIPANTS.values(), []))
    rotated, matrices = sensor.rotate(x, SEED)
    dev = np.load(BASE / "assets.npz", allow_pickle=False)
    np.savez_compressed(OUT / "worker_inputs.npz", train_x=dev["train_x"], train_y=dev["train_y"],
                        query_x=dev["query_x"], query_rotated_x=dev["query_rotated_x"],
                        test_x=x, test_rotated_x=rotated)
    np.savez_compressed(OUT / "truth.npz", test_y=y, test_subject=subjects, test_rotation=matrices)
    write(OUT / "input_manifest.json", {
        "prepared_at": time.time(), "design_sha256": sensor.sha(OUT / "design.json"),
        "worker_inputs_sha256": sensor.sha(OUT / "worker_inputs.npz"),
        "truth_sha256": sensor.sha(OUT / "truth.npz"), "test_rows": len(y),
        "test_subjects": sorted(int(s) for s in set(subjects)),
        "worker_truth_absent": True,
    })
    print(json.dumps({"stage": "prepared", "test_rows": len(y), "test_subjects": 9}), flush=True)


def worker(directory, kind, option):
    import resource
    from sklearn.ensemble import ExtraTreesClassifier
    resource.setrlimit(resource.RLIMIT_CPU, (90, 90))
    resource.setrlimit(resource.RLIMIT_AS, (5 * 1024**3, 5 * 1024**3))
    directory = Path(directory)
    data = np.load(directory / "inputs.npz", allow_pickle=False)
    result = {"execution_valid": False, "classifier_fits": 0}
    try:
        if kind == "agent":
            ns = {"__name__": "candidate"}
            code = (directory / "program.py").read_text()
            assert agent.static_gate(code) is None
            exec(compile(code, "<frozen-feature-program>", "exec"), ns)
            build_function = ns["build_features"]
        else:
            build_function = lambda windows: sensor.features(windows, option)
        def build(windows):
            feat = np.asarray(build_function(windows.copy()), dtype=float)
            assert feat.ndim == 2 and len(feat) == len(windows)
            assert 1 <= feat.shape[1] <= 256 and np.isfinite(feat).all()
            return feat
        train = build(data["train_x"])
        probe = build(data["train_x"][:3])
        assert np.allclose(probe, train[:3], rtol=1e-8, atol=1e-8)
        model = ExtraTreesClassifier(**sensor.CLASSIFIER).fit(train, data["train_y"])
        result["classifier_fits"] = 1
        regimes = [option] if kind == "agent" else agent.REGIMES
        for regime in regimes:
            suffix = "_rotated_x" if regime == "rotated" else "_x"
            for stage in ("query", "test"):
                features = build(data[stage + suffix])
                assert features.shape[1] == train.shape[1]
                np.save(directory / (stage + "_" + regime + ".npy"), model.predict(features), allow_pickle=False)
        result.update(execution_valid=True, feature_count=train.shape[1])
    except Exception as exc:
        result["error"] = type(exc).__name__ + ": " + str(exc)[:500]
    write(directory / "result.json", result)


def run():
    design = verify()
    manifest = read(OUT / "input_manifest.json")
    assert manifest["worker_inputs_sha256"] == sensor.sha(OUT / "worker_inputs.npz")
    assert manifest["truth_sha256"] == sensor.sha(OUT / "truth.npz")
    assert not (OUT / "execution.json").exists(), "Never rerun the holdout batch"
    executions = OUT / "executions"
    executions.mkdir()
    predictions = OUT / "predictions"
    predictions.mkdir()
    environment = {"PATH": os.defpath, "PYTHONHASHSEED": "0", "OPENBLAS_NUM_THREADS": "1",
                   "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}
    records = []
    for cell in design["cells"]:
        began = time.time()
        result = {"execution_valid": False, "classifier_fits": 0}
        if cell["kind"] == "agent" and not cell["original_execution_valid"]:
            result.update(status="original_unavailable", error=cell["original_error"])
        else:
            with tempfile.TemporaryDirectory(prefix="egab-har-holdout-") as folder:
                directory = Path(folder)
                (directory / "inputs.npz").write_bytes((OUT / "worker_inputs.npz").read_bytes())
                if cell["kind"] == "agent":
                    (directory / "program.py").write_bytes(local(cell["program"]).read_bytes())
                option = cell.get("regime", cell.get("policy"))
                try:
                    proc = subprocess.run([sys.executable, str(Path(__file__).resolve()), "worker",
                                           str(directory), cell["kind"], option], cwd=directory,
                                          env=environment, stdout=subprocess.DEVNULL,
                                          stderr=subprocess.DEVNULL, timeout=120)
                    if proc.returncode or not (directory / "result.json").exists():
                        result.update(error="Worker failure", returncode=proc.returncode, fit_count_known=False)
                    else:
                        result = read(directory / "result.json")
                        result["fit_count_known"] = True
                except subprocess.TimeoutExpired:
                    result.update(error="Execution wall limit", fit_count_known=False)
                if result["execution_valid"] and cell["kind"] == "agent":
                    original = np.load(local(cell["development_prediction"]), allow_pickle=False)
                    reproduced = np.load(directory / ("query_" + option + ".npy"), allow_pickle=False)
                    result["development_prediction_identical"] = bool(np.array_equal(original, reproduced))
                    if not result["development_prediction_identical"]:
                        result.update(execution_valid=False, error="Development prediction mismatch")
                result["status"] = "completed" if result["execution_valid"] else "verification_failed"
                result["prediction_files"] = {}
                for file in sorted(directory.glob("*.npy")):
                    destination = predictions / (cell["cell_id"].replace(":", "_") + "_" + file.name)
                    destination.write_bytes(file.read_bytes())
                    result["prediction_files"][str(destination.relative_to(OUT))] = sensor.sha(destination)
        record = {"cell_id": cell["cell_id"], "started_at": began, "ended_at": time.time(), **result}
        write(executions / (cell["cell_id"].replace(":", "_") + ".json"), record)
        records.append(record)
        if len(records) % 10 == 0:
            print(json.dumps({"terminal_slots": len(records), "planned_slots": 44}), flush=True)
    write(OUT / "execution.json", {"ended_at": time.time(), "records": records, "model_calls": 0})
    print(json.dumps({"stage": "predictions_finished", "slots": len(records),
                      "valid": sum(r["execution_valid"] for r in records)}), flush=True)


def analyze():
    design = verify()
    assert not (OUT / "analysis.json").exists(), "Never replace a scored holdout"
    execution = read(OUT / "execution.json")
    assert len(execution["records"]) == len(design["cells"]) == 44
    records = {r["cell_id"]: r for r in execution["records"]}
    assert set(records) == {c["cell_id"] for c in design["cells"]}
    truth = np.load(OUT / "truth.npz", allow_pickle=False)
    y, subjects = truth["test_y"], truth["test_subject"]
    outputs, predictions = [], {}
    for cell in design["cells"]:
        record = records[cell["cell_id"]]
        row = {**cell, **record}
        if row["execution_valid"]:
            scores = {}
            for regime in ([cell["regime"]] if cell["kind"] == "agent" else agent.REGIMES):
                name = "predictions/" + cell["cell_id"].replace(":", "_") + "_test_" + regime + ".npy"
                assert sensor.sha(OUT / name) == record["prediction_files"][name]
                prediction = np.load(OUT / name, allow_pickle=False)
                scores[regime] = sensor.score(y, prediction)
                scores[regime]["participants"] = {
                    str(int(s)): sensor.score(y[subjects == s], prediction[subjects == s])["macro_f1"]
                    for s in sorted(set(subjects))}
                predictions[(cell["cell_id"], regime)] = prediction
            row["holdout"] = scores
        outputs.append(row)
    lookup = {r["cell_id"]: r for r in outputs}
    contrasts, summaries = [], []
    for model in agent.MODELS:
        for regime in agent.REGIMES:
            for contrast in ("M-N", "M-B", "C-M", "C-N"):
                group = []
                for draw in range(2):
                    a, b = [lookup[f"revision:{model}:{regime}:{draw}:{arm}"] for arm in contrast.split("-")]
                    complete = a["execution_valid"] and b["execution_valid"]
                    row = dict(model=model, regime=regime, draw=draw, contrast=contrast, complete=complete,
                               macro_f1_delta=None)
                    if complete:
                        left, right = a["holdout"][regime], b["holdout"][regime]
                        row["macro_f1_delta"] = left["macro_f1"] - right["macro_f1"]
                        deltas = {s: left["participants"][s] - right["participants"][s] for s in left["participants"]}
                        row["participant_deltas"] = deltas
                        row["participant_equal_mean_delta"] = mean(deltas.values())
                        row["participant_wins"] = sum(d > 1e-12 for d in deltas.values())
                        row["participant_ties"] = sum(abs(d) <= 1e-12 for d in deltas.values())
                        row["participant_losses"] = sum(d < -1e-12 for d in deltas.values())
                        group.append(row["macro_f1_delta"])
                    contrasts.append(row)
                summaries.append(dict(model=model, regime=regime, contrast=contrast, planned=2,
                                      complete=len(group), mean_delta=mean(group) if group else None))
    result = {"analyzed_at": time.time(), "execution_sha256": sensor.sha(OUT / "execution.json"),
              "design_sha256": sensor.sha(OUT / "design.json"), "model_calls": 0,
              "known_fits": sum(r["classifier_fits"] for r in records.values()),
              "test_rows": len(y), "test_subjects": sorted(int(s) for s in set(subjects)),
              "outputs": outputs, "contrasts": contrasts, "summaries": summaries}
    write(OUT / "analysis.json", result)
    lines = ["# Fixed-program official-test verification", "",
             "All 40 original request slots are retained. Zero new model requests.",
             "All 2947 windows from nine unused participants; same development training.",
             "Positive macro F1 differences favor the left arm. Missing is not zero.", "",
             "| Model | Regime | Contrast | Complete / planned | F1 difference |",
             "| --- | --- | --- | ---: | ---: |"]
    for row in summaries:
        value = f"{row['mean_delta']:+.6f}" if row["mean_delta"] is not None else "unavailable"
        lines.append(f"| {row['model']} | {row['regime']} | {row['contrast']} | {row['complete']}/2 | {value} |")
    lines += ["", "## All saved-program endpoints", "",
              "| Model | Regime | Draw | Initial | N | B | M | C |",
              "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for model in agent.MODELS:
        for regime in agent.REGIMES:
            for draw in range(2):
                cells = [model, regime, str(draw)]
                for stage, arm in [("initial", "N")] + [("revision", a) for a in agent.ARMS]:
                    key = f"initial:{model}:{regime}:{draw}" if stage == "initial" else f"revision:{model}:{regime}:{draw}:{arm}"
                    row = lookup[key]
                    cells.append(f"{row['holdout'][regime]['macro_f1']:.6f}" if row["execution_valid"] else "unavailable")
                lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "This verifies transfer of fixed generated programs within one selected",
              "dataset. It does not replicate generation or establish independent-task",
              "efficacy. Regimes share recordings, rotations are artificial, and",
              "participants share training/programs. C-M bundles content and length.", ""]
    (OUT / "result.md").write_text("\n".join(lines))
    print(json.dumps({"stage": "analyzed", "known_fits": result["known_fits"], "summaries": summaries}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("freeze", "prepare", "run", "analyze", "worker"))
    parser.add_argument("directory", nargs="?")
    parser.add_argument("kind", nargs="?")
    parser.add_argument("option", nargs="?")
    args = parser.parse_args()
    if args.action == "worker":
        worker(args.directory, args.kind, args.option)
    else:
        globals()[args.action]()
