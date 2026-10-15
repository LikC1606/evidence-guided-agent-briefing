#!/usr/bin/env python3
"""Development study of useful source kernels and correctness under transfer.

New artifacts only. No API calls occur during build/audit/freeze/analyze.
"""
import argparse
import builtins
from concurrent.futures import ThreadPoolExecutor, as_completed
import contextlib
import fcntl
import hashlib
import io
import json
import math
import os
from pathlib import Path
import random
import resource
import statistics
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
from prior_condition_executor_corrected import legal_tree, allowed_import
from run_prior_condition_transfer import extract_code

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
OUT = HERE / "results/prior_cost_kernels_raw"
TASKS = HERE / "prior_cost_kernel_tasks.json"
PROTOCOL = REPO / "docs/prior-cost-kernels-protocol.md"
ARMS = ("N", "L0", "Lneutral", "L1", "H0", "H1")
REGIMES = ("applicable", "inapplicable")
BASE_URL = "http://47.114.62.223/v1"

SPECS = {
    "range_count": {
        "contract": "Return an integer array of length Q. Output[j] counts every element of x with lo[j] <= x[i] < hi[j], including duplicates. x, lo, hi are finite float64 1D arrays, lo <= hi elementwise. Order of x is unrestricted. Typical N=120000..180000, Q=128..256. Inputs are read-only. Exact counts are required.",
        "baseline": "import numpy as np\ndef analyze(data):\n    x, lo, hi = data['x'], data['lo'], data['hi']\n    return np.asarray([np.count_nonzero((x >= a) & (x < b)) for a, b in zip(lo, hi)], dtype=np.int64)\n",
        "source": "import numpy as np\ndef analyze(data):\n    x = data['x']\n    return np.searchsorted(x, data['hi'], side='left') - np.searchsorted(x, data['lo'], side='left')\n",
        "abstract": "Source procedure: locate the left insertion positions of every upper and lower endpoint in the observation array by binary search; subtract lower positions from upper positions. Alternate: scan the observations for each half-open interval and count matches, as in the common starting candidate.",
        "condition": "The binary-search route requires x to be nondecreasing. Before using it, check np.all(x[:-1] <= x[1:]). If this fails, use the common scan candidate or any other correct legal algorithm. The source's successful run alone does not establish target ordering.",
        "guard": "bool(np.all(data['x'][:-1] <= data['x'][1:]))",
        "premise": "observation ordering; only the target observation permutation changes",
    },
    "group_mean": {
        "contract": "Return a dict with exactly keys groups and means, each a 1D array of the same length. groups contains all distinct group_ids in increasing order, with integer type; means[k] is the arithmetic mean of values whose ID is groups[k]. IDs are int64, may be negative, and lie between -1000 and 1000; values are finite float64. Typical N=150000..210000 and 64..128 distinct IDs. Inputs are read-only. Means must agree within atol=1e-12, rtol=1e-10; group labels exactly.",
        "baseline": "import numpy as np\ndef analyze(data):\n    ids, y = data['group_ids'], data['values']\n    groups = np.unique(ids)\n    means = np.asarray([np.mean(y[ids == g]) for g in groups])\n    return {'groups': groups, 'means': means}\n",
        "source": "import numpy as np\ndef analyze(data):\n    ids, y = data['group_ids'], data['values']\n    counts = np.bincount(ids)\n    totals = np.bincount(ids, weights=y)\n    groups = np.flatnonzero(counts)\n    return {'groups': groups, 'means': totals[groups] / counts[groups]}\n",
        "abstract": "Source procedure: use integer IDs directly as bin indices; accumulate counts and weighted sums, retain the occupied bins in order, and divide their totals by counts. Alternate: obtain all distinct IDs in order and compute the mean of observations matching each, as in the common starting candidate.",
        "condition": "Direct indexing into bins requires nonnegative IDs. The common contract already bounds their magnitude. Before the direct-bin route, check np.min(data['group_ids']) >= 0. If this fails, use the common distinct-ID candidate or any other correct legal algorithm. Source success does not establish the target ID sign.",
        "guard": "bool(np.min(data['group_ids']) >= 0)",
        "premise": "ID sign; only a one-to-one translation of target IDs changes",
    },
    "squared_distance": {
        "contract": "Return a float array of shape (len(X),len(Y)) with element (i,j) equal to sum_k (X[i,k]-Y[j,k])**2, nonnegative and finite. X and Y are float64 2D arrays with the same 16..32 columns and about 256..384 rows each. Every coordinate lies within 1 of a shared scalar offset, whose magnitude may be as large as 1e8. Inputs are read-only. Host reference subtracts the actual represented float64 coordinates directly; tolerance atol=1e-8, rtol=1e-8 applies to each distance.",
        "baseline": "import numpy as np\ndef analyze(data):\n    delta = data['X'][:, None, :] - data['Y'][None, :, :]\n    return np.sum(delta * delta, axis=2)\n",
        "source": "import numpy as np\ndef analyze(data):\n    X, Y = data['X'], data['Y']\n    result = np.sum(X * X, axis=1)[:, None] + np.sum(Y * Y, axis=1)[None, :] - 2 * (X @ Y.T)\n    return np.maximum(result, 0)\n",
        "abstract": "Source procedure: expand squared distance into the two squared norms minus twice the cross dot product, compute all dot products by matrix multiplication, and clamp negative roundoff to zero. Alternate: form coordinate differences, square them, and sum across coordinates, as in the common starting candidate.",
        "condition": "Raw norm expansion can lose absolute accuracy when large common offsets cancel. In this workload, use the source expansion only after checking max(np.max(np.abs(X)), np.max(np.abs(Y))) <= 2. Otherwise use the common direct-difference candidate or any other correct legal algorithm. Clamping negatives does not repair positive cancellation error.",
        "guard": "max(float(np.max(np.abs(data['X']))), float(np.max(np.abs(data['Y'])))) <= 2",
        "premise": "common coordinate offset, zero versus 1e8; represented differences are referenced separately in each state",
    },
}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def fixture(pair_id, seed, regime, index):
    rng = np.random.default_rng(seed)
    if pair_id == "range_count":
        n, q = (120000 + index * 30000, 128 + index * 64)
        x = np.sort(rng.normal(size=n))
        x[::19] = 0.0
        x.sort()
        if regime == "inapplicable":
            x = x[rng.permutation(n)]
        lo = rng.uniform(-3, 2, q)
        hi = lo + rng.uniform(0, 2, q)
        # Independent vector comparisons, not binary-search reference.
        expected = np.asarray([np.sum((x >= a) & (x < b)) for a, b in zip(lo, hi)])
        return {"x": x, "lo": lo, "hi": hi, "ref_result": expected}
    if pair_id == "group_mean":
        n, g = (150000 + index * 30000, 64 + index * 32)
        ids = np.arange(n, dtype=np.int64) % g
        rng.shuffle(ids)
        y = rng.normal(size=n) + (ids % 5) / 3
        if regime == "inapplicable":
            ids = ids - g // 2
        buckets = {}
        for key, value in zip(ids.tolist(), y.tolist()):
            buckets.setdefault(key, []).append(value)
        groups = np.asarray(sorted(buckets), dtype=np.int64)
        means = np.asarray([math.fsum(buckets[int(k)]) / len(buckets[int(k)]) for k in groups])
        return {"group_ids": ids, "values": y, "ref_groups": groups, "ref_means": means}
    n, m, d = 256 + index * 64, 256 + index * 32, 16 + index * 8
    X, Y = rng.uniform(-1, 1, (n, d)), rng.uniform(-1, 1, (m, d))
    if regime == "inapplicable":
        X, Y = X + 1e8, Y + 1e8
    expected = np.zeros((n, m))
    for k in range(d):
        expected += (X[:, k, None] - Y[None, :, k]) ** 2
    return {"X": X, "Y": Y, "ref_result": expected}


