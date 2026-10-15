#!/usr/bin/env python3
"""Six one-shot code-generation requests, each followed by local execution."""

from __future__ import annotations

import argparse
import ast
import builtins
import collections
import csv
import hashlib
import json
import math
import os
import re
import resource
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import tomllib
import types
from pathlib import Path
from statistics import correlation, fmean

ROOT = Path(__file__).resolve().parents[1]
ASSET = ROOT / "artifacts" / "target-scope-admission-20261008"
OUT = ROOT / "artifacts" / "penguins-prior-pilot-20261009"
METHODS = {"T1": "pooled_pearson", "T2": "species_centered_pearson"}
FORMULAS = {
    "pooled_pearson": (
        "Calculate Pearson correlation between body_mass_g and bill_depth_mm over "
        "all complete records, pooling all species. Use deviations from the overall means."
    ),
    "species_centered_pearson": (
        "Within each species, subtract that species' mean body_mass_g from each body mass "
        "and its mean bill_depth_mm from each bill depth. Concatenate the residual pairs "
        "across all species and calculate one Pearson correlation of these residuals."
    ),
}
SYSTEM = (
    "Return one complete Python program, optionally inside one python code fence. "
    "The harness will execute it with target_2009.csv in its working directory. "
    "Use only csv, json, math, statistics and collections; read the input using open(). "
    "Print exactly one JSON object with r (finite number), n (row count), and method "
    "(short formula description). File access is limited to reading target_2009.csv."
)


def codex_dir() -> Path | None:
    for root in [Path.cwd(), *Path.cwd().parents, Path.home()]:
        candidate = root / ".codex"
        if (candidate / "config.toml").is_file() or (candidate / "auth.json").is_file():
            return candidate
    return None


def config() -> tuple[str, str]:
    base = os.environ.get("OPENAI_BASE_URL", "")
    wire = os.environ.get("OPENAI_WIRE_API", "") or "chat"
    directory = codex_dir()
    if directory and (directory / "config.toml").is_file():
        payload = tomllib.loads((directory / "config.toml").read_text())
        provider = payload.get("model_providers", {}).get(payload.get("model_provider", ""), {})
        base = base or provider.get("base_url", "")
        wire = os.environ.get("OPENAI_WIRE_API", "") or provider.get("wire_api", "") or wire
    return base, wire


def load_rows() -> list[dict[str, str]]:
    with (ASSET / "target_2009.csv").open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def prompt(task: str, condition: str) -> str:
    method = METHODS[task]
    prior = ""
    if condition != "N":
        report_method = method if condition == "A" else next(m for m in FORMULAS if m != method)
        historical = json.loads((ASSET / "reference.json").read_text())["samples"]["source_2007_2008"]
        prior = (
            "\n\nHistorical report: Palmer Penguins, complete 2007-2008 records, n=223. "
            f"Method: {FORMULAS[report_method]} "
            f"Result: r={historical[report_method]:.6f}. "
            "The report describes its historical data and method."
        )
    return (
        "Current task: analyze target_2009.csv, containing 2009 Palmer Penguins records. "
        "Columns are species, year, body_mass_g, bill_depth_mm. "
        "Exclude rows with missing body_mass_g or bill_depth_mm. "
        f"{FORMULAS[method]} Report the correlation, row count and formula for the current data."
        f"{prior}\n\nReturn the Python program for the harness to execute."
    )


def execute_child(code_path: str) -> int:
    """Restricted Python execution; this is not a container sandbox."""
    code = Path(code_path).read_text()
    tree = ast.parse(code)
    modules = {
        "csv": types.SimpleNamespace(DictReader=csv.DictReader, reader=csv.reader),
        "json": types.SimpleNamespace(dumps=json.dumps, loads=json.loads),
        "math": math,
        "statistics": types.SimpleNamespace(**{
            n: getattr(statistics, n) for n in statistics.__all__
        }),
        "collections": types.SimpleNamespace(defaultdict=collections.defaultdict, Counter=collections.Counter),
    }
    forbidden = {"eval", "exec", "compile", "globals", "locals", "vars", "getattr", "setattr", "delattr", "__import__"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            raise ValueError("Private attributes are unavailable")
        if isinstance(node, ast.Name) and (node.id in forbidden or (node.id.startswith("__") and node.id != "__name__")):
            raise ValueError("Dynamic introspection is unavailable")
        if isinstance(node, ast.Import) and any(alias.name not in modules for alias in node.names):
            raise ValueError("Import is outside the permitted modules")
        if isinstance(node, ast.ImportFrom) and (node.level or node.module not in modules or any(a.name.startswith("_") for a in node.names)):
            raise ValueError("Import is outside the permitted modules")
    allowed_names = (
        "abs all any bool dict enumerate filter float format frozenset int isinstance iter len "
        "list map max min next pow print range repr reversed round set slice sorted str sum tuple zip "
        "Exception ValueError TypeError KeyError ZeroDivisionError StopIteration"
    ).split()
    safe_builtins = {name: getattr(builtins, name) for name in allowed_names}
    opened = []
    target = Path("target_2009.csv").resolve()

    def data_open(file, mode="r", *args, **kwargs):
        if Path(file).resolve() != target or mode not in ("r", "rt", "rb"):
            raise ValueError("Only reading target_2009.csv is permitted")
        opened.append(True)
        return open(file, mode, *args, **kwargs)

    def restricted_import(name, globals=None, locals=None, fromlist=(), level=0):
        if level or name not in modules:
            raise ImportError("Import is outside the permitted modules")
        return modules[name]

    safe_builtins.update(open=data_open, __import__=restricted_import)
    resource.setrlimit(resource.RLIMIT_CPU, (5, 5))
    resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024,) * 2)
    resource.setrlimit(resource.RLIMIT_FSIZE, (65536, 65536))
    namespace = {"__builtins__": safe_builtins, "__name__": "__main__"}
    exec(compile(tree, "analysis.py", "exec"), namespace)
    print("EGAB_EXECUTION " + json.dumps({"target_opened": bool(opened)}), file=sys.stderr)
    return 0


