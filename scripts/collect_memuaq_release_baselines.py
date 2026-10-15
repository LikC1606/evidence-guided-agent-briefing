#!/usr/bin/env python3
"""Wait for native baseline jobs, preserve their scores, and close owned service."""

import hashlib
import json
import os
from pathlib import Path
import signal
import time


OUT = Path(__file__).resolve().parents[1] / "artifacts/memuaq-extension-20261011/baseline-release-20261012"


def read(path):
    return json.loads(path.read_text())


def write(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)


def main():
    supervisor = read(OUT / "supervisor-process.json")
    while not (OUT / "supervisor-completed.json").exists():
        try:
            os.kill(supervisor["pid"], 0)
        except ProcessLookupError:
            write(OUT / "collection-failed.json", {"reason": "Supervisor exited without all job exit records"})
            return
        time.sleep(30)
    manifest = read(OUT / "manifest.json")
    changed = [str(path) for path, expected in manifest["files"].items()
               if hashlib.sha256(Path(path).read_bytes()).hexdigest() != expected]
    results = []
    for job in manifest["scope"]:
        folder = OUT / "jobs" / job
        if not (folder / "completed.json").exists():
            results.append({"job": job, "status": "failed", "detail": read(folder / "failed.json") if
                            (folder / "failed.json").exists() else read(folder / "exit.json")})
            continue
        completed = read(folder / "completed.json")
        metric_path = Path(completed["metrics"])
        metrics = read(metric_path)
        stages = read(folder / "stages.json")
        evaluation_rows = [json.loads(line) for line in (Path(stages["evaluation"]) / "trajectories.jsonl").read_text().splitlines() if line.strip()]
        judgments = [json.loads(line) for line in Path(stages["judge"]).read_text().splitlines() if line.strip()]
        assert len(evaluation_rows) == len(judgments) == 400
        assert sum(row["answerable"] for row in evaluation_rows) == 200
        assert not any(row.get("error") for row in evaluation_rows)
        record = {"job": job, "status": "complete", "metrics": metrics,
                  "metrics_file": str(metric_path), "test_episodes": 400}
        if "memory_build" in stages:
            build = Path(stages["memory_build"])
            train_rows = [line for line in (build / "trajectories.jsonl").read_text().splitlines() if line.strip()]
            assert len(train_rows) == 200
            record.update(training_episodes=200, memory_items=len(read(build / "memory.json")))
        results.append(record)
    write(OUT / "results.json", {"status": "complete" if not changed and all(row["status"] == "complete" for row in results) else "incomplete",
                                "changed_frozen_files": changed, "model_substitutions": manifest["model_substitutions"],
                                "jobs": results})
    text = ["# MemUAQ 发布版 baseline 原生结果", "", "模型替换见 manifest.json；分数直接来自作者的 metrics.json。", ""]
    for row in results:
        text += [f"## {row['job']}", "", f"状态：{row['status']}", ""]
        if row["status"] == "complete":
            text += ["```json", json.dumps(row["metrics"], ensure_ascii=False, indent=2), "```", ""]
    (OUT / "results.md").write_text("\n".join(text))
    process_path = OUT / "embedding-process.json"
    if process_path.exists():
        process = read(process_path)
        if process.get("owned_by_baseline_campaign"):
            try:
                command = Path(f"/proc/{process['pid']}/cmdline").read_bytes()
                if b"serve_memuaq_embedding.py" in command:
                    os.kill(process["pid"], signal.SIGTERM)
                    write(OUT / "embedding-service-closed.json", {"pid": process["pid"], "unix_time": time.time()})
            except FileNotFoundError:
                pass


if __name__ == "__main__":
    main()