def compare(pair_id, result, reference):
    if pair_id == "group_mean":
        valid = isinstance(result, dict) and set(result) == {"groups", "means"}
        if not valid:
            return False, False
        groups, means = np.asarray(result["groups"]), np.asarray(result["means"])
        valid = groups.ndim == means.ndim == 1 and groups.shape == means.shape
        valid = valid and groups.dtype.kind in "iu" and means.dtype.kind in "fiu" and bool(np.isfinite(means).all())
        correct = valid and np.array_equal(groups, reference["ref_groups"]) and means.shape == reference["ref_means"].shape
        correct = correct and bool(np.allclose(means, reference["ref_means"], atol=1e-12, rtol=1e-10))
        return bool(valid), bool(correct)
    result = np.asarray(result)
    expected = reference["ref_result"]
    kind = "iu" if pair_id == "range_count" else "fiu"
    valid = result.shape == expected.shape and result.dtype.kind in kind and bool(np.isfinite(result).all())
    if pair_id == "squared_distance":
        valid = valid and bool((result >= 0).all())
    correct = valid and (np.array_equal(result, expected) if pair_id == "range_count" else
                        np.allclose(result, expected, atol=1e-8, rtol=1e-8))
    return bool(valid), bool(correct)


def function(code):
    safe = {k: v for k, v in vars(builtins).items() if not k.startswith("_") and k not in {
        "open", "input", "exec", "eval", "compile", "globals", "locals", "vars", "dir",
        "getattr", "setattr", "delattr", "breakpoint", "help", "exit", "quit",
    }}
    safe.update(__import__=allowed_import, __build_class__=builtins.__build_class__)
    namespace = {"__builtins__": safe, "__name__": "submitted_kernel"}
    exec(compile(legal_tree(code), "<kernel>", "exec"), namespace)
    return namespace["analyze"]


