#!/usr/bin/env python3
"""Audit public SAB inputs and run a bounded upstream-data baseline smoke.

This is not the official SAB evaluator or an effectiveness experiment. The
official verified bundle must be available before reporting benchmark success.
"""
import argparse
import ast
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

import numpy as np
import requests

PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT / "artifacts/egab-future-work-refresh-20261012"
UPSTREAM = ROOT / "upstream/ScienceAgentBench-main"
OUT = ROOT / "execution"


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit(rows):
    present = [r for r in rows if r["domain_knowledge"]]
    groups = defaultdict(list)
    for row in present:
        groups[row["domain_knowledge"].strip()].append(row["instance_id"])
    lengths = sorted(len(r["domain_knowledge"]) for r in present)
    records = [
        (24, "factual_conflict", "R peak refers to the theoretical peak performance of the system.",
         "NeuroKit ecg_peaks docstring instead describes local maxima in QRS complexes. This is one confirmed counterexample, not an error-rate estimate."),
        (27, "decision_specific", "reverse=True should be flagged during sort", "Specifies the direction of neighbor selection; test whether code selects highest similarities."),
        (28, "data_precondition", "NX, NY, NZ should be the same", "An explicit precondition on grids, unlike a general definition of CHGCAR."),
        (49, "conceptual_context", "Empirical Orthogonal Function (EOF)", "Does not itself specify temporal filtering, latitude weights, or missing-value handling. This is an omission observation, not proof of harm."),
        (62, "conceptual_context", "Syllogistic reasoning is one of the core domains", "Broad domain background; causal relevance to computing misses/false alarms is not established."),
        (69, "data_schema", "cells as rows and genes as columns", "Specifies matrix orientation and metadata; check loading and preprocessing actions."),
        (71, "data_precondition", "normalize the data based on the training data", "Specifies which data may inform normalization; final execution alone cannot prove compliance."),
        (76, "mixed", "sklearn.ensemble.RandomForestClassifier()", "Mixes an API recommendation, buffer definition, and file-schema relation. Split components before attributing effects."),
        (85, "mixed", "biopsykit.saliva.standard_features", "Contains API guidance, feature definitions and condition metadata. Multiple possible mechanisms."),
        (92, "conceptual_context", "Joint Nonnegative Matrix Factorization (JNMF)", "Task instructions already give six formulas. This case is an execution control, not a candidate for large prior gains."),
    ]
    indexed = {r["instance_id"]: r for r in rows}
    inspected = []
    for iid, label, span, reason in records:
        row = indexed[iid]
        assert span in row["domain_knowledge"]
        inspected.append({"instance_id": iid, "domain": row["domain"],
                          "label": label, "exact_knowledge_span": span, "interpretation": reason})
    ecg = ROOT / "primary/ecg_peaks.py"
    evidence = "R-peaks are detected as local maxima in"
    assert evidence in ecg.read_text()
    result = {"instances": len(rows), "with_knowledge": len(present),
              "missing_knowledge_ids": [r["instance_id"] for r in rows if not r["domain_knowledge"]],
              "domain_counts": dict(Counter(r["domain"] for r in rows)),
              "knowledge_chars": {"min": lengths[0], "median": float(np.median(lengths)), "max": lengths[-1]},
              "exact_duplicate_groups": [ids for ids in groups.values() if len(ids) > 1],
              "manual_inspection": inspected,
              "ecg_counterevidence": {"file": str(ecg.relative_to(PROJECT)), "sha256": digest(ecg), "span": evidence},
              "scope": "Public verified inputs, 10 purposive manual examples, one primary-source factual conflict. Labels are not exhaustive or independently annotated. No inference of prevalence or task performance."}
    write(OUT / "input-audit.json", result)
    return result


def prompt_constants():
    tree = ast.parse((UPSTREAM / "agent.py").read_text())
    return {n.targets[0].id: ast.literal_eval(n.value) for n in tree.body
            if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
            and n.targets[0].id.endswith("_PROMPT")}


def prepare(rows):
    audit_result = audit(rows)
    task = next(r for r in rows if r["instance_id"] == 92)
    data = OUT / "datasets/jnmf_visualization"
    data.mkdir(parents=True, exist_ok=True)
    inputs = []
    for name in ("W_high", "W_low", "H_high", "H_low"):
        fname = "fit_result_conscientiousness_" + name + ".npy"
        source = ROOT / "upstream/cogsci-jnmf-master/matrices" / fname
        destination = data / fname
        if not destination.exists():
            shutil.copyfile(source, destination)
        assert digest(source) == digest(destination)
        inputs.append({"name": fname, "sha256": digest(source),
                       "shape": list(np.load(source, allow_pickle=False).shape)})
    p = prompt_constants()
    for arm in ("none", "expert_original"):
        text = p["SYSTEM_PROMPT"] + "\n\n" + p["FORMAT_PROMPT"] + "\n\n" + p["REQUEST_PROMPT"]
        text += "\n" + task["task_inst"]
        if arm == "expert_original":
            text += "\n" + task["domain_knowledge"]
        text += "\n" + p["DATA_INFO_PROMPT"].format(dataset_path=str(data),
                    dataset_folder_tree=task["dataset_folder_tree"], dataset_preview=task["dataset_preview"])
        write(OUT / arm / "request.json", {"model": "deepseek", "temperature": 0.2,
               "top_p": 0.95, "max_tokens": 2000, "messages": [{"role": "user", "content": text}]})
    protocol = {"kind": "upstream-data execution smoke, not official SAB evaluation",
                "instance_id": 92, "split": "verified", "arms": ["none", "expert_original"],
                "source": "brand-d/cogsci-jnmf public original-paper arrays",
                "inputs": inputs, "upstream_agent_sha256": digest(UPSTREAM / "agent.py"),
                "base_url": "http://47.114.62.223/v1", "max_calls": 2,
                "selection": "Task chosen for public numerical data and cheap deterministic execution, before model outputs. Task instructions already contain formulas; this is deliberately an execution control.",
                "baseline": "Upstream direct-generation prompts, temperature, top_p and token cap. Same source inputs for both arms. No prompt optimization, repair, judge, retrieval or retries.",
                "departures": ["DeepSeek model substitution", "Original-paper arrays rather than unavailable verified bundle", "Preinstalled numpy, no pipreqs/pip-tools environment construction", "Local deterministic formula comparison rather than official evaluator", "One sample per arm; no best-of-three or self-debug performance claim"],
                "stop_rule": "Only validate API/code/data/output execution. Do not interpret a two-call control as prior effectiveness."}
    write(OUT / "protocol.json", protocol)
    print(json.dumps({"audit_instances": audit_result["instances"], "knowledge_instances": audit_result["with_knowledge"], "protocol": str(OUT / "protocol.json")}))


