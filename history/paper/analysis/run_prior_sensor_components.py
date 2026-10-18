"""Single-attempt MotionSense generation with frozen material components."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
import os
from pathlib import Path
import random
from statistics import mean
import subprocess
import sys
import tempfile
import time

import numpy as np

import prior_sensor_component_transfer as data
import prior_sensor_invariance as har
import prior_stream_transport as stream
import run_prior_sensor_agent as original


OUT = data.OUT / "agent"
MODELS = ("deepseek-flash",)
REGIMES = ("native", "rotated")
ARMS = ("N", "B", "V", "R", "M", "C", "P")
CONTRASTS = ("M-N", "M-B", "M-V", "M-R", "C-M", "P-M", "C-P")
MAGNITUDE = (
    "Orientation-invariant magnitude information: a common proper rotation R "
    "preserves vector length, ||Rv||=||v||. Gravity is total acceleration minus "
    "body acceleration. The scalar magnitude sequences of body acceleration, "
    "angular velocity, total acceleration and gravity therefore retain their "
    "values when the phone coordinate frame changes. Summarize these scalar "
    "sequences using time-domain means, spread, quantiles, energy and frequency "
    "content. Magnitudes describe motion intensity without assigning it to a "
    "particular absolute phone axis. Use safe numerical operations and finite "
    "outputs. Raw axis statistics remain a legal alternative or addition. "
    "Choose any useful features under the shared feature budget; no particular "
    "family is required. Vector-length approaches are established in Yurtman "
    "and Barshan, Sensors 2017, section 3."
)
RELATION = (
    "Orientation-invariant relation information: a common proper rotation R "
    "preserves inner products, (Rv).(Rw)=v.w. A rotation constant within a "
    "window also preserves lengths of temporal vector differences and angles "
    "between consecutive vectors. Gravity is total acceleration minus body "
    "acceleration. Summarize temporal vector-angle, difference-length and "
    "inner-product or cosine sequences relating body acceleration, gravity, "
    "total acceleration and angular velocity in time and frequency domains. "
    "Use vector norms for safe cosine normalization and clip denominators. "
    "These relations retain relative directions and temporal vector changes "
    "without assigning them to absolute phone axes. Raw axis statistics remain "
    "a legal alternative or addition. Vector-difference and temporal-angle "
    "approaches are established in Yurtman and Barshan, Sensors 2017, section 3."
)
MATERIALS = {"N": "", "B": original.BACKGROUND, "V": MAGNITUDE, "R": RELATION,
             "M": original.METHOD, "C": original.METHOD + "\n\n" + original.CONDITION,
             "P": original.METHOD + "\n\n" + original.BACKGROUND}


def task(regime):
    convention = (
        "Deployment keeps the original phone coordinate convention."
        if regime == "native" else
        "Deployment independently rotates each window by an unknown proper orthogonal matrix, "
        "shared by the three xyz sensor groups and constant within that window. Training remains native."
    )
    summary = data.read(data.OUT / "input_manifest.json")["summary"]
    return (
        "Construct features for participant-held-out activity recognition from MotionSense iPhone recordings. "
        "Each window has 128 samples at 50 Hz. Columns 0:3 are user/body acceleration xyz, "
        "3:6 angular velocity xyz, and 6:9 total acceleration xyz (user acceleration plus gravity). "
        "Gravity is total minus body acceleration; iOS upstream sensor estimation is retained. "
        "All arrays are finite. Six activities are downstairs, upstairs, walking, jogging, sitting and standing. "
        + convention + " Public validation uses this deployment convention on different participants. "
        "The fixed downstream classifier is ExtraTreesClassifier with 160 trees, min_samples_leaf=2, "
        "max_features=1.0, random_state=611203, n_jobs=1. Training uses "
        + str(summary["train"]["rows"]) + " windows from 12 participants; validation uses "
        + str(summary["validation"]["rows"]) + " windows from four other participants. Maximize macro F1 "
        "on future participants. Construct any useful representation within 256 features. "
        "There is no required feature family. Do not train classifiers; return only build_features(windows)."
    )


def source_hashes():
    return {**data.sources(), **{str((data.OUT / n).relative_to(data.REPO)): data.sha(data.OUT / n)
                               for n in ("design.json", "acquisition.json", "input_manifest.json",
                                         "reference_manifest.json", "reference_predictions.npz")}}


def freeze():
    data.verify()
    assert not OUT.exists(), "Never replace a frozen component batch"
    condition, background = original.CONDITION, original.BACKGROUND
    for measure in (len, lambda text: len(text.split())):
        assert .9 <= measure(background) / measure(condition) <= 1.1, "Extension length control failed"
    arrays = np.load(data.OUT / "assets.npz", allow_pickle=False)
    OUT.mkdir()
    np.savez_compressed(OUT / "worker_inputs.npz", **{name: arrays[name] for name in (
        "train_x", "train_y", "validation_x", "validation_y", "validation_rotated_x", "query_x", "query_rotated_x")})
    cells = []
    for regime in REGIMES:
        for draw in range(3):
            payload = original.payload(MODELS[0], [{"role": "system", "content": original.SYSTEM},
                                                 {"role": "user", "content": task(regime)}])
            cells.append({"cell_id": f"initial:{MODELS[0]}:{regime}:{draw}", "stage": "initial",
                          "model": MODELS[0], "regime": regime, "draw": draw, "arm": "N",
                          "payload": payload, "payload_sha256": original.digest(payload)})
    random.Random(612103).shuffle(cells)
    data.write(OUT / "initial_manifest.json", {
        "frozen_at": time.time(), "source_hashes": source_hashes(),
        "assets_sha256": data.sha(data.OUT / "assets.npz"),
        "worker_inputs_sha256": data.sha(OUT / "worker_inputs.npz"),
        "base_url": "http://47.114.62.223/v1", "planned_calls": 48, "initial_calls": 6, "revision_calls": 42,
        "workers": 2, "attempts_per_cell": 1, "stream_byte_bound": 8 * 1024**2,
        "parameters": original.PARAMETERS, "materials": MATERIALS,
        "material_lengths": {a: {"characters": len(s), "words": len(s.split())} for a, s in MATERIALS.items()},
        "extension_lengths": {"C": {"characters": len(condition), "words": len(condition.split())},
                              "P": {"characters": len(background), "words": len(background.split())}},
        "cells": cells, "contrasts": CONTRASTS, "performance_admission": "none"})
    print(json.dumps({"stage": "frozen", "initial_calls": 6, "total_calls": 48,
                      "extension_lengths": data.read(OUT / "initial_manifest.json")["extension_lengths"]}), flush=True)


def validate_sources():
    data.verify()
    manifest = data.read(OUT / "initial_manifest.json")
    assert manifest["source_hashes"] == source_hashes(), "Frozen component sources changed"
    assert manifest["assets_sha256"] == data.sha(data.OUT / "assets.npz")
    assert manifest["worker_inputs_sha256"] == data.sha(OUT / "worker_inputs.npz")
    return manifest


def evaluate(code, cell):
    error = original.static_gate(code)
    if error:
        return {"execution_valid": False, "error": error}
    environment = {"PATH": os.defpath, "PYTHONHASHSEED": "0", "OPENBLAS_NUM_THREADS": "1",
                   "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}
    with tempfile.TemporaryDirectory(prefix="egab-ms-components-") as folder:
        directory = Path(folder)
        (directory / "inputs.npz").write_bytes((OUT / "worker_inputs.npz").read_bytes())
        (directory / "program.py").write_text(code)
        began = time.monotonic()
        try:
            proc = subprocess.run([sys.executable, str(Path(__file__).resolve()), "worker", str(directory), cell["regime"]],
                                  cwd=directory, env=environment, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL, timeout=120)
        except subprocess.TimeoutExpired:
            return {"execution_valid": False, "error": "Execution wall limit"}
        if proc.returncode or not (directory / "result.json").exists():
            return {"execution_valid": False, "error": "Worker failure", "returncode": proc.returncode}
        result = data.read(directory / "result.json")
        result["execution_seconds"] = time.monotonic() - began
        if result["execution_valid"]:
            for stage in ("query", "validation"):
                destination = OUT / "predictions" / (cell["cell_id"].replace(":", "_") + "_" + stage + ".npy")
                destination.write_bytes((directory / (stage + "_prediction.npy")).read_bytes())
                result[stage + "_prediction_path"] = str(destination.relative_to(OUT))
                result[stage + "_prediction_sha256"] = data.sha(destination)
        return result


def run_cell(cell):
    began = time.time()
    original.append(OUT / "started.jsonl", {"cell_id": cell["cell_id"], "at": began,
                                           "payload_sha256": cell["payload_sha256"]})
    reply = stream.request(cell["payload"])
    code = original.extract(reply["text"]) if reply["status"] == "response" and reply["finish_reason"] == "stop" else None
    evaluation = evaluate(code, cell)
    record = {k: cell[k] for k in ("cell_id", "stage", "model", "regime", "draw", "arm", "payload_sha256")}
    record.update(began_at=began, ended_at=time.time(), reply=reply, code=code, evaluation=evaluation)
    original.append(OUT / "runs.jsonl", record)
    if code:
        (OUT / "programs" / (cell["cell_id"].replace(":", "_") + ".py")).write_text(code)
    print(json.dumps({"cell": cell["cell_id"], "status": reply["status"], "finish": reply["finish_reason"],
                      "valid": evaluation["execution_valid"], "public_f1": evaluation.get("validation", {}).get("macro_f1")}), flush=True)


def revisions(initial):
    path = OUT / "revision_manifest.json"
    if path.exists():
        return data.read(path)
    existing = {r["cell_id"]: r for r in original.rows(OUT / "runs.jsonl")}
    assert set(existing) == {c["cell_id"] for c in initial["cells"]}
    cells = []
    for parent in initial["cells"]:
        record = existing[parent["cell_id"]]
        public = {k: v for k, v in record["evaluation"].items() if k not in {
            "query_prediction_path", "query_prediction_sha256", "validation_prediction_path",
            "validation_prediction_sha256", "execution_seconds"}}
        common = task(parent["regime"]) + "\n\nInitial program:\n" + (record["code"] or "[No complete program]")
        common += "\n\nShared public execution feedback:\n" + json.dumps(public)
        for arm in ARMS:
            text = common + ("\n\nOptional prior material:\n" + MATERIALS[arm] if MATERIALS[arm] else "")
            text += "\n\nRevise the feature program. Return only complete build_features code."
            payload = original.payload(parent["model"], [{"role": "system", "content": original.SYSTEM},
                                                         {"role": "user", "content": text}])
            cells.append({"cell_id": f"revision:{parent['model']}:{parent['regime']}:{parent['draw']}:{arm}",
                          "stage": "revision", "model": parent["model"], "regime": parent["regime"],
                          "draw": parent["draw"], "arm": arm, "parent": parent["cell_id"],
                          "payload": payload, "payload_sha256": original.digest(payload)})
    random.Random(612104).shuffle(cells)
    manifest = {"frozen_at": time.time(), "source_hashes": source_hashes(), "cells": cells,
                "initial_runs_sha256": data.sha(OUT / "runs.jsonl")}
    data.write(path, manifest)
    return manifest


def run():
    initial = validate_sources()
    key = os.environ.get("WESTLAKEHPC_API_KEY") or os.environ.get("EGAB_LLM_API_KEY")
    assert key, "Missing authorized credential"
    os.environ["EGAB_LLM_API_KEY"] = key
    stream.MAX_BYTES = initial["stream_byte_bound"]
    for name in ("predictions", "programs"):
        (OUT / name).mkdir(exist_ok=True)
    with (OUT / "run.lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for stage in ("initial", "revision"):
            manifest = initial if stage == "initial" else revisions(initial)
            done = {r["cell_id"] for r in original.rows(OUT / "runs.jsonl")}
            started = {r["cell_id"] for r in original.rows(OUT / "started.jsonl")}
            assert done == started, "Started outcome missing; never regenerate"
            pending = [c for c in manifest["cells"] if c["cell_id"] not in done]
            with ThreadPoolExecutor(max_workers=2) as pool:
                for _ in pool.map(run_cell, pending):
                    pass
    print(json.dumps({"completed_calls": len(original.rows(OUT / "runs.jsonl"))}), flush=True)


def analyze():
    validate_sources()
    assert not (OUT / "analysis.json").exists(), "Never overwrite final analysis"
    records = original.rows(OUT / "runs.jsonl")
    started = original.rows(OUT / "started.jsonl")
    assert len(records) == len(started) == len({r["cell_id"] for r in records}) == 48
    assert {r["cell_id"] for r in started} == {r["cell_id"] for r in records}
    arrays = np.load(data.OUT / "assets.npz", allow_pickle=False)
    outputs = []
    for record in records:
        ev = record["evaluation"]
        row = {k: record[k] for k in ("cell_id", "stage", "model", "regime", "draw", "arm")}
        row.update(execution_valid=ev["execution_valid"], finish_reason=record["reply"]["finish_reason"],
                   transport_status=record["reply"]["status"], usage=record["reply"]["usage"],
                   error=ev.get("error"))
        if ev["execution_valid"]:
            prediction = OUT / ev["query_prediction_path"]
            assert data.sha(prediction) == ev["query_prediction_sha256"]
            predicted = np.load(prediction, allow_pickle=False)
            row["query"] = har.score(arrays["query_y"], predicted)
            row["query"]["participants"] = {str(int(s)): har.score(arrays["query_y"][arrays["query_subject"] == s],
                    predicted[arrays["query_subject"] == s])["macro_f1"] for s in sorted(set(arrays["query_subject"]))}
            row["validation"], row["feature_count"] = ev["validation"], ev["feature_count"]
        outputs.append(row)
    lookup = {r["cell_id"]: r for r in outputs}
    contrasts, summaries = [], []
    for regime in REGIMES:
        for contrast in CONTRASTS:
            deltas = []
            for draw in range(3):
                a, b = [lookup[f"revision:{MODELS[0]}:{regime}:{draw}:{arm}"] for arm in contrast.split("-")]
                complete = a["execution_valid"] and b["execution_valid"]
                row = dict(model=MODELS[0], regime=regime, draw=draw, contrast=contrast,
                           complete=complete, macro_f1_delta=None)
                if complete:
                    row["macro_f1_delta"] = a["query"]["macro_f1"] - b["query"]["macro_f1"]
                    pd = {s: a["query"]["participants"][s] - b["query"]["participants"][s] for s in a["query"]["participants"]}
                    row.update(participant_deltas=pd, participant_equal_mean_delta=mean(pd.values()),
                               participant_wins=sum(d > 1e-12 for d in pd.values()),
                               participant_ties=sum(abs(d) <= 1e-12 for d in pd.values()),
                               participant_losses=sum(d < -1e-12 for d in pd.values()))
                    deltas.append(row["macro_f1_delta"])
                contrasts.append(row)
            summaries.append(dict(model=MODELS[0], regime=regime, contrast=contrast, planned=3,
                                  complete=len(deltas), mean_delta=mean(deltas) if deltas else None))
    reference_predictions = np.load(data.OUT / "reference_predictions.npz", allow_pickle=False)
    references = {policy: {regime: har.score(arrays["query_y"], reference_predictions[policy + "_" + regime + "_query"])
                           for regime in REGIMES} for policy in har.POLICIES}
    result = {"analyzed_at": time.time(), "calls": 48, "valid_programs": sum(r["execution_valid"] for r in outputs),
              "runs_sha256": data.sha(OUT / "runs.jsonl"), "revision_manifest_sha256": data.sha(OUT / "revision_manifest.json"),
              "outputs": outputs, "contrasts": contrasts, "summaries": summaries, "references": references,
              "interpretation": "Single-model independently collected dataset, bundled content contrasts, no performance admission"}
    data.write(OUT / "analysis.json", result)
    lines = ["# MotionSense material-component results", "", "Every planned draw and failure is retained.", "",
             "| Regime | Draw | Initial | N | B | V | R | M | C | P |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for regime in REGIMES:
        for draw in range(3):
            cells = [regime, str(draw)]
            for stage, arm in [("initial", "N")] + [("revision", a) for a in ARMS]:
                key = f"initial:{MODELS[0]}:{regime}:{draw}" if stage == "initial" else f"revision:{MODELS[0]}:{regime}:{draw}:{arm}"
                row = lookup[key]
                cells.append(f"{row['query']['macro_f1']:.6f}" if row["execution_valid"] else "unavailable")
            lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "| Regime | Contrast | Complete/planned | Mean F1 difference |",
              "| --- | --- | ---: | ---: |"]
    for r in summaries:
        value = f"{r['mean_delta']:+.6f}" if r["mean_delta"] is not None else "unavailable"
        lines.append(f"| {r['regime']} | {r['contrast']} | {r['complete']}/3 | {value} |")
    lines += ["", "No population efficacy, internal mechanism or feature mediation is identified.",
              "Materials differ in wording/length; extension length matching is approximate.", ""]
    (OUT / "result.md").write_text("\n".join(lines))
    print(json.dumps({"calls": 48, "valid_programs": result["valid_programs"], "summaries": summaries}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("freeze", "run", "analyze", "worker"))
    parser.add_argument("directory", nargs="?")
    parser.add_argument("regime", nargs="?")
    args = parser.parse_args()
    original.worker(args.directory, args.regime) if args.action == "worker" else globals()[args.action]()