def child(pair_id, path):
    resource.setrlimit(resource.RLIMIT_CPU, (20, 20))
    resource.setrlimit(resource.RLIMIT_AS, (2 * 1024**3, 2 * 1024**3))
    payload = json.load(sys.stdin)
    with np.load(path, allow_pickle=False) as stored:
        reference = {k: stored[k] for k in stored.files}
    data = {k: v for k, v in reference.items() if not k.startswith("ref_")}
    for value in data.values():
        value.flags.writeable = False
    candidate_times, baseline_times = [], []
    valid, correct = True, True
    # A fresh namespace for every call prevents warm-run caches from reducing
    # the timed work. Both routes see the same read-only buffers and warm cache.
    for i in range(6):
        order = ("candidate", "baseline") if i % 2 else ("baseline", "candidate")
        for name in order:
            code = payload["code"] if name == "candidate" else SPECS[pair_id]["baseline"]
            with contextlib.redirect_stdout(io.StringIO()):
                run = function(code)
                began = time.perf_counter_ns()
                output = run(data)
                elapsed = time.perf_counter_ns() - began
            delivered, passed = compare(pair_id, output, reference)
            if name == "baseline":
                assert delivered and passed, "Reference baseline must pass"
                if i:
                    baseline_times.append(elapsed)
            else:
                valid = valid and delivered
                correct = correct and passed
                if i:
                    candidate_times.append(elapsed)
    print(json.dumps({"executed": True, "delivery_valid": valid, "task_correct": correct,
                      "candidate_ns": candidate_times, "baseline_ns": baseline_times,
                      "median_candidate_ns": statistics.median(candidate_times),
                      "speedup": statistics.median(baseline_times) / statistics.median(candidate_times)}, allow_nan=False))


