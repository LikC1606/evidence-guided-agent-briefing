"""Record an outcome-independent train-only source/development task order."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re

SALT = "egab-procedural-development-v1-20261018"
SOURCE_FAMILIES = 3


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rank(kind: str, identifier: str) -> str:
    return hashlib.sha256(f"{SALT}:{kind}:{identifier}".encode("ascii")).hexdigest()


def prepare(train: Path, census: Path, readiness: Path) -> dict:
    tasks = train.read_text(encoding="utf-8").split()
    if len(set(tasks)) != len(tasks) or not tasks or any(
        re.fullmatch(r"[0-9a-f]{7}_[1-9][0-9]*", task) is None for task in tasks
    ):
        raise ValueError("Expected unique native AppWorld train IDs")
    previous = json.loads(census.read_text(encoding="utf-8"))
    sources = json.loads(readiness.read_text(encoding="utf-8"))
    if previous.get("schema") != "egab.appworld_existing_trajectory_census.v1" or previous.get("status") != "ok":
        raise ValueError("Expected the existing development census")
    if sources.get("schema") != "egab.appworld.readiness.v1":
        raise ValueError("Expected the original source-readiness record")
    live_groups = set(previous["summary"]["scenario_ids"])
    manual_groups = {row["task_group_id"] for row in sources["manual_sources"]}
    groups = {task.rsplit("_", 1)[0] for task in tasks}
    excluded = live_groups | manual_groups
    if not excluded <= groups:
        raise ValueError("Prior source/development family missing from train IDs")
    ordered = sorted(groups - excluded, key=lambda group: rank("family", group))
    if len(ordered) <= SOURCE_FAMILIES:
        raise ValueError("Not enough distinct families for source and development")

    def row(group: str) -> dict:
        variants = [task for task in tasks if task.rsplit("_", 1)[0] == group]
        return {"task_group_id": group, "task_id": min(variants, key=lambda task: rank("variant", task)),
                "family_rank_sha256": rank("family", group)}

    return {
        "schema": "egab.paper_pilot_task_order.v1", "date": "2026-10-18",
        "status": "sampling_order_only", "execution_ready": False,
        "salt": SALT, "algorithm": "SHA-256 of salt:kind:identifier; ascending hex order",
        "input_sha256": {"train.txt": sha(train), "census.json": sha(census), "readiness.json": sha(readiness)},
        "builder_sha256": sha(Path(__file__)),
        "universe": {"split": "train", "tasks": len(tasks), "families": len(groups),
                     "confirmation_eligible": False,
                     "instruction_exposure": "Prior public inventories exist; do not claim these instructions were unseen"},
        "excluded_previous_live_families": sorted(live_groups),
        "excluded_previous_manual_source_families": sorted(manual_groups),
        "source_order": [row(group) for group in ordered[:SOURCE_FAMILIES]],
        "development_order": [row(group) for group in ordered[SOURCE_FAMILIES:]],
        "batch_rule": "Set and record the funded prefix length and repeats before any new calls; do not reorder or replace by outcomes",
        "open_execution_fields": ["funded development prefix and repeats", "extraction/retrieval method",
                                  "model configuration", "four-arm launcher", "campaign cost/call/token/time caps"],
        "new_model_calls": 0, "new_worlds": 0, "new_scorer_calls": 0,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", type=Path, required=True)
    parser.add_argument("--census", type=Path, required=True)
    parser.add_argument("--readiness", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if not args.check and args.out.exists():
        parser.error("Output must be new; use --check for read-only verification")
    result = prepare(args.train, args.census, args.readiness)
    content = json.dumps(result, indent=2, allow_nan=False) + "\n"
    if args.check:
        if args.out.read_text(encoding="utf-8") != content:
            raise ValueError("Recorded pilot task order differs")
    else:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8") as stream:
            stream.write(content)
    print(json.dumps({"status": "ok", "source_families": len(result["source_order"]),
                      "development_families": len(result["development_order"]),
                      "execution_ready": False, "new_model_calls": 0}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