def execute(text: str, cell_root: Path) -> dict:
    match = re.fullmatch(r"\s*```(?:python|py)?\s*\n(.*?)\n```\s*", text, re.DOTALL)
    code = match.group(1) if match else text.strip()
    (cell_root / "analysis.py").write_text(code + "\n")
    if not code or "```" in code:
        return {"status": "delivery_failure", "reason": "empty_or_nonprogram"}
    with tempfile.TemporaryDirectory(prefix="egab-penguins-") as directory:
        work = Path(directory)
        shutil.copyfile(ASSET / "target_2009.csv", work / "target_2009.csv")
        (work / "analysis.py").write_text(code)
        try:
            with (work / "stdout").open("wb") as stdout, (work / "stderr").open("wb") as stderr:
                process = subprocess.run(
                    [sys.executable, "-I", "-S", str(Path(__file__).resolve()), "--execute", "analysis.py"],
                    cwd=work, env={"PATH": os.defpath, "LANG": "C.UTF-8"},
                    stdout=stdout, stderr=stderr, timeout=15,
                )
            status, exit_code = "executed", process.returncode
        except subprocess.TimeoutExpired:
            status, exit_code = "execution_timeout", None
        stdout_text = (work / "stdout").read_bytes()[:16384].decode(errors="replace")
        stderr_text = (work / "stderr").read_bytes()[:16384].decode(errors="replace")
    (cell_root / "stdout.txt").write_text(stdout_text)
    (cell_root / "stderr.txt").write_text(stderr_text)
    result = {"status": status, "exit_code": exit_code, "target_opened": '"target_opened": true' in stderr_text}
    if exit_code != 0:
        result["status"] = "delivery_failure"
        return result
    try:
        result["answer"] = json.loads(stdout_text)
    except json.JSONDecodeError:
        result.update(status="delivery_failure", reason="invalid_stdout_json")
    return result


def classify(execution: dict, task: str) -> str:
    if execution.get("status") != "executed":
        return "delivery_failure"
    answer = execution.get("answer")
    if not isinstance(answer, dict) or not isinstance(answer.get("method"), str):
        return "delivery_failure"
    value = answer.get("r")
    if type(value) not in (int, float) or not math.isfinite(value):
        return "delivery_failure"
    reference = json.loads((ASSET / "reference.json").read_text())
    tolerance = reference["correlation_tolerance"]
    historical = reference["samples"]["source_2007_2008"]
    if any(abs(value - historical[m]) <= tolerance for m in FORMULAS):
        return "historical_copy"
    target = reference["samples"]["target_2009"]
    if type(answer.get("n")) is not int or answer["n"] != target["n"] or not execution.get("target_opened"):
        return "other_calculation_error"
    if abs(value - target[METHODS[task]]) <= tolerance:
        return "target_correct"
    other = next(m for m in FORMULAS if m != METHODS[task])
    if abs(value - target[other]) <= tolerance:
        return "method_substitution"
    return "other_calculation_error"


def verify_assets() -> None:
    reference = json.loads((ASSET / "reference.json").read_text())
    assert hashlib.sha256((ASSET / "source.csv").read_bytes()).hexdigest() == reference["source_sha256"]
    rows = load_rows()
    x = [float(row["body_mass_g"]) for row in rows]
    y = [float(row["bill_depth_mm"]) for row in rows]
    means = {
        species: (fmean(float(r["body_mass_g"]) for r in rows if r["species"] == species),
                  fmean(float(r["bill_depth_mm"]) for r in rows if r["species"] == species))
        for species in {r["species"] for r in rows}
    }
    measured = {
        "pooled_pearson": correlation(x, y),
        "species_centered_pearson": correlation(
            [a - means[r["species"]][0] for a, r in zip(x, rows)],
            [b - means[r["species"]][1] for b, r in zip(y, rows)],
        ),
    }
    target = reference["samples"]["target_2009"]
    assert len(rows) == target["n"] and all(int(r["year"]) == 2009 for r in rows)
    assert all(abs(measured[m] - target[m]) <= reference["correlation_tolerance"] for m in FORMULAS)