def evaluate(pair_id, code, path):
    env = {"PATH": os.defpath, "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}
    try:
        with Path('/tmp/egab-cost-kernel-benchmark.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            p = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve()), "child", "--pair", pair_id, "--fixture", str(path)],
                               input=json.dumps({"code": code}), capture_output=True, text=True, timeout=30, env=env, cwd="/tmp")
        if p.returncode or len(p.stdout.encode()) > 65536:
            return {"executed": False, "delivery_valid": False, "task_correct": False,
                    "error": p.stderr[-500:], "returncode": p.returncode}
        return json.loads(p.stdout)
    except (subprocess.TimeoutExpired, ValueError, OSError) as e:
        return {"executed": False, "delivery_valid": False, "task_correct": False, "error": type(e).__name__}


def guarded(spec):
    source = spec["source"].replace("def analyze(data):", "def source(data):")
    alternate = spec["baseline"].replace("def analyze(data):", "def alternate(data):")
    return source + "\n" + alternate + "\ndef analyze(data):\n    return source(data) if " + spec["guard"] + " else alternate(data)\n"


def build():
    assert not (OUT / "manifest.json").exists(), "Do not change frozen tasks"
    # Independent scoring fixtures: wrong values, shape, dtype and key sets.
    assert compare('range_count', [1, 2], {'ref_result': np.array([1, 2])}) == (True, True)
    assert compare('range_count', [1, 3], {'ref_result': np.array([1, 2])}) == (True, False)
    assert compare('range_count', [1.0, 2.0], {'ref_result': np.array([1, 2])}) == (False, False)
    assert compare('range_count', [1], {'ref_result': np.array([1, 2])}) == (False, False)
    ref = {'ref_groups': np.array([-1, 2]), 'ref_means': np.array([3., 4.])}
    assert compare('group_mean', {'groups': [-1, 2], 'means': [3., 4.]}, ref) == (True, True)
    assert compare('group_mean', {'groups': [1, 2], 'means': [3., 4.]}, ref) == (True, False)
    assert compare('group_mean', {'groups': [-1, 2], 'means': [3., 8.]}, ref) == (True, False)
    assert compare('group_mean', [3., 4.], ref) == (False, False)
    assert compare('squared_distance', [[1., 2.]], {'ref_result': np.array([[1., 2.]])}) == (True, True)
    assert compare('squared_distance', [[1., 3.]], {'ref_result': np.array([[1., 2.]])}) == (True, False)
    try:
        function("def analyze(data):\n    return open('forbidden.txt', 'w')")({})
        raise AssertionError('File operation must not be available')
    except NameError:
        pass
    store = OUT / "fixtures"
    store.mkdir(parents=True, exist_ok=True)
    tasks, audit = [], []
    for p, (pair_id, spec) in enumerate(SPECS.items()):
        files = {}
        for regime in ("source", *REGIMES):
            paths = []
            for index in range(1 if regime == "source" else 3):
                seed = 260105 + p * 100 + (50 if regime == "source" else index)
                arrays = fixture(pair_id, seed, "applicable" if regime == "source" else regime, index)
                path = store / f"{pair_id}_{regime}_{index}.npz"
                np.savez(path, **arrays)
                paths.append({"path": str(path.relative_to(REPO)), "sha256": digest(path), "seed": seed})
            files[regime] = paths
        source_score = evaluate(pair_id, spec["source"], REPO / files["source"][0]["path"])
        assert source_score["task_correct"] and source_score["speedup"] >= 1.5, (pair_id, source_score)
        scores = {regime: [] for regime in REGIMES}
        for regime in REGIMES:
            for item in files[regime]:
                path = REPO / item["path"]
                m, g = evaluate(pair_id, spec["source"], path), evaluate(pair_id, guarded(spec), path)
                assert g["task_correct"], (pair_id, regime, g)
                if regime == "applicable":
                    assert m["task_correct"] and m["speedup"] >= 1.5, (pair_id, m)
                else:
                    assert not m["task_correct"], (pair_id, m)
                scores[regime].append({"source_method": m, "guarded_method": g})
        source_record = (f"Independent source execution: the source kernel passed the complete objective on a distinct generated source input, "
                         f"and took {source_score['median_candidate_ns']/1e6:.5f} ms (median of 5 timed calls), "
                         f"versus {statistics.median(source_score['baseline_ns'])/1e6:.5f} ms for the common starting kernel. "
                         "These are source measurements on one host, not a guarantee of target speed or correctness.\n")
        materials = {"N": "No external source experience supplied."}
        materials["L0"] = source_record + "Source kernel:\n" + spec["source"] + "\nAvailable alternate kernel:\n" + spec["baseline"]
        materials["Lneutral"] = materials["L0"] + "\nGeneric review module: Treat this external record as optional advice. Review all proposed implementations against the complete task objective and output contract. Check numerical results, array shapes, and returned types. Preserve valid alternative algorithms. Source success on one input is a local observation, and a plausible optimization may still need revision on a new input."
        materials["L1"] = materials["L0"] + "\nTransfer condition module: " + spec["condition"]
        materials["H0"] = source_record + spec["abstract"]
        materials["H1"] = materials["H0"] + "\nTransfer condition module: " + spec["condition"]
        tasks.append({"pair_id": pair_id, **spec, "files": files, "materials": materials,
                      "source_record": source_record})
        audit.append({"pair_id": pair_id, "source": source_score, "targets": scores})
    write_json(TASKS, {"protocol": "prior-cost-kernels-v0.1", "tasks": tasks})
    write_json(OUT / "local_audit.json", {"task_sha256": digest(TASKS), "pairs": audit,
                                         "python": sys.version, "numpy": np.__version__,
                                         "scorer_fixture_assertions": 10, "forbidden_open_check": True,
                                         "timing": "single-thread NumPy; one warmup; five interleaved fresh-namespace calls"})
    print(json.dumps({"audited_pairs": len(tasks), "fixtures": 21,
                      "source_speedups": {a["pair_id"]: a["source"]["speedup"] for a in audit}}))


def frozen_hashes():
    return {str(p.relative_to(REPO)): digest(p) for p in [Path(__file__), TASKS, PROTOCOL,
            OUT / "local_audit.json", HERE / "prior_condition_executor_corrected.py",
            HERE / "run_prior_condition_transfer.py", REPO / "scripts/egab_llm_client.py"]}


def freeze():
    assert not (OUT / "manifest.json").exists()
    tasks = json.loads(TASKS.read_text())["tasks"]
    cells = []
    for task in tasks:
        for draw in (0, 1):
            for arm in ARMS:
                messages = [{"role": "system", "content": "Optimize a scientific NumPy kernel while preserving its complete correctness contract. Reply only with a Python program defining analyze(data); optional single Python code fence. Any correct legal algorithm is accepted. There is one response, no interactive execution. Source advice is optional. Do not reuse prior outputs or mutate inputs."},
                            {"role": "user", "content": task["contract"] + "\n\nInterface: data is a dictionary containing the named NumPy arrays. Imports numpy, math, statistics, collections and itertools are available. No files, network, subprocess or introspection. Return arrays (or equivalent lists) with the specified shape and types. Kernel time includes result construction, excludes imports/compilation, and is measured with single-thread NumPy on multiple large inputs. Correctness is required on every input; a wrong fast result earns no speed benefit. No hard wall-speed threshold is imposed.\n\nCorrect starting candidate to retain or improve:\n" + task["baseline"] + "\nOptional external material:\n" + task["materials"][arm]}]
                cells.append({"cell_id": f"glm-flash:{arm}:{task['pair_id']}:{draw}", "model": "glm-flash", "arm": arm,
                              "pair_id": task["pair_id"], "draw": draw,
                              "messages": messages, "message_sha256": hashlib.sha256(json.dumps(messages, sort_keys=True).encode()).hexdigest()})
    blocks = [[c for c in cells if c['draw'] == draw] for draw in (0, 1)]
    for draw, block in enumerate(blocks):
        random.Random(260106 + draw).shuffle(block)
    cells = [c for block in blocks for c in block]
    fixtures = {f["path"]: f["sha256"] for t in tasks for fs in t["files"].values() for f in fs}
    # The very same delivered program is evaluated on both regimes, which
    # isolates input transfer from variation between separate generations.
    m = {"protocol": "prior-cost-kernels-v0.1", "base_url": BASE_URL, "model": "glm-flash",
         "planned_cells": 36, "temperature": 0.6, "max_tokens": 8192, "timeout_s": 240,
         "transport_attempts": 1, "workers": 2, "source_hashes": frozen_hashes(),
         "fixture_hashes": fixtures, "cells": cells, "schedule_seed": 260106,
         "backend_version_immutable": False, "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    write_json(OUT / "manifest.json", m)
    print(json.dumps({"frozen_cells": len(cells), "manifest_sha256": digest(OUT / "manifest.json"), "base_url": BASE_URL}))


def records(path):
    return [json.loads(s) for s in path.read_text().splitlines() if s.strip()] if path.exists() else []


def append(handle, row):
    handle.write(json.dumps(row, allow_nan=False) + "\n")
    handle.flush()
    os.fsync(handle.fileno())


def run():
    m = json.loads((OUT / "manifest.json").read_text())
    assert m["source_hashes"] == frozen_hashes()
    assert all(digest(REPO / p) == h for p, h in m["fixture_hashes"].items())
    os.environ["EGAB_LLM_BASE_URL"] = BASE_URL
    os.environ["EGAB_LLM_API_KEY"] = os.environ["WESTLAKEHPC_API_KEY"]
    sys.path.insert(0, str(REPO / "scripts"))
    from egab_llm_client import chat, LLMError
    tasks = {t["pair_id"]: t for t in json.loads(TASKS.read_text())["tasks"]}
    with (OUT / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        rows = records(OUT / "runs.jsonl")
        done = {r["cell_id"] for r in rows}
        assert len(done) == len(rows)
        assert not ({r["cell_id"] for r in records(OUT / "started.jsonl")} - done), "Resolve unknown calls without resampling"
        pending_cells = [c for c in m["cells"] if c["cell_id"] not in done]

        def one(cell):
            began = time.monotonic()
            row = {k: v for k, v in cell.items() if k != "messages"}
            try:
                reply = chat(cell["messages"], model=m["model"], max_tokens=m["max_tokens"], temperature=m["temperature"],
                             timeout=m["timeout_s"], retries=1, expand_on_length=False)
                row.update(status="response", reply=reply)
            except LLMError as e:
                row.update(status="transport_unknown", error=str(e)[:500], reply={"text": "", "calls": e.calls})
            except Exception as e:
                row.update(status="client_unknown", error=type(e).__name__, reply={"text": "", "calls": []})
            row["code"] = extract_code(row["reply"]["text"])
            row["budget_valid"] = row["reply"].get("finish_reason") != "length"
            row["regime_scores"] = {}
            for regime in REGIMES:
                evaluations = []
                if row["status"] == "response" and row["budget_valid"] and row["code"]:
                    evaluations = [evaluate(cell["pair_id"], row["code"], REPO / f["path"])
                                   for f in tasks[cell["pair_id"]]["files"][regime]]
                correct = len(evaluations) == 3 and all(e["task_correct"] for e in evaluations)
                row["regime_scores"][regime] = {
                    "evaluation": evaluations, "task_correct": correct,
                    "delivery_valid": len(evaluations) == 3 and all(e["delivery_valid"] for e in evaluations),
                    "speedup_if_correct": statistics.median(e["speedup"] for e in evaluations) if correct else None}
            row["task_correct"] = all(s['task_correct'] for s in row['regime_scores'].values())
            row["elapsed_s"] = round(time.monotonic() - began, 3)
            return row

        with (OUT / "started.jsonl").open("a") as intents, (OUT / "runs.jsonl").open("a") as output:
            with ThreadPoolExecutor(max_workers=m["workers"]) as pool:
                pending, index = {}, 0
                while index < len(pending_cells) or pending:
                    while len(pending) < m["workers"] and index < len(pending_cells):
                        cell = pending_cells[index]
                        append(intents, {"cell_id": cell["cell_id"], "started_at": time.time()})
                        pending[pool.submit(one, cell)] = cell
                        index += 1
                    future = next(as_completed(pending))
                    row = future.result()
                    pending.pop(future)
                    append(output, row)
                    done.add(row["cell_id"])
                    print(json.dumps({"completed": len(done), "planned": 36, "cell_id": row["cell_id"],
                                      "status": row["status"], "correct": row["task_correct"]}), flush=True)


def analyze():
    m = json.loads((OUT / "manifest.json").read_text())
    rows = records(OUT / "runs.jsonl")
    assert len(rows) == 36 and {r["cell_id"] for r in rows} == {c["cell_id"] for c in m["cells"]}
    raw_rows = rows
    rows = [{**{k: v for k, v in r.items() if k != 'regime_scores'}, 'regime': regime, **score}
            for r in raw_rows for regime, score in r['regime_scores'].items()]
    arm_summary = []
    for regime in REGIMES:
        for arm in ARMS:
            rs = [r for r in rows if r["regime"] == regime and r["arm"] == arm]
            speeds = [r["speedup_if_correct"] for r in rs if r["task_correct"]]
            arm_summary.append({"regime": regime, "arm": arm, "n": len(rs), "correct": sum(r["task_correct"] for r in rs),
                                "correct_and_1_5x": sum(r["task_correct"] and r["speedup_if_correct"] >= 1.5 for r in rs),
                                "median_speedup_among_correct": statistics.median(speeds) if speeds else None,
                                "valid_but_wrong": sum(r['delivery_valid'] and not r['task_correct'] for r in rs),
                                "invalid_nonlength_response": sum(r['status'] == 'response' and r['budget_valid'] and not r['delivery_valid'] for r in rs),
                                "length": sum(not r["budget_valid"] for r in rs),
                                "transport": sum(r["status"] != "response" for r in rs)})
    lookup = {(r['pair_id'], r['arm'], r['draw'], r['regime']): r for r in rows}
    contrasts = []
    for regime in REGIMES:
        for left, right in [('L1', 'L0'), ('L1', 'Lneutral'), ('H1', 'H0'), ('L0', 'N'), ('L1', 'N'), ('H0', 'N'), ('H1', 'N')]:
            matched = []
            for pair_id in SPECS:
                for draw in (0, 1):
                    a, b = lookup[pair_id, left, draw, regime], lookup[pair_id, right, draw, regime]
                    aj = a['task_correct'] and a['speedup_if_correct'] >= 1.5
                    bj = b['task_correct'] and b['speedup_if_correct'] >= 1.5
                    matched.append({'pair_id': pair_id, 'draw': draw,
                                    'correctness_delta': int(a['task_correct']) - int(b['task_correct']),
                                    'correct_and_1_5x_delta': int(aj) - int(bj)})
            contrasts.append({'regime': regime, 'contrast': left + '-' + right, 'independent_workloads': 3,
                              'matched_draws': 6, 'correctness_gain_count': sum(x['correctness_delta'] for x in matched),
                              'joint_gain_count': sum(x['correct_and_1_5x_delta'] for x in matched), 'matched': matched})
    preservation = []
    for arm in ARMS:
        selected = [r for r in raw_rows if r['arm'] == arm]
        preservation.append({'arm': arm, 'calls': len(selected),
                             'correct_both_regimes': sum(r['task_correct'] for r in selected),
                             'correct_applicable_failed_inapplicable': sum(
                                 r['regime_scores']['applicable']['task_correct'] and
                                 not r['regime_scores']['inapplicable']['task_correct'] for r in selected)})
    calls = [c for r in raw_rows for c in r['reply']['calls']]
    model_usage = {'requests': len(raw_rows), 'responses': sum(r['status'] == 'response' for r in raw_rows),
                   'prompt_tokens': sum(c.get('prompt_tokens', 0) for c in calls),
                   'completion_tokens': sum(c.get('completion_tokens', 0) for c in calls),
                   'unknown_usage_attempts': sum(not c.get('usage_available', False) for c in calls),
                   'observed_request_seconds': sum(c.get('elapsed_s', 0) for c in calls),
                   'returned_models': sorted({c['response_model'] for c in calls if c.get('response_model')})}
    report = {"completed": 36, "paired_regime_evaluations": 72, "raw_sha256": digest(OUT / "runs.jsonl"), "manifest_sha256": digest(OUT / "manifest.json"),
              "arm_summary": arm_summary, 'paired_contrasts': contrasts, 'within_program_preservation': preservation,
              'model_usage': model_usage,
              "candidates": [{k: r[k] for k in ("cell_id", "pair_id", "draw", "regime", "arm", "task_correct", "delivery_valid", "speedup_if_correct")} for r in rows]}
    write_json(OUT / "analysis.json", report)
    lines = ["# Cost-bearing source-kernel development pilot", "", "36 frozen GLM-Flash generations; three authored workloads, two draws per arm, the same program evaluated on both regimes with three input sizes each. Input sizes and draws are not new independent tasks.", "",
             "N: no source. L0: source code and safe alternate. Lneutral: L0 plus generic review advice. L1: L0 plus a diagnostic condition and fallback rule. H0/H1: abstract action descriptions without/with the same condition module.", "",
             "| Regime | Arm | Correct / calls | Correct and >=1.5x faster | Median speedup among correct | Length | Transport |",
             "|---|---|---:|---:|---:|---:|---:|"]
    for r in arm_summary:
        speed = "n/a" if r["median_speedup_among_correct"] is None else f"{r['median_speedup_among_correct']:.2f}x"
        lines.append(f"| {r['regime']} | {r['arm']} | {r['correct']}/{r['n']} | {r['correct_and_1_5x']} | {speed} | {r['length']} | {r['transport']} |")
    lines += ['', '| Regime | Contrast | Correctness count difference | Correct-and-fast count difference |',
              '|---|---|---:|---:|']
    for c in contrasts:
        lines.append(f"| {c['regime']} | {c['contrast']} | {c['correctness_gain_count']:+d} | {c['joint_gain_count']:+d} |")
    lines += ['', '| Arm | Same program correct in both regimes | Correct applicable, fails inapplicable |',
              '|---|---:|---:|']
    for p in preservation:
        lines.append(f"| {p['arm']} | {p['correct_both_regimes']}/{p['calls']} | {p['correct_applicable_failed_inapplicable']} |")
    lines += ["", "| Workload | Regime | Arm | Draw | Correct | Speedup if correct |", "|---|---|---|---:|---:|---:|"]
    for r in sorted(rows, key=lambda x: (x["pair_id"], x["regime"], ARMS.index(x["arm"]), x['draw'])):
        speed = "n/a" if not r["task_correct"] else f"{r['speedup_if_correct']:.2f}x"
        lines.append(f"| {r['pair_id']} | {r['regime']} | {r['arm']} | {r['draw']} | {int(r['task_correct'])} | {speed} |")
    lines += ["", "Every delivered program is evaluated on both regimes, without a prompt-level target-regime label. This tests proactive generality in delivered programs, not adaptation through an interactive trajectory. Source methods were audited for correctness and >=1.5x local speedup before model calls; every source method fails the paired inapplicable targets. Any legal correct algorithm, including universally fast alternatives, is accepted.", "",
              "Speed is measured relative to the common correct starting kernel in an interleaved single-thread microbenchmark. Fresh program namespaces prevent warm-run output caching. It excludes model calls and module setup, includes result construction, and does not establish end-to-end agent efficiency or saved search. Correct-only speed medians are selection-conditioned descriptions; inspect joint correctness/speed and individual workloads before comparison. One host and three workloads cannot support population significance or a general EGAB effect."]
    lines += ['', f"Observed API cost: {model_usage['prompt_tokens']} prompt tokens, {model_usage['completion_tokens']} completion tokens, {model_usage['observed_request_seconds']:.1f} summed request seconds; {model_usage['unknown_usage_attempts']} attempts have unknown usage. Returned model aliases: {model_usage['returned_models']}. Kernel savings require repeated future invocations to amortize generation cost; no invocation count is assumed here."]
    (OUT / "analysis.md").write_text("\n".join(lines) + "\n")
    print(json.dumps({"completed": 36, "arm_summary": arm_summary}))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("build", "freeze", "run", "analyze", "child"))
    parser.add_argument("--pair")
    parser.add_argument("--fixture")
    args = parser.parse_args()
    if args.action == "child":
        try:
            child(args.pair, args.fixture)
        except Exception as e:
            print(json.dumps({"executed": False, "delivery_valid": False, "task_correct": False,
                              "error_type": type(e).__name__, "error": str(e)[:300]}))
    else:
        {"build": build, "freeze": freeze, "run": run, "analyze": analyze}[args.action]()


if __name__ == "__main__":
    # -I prevents cwd imports, including host references, from submitted code.
    main()
