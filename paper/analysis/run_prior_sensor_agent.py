"""Fixed-budget feature-program generation on sensor coordinate regimes."""

import argparse
import ast
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import json
import os
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile
import time

import numpy as np

import prior_sensor_invariance as sensor
import prior_stream_transport as stream


REPO = sensor.REPO
OUT = sensor.OUT / "agent"
MODELS = ("deepseek-flash", "glm-flash")
REGIMES = ("native", "rotated")
ARMS = ("N", "B", "M", "C")
PARAMETERS = dict(temperature=.6, max_tokens=32768)
SYSTEM = (
    "Return only a complete Python program defining build_features(windows). "
    "Use only numpy, scipy or math imports. Do not use files, network, "
    "processes, introspection, external data or labels. Do not print or train "
    "classifiers. Input is a finite float array of shape (n,128,9); return "
    "a finite float array of shape (n,d), 1<=d<=256. The same extractor must "
    "work for arbitrary positive n and use the same feature definitions and "
    "column order in every call. Do not memorize rows or depend on input size. "
    "Bare code or one complete Python fence, no explanation."
)
BACKGROUND = (
    "Signal-analysis background: inertial windows contain both time-domain "
    "and frequency-domain information. Temporal means, variation, quantiles, "
    "energy, first differences, and spectral bands summarize different "
    "properties. Dynamic activities can have periodic content, whereas "
    "postures can have low variation. Sampling is 50 Hz, so use the correct "
    "frequency units. Avoid fitting normalizers on validation or deployment "
    "data. Preserve identical feature meanings across calls, handle small "
    "variances, and return finite values. A large collection of plausible "
    "summaries is not guaranteed to improve generalization; public validation "
    "measures the resulting representation with the fixed classifier. "
    "This background follows the UCI HAR signal and feature documentation."
)
METHOD = (
    "Orientation-invariant method information: a common proper rotation R "
    "preserves vector length and inner products, ||Rv||=||v|| and "
    "(Rv).(Rw)=v.w. A rotation constant within a window also preserves "
    "lengths of temporal vector differences and angles between consecutive "
    "vectors. Gravity is total acceleration minus body acceleration. "
    "Summarize lengths, difference lengths, and inner-product or cosine "
    "series between body motion, gravity and angular velocity in time and "
    "frequency domains. Clip cosine denominators safely. These summaries "
    "remove absolute phone-frame orientation while preserving some motion "
    "and relative-direction information. Raw axis statistics remain a legal "
    "alternative or addition. The vector-length and temporal-angle approach "
    "is established in Yurtman and Barshan, Sensors 2017, section 3."
)
CONDITION = (
    "Applicability and diagnostic module: invariance is useful when the "
    "coordinate frame is an unstable nuisance, but removing direction can "
    "discard posture information in a stable frame. A true invariant can "
    "therefore be a worse predictor. Compare original and independently "
    "rotated windows with the same labels using public validation; a "
    "candidate's rotation sensitivity does not by itself measure accuracy. "
    "The current task states which coordinate regime will be deployed. "
    "Keep axis information or combined features when that regime supports "
    "their validation utility; use invariant information when axis "
    "relationships fail to transfer. Retain alternatives instead of "
    "unconditionally replacing the representation."
)
MATERIALS = {"N": "", "B": BACKGROUND, "M": METHOD, "C": METHOD + "\n\n" + CONDITION}


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def append(path, value):
    with Path(path).open("a") as handle:
        handle.write(json.dumps(value, allow_nan=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def rows(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines()] if Path(path).exists() else []


def sources():
    paths = [Path(__file__), Path(sensor.__file__), Path(stream.__file__),
             sensor.PROTOCOL, REPO / "scripts/egab_llm_client.py",
             sensor.OUT / "admission_design.json", sensor.OUT / "input_manifest.json",
             sensor.OUT / "orientation_paper.xml"]
    return {str(p.relative_to(REPO)): sensor.sha(p) for p in paths}


def task(regime):
    deployment = (
        "Deployment keeps the original phone coordinate convention."
        if regime == "native" else
        "Deployment independently rotates each window by an unknown proper "
        "orthogonal matrix, shared by the three xyz sensor groups and constant "
        "within that window. Training retains the original coordinate convention."
    )
    return (
        "Construct features for participant-held-out human activity recognition. "
        "Each window has 128 samples at 50 Hz. Columns 0:3 are body acceleration "
        "(xyz), 3:6 angular velocity (xyz), and 6:9 total acceleration (xyz). "
        "Gravity is total minus body acceleration. Input is already noise-filtered; "
        "all arrays are finite. Predict six activities: walking, walking upstairs, "
        "walking downstairs, sitting, standing, lying. " + deployment + " "
        "Public validation uses this deployment convention on different participants. "
        "The downstream classifier is fixed: ExtraTreesClassifier with 160 trees, "
        "min_samples_leaf=2, max_features=1.0, random_state=611203, n_jobs=1. "
        "Training uses 558 windows and public validation 251 windows. Maximize "
        "macro F1 on future participants. You may construct any useful representation "
        "within 256 features; there is no required feature family. Do not train "
        "the classifier yourself. Only build_features(windows) is requested."
    )


def payload(model, messages):
    return {"model": model, "messages": messages, **PARAMETERS,
            "stream": True, "stream_options": {"include_usage": True}}


def freeze():
    sensor.verify()
    result = json.loads((sensor.OUT / "admission_result.json").read_text())
    assert result["status"] == "admitted_for_development"
    assert not (OUT / "initial_manifest.json").exists(), "Do not overwrite a frozen stage"
    OUT.mkdir(parents=True, exist_ok=True)
    data = np.load(sensor.OUT / "assets.npz", allow_pickle=False)
    shared = {name: data[name] for name in (
        "train_x", "train_y", "validation_x", "validation_y",
        "validation_rotated_x", "query_x", "query_rotated_x")}
    np.savez_compressed(OUT / "worker_inputs.npz", **shared)
    assert not any("query_y" in name or "subject" in name for name in shared)
    cells = []
    for model in MODELS:
        for regime in REGIMES:
            for draw in range(2):
                messages = [{"role": "system", "content": SYSTEM},
                            {"role": "user", "content": task(regime)}]
                p = payload(model, messages)
                cells.append({"cell_id": f"initial:{model}:{regime}:{draw}",
                              "stage": "initial", "model": model, "regime": regime,
                              "draw": draw, "arm": "N", "payload": p,
                              "payload_sha256": digest(p)})
    random.Random(611204).shuffle(cells)
    manifest = {
        "frozen_at": time.time(), "source_hashes": sources(),
        "worker_inputs_sha256": sensor.sha(OUT / "worker_inputs.npz"),
        "base_url": "http://47.114.62.223/v1", "planned_calls": 40,
        "initial_calls": 8, "revision_calls": 32, "workers": 2,
        "attempts_per_cell": 1, "stream_byte_bound": 8 * 1024**2,
        "parameters": PARAMETERS, "materials": MATERIALS,
        "materials_characters": {k: len(v) for k, v in MATERIALS.items()},
        "cells": cells, "scientific_scope": "Selected development task family",
    }
    write_json(OUT / "initial_manifest.json", manifest)
    print(json.dumps({"stage": "initial_frozen", "requests": 8, "planned_total": 40}), flush=True)


def validate_sources():
    manifest = json.loads((OUT / "initial_manifest.json").read_text())
    assert manifest["source_hashes"] == sources(), "Frozen agent sources changed"
    assert manifest["worker_inputs_sha256"] == sensor.sha(OUT / "worker_inputs.npz")
    return manifest


def extract(text):
    if not text or not text.strip():
        return None
    if "```" not in text:
        return text
    matched = re.fullmatch(r"\s*```(?:python|py)?[ \t]*\r?\n(.*?)\r?\n```[ \t\r\n]*",
                          text, re.DOTALL)
    return matched[1] if matched and "```" not in matched[1] else None


def static_gate(code):
    if not code:
        return "No complete budget-valid code"
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return str(exc)
    forbidden = {
        "open", "exec", "eval", "compile", "__import__", "getattr", "setattr",
        "globals", "locals", "vars", "input", "print", "load", "save", "savez",
        "savez_compressed", "memmap", "fromfile", "tofile", "loadtxt", "savetxt",
        "genfromtxt", "ctypes", "system", "popen",
    }
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            if any(name.split(".")[0] not in {"numpy", "scipy", "math"} for name in names):
                return "Import outside numpy/scipy/math"
        if isinstance(node, ast.Name) and (node.id in forbidden or node.id.startswith("__")):
            return "Forbidden name: " + node.id
        if isinstance(node, ast.Attribute) and (node.attr in forbidden or node.attr.startswith("__")):
            return "Forbidden attribute: " + node.attr
    return None


def worker(directory, regime):
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (90, 90))
    resource.setrlimit(resource.RLIMIT_AS, (5 * 1024**3, 5 * 1024**3))
    directory = Path(directory)
    data = np.load(directory / "inputs.npz", allow_pickle=False)
    result = {"execution_valid": False}
    try:
        ns = {"__name__": "candidate"}
        exec(compile((directory / "program.py").read_text(), "<feature-program>", "exec"), ns)
        def build(windows):
            feat = np.asarray(ns["build_features"](windows), dtype=float)
            assert feat.ndim == 2 and len(feat) == len(windows)
            assert 1 <= feat.shape[1] <= 256 and np.isfinite(feat).all()
            return feat
        train = build(data["train_x"].copy())
        key = "_rotated_x" if regime == "rotated" else "_x"
        validation = build(data["validation" + key].copy())
        query = build(data["query" + key].copy())
        assert train.shape[1] == validation.shape[1] == query.shape[1]
        probe = build(data["train_x"][:3].copy())
        assert np.allclose(probe, train[:3], rtol=1e-8, atol=1e-8), "Features depend on batch composition"
        from sklearn.ensemble import ExtraTreesClassifier
        model = ExtraTreesClassifier(**sensor.CLASSIFIER).fit(train, data["train_y"])
        prediction = model.predict(validation)
        np.save(directory / "query_prediction.npy", model.predict(query), allow_pickle=False)
        np.save(directory / "validation_prediction.npy", prediction, allow_pickle=False)
        original = build(data["validation_x"].copy())
        rotated = build(data["validation_rotated_x"].copy())
        relative = float(np.linalg.norm(original - rotated) / max(np.linalg.norm(original), 1e-12))
        result = {"execution_valid": True, "feature_count": train.shape[1],
                  "validation": sensor.score(data["validation_y"], prediction),
                  "public_rotation_relative_difference": relative, "classifier_fits": 1}
    except Exception as exc:
        result["error"] = type(exc).__name__ + ": " + str(exc)[:700]
    write_json(directory / "result.json", result)


def evaluate(code, cell):
    error = static_gate(code)
    if error:
        return {"execution_valid": False, "error": error}
    name = cell["cell_id"].replace(":", "_")
    env = {"PATH": os.defpath, "PYTHONHASHSEED": "0",
           "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}
    with tempfile.TemporaryDirectory(prefix="egab-sensor-") as folder:
        directory = Path(folder)
        (directory / "inputs.npz").write_bytes((OUT / "worker_inputs.npz").read_bytes())
        (directory / "program.py").write_text(code)
        began = time.monotonic()
        try:
            proc = subprocess.run([sys.executable, str(Path(__file__).resolve()), "worker",
                                   str(directory), cell["regime"]],
                                  cwd=directory, env=env, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL, timeout=120)
        except subprocess.TimeoutExpired:
            return {"execution_valid": False, "error": "Execution wall limit"}
        if proc.returncode or not (directory / "result.json").exists():
            return {"execution_valid": False, "error": "Worker failure",
                    "returncode": proc.returncode}
        result = json.loads((directory / "result.json").read_text())
        result["execution_seconds"] = time.monotonic() - began
        if result["execution_valid"]:
            (OUT / "predictions").mkdir(exist_ok=True)
            for kind in ("query", "validation"):
                destination = OUT / "predictions" / (name + "_" + kind + ".npy")
                destination.write_bytes((directory / (kind + "_prediction.npy")).read_bytes())
                result[kind + "_prediction_path"] = str(destination.relative_to(OUT))
                result[kind + "_prediction_sha256"] = sensor.sha(destination)
        return result


def run_cell(cell):
    began = time.time()
    append(OUT / "started.jsonl", {"cell_id": cell["cell_id"], "at": began,
                                 "payload_sha256": cell["payload_sha256"]})
    reply = stream.request(cell["payload"])
    code = extract(reply["text"]) if reply["status"] == "response" and reply["finish_reason"] == "stop" else None
    evaluation = evaluate(code, cell)
    record = {k: cell[k] for k in ("cell_id", "stage", "model", "regime", "draw", "arm", "payload_sha256")}
    record.update(began_at=began, ended_at=time.time(), reply=reply, code=code, evaluation=evaluation)
    append(OUT / "runs.jsonl", record)
    print(json.dumps({"cell": cell["cell_id"], "status": reply["status"],
                      "finish": reply["finish_reason"], "valid": evaluation["execution_valid"],
                      "public_f1": evaluation.get("validation", {}).get("macro_f1")}), flush=True)


def revision_manifest(initial):
    existing = {r["cell_id"]: r for r in rows(OUT / "runs.jsonl")}
    assert all(c["cell_id"] in existing for c in initial["cells"])
    path = OUT / "revision_manifest.json"
    if path.exists():
        return json.loads(path.read_text())
    cells = []
    for parent in initial["cells"]:
        response = existing[parent["cell_id"]]
        feedback = response["evaluation"]
        public = {k: v for k, v in feedback.items() if k not in {
            "query_prediction_path", "query_prediction_sha256", "validation_prediction_path",
            "validation_prediction_sha256", "execution_seconds"}}
        for arm in ARMS:
            text = task(parent["regime"]) + "\n\nInitial program:\n" + (response["code"] or "[No complete program]")
            text += "\n\nShared public execution feedback:\n" + json.dumps(public)
            if MATERIALS[arm]:
                text += "\n\nOptional prior material:\n" + MATERIALS[arm]
            text += "\n\nRevise the feature program. Return only complete build_features code."
            p = payload(parent["model"], [{"role": "system", "content": SYSTEM},
                                           {"role": "user", "content": text}])
            cells.append({"cell_id": f"revision:{parent['model']}:{parent['regime']}:{parent['draw']}:{arm}",
                          "stage": "revision", "model": parent["model"], "regime": parent["regime"],
                          "draw": parent["draw"], "arm": arm, "parent": parent["cell_id"],
                          "payload": p, "payload_sha256": digest(p)})
    random.Random(611205).shuffle(cells)
    manifest = {"frozen_at": time.time(), "initial_runs_sha256": sensor.sha(OUT / "runs.jsonl"),
                "source_hashes": sources(), "cells": cells}
    write_json(path, manifest)
    return manifest


def run():
    initial = validate_sources()
    key = os.environ.get("WESTLAKEHPC_API_KEY") or os.environ.get("EGAB_LLM_API_KEY")
    assert key, "Missing existing WestlakeHPC credential"
    os.environ["EGAB_LLM_API_KEY"] = key
    stream.MAX_BYTES = initial["stream_byte_bound"]
    with (OUT / "run.lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for stage in ("initial", "revision"):
            manifest = initial if stage == "initial" else revision_manifest(initial)
            done = {r["cell_id"] for r in rows(OUT / "runs.jsonl")}
            started = {r["cell_id"] for r in rows(OUT / "started.jsonl")}
            assert started == done, "Started request missing outcome; do not regenerate it"
            pending = [c for c in manifest["cells"] if c["cell_id"] not in done]
            with ThreadPoolExecutor(max_workers=2) as pool:
                for _ in pool.map(run_cell, pending):
                    pass
    print(json.dumps({"completed_requests": len(rows(OUT / "runs.jsonl"))}), flush=True)


def analyze():
    validate_sources()
    manifest = json.loads((OUT / "revision_manifest.json").read_text())
    records = rows(OUT / "runs.jsonl")
    assert len(records) == len({r["cell_id"] for r in records}) == 40
    assert max(r["ended_at"] for r in records) <= time.time()
    labels = np.load(sensor.OUT / "assets.npz", allow_pickle=False)["query_y"]
    outputs = []
    for record in records:
        ev = record["evaluation"]
        row = {k: record[k] for k in ("cell_id", "stage", "model", "regime", "draw", "arm")}
        row.update(execution_valid=ev["execution_valid"], finish_reason=record["reply"]["finish_reason"],
                   transport_status=record["reply"]["status"], usage=record["reply"]["usage"])
        if ev["execution_valid"]:
            path = OUT / ev["query_prediction_path"]
            assert sensor.sha(path) == ev["query_prediction_sha256"]
            row["query"] = sensor.score(labels, np.load(path, allow_pickle=False))
            row["validation"] = ev["validation"]
            row["feature_count"] = ev["feature_count"]
        outputs.append(row)
    lookup = {r["cell_id"]: r for r in outputs}
    contrasts = []
    for model in MODELS:
        for regime in REGIMES:
            for draw in range(2):
                for left, right in (("M", "N"), ("M", "B"), ("C", "M"), ("C", "N")):
                    a, b = [lookup[f"revision:{model}:{regime}:{draw}:{arm}"] for arm in (left, right)]
                    complete = a["execution_valid"] and b["execution_valid"]
                    contrasts.append({"model": model, "regime": regime, "draw": draw,
                                      "contrast": left + "-" + right, "complete": complete,
                                      "macro_f1_delta": a["query"]["macro_f1"] - b["query"]["macro_f1"] if complete else None})
    write_json(OUT / "analysis.json", {
        "analyzed_at": time.time(), "calls": 40,
        "valid_programs": sum(r["execution_valid"] for r in outputs),
        "runs_sha256": sensor.sha(OUT / "runs.jsonl"),
        "revision_manifest_sha256": sensor.sha(OUT / "revision_manifest.json"),
        "outputs": outputs, "contrasts": contrasts,
        "interpretation": "One selected task family and shared participants; descriptive development contrasts",
    })
    print(json.dumps({"calls": 40, "valid_programs": sum(r["execution_valid"] for r in outputs),
                      "contrasts": contrasts}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("freeze", "run", "analyze", "worker"))
    parser.add_argument("directory", nargs="?")
    parser.add_argument("regime", nargs="?")
    args = parser.parse_args()
    worker(args.directory, args.regime) if args.action == "worker" else globals()[args.action]()
