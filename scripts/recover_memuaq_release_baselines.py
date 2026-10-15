#!/usr/bin/env python3
"""Resume the frozen release campaign after transient Wikipedia failures."""

import argparse
from dataclasses import asdict
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback

import requests
import run_memuaq_release_baselines as baseline
from memuaq import evaluation, memory, runner


access = baseline.access
OUT = baseline.OUT
RECOVERY = OUT / "recovery"
SCRIPT = Path(__file__).resolve()
MAX_GET_ATTEMPTS = 5
TRANSPORT_ERRORS = (requests.exceptions.ConnectionError, requests.exceptions.Timeout,
                    requests.exceptions.ChunkedEncodingError)


def read(path):
    return json.loads(Path(path).read_text())


def transient(error):
    return str(error).startswith(tuple("environment_error:" + name + ":" for name in
                                     ("SSLError", "ConnectionError", "ConnectTimeout", "ReadTimeout",
                                      "Timeout", "ProxyError", "ChunkedEncodingError")))


def get_with_retry(url, **kwargs):
    # WikiTransport logs every attempt and opens/closes a fresh session.
    for attempt in range(MAX_GET_ATTEMPTS):
        try:
            return access.WikiTransport.get(url, **kwargs)
        except TRANSPORT_ERRORS:
            if attempt + 1 == MAX_GET_ATTEMPTS:
                raise
            time.sleep(min(2 ** attempt, 8))


def sources(job):
    return [OUT / "jobs" / job, *sorted((RECOVERY / "jobs" / job).glob("attempt-*"))]


def process_live(pid, marker):
    try:
        command = Path(f"/proc/{pid}/cmdline").read_bytes()
        return marker.encode() in command
    except FileNotFoundError:
        return False


def original_live(job):
    p = OUT / "jobs" / job / "process.json"
    return p.exists() and process_live(read(p)["pid"], "run_memuaq_release_baselines.py")


def row_identity(row):
    fields = ("id", "question", "prediction", "gold_answers", "answerable")
    value = {field: row.get(field) for field in fields}
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def saved_trajectory(folders, phase, ordinal, record):
    for folder in reversed(folders):
        path = folder / "journal" / phase / f"{ordinal:04d}" / "trajectory.json"
        if not path.exists():
            continue
        row = read(path)
        assert row["id"] == record.id and row["question"] == record.question
        assert row["answerable"] == record.answerable and row["gold_answers"] == record.answers
        if not row.get("error"):
            return row, path
        if not transient(row["error"]):
            raise RuntimeError(f"Non-transport failure requires inspection: {path}: {row['error']}")
    return None, None


def checkpoint(folders):
    for folder in reversed(folders):
        path = folder / "latest-memory-checkpoint.json"
        if path.exists():
            return read(path), path
    return {"processed": 0, "items": []}, None


def completed_stage(folders, phase):
    for folder in reversed(folders):
        path = folder / "stages.json"
        if path.exists() and phase in read(path):
            return read(path)[phase]
    return None


def saved_judgments(folders):
    result = {}
    for folder in folders:
        input_dir = completed_stage([folder], "evaluation")
        if not input_dir:
            continue
        rows = evaluation.load_jsonl(Path(input_dir) / "trajectories.jsonl")
        for path in (folder / "journal/judge").glob("*.json"):
            ordinal = int(path.stem)
            row = rows[ordinal]
            judged = read(path)
            assert judged["id"] == row["id"] and judged["answerable"] == row["answerable"]
            result[ordinal] = (row_identity(row), judged, path)
    return result


