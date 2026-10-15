"""Frozen two-slot factual/construction intervention on common sensor states."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import random
from statistics import mean
import subprocess
import sys
import tempfile
import threading
import time

import numpy as np

import prior_sensor_invariance as har
import prior_sensor_component_transfer as motion
import prior_stream_transport as stream
import run_prior_sensor_agent as original


ROOT = har.REPO
OUT = ROOT / "paper/analysis/results/prior_sensor_facts_construction_raw"
PROTOCOL = ROOT / "docs/prior-sensor-facts-construction-protocol.md"
DATASETS = {"har": har.OUT, "motion": motion.OUT}
MODELS = ("deepseek-flash", "glm-flash")
ARMS = ("G", "F", "O", "FO")
CONTRASTS = ("F-G", "O-G", "FO-F", "FO-O", "FO-G")
WRITE_LOCK = threading.Lock()
FACT = (
    "Physical identities: a common proper rotation R preserves vector lengths, "
    "||Rv||=||v||, and inner products, (Rv).(Rw)=v.w. It preserves the angle "
    "between two vectors. When R stays constant over a window, vector time "
    "differences transform by the same R; their lengths and angles are also "
    "preserved. The gravity vector is total acceleration minus body acceleration. "
    "These are mathematical properties of the given vectors, not measured "
    "comparisons of classifiers or guarantees about activity prediction. "
    "They do not state that a particular feature collection is best."
)
FACT_CONTROL = (
    "Physical context: smartphone motion combines linear movement, rotation "
    "and gravitational acceleration. The body, angular velocity, total and "
    "gravity signals describe different aspects of the recorded activity. "
    "Measurements vary during a window and across people. Gravity is total "
    "acceleration minus body acceleration. Walking, stair motion and stationary "
    "postures can produce different motion patterns. These are general "
    "properties of the given signals, not measured comparisons of classifiers "
    "or guarantees about activity prediction. They do not state that a "
    "particular feature collection is best."
)
CONSTRUCTION = (
    "Construction suggestions: compute vector-length series for body, angular "
    "velocity, total and gravity. Compute lengths of successive vector "
    "differences and cosines between successive vectors. Compute inner-product "
    "and cosine series between body, gravity and angular velocity. Summarize "
    "each scalar series with temporal statistics and frequency-domain summaries. "
    "Normalize cosines safely and return finite features. Allocate columns "
    "among these constructions within the shared limit; raw-axis features are "
    "still legal additions or alternatives. Keep the same operations and "
    "column order for every input batch."
)
CONSTRUCTION_CONTROL = (
    "Summary context: window measurements contain time-domain and frequency-"
    "domain information. Means, variation, quantiles, energy, change statistics "
    "and spectral bands describe different properties. Periodic motion can "
    "produce spectral peaks, while stationary posture can have little variation. "
    "The sampling rate is fifty hertz; frequency units should match it. "
    "Handle small variances safely and return finite features. Allocate "
    "columns among useful summaries within the shared limit. Keep the same "
    "operations and column order for every input batch. No particular "
    "summary collection is required."
)
MODULES = {"fact": FACT, "fact_control": FACT_CONTROL,
           "construction": CONSTRUCTION, "construction_control": CONSTRUCTION_CONTROL}
MATERIALS = {a: (FACT if a in ("F", "FO") else FACT_CONTROL) + "\n\n" +
                  (CONSTRUCTION if a in ("O", "FO") else CONSTRUCTION_CONTROL) for a in ARMS}


def read(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    har.write_json(path, value)


def sha(path):
    return motion.sha(path)


def append(path, value):
    with WRITE_LOCK:
        original.append(path, value)


def sources():
    paths = [Path(__file__), PROTOCOL, Path(original.__file__), Path(har.__file__),
             Path(motion.__file__), Path(stream.__file__), ROOT / "scripts/egab_llm_client.py"]
    paths.extend(base / "agent" / name for base in DATASETS.values()
                 for name in ("analysis.json", "runs.jsonl", "initial_manifest.json"))
    paths.extend(base / "assets.npz" for base in DATASETS.values())
    paths.extend([har.OUT / "independent_agent_audit.json", har.OUT / "holdout/design.json",
                  har.OUT / "holdout/input_manifest.json", har.OUT / "holdout/worker_inputs.npz",
                  har.OUT / "holdout/independent_audit.json", motion.OUT / "independent_audit.json"])
    return {str(p.relative_to(ROOT)): sha(p) for p in paths}


def freeze():
    assert not OUT.exists(), "Never replace a frozen factorial batch"
    for active, control in ((FACT, FACT_CONTROL), (CONSTRUCTION, CONSTRUCTION_CONTROL)):
        for measure in (len, lambda text: len(text.split())):
            assert .9 <= measure(active) / measure(control) <= 1.1, "Module length control failed"
    assert read(har.OUT / "independent_agent_audit.json")["passed"]
    assert read(har.OUT / "holdout/independent_audit.json")["passed"]
    assert read(motion.OUT / "independent_audit.json")["passed"]
    OUT.mkdir()
    shared_sources = sources()
    parents, cells = [], []
    for dataset, base in DATASETS.items():
        arrays = np.load(base / "assets.npz", allow_pickle=False)
        shared = {n: arrays[n] for n in ("train_x", "train_y", "validation_x", "validation_y", "validation_rotated_x")}
        if dataset == "har":
            holdout = np.load(base / "holdout/worker_inputs.npz", allow_pickle=False)
            shared.update(query_x=holdout["test_x"], query_rotated_x=holdout["test_rotated_x"])
        else:
            shared.update(query_x=arrays["query_x"], query_rotated_x=arrays["query_rotated_x"])
        np.savez_compressed(OUT / (dataset + "_worker_inputs.npz"), **shared)
        saved_initial = read(base / "agent/initial_manifest.json")
        raw = {r["cell_id"]: r for r in original.rows(base / "agent/runs.jsonl")}
        for parent in saved_initial["cells"]:
            if parent["model"] != "deepseek-flash":
                continue
            record = raw[parent["cell_id"]]
            assert record["evaluation"]["execution_valid"] and record["code"]
            program = base / "agent/programs" / (parent["cell_id"].replace(":", "_") + ".py")
            assert program.read_text() == record["code"]
            shared_sources[str(program.relative_to(ROOT))] = sha(program)
            public = {k: v for k, v in record["evaluation"].items() if k not in {
                "query_prediction_path", "query_prediction_sha256", "validation_prediction_path",
                "validation_prediction_sha256", "execution_seconds"}}
            context = parent["payload"]["messages"][1]["content"]
            common = context + "\n\nInitial program:\n" + record["code"]
            common += "\n\nShared public execution feedback:\n" + json.dumps(public)
            parent_id = dataset + ":" + parent["regime"] + ":" + str(parent["draw"])
            parents.append({"parent_id": parent_id, "dataset": dataset, "regime": parent["regime"],
                            "draw": parent["draw"], "program": str(program.relative_to(ROOT)),
                            "context": context, "public_feedback": public,
                            "common_revision_prefix": common, "source_cell": parent["cell_id"]})
            for model in MODELS:
                for arm in ARMS:
                    text = common + "\n\nOptional prior material:\n" + MATERIALS[arm]
                    text += "\n\nRevise the feature program. Return only complete build_features code."
                    payload = original.payload(model, [{"role": "system", "content": original.SYSTEM},
                                                       {"role": "user", "content": text}])
                    cells.append({"cell_id": f"{dataset}:{model}:{parent['regime']}:{parent['draw']}:{arm}",
                                  "dataset": dataset, "model": model, "regime": parent["regime"],
                                  "draw": parent["draw"], "arm": arm, "parent_id": parent_id,
                                  "payload": payload, "payload_sha256": original.digest(payload)})
    assert len(parents) == 10 and len(cells) == 80
    random.Random(613101).shuffle(cells)
    write(OUT / "manifest.json", {"frozen_at": time.time(), "source_hashes": shared_sources,
          "worker_inputs_sha256": {d: sha(OUT / (d + "_worker_inputs.npz")) for d in DATASETS},
          "parents": parents, "cells": cells, "modules": MODULES, "materials": MATERIALS,
          "module_lengths": {k: {"characters": len(v), "words": len(v.split())} for k, v in MODULES.items()},
          "parameters": original.PARAMETERS, "attempts_per_cell": 1, "workers": 2,
          "stream_byte_bound": 8 * 1024**2, "planned_calls": 80,
          "primary_query": {"har": "previously scored official test, 2947 windows", "motion": "previously scored query, 921 windows"},
          "models_share_deepseek_initial_states": True, "interpretation": "Exploratory exact-module factorial on reused datasets"})
    print(json.dumps({"stage": "frozen", "parents": 10, "requests": 80,
                      "module_lengths": read(OUT / "manifest.json")["module_lengths"]}), flush=True)


def verify():
    manifest = read(OUT / "manifest.json")
    for name, expected in manifest["source_hashes"].items():
        assert sha(ROOT / name) == expected, "Frozen source changed: " + name
    for dataset, expected in manifest["worker_inputs_sha256"].items():
        assert sha(OUT / (dataset + "_worker_inputs.npz")) == expected
    return manifest


def evaluate(code, cell):
    error = original.static_gate(code)
    if error:
        return {"execution_valid": False, "error": error}
    env = {"PATH": os.defpath, "PYTHONHASHSEED": "0", "OPENBLAS_NUM_THREADS": "1",
           "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}
    with tempfile.TemporaryDirectory(prefix="egab-sensor-facts-") as folder:
        directory = Path(folder)
        (directory / "inputs.npz").write_bytes((OUT / (cell["dataset"] + "_worker_inputs.npz")).read_bytes())
        (directory / "program.py").write_text(code)
        began = time.monotonic()
        try:
            proc = subprocess.run([sys.executable, str(Path(original.__file__).resolve()), "worker", str(directory), cell["regime"]],
                                  cwd=directory, env=env, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL, timeout=120)
        except subprocess.TimeoutExpired:
            return {"execution_valid": False, "error": "Execution wall limit"}
        if proc.returncode or not (directory / "result.json").exists():
            return {"execution_valid": False, "error": "Worker failure", "returncode": proc.returncode}
        result = read(directory / "result.json")
        result["execution_seconds"] = time.monotonic() - began
        if result["execution_valid"]:
            for stage in ("query", "validation"):
                destination = OUT / "predictions" / (cell["cell_id"].replace(":", "_") + "_" + stage + ".npy")
                destination.write_bytes((directory / (stage + "_prediction.npy")).read_bytes())
                result[stage + "_prediction_path"] = str(destination.relative_to(OUT))
                result[stage + "_prediction_sha256"] = sha(destination)
        return result


def run_cell(cell):
    began = time.time()
    append(OUT / "started.jsonl", {"cell_id": cell["cell_id"], "at": began,
                                  "payload_sha256": cell["payload_sha256"]})
    reply = stream.request(cell["payload"])
    code = original.extract(reply["text"]) if reply["status"] == "response" and reply["finish_reason"] == "stop" else None
    evaluation = evaluate(code, cell)
    record = {k: cell[k] for k in ("cell_id", "dataset", "model", "regime", "draw", "arm", "parent_id", "payload_sha256")}
    record.update(began_at=began, ended_at=time.time(), reply=reply, code=code, evaluation=evaluation)
    append(OUT / "runs.jsonl", record)
    if code:
        (OUT / "programs" / (cell["cell_id"].replace(":", "_") + ".py")).write_text(code)
    print(json.dumps({"cell": cell["cell_id"], "status": reply["status"], "finish": reply["finish_reason"],
                      "valid": evaluation["execution_valid"], "public_f1": evaluation.get("validation", {}).get("macro_f1")}), flush=True)


def run():
    import fcntl
    manifest = verify()
    key = os.environ.get("WESTLAKEHPC_API_KEY") or os.environ.get("EGAB_LLM_API_KEY")
    assert key, "Missing existing authorized credential"
    os.environ["EGAB_LLM_API_KEY"] = key
    stream.MAX_BYTES = manifest["stream_byte_bound"]
    for name in ("predictions", "programs"):
        (OUT / name).mkdir(exist_ok=True)
    with (OUT / "run.lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        done = {r["cell_id"] for r in original.rows(OUT / "runs.jsonl")}
        started = {r["cell_id"] for r in original.rows(OUT / "started.jsonl")}
        assert done == started, "Started outcome missing; never regenerate"
        pending = [c for c in manifest["cells"] if c["cell_id"] not in done]
        with ThreadPoolExecutor(max_workers=2) as pool:
            for _ in pool.map(run_cell, pending):
                pass
    print(json.dumps({"completed_calls": len(original.rows(OUT / "runs.jsonl"))}), flush=True)


def analyze():
    manifest = verify()
    assert not (OUT / "analysis.json").exists(), "Never replace scored factorial"
    records = original.rows(OUT / "runs.jsonl")
    assert len(records) == len({r["cell_id"] for r in records}) == 80
    assert {r["cell_id"] for r in records} == {c["cell_id"] for c in manifest["cells"]}
    truth = {}
    har_truth = np.load(har.OUT / "holdout/truth.npz", allow_pickle=False)
    motion_truth = np.load(motion.OUT / "assets.npz", allow_pickle=False)
    truth["har"] = (har_truth["test_y"], har_truth["test_subject"])
    truth["motion"] = (motion_truth["query_y"], motion_truth["query_subject"])
    outputs = []
    for record in records:
        ev = record["evaluation"]
        row = {k: record[k] for k in ("cell_id", "dataset", "model", "regime", "draw", "arm", "parent_id")}
        row.update(execution_valid=ev["execution_valid"], transport_status=record["reply"]["status"],
                   finish_reason=record["reply"]["finish_reason"], usage=record["reply"]["usage"], error=ev.get("error"))
        if ev["execution_valid"]:
            path = OUT / ev["query_prediction_path"]
            assert sha(path) == ev["query_prediction_sha256"]
            y, subject = truth[row["dataset"]]
            predicted = np.load(path, allow_pickle=False)
            row["query"] = har.score(y, predicted)
            row["query"]["participants"] = {str(int(s)): har.score(y[subject == s], predicted[subject == s])["macro_f1"] for s in sorted(set(subject))}
            row["validation"], row["feature_count"] = ev["validation"], ev["feature_count"]
            row["public_rotation_relative_difference"] = ev["public_rotation_relative_difference"]
        outputs.append(row)
    lookup = {r["cell_id"]: r for r in outputs}
    contrasts, quadruples, summaries = [], [], []
    for dataset in DATASETS:
        draws = 2 if dataset == "har" else 3
        for model in MODELS:
            for regime in ("native", "rotated"):
                for draw in range(draws):
                    prefix = f"{dataset}:{model}:{regime}:{draw}:"
                    block = {a: lookup[prefix + a] for a in ARMS}
                    for contrast in CONTRASTS:
                        a, b = [block[arm] for arm in contrast.split("-")]
                        complete = a["execution_valid"] and b["execution_valid"]
                        contrasts.append(dict(dataset=dataset, model=model, regime=regime, draw=draw,
                                              contrast=contrast, complete=complete,
                                              macro_f1_delta=a["query"]["macro_f1"] - b["query"]["macro_f1"] if complete else None))
                    complete = all(r["execution_valid"] for r in block.values())
                    q = dict(dataset=dataset, model=model, regime=regime, draw=draw, complete=complete,
                             fact_main=None, construction_main=None, interaction=None)
                    if complete:
                        g, f, o, fo = [block[a]["query"]["macro_f1"] for a in ARMS]
                        q.update(fact_main=((f - g) + (fo - o)) / 2,
                                 construction_main=((o - g) + (fo - f)) / 2, interaction=fo - f - o + g)
                    quadruples.append(q)
                pairs = {name: [r for r in contrasts if (r["dataset"], r["model"], r["regime"], r["contrast"]) ==
                               (dataset, model, regime, name)] for name in CONTRASTS}
                q = [r for r in quadruples if (r["dataset"], r["model"], r["regime"]) == (dataset, model, regime)]
                complete_q = [r for r in q if r["complete"]]
                summaries.append(dict(dataset=dataset, model=model, regime=regime, planned=draws,
                      pairs={name: dict(complete=sum(r["complete"] for r in group),
                                       mean_delta=mean(r["macro_f1_delta"] for r in group if r["complete"])
                                       if any(r["complete"] for r in group) else None) for name, group in pairs.items()},
                      complete_quadruples=len(complete_q),
                      factorial={name: mean(r[name] for r in complete_q) if complete_q else None
                                 for name in ("fact_main", "construction_main", "interaction")}))
    result = dict(analyzed_at=time.time(), calls=80, valid_programs=sum(r["execution_valid"] for r in outputs),
                  manifest_sha256=sha(OUT / "manifest.json"), runs_sha256=sha(OUT / "runs.jsonl"),
                  outputs=outputs, contrasts=contrasts, quadruples=quadruples, summaries=summaries,
                  interpretation="Exact text-module interventions on reused tasks/common DeepSeek parent states; descriptive")
    write(OUT / "analysis.json", result)
    print(json.dumps({"calls": 80, "valid_programs": result["valid_programs"], "summaries": summaries}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("freeze", "run", "analyze"))
    args = parser.parse_args()
    globals()[args.action]()
