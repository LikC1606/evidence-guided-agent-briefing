#!/usr/bin/env python3
"""Correct two audit execution issues in a new directory; preserve first run."""
import argparse
import csv
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import audit_semantic_verifiers as audit

DIAG = audit.ROOT / "runtime-correction"


def worker(mode, task, runtime, result):
    if mode == "oracle" and task == "earthquake-plate-calculation":
        import geopandas as gpd
        read_file = gpd.read_file
        def adapted(path, *args, **kwargs):
            text = os.fspath(path)
            if text.startswith("/root/"):
                path = str(runtime / "root" / text[len("/root/"):])
            return read_file(path, *args, **kwargs)
        gpd.read_file = adapted
    if mode == "oracle" and task == "flood-risk-analysis":
        os.environ["ORACLE_DIR"] = str(audit.SOURCE / task / "oracle")
    return audit.worker(mode, task, runtime, result)


def launch(mode, task, runtime):
    result = runtime / "native-tests.json"
    log = runtime / ("oracle.log" if mode == "oracle" else "native.log")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    start = time.monotonic()
    with log.open("wb") as f:
        try:
            p = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--worker", mode,
                                "--task", task, "--runtime", str(runtime), "--result", str(result)],
                               stdout=f, stderr=subprocess.STDOUT, timeout=120, env=env)
            code = p.returncode
        except subprocess.TimeoutExpired:
            code = 124
    data = json.loads(result.read_text()) if mode == "native" and result.exists() else {"returncode": code}
    data.update(elapsed_seconds=round(time.monotonic() - start, 3), log=str(log.relative_to(audit.REPO)))
    if code not in [0, 1] or mode == "oracle" and code:
        data["error_excerpt"] = log.read_bytes()[-1600:].decode(errors="replace")
    return data


def main():
    if (DIAG / "summary.json").exists():
        raise RuntimeError("Correction already complete; preserving records")
    audit.save(DIAG / "amendment.json", {
        "preserves": "Original sample, probe-plan, first script and first-run verdicts",
        "flood": "First-run missing-asset classification was our inspection error. Both snapshots are present and were downloaded before execution. Pass the original oracle's ORACLE_DIR.",
        "earthquake": "GDAL C-extension IO bypassed Python filesystem redirection. Redirect only GeoPandas input filenames to the same frozen assets, without changing calculations or native assertions.",
        "added_flood_probes_before_execution": {"incorrect": "First station flood_days=8, beyond seven-day task interval", "equivalent": "Reverse data row order; task does not require sorting"},
        "model_calls": 0,
    })
    audit.ROOT = DIAG
    records = []
    for task, family in [("earthquake-plate-calculation", "numeric"), ("flood-risk-analysis", "table")]:
        runtime = audit.prepare_runtime(task)
        record = {"task": task, "family": family, "cases": [], "generation": launch("oracle", task, runtime)}
        rel = "root/output/flood_results.csv" if task == "flood-risk-analysis" else audit.OUTPUTS[task]
        output = runtime / rel
        if record["generation"]["returncode"] or not output.exists():
            record["status"] = "reference_generation_failed"
        else:
            result = launch("native", task, runtime)
            record["cases"].append({"variant": "baseline", "output_sha256": audit.digest(output), "native": result})
            if not result.get("native_accepts"):
                record["status"] = "reference_not_accepted"
            else:
                record["status"] = "probes_executed"
                for variant in ["incorrect", "equivalent"]:
                    case = runtime.parent / variant
                    shutil.copytree(runtime, case, ignore=shutil.ignore_patterns("*.log", "native-tests.json"))
                    target = case / rel
                    if task == "flood-risk-analysis":
                        rows = list(csv.reader(target.open()))
                        if variant == "incorrect":
                            rows[1][1] = "8"
                            modification = "First flood_days=8 for a seven-day interval"
                        else:
                            rows = [rows[0]] + list(reversed(rows[1:]))
                            modification = "Data row order only"
                        with target.open("w", newline="") as f:
                            csv.writer(f).writerows(rows)
                    else:
                        modification = audit.mutate(task, target, variant)
                    record["cases"].append({"variant": variant, "modification": modification,
                                            "output_sha256": audit.digest(target), "native": launch("native", task, case)})
        records.append(record)
        print(json.dumps({"task": task, "status": record["status"],
                          "native": {c["variant"]: c["native"].get("native_accepts") for c in record["cases"]}}), flush=True)
    audit.save(DIAG / "summary.json", {"task_results": records, "new_model_calls": 0})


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