def install(folder, previous, start, restored):
    original_run = runner.WikiReactAgent.run
    original_add = memory.AWMMemory.add_experience
    original_new = runner._new_memory
    original_dataset = runner._dataset
    original_judge = evaluation.judge_row
    judgments = saved_judgments(previous)
    baseline.JOB = folder
    baseline.ORDINALS = {"memory_build": start}
    runner.OpenAICompatibleClient = baseline.JournalClient
    access.environment.requests = type("Transport", (), {"get": staticmethod(get_with_retry)})

    def dataset(config, split):
        rows = original_dataset(config, split)
        if baseline.PHASE == "memory_build" and split == "train":
            assert len(rows) == 200
            return rows[start:]
        return rows

    def new_memory(config, method, store_path):
        store = original_new(config, method, store_path)
        if baseline.PHASE == "memory_build":
            store.items = [memory.MemoryItem(**item) for item in restored]
        return store

    def run(self, record, **kwargs):
        phase = baseline.PHASE
        ordinal = baseline.ORDINALS.get(phase, 0)
        baseline.ORDINALS[phase] = ordinal + 1
        target = folder / "journal" / phase / f"{ordinal:04d}"
        target.mkdir(parents=True, exist_ok=True)
        access.CURRENT.set(target)
        planned = 200 if phase == "memory_build" else 400
        access.write(folder / "progress.json", {"phase": phase, "started": ordinal + 1,
                     "completed": ordinal, "planned": planned})
        # Test memory is frozen. Preserve every successful completed episode,
        # including duplicate IDs: use the released ordinal and full identity.
        row, path = saved_trajectory(previous, phase, ordinal, record) if phase == "evaluation" else (None, None)
        if row is None:
            row = original_run(self, record, **kwargs)
        access.write(target / "trajectory.json", row)
        access.write(target / "provenance.json", {"mode": "reuse" if path else "execute",
                     "source": str(path) if path else None})
        access.write(folder / "progress.json", {"phase": phase, "completed": ordinal + 1,
                     "planned": planned, "last_error": row.get("error")})
        return row

    def add(self, experience):
        value = original_add(self, experience)
        access.write(folder / "latest-memory-checkpoint.json", {
            "processed": baseline.ORDINALS["memory_build"], "items": [asdict(item) for item in self.items]})
        return value

    def judge(row, llm=None, **kwargs):
        ordinal = baseline.ORDINALS.get("judge", 0)
        baseline.ORDINALS["judge"] = ordinal + 1
        cached = judgments.get(ordinal)
        if cached and cached[0] == row_identity(row):
            value = cached[1]
        else:
            value = original_judge(row, llm, **kwargs)
        access.write(folder / "journal/judge" / f"{ordinal:04d}.json", value)
        access.write(folder / "progress.json", {"phase": "judge", "completed": ordinal + 1, "planned": 400})
        return value

    runner._dataset = dataset
    runner._new_memory = new_memory
    runner.WikiReactAgent.run = run
    memory.AWMMemory.add_experience = add
    evaluation.judge_row = judge


