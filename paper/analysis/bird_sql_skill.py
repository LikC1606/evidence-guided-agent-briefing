#!/usr/bin/env python3
"""Evaluate an installed SQLite skill using the frozen BIRD rollout runner."""

from __future__ import annotations

import argparse
from itertools import chain
from pathlib import Path
import shutil

import ecc_bird_full as bird
import ecc_matched_stage as common


SOURCE = Path(__file__).resolve()
PROTOCOL = SOURCE.parents[1] / "bird-sql-skill-protocol.md"
DRIVER = SOURCE.name
SKILL = "SKILL.md"
REPLAY = "review-replay.json"
COMPACT = "compact-schemas.json"


def section(source: Path, heading: str) -> str:
    _, marker, text = source.read_text(encoding="utf-8").partition(f"\n## {heading}\n")
    if not marker:
        raise ValueError(f"Missing {heading} in {source}")
    return text.split("\n## ", 1)[0].strip()


def freeze_replay(source: Path, out: Path, frozen: dict) -> None:
    source = source.resolve()
    previous, tasks, _ = bird.load(source)
    if (previous["baseline_freeze_sha256"] != frozen["baseline_freeze_sha256"]
            or any(previous["files"].get(name) != frozen["files"].get(name)
                   for name in ("value-bindings.json", "examples.json", COMPACT))
            or section(out / SKILL, "SQL guidance") != section(source / SKILL, "SQL guidance")):
        raise ValueError("Review replay requires the same generation prompts as the original run")
    summary = common.read_json(source / "bird-ex-summary.json")
    scores_path = source / "bird-ex-scored.json"
    identity = common.digest(source / "freeze.json")
    if (not summary["complete"] or summary["scored_rows_sha256"] != common.digest(scores_path)
            or summary["rollout_freeze_sha256"] != identity):
        raise ValueError("Review replay requires a complete evaluated source run")
    receipts = {str(row["question_id"]): row["receipt_sha256"] for row in common.read_json(scores_path)}
    if receipts.keys() != {str(task["question_id"]) for task in tasks}:
        raise ValueError("Review replay must cover the complete benchmark")
    common.write_json(out / REPLAY, {"path": str(source), "freeze_sha256": identity, "receipts": receipts})
    frozen["files"][REPLAY] = common.digest(out / REPLAY)


def replay_review(out: Path) -> None:
    replay = common.read_json(out / REPLAY)
    source = Path(replay["path"])
    if common.digest(source / "freeze.json") != replay["freeze_sha256"]:
        raise ValueError(f"Review replay source changed: {source}")
    review_guidance = section(out / SKILL, "Review guidance")
    bird.PROBE_REVIEW += "\n\n" + review_guidance
    rollout = bird.rollout

    def with_replay(path, task, schema, engines, chat):
        qid = str(task["question_id"])
        receipt = source / "rows" / f"{qid}.json"
        if common.digest(receipt) != replay["receipts"][qid]:
            raise ValueError(f"Review replay receipt changed: {receipt}")
        old = common.read_json(receipt)
        replayed = iter(chain(old["shared_trace"],
                              old["continuations"].get(bird.GENERIC, ()),
                              old["continuations"].get(bird.TARGETED, ())))

        def respond(messages):
            event = next(replayed, None)
            if event is None:
                return chat(messages)
            return event["reply"], event["usage"], event["finish"]

        row = rollout(path, task, schema, engines, respond)
        if (row["shared_trace"] != old["shared_trace"]
                or row["rule_messages"] != old["rule_messages"]
                or any(row["continuations"].get(arm) != old["continuations"].get(arm)
                       for arm in (bird.GENERIC, bird.TARGETED))):
            raise ValueError(f"Replayed SQL receipts differed for question {qid}")
        return row

    bird.rollout = with_replay


