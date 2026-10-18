"""Empirical per-column rotation probes and fixed-program mask diagnostics."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import numpy as np

import run_prior_sensor_facts_construction as factorial
import run_prior_sensor_agent as original


ROOT = factorial.ROOT
OUT = ROOT / "paper/analysis/results/prior_sensor_rotation_ablation_raw"
PROTOCOL = ROOT / "docs/prior-sensor-rotation-ablation-protocol.md"
POLICIES = ("full", "invariant_only", "sensitive_only")


def freeze():
    assert not OUT.exists(), "Never replace a frozen diagnostic"
    OUT.mkdir()
    paths = [Path(__file__), PROTOCOL, Path(original.__file__), Path(factorial.har.__file__),
             factorial.har.OUT / "holdout/worker_inputs.npz", factorial.har.OUT / "holdout/truth.npz"]
    cells = []
    for dataset, base in factorial.DATASETS.items():
        arrays = np.load(base / "assets.npz", allow_pickle=False)
        paths.extend([base / "assets.npz", base / "agent/analysis.json", base / "agent/runs.jsonl"])
        shared = {n: arrays[n] for n in ("train_x", "train_y", "query_x", "query_rotated_x")}
        if dataset == "har":
            holdout = np.load(base / "holdout/worker_inputs.npz", allow_pickle=False)
            shared.update(final_x=holdout["test_x"], final_rotated_x=holdout["test_rotated_x"])
        else:
            shared.update(final_x=arrays["query_x"], final_rotated_x=arrays["query_rotated_x"])
        np.savez_compressed(OUT / (dataset + "_inputs.npz"), **shared)
        records = {r["cell_id"]: r for r in original.rows(base / "agent/runs.jsonl")}
        for row in factorial.read(base / "agent/analysis.json")["outputs"]:
            if row["model"] != "deepseek-flash" or row["stage"] != "revision" or row["arm"] not in ("N", "M"):
                continue
            cell = {k: row[k] for k in ("regime", "draw", "arm")}
            cell.update(cell_id=dataset + ":" + row["cell_id"], dataset=dataset,
                        original_valid=row["execution_valid"], source_cell=row["cell_id"])
            if row["execution_valid"]:
                program = base / "agent/programs" / (row["cell_id"].replace(":", "_") + ".py")
                assert program.read_text() == records[row["cell_id"]]["code"]
                prediction = base / "agent" / records[row["cell_id"]]["evaluation"]["query_prediction_path"]
                paths.extend([program, prediction])
                cell.update(program=str(program.relative_to(ROOT)), development_prediction=str(prediction.relative_to(ROOT)))
            else:
                cell["original_error"] = records[row["cell_id"]]["evaluation"].get("error")
            cells.append(cell)
    assert len(cells) == 20 and sum(c["original_valid"] for c in cells) == 18
    factorial.write(OUT / "manifest.json", dict(frozen_at=time.time(), cells=cells, planned_fits=54, model_calls=0,
        source_hashes={str(p.relative_to(ROOT)): factorial.sha(p) for p in set(paths)},
        worker_input_hashes={d: factorial.sha(OUT / (d + "_inputs.npz")) for d in factorial.DATASETS},
        probe_seeds=[614101, 614102], probe_rows=96, rtol=1e-7, atol=1e-8))
    print({"stage": "frozen", "slots": 20, "valid_programs": 18, "fits": 54}, flush=True)


def verify():
    manifest = factorial.read(OUT / "manifest.json")
    for name, expected in manifest["source_hashes"].items():
        assert factorial.sha(ROOT / name) == expected
    for dataset, expected in manifest["worker_input_hashes"].items():
        assert factorial.sha(OUT / (dataset + "_inputs.npz")) == expected
    return manifest


def worker(directory, regime):
    import resource
    from sklearn.ensemble import ExtraTreesClassifier
    resource.setrlimit(resource.RLIMIT_CPU, (210, 210))
    resource.setrlimit(resource.RLIMIT_AS, (5 * 1024**3, 5 * 1024**3))
    directory = Path(directory)
    arrays = np.load(directory / "inputs.npz", allow_pickle=False)
    result = {"execution_valid": False, "fits": 0}
    try:
        code = (directory / "program.py").read_text()
        assert original.static_gate(code) is None
        ns = {"__name__": "candidate"}
        exec(compile(code, "<frozen-sensor-program>", "exec"), ns)
        def build(windows):
            features = np.asarray(ns["build_features"](windows.copy()), dtype=float)
            assert features.ndim == 2 and len(features) == len(windows)
            assert 1 <= features.shape[1] <= 256 and np.isfinite(features).all()
            return features
        train = build(arrays["train_x"])
        assert np.allclose(build(arrays["train_x"][:3]), train[:3], rtol=1e-8, atol=1e-8)
        selected = np.linspace(0, len(train) - 1, 96, dtype=np.int64)
        probe = arrays["train_x"][selected]
        native = build(probe)
        transformed = [build(factorial.har.rotate(probe, seed)[0]) for seed in (614101, 614102)]
        mask = np.logical_and.reduce([np.all(np.isclose(native, x, rtol=1e-7, atol=1e-8), axis=0) for x in transformed])
        np.savez_compressed(directory / "probe.npz", source_indices=selected, native=native,
                            rotated_0=transformed[0], rotated_1=transformed[1], invariant_mask=mask)
        suffix = "_rotated_x" if regime == "rotated" else "_x"
        query, final = build(arrays["query" + suffix]), build(arrays["final" + suffix])
        assert train.shape[1] == query.shape[1] == final.shape[1]
        for policy in POLICIES:
            keep = np.ones(len(mask), dtype=bool) if policy == "full" else mask if policy == "invariant_only" else ~mask
            model = ExtraTreesClassifier(**factorial.har.CLASSIFIER).fit(np.where(keep, train, 0.0), arrays["train_y"])
            result["fits"] += 1
            np.save(directory / (policy + "_final.npy"), model.predict(np.where(keep, final, 0.0)), allow_pickle=False)
            if policy == "full":
                np.save(directory / "full_query.npy", model.predict(query), allow_pickle=False)
        result.update(execution_valid=True, feature_count=train.shape[1], empirical_invariant_columns=int(mask.sum()),
                      empirical_sensitive_columns=int((~mask).sum()))
    except Exception as exc:
        result["error"] = type(exc).__name__ + ": " + str(exc)[:500]
    factorial.write(directory / "result.json", result)


def run():
    manifest = verify()
    assert not (OUT / "execution.json").exists() and not (OUT / "records").exists(), "Never rerun diagnostic"
    for name in ("records", "predictions", "probes"):
        (OUT / name).mkdir()
    env = {"PATH": os.defpath, "PYTHONHASHSEED": "0", "OPENBLAS_NUM_THREADS": "1",
           "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}
    records = []
    for cell in manifest["cells"]:
        result = dict(execution_valid=False, fits=0, began_at=time.time(), cell_id=cell["cell_id"])
        if not cell["original_valid"]:
            result.update(status="original_unavailable", error=cell["original_error"])
        else:
            with tempfile.TemporaryDirectory(prefix="egab-rotation-mask-") as folder:
                directory = Path(folder)
                (directory / "inputs.npz").write_bytes((OUT / (cell["dataset"] + "_inputs.npz")).read_bytes())
                (directory / "program.py").write_bytes((ROOT / cell["program"]).read_bytes())
                try:
                    proc = subprocess.run([sys.executable, str(Path(__file__).resolve()), "worker", str(directory), cell["regime"]],
                                          cwd=directory, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=240)
                    if proc.returncode or not (directory / "result.json").exists():
                        result.update(status="worker_failure", returncode=proc.returncode, fit_count_known=False)
                    else:
                        result.update(factorial.read(directory / "result.json"), fit_count_known=True)
                        if result["execution_valid"]:
                            reproduced = np.load(directory / "full_query.npy", allow_pickle=False)
                            original_prediction = np.load(ROOT / cell["development_prediction"], allow_pickle=False)
                            result["development_prediction_identical"] = bool(np.array_equal(reproduced, original_prediction))
                            if not result["development_prediction_identical"]:
                                result.update(execution_valid=False, error="Development prediction mismatch")
                        result["status"] = "completed" if result["execution_valid"] else "verification_failed"
                except subprocess.TimeoutExpired:
                    result.update(status="worker_wall_limit", fit_count_known=False)
                result["prediction_files"] = {}
                for p in directory.glob("*.npy"):
                    target = OUT / "predictions" / (cell["cell_id"].replace(":", "_") + "_" + p.name)
                    target.write_bytes(p.read_bytes())
                    result["prediction_files"][str(target.relative_to(OUT))] = factorial.sha(target)
                if (directory / "probe.npz").exists():
                    target = OUT / "probes" / (cell["cell_id"].replace(":", "_") + ".npz")
                    target.write_bytes((directory / "probe.npz").read_bytes())
                    result["probe_path"], result["probe_sha256"] = str(target.relative_to(OUT)), factorial.sha(target)
        result["ended_at"] = time.time()
        factorial.write(OUT / "records" / (cell["cell_id"].replace(":", "_") + ".json"), result)
        records.append(result)
        print({"terminal": len(records), "cell": cell["cell_id"], "status": result["status"]}, flush=True)
    factorial.write(OUT / "execution.json", dict(ended_at=time.time(), records=records, model_calls=0))


def analyze():
    manifest = verify()
    assert not (OUT / "analysis.json").exists()
    execution = factorial.read(OUT / "execution.json")
    records = {r["cell_id"]: r for r in execution["records"]}
    assert len(records) == 20
    truth = {}
    for dataset, base in factorial.DATASETS.items():
        if dataset == "har":
            arrays = np.load(base / "holdout/truth.npz", allow_pickle=False)
            truth[dataset] = arrays["test_y"]
        else:
            arrays = np.load(base / "assets.npz", allow_pickle=False)
            truth[dataset] = arrays["query_y"]
    outputs = []
    for cell in manifest["cells"]:
        row = {**cell, **records[cell["cell_id"]]}
        if row["execution_valid"]:
            row["endpoints"] = {}
            for policy in POLICIES:
                name = "predictions/" + cell["cell_id"].replace(":", "_") + "_" + policy + "_final.npy"
                assert factorial.sha(OUT / name) == row["prediction_files"][name]
                row["endpoints"][policy] = factorial.har.score(truth[cell["dataset"]], np.load(OUT / name, allow_pickle=False))
        outputs.append(row)
    lookup = {r["cell_id"]: r for r in outputs}
    contrasts = []
    for dataset in factorial.DATASETS:
        for regime in ("native", "rotated"):
            for draw in range(2 if dataset == "har" else 3):
                n, m = [lookup[f"{dataset}:revision:deepseek-flash:{regime}:{draw}:{arm}"] for arm in ("N", "M")]
                complete = n["execution_valid"] and m["execution_valid"]
                contrasts.append(dict(dataset=dataset, regime=regime, draw=draw, complete=complete,
                    deltas={p: m["endpoints"][p]["macro_f1"] - n["endpoints"][p]["macro_f1"] for p in POLICIES} if complete else None))
    result = dict(analyzed_at=time.time(), model_calls=0, known_fits=sum(r["fits"] for r in records.values()),
                  manifest_sha256=factorial.sha(OUT / "manifest.json"), execution_sha256=factorial.sha(OUT / "execution.json"),
                  outputs=outputs, contrasts=contrasts, interpretation="Post hoc fixed-program mask/refit diagnostic, not textual-prior mediation")
    factorial.write(OUT / "analysis.json", result)
    print(json.dumps({"known_fits": result["known_fits"], "contrasts": contrasts}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("freeze", "run", "analyze", "worker"))
    parser.add_argument("directory", nargs="?")
    parser.add_argument("regime", nargs="?")
    args = parser.parse_args()
    worker(args.directory, args.regime) if args.action == "worker" else globals()[args.action]()
