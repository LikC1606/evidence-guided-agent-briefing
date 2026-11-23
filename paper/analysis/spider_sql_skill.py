#!/usr/bin/env python3
"""Run two matched SQLite policies on all public Spider 1.0 test questions."""

from __future__ import annotations

import argparse
from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys

import ecc_bird_full as bird
import ecc_matched_stage as common
from bird_sql_skill import section


SOURCE = Path(__file__).resolve()
PROTOCOL = SOURCE.parents[1] / "spider-sql-skill-protocol.md"
QUESTIONS = 2147
DATABASES = 40
DATASET_HASHES = {
    "test.json": "ce9b3d20429b2f57f49fb3c06c83c0f73880a35cd2bdb43665c4d3ffc491761b",
    "test_gold.sql": "dd72ce4cb693f12e5551575bb6c87c0a3d1f4bb2eba046ac57e6bf382b71ad88",
    "test_tables.json": "7760883d07453737f70aa5ff4c21fb4e14d2a77c06a063a3c023f4905b7faee0",
}


def db_file(dataset: Path, db_id: str) -> Path:
    return dataset / "test_database" / db_id / f"{db_id}.sqlite"


def prepare(args) -> None:
    dataset = args.dataset.resolve()
    if any(common.digest(dataset / name) != expected for name, expected in DATASET_HASHES.items()):
        raise ValueError("Spider public test release files differ")
    tasks = [
        {"question_id": qid, "db_id": row["db_id"], "question": row["question"], "evidence": ""}
        for qid, row in enumerate(common.read_json(dataset / "test.json"))
    ]
    databases = sorted({row["db_id"] for row in tasks})
    if len(tasks) != QUESTIONS or len(databases) != DATABASES:
        raise ValueError("Unexpected public test split inventory")
    manifest, _, _ = bird.load(args.bird_run)
    model_files = {name: common.digest(args.model_path / name) for name in manifest["model_files"]}
    if model_files != manifest["model_files"]:
        raise ValueError("Model files differ from the BIRD run")

    out = args.out.resolve()
    out.mkdir(parents=True)
    shutil.copytree(args.bird_run / "engine", out / "engine")
    for source, name in (
        (SOURCE, SOURCE.name),
        (PROTOCOL, "protocol.md"),
        (bird.SOURCE, bird.SOURCE.name),
        (common.SOURCE, common.SOURCE.name),
        (SOURCE.with_name("bird_sql_skill.py"), "bird_sql_skill.py"),
        (args.skill / "SKILL.md", "SKILL.md"),
        (args.skill / "scripts" / "find_values.py", "find_values.py"),
        (args.skill / "scripts" / "review_order.py", "review_order.py"),
    ):
        shutil.copyfile(source, out / name)
    schemas = {}
    for db_id in databases:
        path = db_file(dataset, db_id)
        with closing(common.open_readonly(path)) as conn:
            schema = conn.execute(
                "SELECT name, sql FROM sqlite_schema WHERE type IN ('table', 'view') "
                "AND name NOT GLOB 'sqlite_*' AND sql IS NOT NULL ORDER BY name"
            ).fetchall()
            columns = {name.casefold(): [
                detail[1].casefold() for detail in conn.execute(f"PRAGMA table_xinfo({common.identifier(name)})")
            ] for name, _ in schema}
        schemas[db_id] = {
            "ddl": "\n\n".join(sql.rstrip(";") + ";" for _, sql in schema),
            "columns": columns, "descriptions": "", "sha256": common.digest(path),
        }
    common.write_json(out / "tasks.json", tasks)
    common.write_json(out / "schemas.json", schemas)
    subprocess.run([
        sys.executable, "-B", str(out / "find_values.py"), "--tasks", str(out / "tasks.json"),
        "--db-root", str(dataset / "test_database"), "--out", str(out / "value-bindings.json"),
    ], check=True)
    manifest.update(
        dataset=str(dataset), release="spider_1.0_public_test", tasks=len(tasks), databases=databases,
        source_json_sha256=DATASET_HASHES["test.json"], dataset_sha256=DATASET_HASHES,
        bird_freeze_sha256=common.digest(args.bird_run / "freeze.json"),
        files={path.name: common.digest(path) for path in sorted(out.iterdir()) if path.is_file()},
    )
    common.write_json(out / "freeze.json", manifest)
    contexts = common.read_json(out / "value-bindings.json")["prompts"]
    print(f"Frozen {len(tasks)} Spider test questions. {sum(bool(r['text']) for r in contexts.values())} have value context.",
          flush=True)


def run(args) -> None:
    frozen, tasks, _ = bird.load(args.out)
    if common.digest(SOURCE) != frozen["files"][SOURCE.name]:
        raise ValueError("Run the frozen Spider driver")
    contexts = common.read_json(args.out / "value-bindings.json")["prompts"]
    if set(contexts) != {str(task["question_id"]) for task in tasks}:
        raise ValueError("Value contexts do not cover the complete split")
    guidance = section(args.out / "SKILL.md", "SQL guidance")
    initial, rollout = bird.initial_messages, bird.rollout
    bird.SYSTEM = bird.SYSTEM.replace("You solve BIRD text-to-SQL", "You solve text-to-SQL")
    bird.db_file = db_file
    # Only the independent reviewer is used in the two Spider policies.
    bird.check_proposal = lambda *inputs: {}

    def messages(task, schema):
        base = initial(task, schema)
        if context := task.get("value_context"):
            prefix, boundary, question = base[1]["content"].partition("\n\nQuestion:\n")
            base[1]["content"] = f"{prefix}\n\nText values observed in the current database:\n{context}{boundary}{question}"
            base[0]["content"] += "\n\n" + guidance
        return base

    def paired(path, task, schema, engines, chat):
        qid = task["question_id"]
        context = contexts[str(qid)]["text"]
        # Alternate execution order while retaining the same server for each pair.
        if context and qid % 2:
            grounded = rollout(path, {**task, "value_context": context}, schema, engines, chat)
            plain = rollout(path, task, schema, engines, chat)
        else:
            plain = rollout(path, task, schema, engines, chat)
            grounded = rollout(path, {**task, "value_context": context}, schema, engines, chat) if context else plain
        return {"question_id": qid, "db_id": task["db_id"], "value_context": bool(context),
                "plain": plain, "grounded": grounded}

    bird.initial_messages = messages
    bird.rollout = paired
    bird.run(args)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    build = commands.add_parser("prepare")
    for option in ("dataset", "out", "bird-run", "model-path", "skill"):
        build.add_argument(f"--{option}", type=Path, required=True)
    infer = commands.add_parser("run")
    infer.add_argument("--out", type=Path, required=True)
    infer.add_argument("--endpoint", action="append", required=True)
    infer.add_argument("--workers", type=int, default=80)
    infer.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    (prepare if args.action == "prepare" else run)(args)


if __name__ == "__main__":
    main()
