#!/usr/bin/env python3
"""Summarize exact-state AppWorld replay and reconcile historical assertion counts."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from appworld_agent_results import SPLIT_SIZES, load_split, read_json


MODELS = {"qwen": "qwen3.5-27b", "gemma": "gemma-4-31b-it"}
SCORE_FIELDS = ("success", "tests_passed", "tests")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def state_digests(path):
    files = {entry.name: digest(entry) for entry in path.iterdir() if entry.is_file()}
    if "model_hashes.json" not in files:
        raise ValueError("Missing the native final state")
    return files


def regrade(case, archive, data, *, driver=None):
    driver = (driver or archive / "driver.py").resolve()
    with TemporaryDirectory(dir=archive, prefix="regrade.") as temp:
        work = Path(temp)
        (work / "data").symlink_to(data.resolve(), target_is_directory=True)
        (work / "experiments").symlink_to((case / "experiments").resolve(), target_is_directory=True)
        subprocess.run(
            [sys.executable, str(driver), "_grade", case.name, str(work)],
            env=dict(os.environ, APPWORLD_ROOT=str(work), APPWORLD_CACHE=str(work / "cache"),
                     PYTHONHASHSEED="42"),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, timeout=120,
        )
        score = read_json(work / "score.json")
        return tuple(score[key] for key in SCORE_FIELDS)


def audit_split(archive, data, model, split, driver_digest, replay_digest, *, read_cache=False):
    path = archive / f"{model}-{split}"
    manifest = read_json(path / "run.json")
    original = Path(manifest["source"])
    original_run = read_json(original / "run.json")
    ids, _, split_digest = load_split(data / "datasets" / f"{split}.txt")
    reuse_enabled = (manifest["reuse_observed_pages"] and manifest["reuse_observed_details"]
                     if read_cache else manifest.get("reuse_rejected_writes"))
    if (manifest["task_ids"] != ids or manifest["split"] != split
            or manifest["split_sha256"] != split_digest or manifest["driver_sha256"] != driver_digest
            or manifest["audit_sha256"] != replay_digest or not reuse_enabled
            or original_run["model"] != MODELS[model] or original_run["split_sha256"] != split_digest
            or original_run["data_version"] != (data / "version.txt").read_text().strip()
            or digest(original / "results.json") != manifest["source_results_sha256"]):
        raise ValueError(f"Mismatched replay inputs for {model} {split}")
    rows, previous = (read_json(file) for file in (path / "equivalence.json", original / "results.json"))
    if any([row["task_id"] for row in records] != ids for records in (rows, previous)):
        raise ValueError(f"Incomplete replay for {model} {split}")

    counts = Counter(tasks=0, passed=0, identical_final_states=0, logical_attempts=0,
                     native_dispatches_before=0, native_dispatches_after=0, tasks_with_reuse=0,
                     avoided_dispatches=0, historical_assertion_differences=0, matched_pair_regrades=0)
    for row, saved in zip(rows, previous, strict=True):
        task = row["task_id"]
        saved_state = Path("experiments/outputs/run/tasks") / task / "dbs"
        if read_cache:
            pages, details = (row[key] for key in ("reused_observed_pages", "reused_observed_details"))
            avoided = pages + details
            counts.update(reused_observed_pages=pages, reused_observed_details=details)
        else:
            avoided = row["reused_write_rejections"]
        if (row["success"] != saved["success"] or row["model_calls"] != saved["model_calls"]
                or row["api_attempts"] != saved["api_calls"]
                or row["native_dispatches_before"] != row["native_dispatches"] + avoided
                or state_digests(original / task / saved_state) != state_digests(path / task / saved_state)):
            raise ValueError(f"Replay outcome, final state or cost accounting differs for {model} {split}")
        if differences := row.get("differences"):
            if (not read_cache and avoided) or set(differences) != {"episode_summary", "tests_passed"}:
                raise ValueError(f"Unexpected strict replay difference for {model} {split}")
            baseline, treatment = (regrade(root / task, archive, data) for root in (original, path))
            if baseline != treatment or baseline[0] != row["success"]:
                raise ValueError(f"Paired native regrade differs for {model} {split}")
            counts.update(historical_assertion_differences=1, matched_pair_regrades=1)
        counts.update(tasks=1, passed=int(row["success"]), identical_final_states=1,
                      logical_attempts=row["api_attempts"], native_dispatches_before=row["native_dispatches_before"],
                      native_dispatches_after=row["native_dispatches"], tasks_with_reuse=int(avoided > 0),
                      avoided_dispatches=avoided)
    return dict(counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("run", "data", "out"):
        parser.add_argument(f"--{field}", required=True, type=lambda raw: Path(raw).resolve())
    parser.add_argument("--read-cache", action="store_true",
                        help="Audit page and detail reads reused under the pagination receipt policy")
    args = parser.parse_args()
    driver_digest = digest(args.run / "driver.py")
    replay_digest = digest(args.run / "appworld_agent_replay.py")
    models = {
        name: {split: audit_split(args.run, args.data, name, split, driver_digest, replay_digest,
                                  read_cache=args.read_cache)
               for split in SPLIT_SIZES}
        for name in MODELS
    }
    args.out.write_text(json.dumps({
        "driver_sha256": driver_digest, "replay_sha256": replay_digest, "models": models,
    }, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
