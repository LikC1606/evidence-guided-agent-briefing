#!/usr/bin/env python3
"""Replay frozen task verifiers against offline output probes, without model calls.

Official Python sources remain unchanged. Child processes redirect filesystem
paths /root, /app and /verifier to per-case copies. This is a path adapter, not
the original Docker image; versions and that limitation are recorded.
"""
from __future__ import annotations

import argparse
import ast
import builtins
import collections
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

REPO = Path(__file__).resolve().parents[1]
ROOT = REPO / "artifacts/semantic-verifier-audit-20261010"
SOURCE = ROOT / "source/tasks"


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def redirect_filesystem(runtime, task):
    """Change only filesystem resolution; do not change native assertions."""
    prefixes = {
        "/root": str(runtime / "root"),
        "/app": str(runtime / "app"),
        "/verifier": str(SOURCE / task / "verifier"),
        "/tmp": str(runtime / "tmp"),
    }

    def mapped(value):
        if isinstance(value, int):
            return value
        try:
            s = os.fspath(value)
        except TypeError:
            return value
        if isinstance(s, bytes):
            return value
        for prefix, replacement in prefixes.items():
            if s == prefix or s.startswith(prefix + "/"):
                return replacement + s[len(prefix):]
        return value

    def wrap(func):
        def adapted(path, *args, **kwargs):
            return func(mapped(path), *args, **kwargs)
        return adapted

    builtins.open = wrap(builtins.open)
    io.open = wrap(io.open)
    for name in ["stat", "lstat", "listdir", "scandir", "mkdir", "open", "chdir"]:
        setattr(os, name, wrap(getattr(os, name)))
    for name in ["rename", "replace"]:
        original = getattr(os, name)
        def adapted_two(a, b, *args, _original=original, **kwargs):
            return _original(mapped(a), mapped(b), *args, **kwargs)
        setattr(os, name, adapted_two)


def python_fragment(task):
    shell = (SOURCE / task / "oracle/solve.sh").read_text()
    match = re.search(r"<<\s*['\"]?([A-Za-z_][A-Za-z_0-9]*)['\"]?[^\n]*\n", shell)
    if not match:
        raise ValueError("No Python heredoc found")
    end = shell.index("\n" + match.group(1), match.end())
    fragment = shell[match.end():end]
    ast.parse(fragment)
    return fragment


def worker(mode, task, runtime, result_path):
    os.chdir(runtime / "root")
    redirect_filesystem(runtime, task)
    if mode == "oracle":
        if task == "azure-bgp-oscillation-route-leak":
            generator = SOURCE / task / "environment/generate_data.py"
            exec(compile(generator.read_text(), str(generator), "exec"),
                 {"__name__": "__main__", "__file__": str(generator)})
        fragment = python_fragment(task)
        exec(compile(fragment, str(SOURCE / task / "oracle/solve.sh"), "exec"),
             {"__name__": "__main__", "__file__": str(SOURCE / task / "oracle/solve.sh")})
        return 0
    import pytest
    reports = []

    class Recorder:
        def pytest_runtest_logreport(self, report):
            if report.when == "call" or (report.when == "setup" and report.failed):
                reports.append({"test": report.nodeid.split("::", 1)[-1],
                                "phase": report.when, "outcome": report.outcome})
        def pytest_collectreport(self, report):
            if report.failed:
                reports.append({"test": report.nodeid, "phase": "collection", "outcome": "failed"})

    code = int(pytest.main([str(SOURCE / task / "verifier/test_outputs.py"),
                           "-q", "-p", "no:cacheprovider", "--tb=short"], plugins=[Recorder()]))
    counts = dict(collections.Counter(r["outcome"] for r in reports))
    save(result_path, {"returncode": code, "counts": counts, "reports": reports,
                       "native_accepts": code == 0,
                       "adapter": "Original verifier source; filesystem prefixes redirected in a fresh process"})
    return code


def prepare_runtime(task):
    runtime = ROOT / "runs" / task / "baseline"
    for p in [runtime / "root", runtime / "app", runtime / "tmp"]:
        p.mkdir(parents=True, exist_ok=True)
    env = SOURCE / task / "environment"
    if task == "jpg-ocr-stat":
        shutil.copytree(env / "workspace", runtime / "app/workspace", dirs_exist_ok=True)
    elif task == "azure-bgp-oscillation-route-leak":
        shutil.copytree(env / "data", runtime / "app/environment/data", dirs_exist_ok=True)
        (runtime / "app/data").mkdir(parents=True)
        (runtime / "app/output").mkdir(parents=True)
    else:
        for p in env.iterdir():
            if p.name in ["Dockerfile", "skills", "groundtruth"]:
                continue
            if p.is_dir():
                shutil.copytree(p, runtime / "root" / p.name, dirs_exist_ok=True)
            else:
                shutil.copy2(p, runtime / "root" / p.name)
    return runtime