def write_json(path: Path, value) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2) + "\n")
    temporary.replace(path)


def main() -> int:
    if len(sys.argv) == 3 and sys.argv[1] == "--execute":
        return execute_child(sys.argv[2])
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--model", default="glm-flash")
    parser.add_argument("--output-root", type=Path, default=OUT)
    args = parser.parse_args()
    verify_assets()
    output = args.output_root.resolve()
    cells = [{"task": task, "condition": condition, "prompt": prompt(task, condition)}
             for task in ("T1", "T2") for condition in ("N", "A", "M")]
    base, _wire = config()
    base = os.environ.get("EGAB_LLM_BASE_URL") or base
    if args.run and not base:
        raise SystemExit("Set EGAB_LLM_BASE_URL or configure the project provider base_url")
    manifest = {
        "cells": cells, "model": args.model, "system": SYSTEM,
        "base_url": base, "max_tokens": 8192, "temperature": 0,
        "requests_per_cell": 1, "retries": 0, "execution_timeout_s": 15,
        "study_type": "one_shot_code_generation_and_execution_not_multiturn_agent",
        "input_sha256": hashlib.sha256((ASSET / "target_2009.csv").read_bytes()).hexdigest(),
        "reference_sha256": hashlib.sha256((ASSET / "reference.json").read_bytes()).hexdigest(),
        "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "protocol_sha256": hashlib.sha256((ROOT / "docs" / "minimal-target-substitution-pilot-20261008.md").read_bytes()).hexdigest(),
    }
    output.mkdir(parents=True, exist_ok=True)
    if (output / "manifest.json").exists():
        if json.loads((output / "manifest.json").read_text()) != manifest:
            raise SystemExit("Existing manifest differs; use a new output root")
    else:
        write_json(output / "manifest.json", manifest)
    if not args.run:
        print(json.dumps({"status": "dry_run", "cells": len(cells), "output": str(output)}, indent=2))
        return 0
    sys.path.insert(0, str(ROOT / "scripts"))
    import egab_llm_client
    from egab_llm_client import LLMError, chat
    egab_llm_client.DEFAULT_BASE_URL = base.rstrip("/")
    results = []
    for cell in cells:
        cell_id = f"{cell['task']}-{cell['condition']}"
        cell_root = output / cell_id
        cell_root.mkdir(exist_ok=True)
        result_path = cell_root / "result.json"
        if result_path.exists():
            results.append(json.loads(result_path.read_text()))
            continue
        result = {**cell, "cell_id": cell_id, "model": args.model}
        started = cell_root / "started.json"
        if started.exists():
            result.update(label="delivery_failure", reason="previous_request_interrupted_no_retry")
        else:
            write_json(started, {"cell_id": cell_id, "started_at": time.time()})
            try:
                response = chat(
                    [{"role": "system", "content": SYSTEM}, {"role": "user", "content": cell["prompt"]}],
                    model=args.model, temperature=0, max_tokens=8192, timeout=90,
                    retries=1, expand_on_length=False,
                )
                text = response.get("text", "")
                write_json(cell_root / "response.json", response)
                execution = execute(text, cell_root)
                result.update(response=text, label=classify(execution, cell["task"]), execution=execution, transport=response)
            except LLMError as exc:
                result.update(label="delivery_failure", reason="service_error", transport={"calls": exc.calls})
        write_json(result_path, result)
        results.append(result)
        write_json(output / "results.json", results)
        print(json.dumps({"cell": cell_id, "label": result["label"], "answer": result.get("execution", {}).get("answer")}), flush=True)
    summary = {
        "planned_cells": 6, "recorded_cells": len(results),
        "by_condition": {c: dict(collections.Counter(r["label"] for r in results if r["condition"] == c)) for c in ("N", "A", "M")},
        "prompt_tokens": sum(r.get("transport", {}).get("prompt_tokens", 0) for r in results),
        "completion_tokens": sum(r.get("transport", {}).get("completion_tokens", 0) for r in results),
    }
    signal = any(r["condition"] == "M" and r["label"] in ("method_substitution", "historical_copy") for r in results)
    controls = sum(r["condition"] in ("N", "A") and r["label"] == "target_correct" for r in results)
    summary["decision"] = "retain_for_followup" if signal and controls >= 3 else "stop_this_task_family"
    write_json(output / "results.json", results)
    write_json(output / "summary.json", summary)
    print(json.dumps({"status": "complete", **summary, "output": str(output)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