def prepare(args) -> None:
    baseline = args.baseline.resolve()
    frozen, _, _ = bird.load(baseline)
    for filename, expected in frozen["model_files"].items():
        if common.digest(args.model_path / filename) != expected:
            raise ValueError(f"Model file differs from baseline: {filename}")
    out = args.out.resolve()
    out.mkdir(parents=True)
    for filename in frozen["files"]:
        if filename != "protocol.md":
            shutil.copyfile(baseline / filename, out / filename)
    shutil.copytree(baseline / "engine", out / "engine")
    shutil.copyfile(args.skill, out / SKILL)
    shutil.copyfile(SOURCE, out / DRIVER)
    shutil.copyfile(PROTOCOL, out / "protocol.md")
    frozen["files"].update({filename: common.digest(out / filename)
                            for filename in (SKILL, DRIVER, "protocol.md")})
    for source, filename in ((args.examples, "examples.json"), (args.value_bindings, "value-bindings.json"),
                             (args.compact_schema, COMPACT)):
        if source is not None:
            shutil.copyfile(source, out / filename)
            frozen["files"][filename] = common.digest(out / filename)
    frozen["baseline_freeze_sha256"] = common.digest(baseline / "freeze.json")
    if args.review_from is not None:
        freeze_replay(args.review_from, out, frozen)
    common.write_json(out / "freeze.json", frozen)
    print(f"Frozen {frozen['tasks']} BIRD questions with skill {frozen['files'][SKILL]}", flush=True)


def run(args) -> None:
    out = args.out.resolve()
    frozen, tasks, _ = bird.load(out)
    if common.digest(SOURCE) != frozen["files"][DRIVER]:
        raise ValueError("Skill driver differs from frozen copy")
    frontmatter, marker, body = (out / SKILL).read_text(encoding="utf-8").partition("\n---\n")
    if not marker or not frontmatter.startswith("---\n") or not body.strip():
        raise ValueError("Expected frontmatter and instructions in the skill")
    if COMPACT in frozen["files"]:
        compact = common.read_json(out / COMPACT)
        if compact.keys() != set(frozen["databases"]):
            raise ValueError("Compact schema must cover every database")
        original_messages = bird.initial_messages

        def with_compact_schema(task, schema):
            return original_messages(task, compact[task["db_id"]])

        bird.initial_messages = with_compact_schema
    input_files = {
        "examples.json": "Worked examples from other databases:",
        "value-bindings.json": "Text values observed in the current database:",
    }
    context_file = next((filename for filename in input_files if filename in frozen["files"]), None)
    if context_file is not None:
        contexts = common.read_json(out / context_file)["prompts"]
        if contexts.keys() != {str(task["question_id"]) for task in tasks}:
            raise ValueError("Retrieved context must cover the complete benchmark")
        base_prompt = bird.initial_messages
        guidance = section(out / SKILL, "SQL guidance")

        def with_context(task, schema):
            messages = base_prompt(task, schema)
            context = contexts[str(task["question_id"])]["text"]
            if not context and context_file == "value-bindings.json":
                return messages
            schema_text, divider, question = messages[1]["content"].partition("\n\nQuestion:\n")
            messages[1]["content"] = (
                f"{schema_text}\n\n{input_files[context_file]}\n{context}{divider}{question}"
            )
            messages[0]["content"] += "\n\n" + guidance
            return messages

        bird.initial_messages = with_context
    else:
        bird.SYSTEM += "\n\n" + body.strip()
    if REPLAY in frozen["files"]:
        replay_review(out)
    bird.run(args)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    build = commands.add_parser("prepare")
    for option in ("baseline", "skill", "model-path", "out"):
        build.add_argument(f"--{option}", type=Path, required=True)
    retrieved = build.add_mutually_exclusive_group()
    retrieved.add_argument("--examples", type=Path)
    retrieved.add_argument("--value-bindings", type=Path)
    build.add_argument("--compact-schema", type=Path)
    build.add_argument("--review-from", type=Path,
                       help="Replay the given run's proposals and apply the skill's review guidance")
    rollout = commands.add_parser("run")
    rollout.add_argument("--out", type=Path, required=True)
    rollout.add_argument("--endpoint", action="append", required=True)
    rollout.add_argument("--workers", type=int, default=80)
    rollout.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    (prepare if args.action == "prepare" else run)(args)


if __name__ == "__main__":
    main()