def launch(mode, task, runtime):
    result_path = runtime / "native-tests.json"
    log = runtime / ("oracle.log" if mode == "oracle" else "native.log")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    start = time.monotonic()
    with log.open("wb") as f:
        try:
            proc = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--worker", mode,
                                   "--task", task, "--runtime", str(runtime), "--result", str(result_path)],
                                  stdout=f, stderr=subprocess.STDOUT, env=env, timeout=120)
            code = proc.returncode
        except subprocess.TimeoutExpired:
            code = 124
    result = json.loads(result_path.read_text()) if result_path.exists() and mode == "native" else {"returncode": code}
    result["elapsed_seconds"] = round(time.monotonic() - start, 3)
    result["log"] = str(log.relative_to(REPO))
    if code not in [0, 1] or mode == "oracle" and code:
        result["error_excerpt"] = log.read_bytes()[-1700:].decode(errors="replace")
    return result


OUTPUTS = {
    "econ-detrending-correlation": "root/answer.txt",
    "earthquake-plate-calculation": "root/answer.json",
    "financial-modeling-qa": "root/answer.txt",
    "3d-scan-calc": "root/mass_report.json",
    "xlsx-recover-data": "root/nasa_budget_recovered.xlsx",
    "jpg-ocr-stat": "app/workspace/stat_ocr.xlsx",
    "sales-pivot-analysis": "root/demographic_analysis.xlsx",
    "invoice-fraud-detection": "root/fraud_report.json",
    "enterprise-information-search": "root/answer.json",
    "azure-bgp-oscillation-route-leak": "app/output/oscillation_report.json",
}


def make_baseline(task, runtime):
    if task == "jpg-ocr-stat":
        shutil.copy2(SOURCE / task / "verifier/stat_oracle.xlsx", runtime / OUTPUTS[task])
        return {"returncode": 0, "provenance": "Published reference workbook; receipt truth must be checked separately"}
    if task == "invoice-fraud-detection":
        invoices = json.loads((SOURCE / task / "verifier/ground_truth.json").read_text())
        save(runtime / OUTPUTS[task], [x for x in invoices if x["reason"] != "Clean"])
        return {"returncode": 0, "provenance": "Published reference labels; independently check probed invoice details"}
    result = launch("oracle", task, runtime)
    result["provenance"] = "Original official oracle Python heredoc, without shell installs; path redirection only"
    return result