def validate_code(code):
    tree = ast.parse(code)
    allowed = {"numpy", "json", "os", "pathlib", "math"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert all(n.name.split('.')[0] in allowed for n in node.names), "smoke import restriction"
        elif isinstance(node, ast.ImportFrom):
            assert node.module and node.module.split('.')[0] in allowed, "smoke import restriction"
        elif isinstance(node, ast.Name):
            assert node.id not in {"eval", "exec", "compile", "__import__"}, "smoke dynamic-code restriction"
        elif isinstance(node, ast.Attribute):
            assert node.attr not in {"system", "popen", "environ", "getenv", "remove", "unlink", "rmdir"}, "smoke process/file restriction"


def run():
    protocol = json.loads((OUT / "protocol.json").read_text())
    key = os.environ["WESTLAKEHPC_API_KEY"]
    client = requests.Session()
    client.trust_env = False
    results = []
    for arm in protocol["arms"]:
        folder = OUT / arm
        request = json.loads((folder / "request.json").read_text())
        response_file = folder / "response.json"
        if not response_file.exists():
            started = time.monotonic()
            response = client.post(protocol["base_url"] + "/chat/completions",
                                   headers={"Authorization": "Bearer " + key}, json=request, timeout=180)
            if response.status_code != 200:
                write(folder / "api-error.json", {"http_status": response.status_code})
                raise RuntimeError("service call failed, HTTP " + str(response.status_code))
            raw = response.json()
            write(response_file, raw)
            write(folder / "timing.json", {"seconds": time.monotonic() - started})
        raw = json.loads(response_file.read_text())
        text = raw["choices"][0]["message"]["content"]
        match = re.search(r"```python(.*?)```", text, re.DOTALL)
        if not match:
            results.append({"arm": arm, "code_extracted": False, "usage": raw.get("usage")})
            continue
        code = match.group(1).strip()
        (folder / "pred_program.py").write_text(code + "\n")
        try:
            validate_code(code)
            env = {"PATH": os.environ["PATH"], "PYTHONNOUSERSITE": "1", "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"}
            with (folder / "stdout.txt").open('w') as stdout, (folder / "stderr.txt").open('w') as stderr:
                completed = subprocess.run([sys.executable, "pred_program.py"], cwd=folder, env=env,
                                           stdout=stdout, stderr=stderr, timeout=60)
            observed_path = folder / "pred_results/jnmf_h_importances.json"
            observed = json.loads(observed_path.read_text()) if observed_path.exists() else {}
            data = OUT / "datasets/jnmf_visualization"
            w1, w2, h1, h2 = [np.load(data / ("fit_result_conscientiousness_" + n + ".npy"), allow_pickle=False)
                              for n in ("W_high", "W_low", "H_high", "H_low")]
            expected = {"common error": 1 - np.dot(w1[:, 0], w2[:, 0]),
                        "common importance": (h1[:, 0].sum() + h2[:, 0].sum()) / (h1.sum() + h2.sum()),
                        "high importance": h1[:, 1].sum() / h1.sum(), "low importance": h2[:, 1].sum() / h2.sum(),
                        "distinct error": np.dot(w1[:, 1], w2[:, 1]),
                        "distinct importance": (h1[:, 1].sum() + h2[:, 1].sum()) / (h1.sum() + h2.sum())}
            normalized = {k.replace('_', ' ').lower(): v for k, v in observed.items()}
            checks = {k: k in normalized and bool(np.isclose(normalized[k], v, rtol=1e-6, atol=1e-8)) for k, v in expected.items()}
            result = {"arm": arm, "exit_code": completed.returncode, "local_formula_checks": checks,
                      "local_control_pass": completed.returncode == 0 and all(checks.values()), "observed": observed}
        except Exception as exc:
            result = {"arm": arm, "execution_error": str(exc)[:400], "local_control_pass": False}
        result.update({"usage": raw.get("usage"), "returned_model": raw.get("model"),
                       "system_fingerprint": raw.get("system_fingerprint"), "finish_reason": raw["choices"][0].get("finish_reason")})
        results.append(result)
    write(OUT / "smoke-results.json", {"scope": protocol["kind"], "results": results,
          "conclusion": "Execution control only. No official success-rate, self-debug reproduction, or research gain established."})
    print(json.dumps({"arms": [{"arm": r["arm"], "local_control_pass": r.get("local_control_pass", False)} for r in results]}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["prepare", "run"])
    args = parser.parse_args()
    if args.mode == "prepare":
        prepare(json.loads((ROOT / "primary/sab-verified-all.json").read_text()))
    else:
        run()