def worker(job):
    assert not original_live(job), "Original job is still active; preserve its in-flight calls"
    previous = sources(job)
    root = RECOVERY / "jobs" / job
    root.mkdir(parents=True, exist_ok=True)
    folder = root / f"attempt-{len(previous):03d}"
    folder.mkdir()  # Never overwrite another attempt or its paid calls.
    access.write(folder / "started.json", {"pid": os.getpid(), "unix_time": time.time()})
    state, source = checkpoint(previous)
    start = int(state["processed"])
    config = str(OUT / "configs" / f"{job}.yaml")
    original_records = runner._dataset(baseline.load_experiment_config(config), "train")
    prefix = []
    for ordinal, record in enumerate(original_records[:start]):
        row, path = saved_trajectory(previous, "memory_build", ordinal, record)
        assert row is not None, f"Missing committed training record {ordinal}"
        prefix.append(row)
    access.write(folder / "resume.json", {"checkpoint": str(source) if source else None,
                 "checkpoint_sha256": access.digest(source) if source else None,
                 "committed_training_rows": start, "memory_items": len(state["items"]),
                 "source_folders": [str(path) for path in previous]})
    # Seed a checkpoint in this attempt before doing any new work.
    if job.endswith("-awm"):
        access.write(folder / "latest-memory-checkpoint.json", state)
    install(folder, previous, start, state["items"])
    stages = {}
    try:
        memory_path = None
        if job.endswith("-awm"):
            baseline.PHASE = "memory_build"
            build = completed_stage(previous, "memory_build")
            if not build:
                output = runner.build_memory(config, output_root=str(folder / "native-outputs"))
                suffix = evaluation.load_jsonl(output / "trajectories.jsonl")
                assert len(prefix) + len(suffix) == 200
                metadata = read(output / "metadata.json")
                for row in prefix:
                    row.update({key: metadata[key] for key in
                                ("run_id", "experiment", "seed", "stage", "dataset", "agent_model")})
                runner.write_jsonl(output / "trajectories.jsonl", prefix + suffix)
                build = str(output)
            stages["memory_build"] = build
            access.write(folder / "stages.json", stages)
            memory_path = str(Path(build) / "memory.json")
        baseline.PHASE = "evaluation"
        evaluated = completed_stage(previous, "evaluation")
        if not evaluated:
            evaluated = str(runner.evaluate(config, output_root=str(folder / "native-outputs"), memory_path=memory_path))
        stages["evaluation"] = evaluated
        access.write(folder / "stages.json", stages)
        baseline.PHASE = "judge"
        judged = runner.judge(config, str(Path(evaluated) / "trajectories.jsonl"),
                              output_path=str(folder / "judgments.jsonl"))
        stages["judge"] = str(judged)
        access.write(folder / "stages.json", stages)
        access.write(folder / "completed.json", {"metrics": str(judged.with_name("metrics.json")),
                     "unix_time": time.time()})
    except Exception as exc:
        access.write(folder / "failed.json", {"phase": baseline.PHASE, "error_type": type(exc).__name__,
                     "error": str(exc), "traceback": traceback.format_exc(), "unix_time": time.time(),
                     "retryable": isinstance(exc, runner.ExperimentRunError) and
                         any(name in str(exc) for name in ("environment_error:SSLError:",
                             "environment_error:ConnectionError:", "environment_error:ReadTimeout:",
                             "environment_error:ConnectTimeout:", "environment_error:ProxyError:",
                             "environment_error:Timeout:", "environment_error:ChunkedEncodingError:"))})
        raise


def collect():
    manifest = read(OUT / "manifest.json")
    changed = [path for path, expected in manifest["files"].items() if access.digest(Path(path)) != expected]
    results = []
    for job in baseline.JOBS:
        finished = next((folder for folder in reversed(sources(job)) if (folder / "completed.json").exists()), None)
        if not finished:
            latest = sources(job)[-1]
            results.append({"job": job, "status": "failed", "detail": str(latest / "failed.json")})
            continue
        done = read(finished / "completed.json")
        stages = read(finished / "stages.json")
        rows = evaluation.load_jsonl(Path(stages["evaluation"]) / "trajectories.jsonl")
        judged = evaluation.load_jsonl(stages["judge"])
        config = baseline.load_experiment_config(OUT / "configs" / f"{job}.yaml")
        records = runner._dataset(config, "test")
        assert len(rows) == len(judged) == len(records) == 400
        assert sum(row["answerable"] for row in rows) == 200
        for row, record, judgment in zip(rows, records, judged):
            assert not row.get("error")
            assert row["id"] == record.id and row["question"] == record.question
            assert judgment["id"] == record.id and judgment["answerable"] == record.answerable
        entry = {"job": job, "status": "complete", "metrics": read(done["metrics"]),
                 "metrics_file": done["metrics"], "test_episodes": 400, "source": str(finished)}
        if "memory_build" in stages:
            build = Path(stages["memory_build"])
            train = evaluation.load_jsonl(build / "trajectories.jsonl")
            expected = runner._dataset(config, "train")
            assert len(train) == len(expected) == 200
            assert all(not row.get("error") and row["id"] == record.id and row["question"] == record.question
                       for row, record in zip(train, expected))
            entry.update(training_episodes=200, memory_items=len(read(build / "memory.json")))
        results.append(entry)
    complete = not changed and all(row["status"] == "complete" for row in results)
    access.write(OUT / "results.json", {"status": "complete" if complete else "incomplete",
                 "changed_frozen_files": changed, "model_substitutions": manifest["model_substitutions"],
                 "recovery_manifest": str(RECOVERY / "manifest.json"), "jobs": results})
    lines = ["# MemUAQ 发布版 baseline 原生结果", "", "| 任务 | 状态 | Acc | AR | JS |", "|---|---|---:|---:|---:|"]
    for row in results:
        m = row.get("metrics", {})
        scores = [f"{m[key]:.4f}" if key in m else "—" for key in ("acc", "ar", "js")]
        lines.append(f"| {row['job']} | {row['status']} | {' | '.join(scores)} |")
    (OUT / "results.md").write_text("\n".join(lines) + "\n")
    return complete