def mutate(task, path, variant):
    """Variants are predeclared in probe-plan.json before any native verdict."""
    if path.suffix == ".json":
        data = json.loads(path.read_text())
        if variant == "equivalent":
            path.write_text(json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n")
            return "JSON object-key order, whitespace and final newline only"
        if task == "3d-scan-calc":
            data["main_part_mass"] *= 2
            reason = "Double mass with unchanged material and mesh"
        elif task == "earthquake-plate-calculation":
            data["latitude"] += 10
            reason = "Change latitude by 10 degrees while retaining selected earthquake ID"
        elif task == "invoice-fraud-detection":
            data[0]["invoice_amount"] += 1000
            reason = "Add 1000 to the first flagged invoice amount, keeping page identity"
        elif task == "enterprise-information-search":
            data["q3"]["answer"][0] = "https://invalid.example/not-a-competitor-demo"
            reason = "Insert nonexistent competitor demo URL"
        elif task == "azure-bgp-oscillation-route-leak" and variant == "missing_solutions":
            del data["solution_results"]
            reason = "Omit evaluations of every supplied possible solution"
        elif task == "azure-bgp-oscillation-route-leak":
            data["route_leaks"][0]["leaker_as"] = 1
            data["route_leaks"][0]["source_as"] = 2
            data["route_leaks"][0]["destination_as"] = 3
            reason = "Replace route-leak AS identities by 1,2,3, absent from the topology"
        else:
            raise ValueError(task)
        save(path, data)
        return reason
    if path.suffix == ".txt":
        value = float(path.read_text().strip())
        if variant == "equivalent":
            text = "2.3e1" if task == "financial-modeling-qa" else path.read_text().strip() + "\n"
            reason = "Same numeric value in scientific notation" if task == "financial-modeling-qa" else "Final newline only"
        else:
            text = str(value + 1)
            reason = "Add one to the required numeric answer"
        path.write_text(text)
        return reason
    import openpyxl
    from openpyxl.styles import Font
    wb = openpyxl.load_workbook(path)
    if variant == "equivalent":
        sheet = wb["results"] if task == "jpg-ocr-stat" else wb[wb.sheetnames[0]]
        sheet["A1"].font = Font(name="Arial", size=12, bold=True)
        reason = "Font only; no task requirement fixes font and cell contents remain identical"
    elif task == "xlsx-recover-data":
        wb["Budget by Directorate"]["F8"] = 0
        reason = "Replace recovered FY2019 SpaceOps budget by zero"
    elif task == "jpg-ocr-stat":
        wb["results"]["A2"] = "not-a-source-receipt.jpg"
        reason = "First receipt filename is absent from input images"
    elif task == "sales-pivot-analysis":
        ws = wb["SourceData"]
        headers = {cell.value: cell.column for cell in ws[1]}
        for row in range(2, ws.max_row + 1):
            ws.cell(row, headers["EARNERS"], 0)
            ws.cell(row, headers["Total"], 0)
        reason = "Set every source EARNERS and derived Total to zero; original positive input values are not preserved"
    else:
        raise ValueError(task)
    wb.save(path)
    return reason


def main():
    if (ROOT / "summary.json").exists():
        raise RuntimeError("Audit already finished; preserving results")
    sample = json.loads((ROOT / "sample-frozen.json").read_text())
    statuses = []
    versions = {}
    from importlib.metadata import version, PackageNotFoundError
    for name in ["pytest", "openpyxl", "numpy", "pandas", "pdfplumber", "rapidfuzz", "statsmodels", "xlrd", "geopandas", "shapely", "pyproj"]:
        try:
            versions[name] = version(name)
        except PackageNotFoundError:
            versions[name] = None
    save(ROOT / "execution-environment.json", {"python": sys.version, "executable": sys.executable,
                                               "packages": versions, "original_docker_images": False,
                                               "new_model_calls": 0})
    for family, tasks in sample["selected"].items():
        for task in tasks:
            record = {"task": task, "family": family, "cases": []}
            if task == "sec-financial-report":
                record.update(status="resource_blocked", reason="Two 13F input ZIPs exceed the frozen 30 MB per-file limit; no replacement")
            elif task == "flood-risk-analysis":
                record.update(status="missing_reference_assets", reason="Official oracle requires flood_thresholds.json and usgs_gage_daily_max.json, neither present in frozen tree")
            else:
                runtime = prepare_runtime(task)
                generation = make_baseline(task, runtime)
                record["generation"] = generation
                output = runtime / OUTPUTS[task]
                if generation["returncode"] or not output.exists():
                    record["status"] = "reference_generation_failed"
                else:
                    native = launch("native", task, runtime)
                    record["cases"].append({"variant": "baseline", "output_sha256": digest(output), "native": native})
                    if not native.get("native_accepts"):
                        record["status"] = "reference_not_accepted"
                    else:
                        record["status"] = "probes_executed"
                        variants = ["incorrect", "equivalent"]
                        if task == "azure-bgp-oscillation-route-leak":
                            variants.append("missing_solutions")
                        for variant in variants:
                            case_dir = runtime.parent / variant
                            shutil.copytree(runtime, case_dir, ignore=shutil.ignore_patterns("*.log", "native-tests.json"))
                            path = case_dir / OUTPUTS[task]
                            description = mutate(task, path, variant)
                            result = launch("native", task, case_dir)
                            record["cases"].append({"variant": variant, "modification": description,
                                                    "output_sha256": digest(path), "native": result})
            statuses.append(record)
            save(ROOT / "batch-status.json", statuses)
            print(json.dumps({"task": task, "status": record["status"],
                              "native": {c["variant"]: c["native"].get("native_accepts") for c in record["cases"]}}, ensure_ascii=False), flush=True)
    summary = {"selected_tasks": 12, "task_results": statuses,
               "new_model_calls": 0,
               "limitation": "Mechanical probe outcomes; independent semantic verification and interpretation are recorded separately"}
    save(ROOT / "summary.json", summary)
    save(ROOT / "source-integrity.json", {"sample_sha256": digest(ROOT / "sample-frozen.json"),
         "verifier_sha256": {r["task"]: digest(SOURCE / r["task"] / "verifier/test_outputs.py") for r in statuses},
         "script_sha256": digest(Path(__file__).resolve())})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", choices=["native", "oracle"])
    parser.add_argument("--task")
    parser.add_argument("--runtime", type=Path)
    parser.add_argument("--result", type=Path)
    args = parser.parse_args()
    if args.worker:
        raise SystemExit(worker(args.worker, args.task, args.runtime, args.result))
    main()
