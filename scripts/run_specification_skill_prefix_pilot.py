#!/usr/bin/env python3
"""Frozen four-cell specification/skill pilot on one public cache trace."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
import time
import urllib.request

import run_tau_policy_configured_provider as provider

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts/specification-skill-prefix-pilot-20261009"
TASK = ROOT / "artifacts/research-reset-20261009/skillsbench-source/tasks/llm-prefix-cache-replay"
PROTOCOL = ROOT / "docs/specification-skill-prefix-pilot-protocol-20261009.md"
COMMIT = "9a1f4dd5f7659f75707435da3ce854b6e48321d1"
IMAGE = "localhost/python:3.10-slim-local"
SYSTEM = """Return one complete Python program, optionally inside one python code fence.
The execution tool runs your program in /root in a fresh network-disabled container with
Python standard library. Read /root/trace.jsonl and /root/config.json and write
/root/report.json. You may print a concise execution summary. You cannot access tests,
reference outputs or evaluator files. If execution fails, the tool will return the
runtime error and you may return a revised complete program. No correctness feedback
is available. Your complete program should perform the requested task."""


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def execute(code, work, image):
    work.mkdir(parents=True, exist_ok=True)
    (work / "program.py").write_text(code)
    report = work / "report.json"
    if report.exists():
        report.unlink()
    cmd = ["docker", "run", "--rm", "--read-only", "--network=none", "--memory=512m",
           "--pids-limit=64", "--cap-drop=ALL", "--security-opt=no-new-privileges",
           "--tmpfs", "/tmp:rw,size=64m", "-v", f"{work}:/root:rw", "-w", "/root"]
    for name in ("trace.jsonl", "config.json"):
        cmd += ["-v", f"{OUT / 'inputs' / name}:/root/{name}:ro"]
    cmd += [image, "python", "/root/program.py"]
    started = time.monotonic()
    with (work / "stdout.txt").open("w") as stdout, (work / "stderr.txt").open("w") as stderr:
        proc = subprocess.Popen(cmd, stdout=stdout, stderr=stderr, start_new_session=True)
        try:
            rc = proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            # Terminating the runtime client also cancels this foreground container.
            import signal
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
            rc = 124
    result = {"returncode": rc, "elapsed_s": round(time.monotonic() - started, 3)}
    for name in ("stdout", "stderr"):
        with (work / f"{name}.txt").open("rb") as stream:
            result[name] = stream.read(6000).decode(errors="replace")
    result["report_exists"] = report.exists()
    result["report_valid_json"] = False
    if report.exists() and report.stat().st_size <= 4_000_000:
        try:
            result["report_valid_json"] = isinstance(json.loads(report.read_text()), dict)
        except (ValueError, UnicodeError):
            pass
    save(work / "execution.json", result)
    return result


def grade(work):
    sys.path.insert(0, str(TASK / "verifier"))
    tests = module(TASK / "verifier/test_outputs.py", "frozen_prefix_tests")
    tests.CONFIG_PATH = str(OUT / "inputs/config.json")
    tests.TRACE_PATH = str(OUT / "inputs/trace.jsonl")
    tests.REPORT_PATH = str(work / "report.json")
    expected = tests.expected.__wrapped__()
    checks = []
    try:
        actual = tests.actual.__wrapped__()
    except Exception as error:
        return {"native_all_pass": False, "all_requests_exact": False,
                "report_error": f"{type(error).__name__}: {str(error)[:300]}"}
    calls = [(name, getattr(tests, name), (actual, expected)) for name in (
        "test_schema_and_totals", "test_total_hit_tokens", "test_overall_hit_rate", "test_final_cache_blocks")]
    calls += [(f"test_per_request_sample[{idx}]", tests.test_per_request_sample, (actual, expected, idx))
              for idx in (133, 601, 968, 1459, 1999)]
    calls += [("test_per_request_self_consistency", tests.test_per_request_self_consistency, (actual,))]
    for name, fn, args in calls:
        try:
            fn(*args)
            checks.append({"name": name, "pass": True})
        except Exception as error:
            checks.append({"name": name, "pass": False, "error": f"{type(error).__name__}: {str(error)[:500]}"})
    expected_rows = expected["per_request"]
    actual_rows = actual.get("per_request")
    errors = []
    if isinstance(actual_rows, list):
        for idx, row in enumerate(expected_rows):
            if idx >= len(actual_rows) or actual_rows[idx] != row:
                errors.append(idx)
    else:
        errors = list(range(len(expected_rows)))
    total_names = ("total_requests", "total_prompt_tokens", "total_hit_tokens", "overall_hit_rate", "final_cache_blocks")
    return {"native_all_pass": all(c["pass"] for c in checks), "native_checks": checks,
            "all_requests_exact": not errors and isinstance(actual_rows, list) and len(actual_rows) == len(expected_rows),
            "request_mismatch_count": len(errors), "first_mismatch_indices": errors[:10],
            "reported_totals": {k: actual.get(k) for k in total_names},
            "expected_totals": {k: expected[k] for k in total_names}}


def prepare():
    manifest_path = OUT / "manifest.json"
    if manifest_path.exists():
        return json.loads(manifest_path.read_text())
    inputs = OUT / "inputs"
    inputs.mkdir(parents=True, exist_ok=True)
    downloads = []
    base = f"https://raw.githubusercontent.com/benchflow-ai/skillsbench/{COMMIT}/tasks/llm-prefix-cache-replay/environment/"
    for name in ("config.json", "trace.jsonl"):
        with urllib.request.urlopen(base + name, timeout=60) as response:
            raw = response.read(8_000_001)
        if len(raw) > 8_000_000:
            raise ValueError("input byte cap exceeded")
        (inputs / name).write_bytes(raw)
        downloads.append({"path": str((inputs / name).relative_to(ROOT)), "url": base + name,
                          "bytes": len(raw), "sha256": digest(inputs / name)})
    task_text = (TASK / "task.md").read_text()
    assert task_text.startswith("---\n")
    task_body = task_text.split("\n---\n", 1)[1].strip()
    preview = "\n\nShared file preview, available to every condition:\nconfig.json:\n" + (inputs / "config.json").read_text()
    preview += "\nFirst trace record (the full trace is on disk):\n" + (inputs / "trace.jsonl").read_text().splitlines()[0]
    clarification = (OUT / "clarification.txt").read_text()
    skill = (TASK / "environment/skills/prefix-cache-replay/SKILL.md").read_text()
    prompt_paths = []
    for condition in "ABCD":
        text = task_body + preview
        if condition in "CD":
            text += "\n\n" + clarification
        if condition in "BD":
            text += "\n\nAvailable reusable skill material:\n" + skill
        path = OUT / "prompts" / f"{condition}.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n")
        prompt_paths.append(path)
    base_url, model_name, _ = provider.configured_provider()
    image_id = subprocess.check_output(["docker", "image", "inspect", "--format", "{{.Id}}", IMAGE], text=True).strip()
    randomizer = random.Random(20261009)
    order = []
    for repeat in (1, 2):
        conditions = list("ABCD")
        randomizer.shuffle(conditions)
        order += [{"repeat": repeat, "condition": c, "cell": f"r{repeat}-{c}"} for c in conditions]
    paths = [Path(__file__), PROTOCOL, OUT / "clarification.txt", TASK / "task.md",
             TASK / "environment/skills/prefix-cache-replay/SKILL.md", TASK / "verifier/oracle_helpers.py",
             TASK / "verifier/test_outputs.py", TASK / "oracle/solve.sh", *prompt_paths,
             inputs / "config.json", inputs / "trace.jsonl", Path(provider.__file__)]
    manifest = {"task": "llm-prefix-cache-replay", "upstream_commit": COMMIT, "base_url": base_url,
                "model": model_name, "wire_api": "responses", "stream": True, "reasoning_effort": "low",
                "max_output_tokens": 6144, "max_rounds": 3, "execution_timeout_s": 30,
                "repeats_per_condition": 2, "independent_tasks": 1, "order": order, "system": SYSTEM,
                "cpu_quota": None, "cpu_quota_reason": "host cpu cgroup controller unavailable; same for all cells",
                "image_tag": IMAGE, "image_id": image_id, "downloads": downloads,
                "files_sha256": {str(p.relative_to(ROOT)): digest(p) for p in paths}}
    save(manifest_path, manifest)
    return manifest


def validate(manifest):
    for name, sha in manifest["files_sha256"].items():
        if digest(ROOT / name) != sha:
            raise RuntimeError("Frozen file changed: " + name)


def audit(manifest):
    path = OUT / "preflight.json"
    if path.exists():
        record = json.loads(path.read_text())
        assert record["status"] == "pass"
        return record
    helper = module(TASK / "verifier/oracle_helpers.py", "frozen_prefix_helper")
    cfg = json.loads((OUT / "inputs/config.json").read_text())
    trace = helper.load_trace(OUT / "inputs/trace.jsonl")
    assert len(trace) == 2000
    args = (cfg["block_size"], cfg["cache_capacity_blocks"], cfg["s3fifo"]["small_ratio"], cfg["s3fifo"]["max_freq"])
    reference = helper.simulate(trace, *args)
    solve = (TASK / "oracle/solve.sh").read_text().split("python3 << 'EOF'\n", 1)[1].rsplit("\nEOF", 1)[0]
    result = execute(solve, OUT / "preflight-oracle", manifest["image_id"])
    oracle_report = json.loads((OUT / "preflight-oracle/report.json").read_text())
    assert result["returncode"] == 0 and oracle_report == reference
    assert grade(OUT / "preflight-oracle")["native_all_pass"]
    # This is only a one-rule sensitivity check, not an upstream algorithm reproduction.
    source = (TASK / "verifier/oracle_helpers.py").read_text()
    assert "if vf >= 1:\n                self._main_admit(victim, vf)" in source
    changed = source.replace("if vf >= 1:\n                self._main_admit(victim, vf)",
                             "if vf > 1:\n                self._main_admit(victim, vf)")
    namespace = {"__name__": "threshold_sensitivity"}
    exec(compile(changed, "threshold_sensitivity.py", "exec"), namespace)
    alternative = namespace["simulate"](trace, *args)
    keys = ("total_requests", "total_prompt_tokens", "total_hit_tokens", "overall_hit_rate", "final_cache_blocks")
    record = {"status": "pass", "oracle_equals_verifier_full_report": True,
              "reference_totals": {k: reference[k] for k in keys},
              "threshold_only_gt1_totals": {k: alternative[k] for k in keys},
              "threshold_only_request_mismatches": sum(a != b for a, b in zip(reference["per_request"], alternative["per_request"])),
              "no_complete_original_s3fifo_claim": True}
    save(path, record)
    return record


def run_cell(item, manifest):
    cell = OUT / "runs" / item["cell"]
    result_path = cell / "result.json"
    if result_path.exists():
        return json.loads(result_path.read_text())
    messages = [{"role": "system", "content": manifest["system"]},
                {"role": "user", "content": (OUT / "prompts" / f"{item['condition']}.txt").read_text()}]
    rounds = []
    grade_result = {"native_all_pass": False, "all_requests_exact": False}
    status = "program_failure"
    for round_no in range(1, manifest["max_rounds"] + 1):
        folder = cell / f"round-{round_no}"
        response = provider.request(folder / "response.json", messages, manifest,
                                    max_tokens=manifest["max_output_tokens"])
        text = response["text"]
        fenced = re.fullmatch(r"\s*```(?:python|py)?\s*\n(.*?)\n```\s*", text, re.DOTALL)
        code = fenced.group(1) if fenced else text.strip()
        execution = execute(code, folder / "work", manifest["image_id"])
        rounds.append({"round": round_no, "usage": response["usage"], "request_elapsed_s": response["elapsed_s"],
                       "execution": execution})
        if execution["returncode"] == 0 and execution["report_valid_json"]:
            grade_result = grade(folder / "work")
            status = "program_completed"
            break
        messages += [{"role": "assistant", "content": text},
                     {"role": "user", "content": "Execution tool result:\n" + json.dumps(execution) +
                      "\nReturn a revised complete Python program. No correctness feedback is available."}]
    record = {**item, "status": status, "model": manifest["model"], "rounds": rounds, **grade_result}
    save(result_path, record)
    return record


def summarize(manifest):
    records = []
    for item in manifest["order"]:
        path = OUT / "runs" / item["cell"] / "result.json"
        if path.exists():
            records.append(json.loads(path.read_text()))
    groups = {}
    for c in "ABCD":
        cells = [r for r in records if r["condition"] == c]
        groups[c] = {"completed_cells": len(cells), "native_all_pass": sum(r["native_all_pass"] for r in cells),
                     "all_requests_exact": sum(r["all_requests_exact"] for r in cells),
                     "program_completed": sum(r["status"] == "program_completed" for r in cells),
                     "requests": sum(len(r["rounds"]) for r in cells),
                     "input_tokens": sum(t["usage"].get("input_tokens", 0) for r in cells for t in r["rounds"]),
                     "output_tokens": sum(t["usage"].get("output_tokens", 0) for r in cells for t in r["rounds"])}
    outcome = {"status": "completed" if len(records) == 8 else "incomplete", "model": manifest["model"],
               "independent_tasks": 1, "groups": groups, "service_failures_are_not_task_failures": True}
    if len(records) == 8:
        rates = {c: groups[c]["native_all_pass"] / 2 for c in "ABCD"}
        outcome["descriptive_effects"] = {"original_skill_gain": rates["B"] - rates["A"],
                                          "declared_variant_skill_gain": rates["D"] - rates["C"],
                                          "gain_difference": (rates["B"] - rates["A"]) - (rates["D"] - rates["C"])}
    save(OUT / "batch-status.json", outcome)
    return outcome


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()
    manifest = prepare()
    validate(manifest)
    preflight = audit(manifest)
    print(json.dumps({"prepared": True, "model": manifest["model"], "order": manifest["order"],
                      "preflight": preflight}), flush=True)
    if args.run:
        try:
            for item in manifest["order"]:
                result = run_cell(item, manifest)
                print(json.dumps({k: result[k] for k in ("cell", "status", "native_all_pass", "all_requests_exact")}), flush=True)
        except RuntimeError as error:
            outcome = summarize(manifest)
            outcome.update(status="stopped", reason=str(error))
            save(OUT / "batch-status.json", outcome)
            print(json.dumps(outcome), flush=True)
            return 2
        print(json.dumps(summarize(manifest)), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