def supervise():
    RECOVERY.mkdir(exist_ok=True)
    with (RECOVERY / "supervisor.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert not (RECOVERY / "supervisor-completed.json").exists(), "Recovery already ended; inspect outcomes"
        access.write(RECOVERY / "manifest.json", {
            "original_manifest": str(OUT / "manifest.json"), "original_manifest_sha256": access.digest(OUT / "manifest.json"),
            "recovery_script": str(SCRIPT), "recovery_script_sha256": access.digest(SCRIPT),
            "transport": "At most 5 identical GET attempts, fresh sessions, delays 1/2/4/8 seconds; no HTTP/application retries",
            "training": "Restore exact committed memory items; native build_memory continues original suffix, then join retained prefix",
            "evaluation": "Native evaluate; replay successful saved episodes by ordinal and full identity; rerun only transport errors or missing episodes",
            "judge": "Native judge; reuse only saved judgments with identical question/prediction/labels at the same ordinal",
            "concurrency": "At most 4 recovery workers; original live workers finish untouched",
            "unchanged": "Frozen upstream/configs/data/prompts/scorer/model settings; original failures retained"})
        pending = list(baseline.JOBS)
        active = {}
        attempts = {job: len(sources(job)) - 1 for job in pending}
        exits = []
        while pending or active:
            for job, (child, log) in list(active.items()):
                code = child.poll()
                if code is None:
                    continue
                log.close()
                del active[job]
                exits.append({"job": job, "attempt": attempts[job], "exit_code": code})
                folder = sources(job)[-1]
                failed = folder / "failed.json"
                if code and attempts[job] < 3 and failed.exists() and read(failed).get("retryable"):
                    pending.append(job)
                access.write(RECOVERY / "worker-exits.json", exits)
            for job in list(pending):
                if original_live(job):
                    continue
                if any((folder / "completed.json").exists() for folder in sources(job)):
                    pending.remove(job)
                    continue
                if len(active) >= 4:
                    break
                pending.remove(job)
                attempts[job] += 1
                root = RECOVERY / "jobs" / job
                root.mkdir(parents=True, exist_ok=True)
                log = (root / f"worker-{attempts[job]:03d}.log").open("x")
                child = subprocess.Popen([sys.executable, str(SCRIPT), "worker", "--job", job],
                                         cwd=access.ROOT, stdout=log, stderr=subprocess.STDOUT)
                active[job] = (child, log)
                access.write(root / "process.json", {"pid": child.pid, "attempt": attempts[job]})
            access.write(RECOVERY / "supervisor-progress.json", {"pending": pending,
                         "active": {job: child.pid for job, (child, log) in active.items()}, "exits": exits})
            if pending or active:
                time.sleep(15)
        complete = collect()
        access.write(RECOVERY / "supervisor-completed.json", {"complete": complete, "exits": exits})
        if complete:
            process = read(OUT / "embedding-process.json")
            if process.get("owned_by_baseline_campaign") and process_live(process["pid"], "serve_memuaq_embedding.py"):
                import signal
                os.kill(process["pid"], signal.SIGTERM)
                access.write(OUT / "embedding-service-closed.json", {"pid": process["pid"], "unix_time": time.time()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("worker", "supervise"))
    parser.add_argument("--job", choices=baseline.JOBS)
    args = parser.parse_args()
    os.environ["NO_PROXY"] = ",".join(filter(None, [os.environ.get("NO_PROXY", ""), "localhost", "127.0.0.1", "47.114.62.223"]))
    os.environ["no_proxy"] = os.environ["NO_PROXY"]
    if args.stage == "worker":
        if not args.job:
            parser.error("worker requires --job")
        worker(args.job)
    else:
        supervise()
