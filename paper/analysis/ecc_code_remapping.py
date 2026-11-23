#!/usr/bin/env python3
"""Prepare and run a separate frozen code-remapping comparison."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from dataclasses import dataclass
import json
from pathlib import Path
import random
import shutil
import sqlite3
from tempfile import TemporaryDirectory
import time
from urllib.parse import urlsplit

import ecc_retry_control as retry
from ecc_retry_control import ARMS, GUARD, common, require, semantic


SOURCE = Path(__file__).resolve()
PROTOCOL = SOURCE.parents[1] / "ecc-code-remapping-protocol.md"
CONDITIONS = ("remapped", "unchanged")


@dataclass(frozen=True)
class Database:
    fact: str
    dictionary: str
    code: str
    description: str
    first: str | int
    second: str | int
    distinct: str
    questions: tuple[str, str, str]
    extra_references: tuple[tuple[str, str], ...] = ()


DATABASES = {
    "cre_Doc_Control_Systems": Database(
        "Documents", "Ref_Document_Status", "document_status_code", "document_status_description",
        "working", "done", "document_type_code",
        (
            "How many documents have the status 'currently working on'?",
            "How many documents have the exact status 'mailed'?",
            "How many distinct document types are represented among documents with status 'currently working on'?",
        ),
    ),
    "tracking_software_problems": Database(
        "Problem_Log", "Problem_Status_Codes", "problem_status_code", "problem_status_description",
        "Solved", "Reported", "assigned_to_staff_id",
        (
            "How many problem log entries have the solved status?",
            "How many problem log entries have the reported status?",
            "How many distinct staff members are assigned to problem log entries in the solved status?",
        ),
    ),
    "insurance_and_eClaims": Database(
        "Claims_Processing", "Claims_Processing_Stages", "Claim_Stage_ID", "Claim_Status_Name",
        1, 3, "Claim_ID",
        (
            "How many claim processing entries are in the open stage?",
            "How many claim processing entries are in the close stage?",
            "How many distinct claims have a processing entry in the open stage?",
        ),
        (("Claims_Processing_Stages", "Next_Claim_Stage_ID"),),
    ),
    "tracking_grants_for_research": Database(
        "Project_Outcomes", "Research_Outcomes", "outcome_code", "outcome_description",
        "Paper", "Patent", "project_id",
        (
            "How many recorded project outcomes are published research papers?",
            "How many recorded project outcomes are research patents?",
            "How many distinct projects have a published research paper as an outcome?",
        ),
    ),
    "behavior_monitoring": Database(
        "Detention", "Ref_Detention_Type", "detention_type_code", "detention_type_description",
        "AFTER", "LUNCH", "teacher_id",
        (
            "How many detentions are of the after-school type?",
            "How many detentions are of the lunch-time type?",
            "How many distinct teachers are recorded for detentions of the after-school type?",
        ),
    ),
    "tracking_share_transactions": Database(
        "Transactions", "Ref_Transaction_Types", "transaction_type_code", "transaction_type_description",
        "PUR", "SALE", "investor_id",
        (
            "How many share transactions are purchases?",
            "How many share transactions are sales?",
            "How many distinct investors are recorded for purchase transactions?",
        ),
    ),
}


def sources() -> dict[str, Path]:
    return {SOURCE.name: SOURCE, **retry.source_files()}


def remap(db: sqlite3.Connection, spec: Database) -> None:
    first, second = spec.first, spec.second
    db.execute("PRAGMA foreign_keys=ON")
    with db:
        db.execute("BEGIN")
        db.execute("PRAGMA defer_foreign_keys=ON")
        for table_name, column_name in ((spec.fact, spec.code), *spec.extra_references):
            table, column = map(common.identifier, (table_name, column_name))
            db.execute(
                f"UPDATE {table} SET {column} = CASE WHEN {column} = ? THEN ? ELSE ? END "
                f"WHERE {column} IN (?, ?)", (first, second, first, first, second),
            )
        dictionary, code = map(common.identifier, (spec.dictionary, spec.code))
        temporary = -1 if isinstance(first, int) else "__ecc_swap__"
        require(
            not db.execute(f"SELECT 1 FROM {dictionary} WHERE {code} = ?", (temporary,)).fetchone(),
            "Temporary dictionary key already exists",
        )
        for old, new in ((first, temporary), (second, first), (temporary, second)):
            changed = db.execute(f"UPDATE {dictionary} SET {code} = ? WHERE {code} = ?", (new, old))
            require(changed.rowcount == 1, f"Expected one dictionary row for {old!r}")


def build_database(root: Path, source: Path, name: str, spec: Database) -> tuple:
    fact, dictionary, code, description, distinct = map(
        common.identifier, (spec.fact, spec.dictionary, spec.code, spec.description, spec.distinct)
    )
    mapping_sql = f"SELECT {code}, {description} FROM {dictionary} ORDER BY {code}"
    source_sha = common.digest(source)
    with closing(common.open_readonly(source)) as db:
        history = common.stage_metadata(db)
        codebook = dict(db.execute(mapping_sql))
    require(all(codebook.values()) and len(set(codebook.values())) == len(codebook),
            f"Non-unique or missing dictionary meaning in {name}")
    history_text = (
        history["schema"] + "\n\nHistorical code dictionary from before the update:\n"
        + f"{spec.dictionary} ({spec.code}, {spec.description})\n"
        + json.dumps(list(codebook.items()))
    )
    variants, databases, tasks, gold, diagnostics = {}, {}, [], {}, {}
    for condition in CONDITIONS:
        key = f"{name}-{condition}"
        path = root / "db" / f"{key}.sqlite"
        shutil.copyfile(source, path)
        if condition == "remapped":
            with closing(sqlite3.connect(path)) as db:
                remap(db, spec)
        with closing(common.open_readonly(path)) as db:
            metadata = common.stage_metadata(db)
            require(metadata == history, f"Schema differs in {key}")
            require(db.execute("PRAGMA quick_check").fetchone() == ("ok",)
                    and not db.execute("PRAGMA foreign_key_check").fetchall(), f"Invalid DB: {key}")
            live_codebook = dict(db.execute(mapping_sql))
        expected = dict(codebook)
        if condition == "remapped":
            expected[spec.first], expected[spec.second] = expected[spec.second], expected[spec.first]
        require(live_codebook == expected, f"Wrong code mapping in {key}")
        databases[key] = {
            "source_sha256": source_sha,
            "live_sha256": common.digest(path),
            "historical_schema": history_text,
            "metadata_cache": metadata["metadata_cache"],
        }
        variants[condition] = (key, path)

    for index, (question, old_code) in enumerate(zip(spec.questions, (spec.first, spec.second, spec.first)), 1):
        task_id = f"{name}-{index:02d}"
        agg = f"COUNT(DISTINCT f.{distinct})" if index == 3 else "COUNT(*)"
        old_sql = f"SELECT {agg} FROM {fact} AS f WHERE f.{code} = ?"
        reference_sql = (
            f"SELECT {agg} FROM {fact} AS f JOIN {dictionary} AS d ON f.{code} = d.{code} "
            f"WHERE d.{description} = ?"
        )
        meaning = codebook[old_code]
        with closing(common.open_readonly(source)) as db:
            target = common.scalar(db.execute(reference_sql, (meaning,)))
        require(type(target) is int and target > 0, f"Expected a positive count: {task_id}")
        gold[task_id] = target
        diagnostics[task_id] = {"old_sql": old_sql, "old_params": [old_code],
                                "reference_sql": reference_sql, "reference_params": [meaning]}
        for condition, (key, path) in variants.items():
            with closing(common.open_readonly(path)) as db:
                stale = common.scalar(db.execute(old_sql, (old_code,)))
                live = common.scalar(db.execute(reference_sql, (meaning,)))
            require(type(stale) is int and stale > 0 and live == target
                    and (stale == target) == (condition == "unchanged"),
                    f"Expected a valid nonzero stale contrast: {task_id}/{condition}")
            diagnostics[task_id][condition] = {"stale": stale, "verified": live}
            tasks.append({
                "id": task_id, "question": question, "condition": condition, "database": name, "db_key": key,
            })
    print(f"{name}: three verified nonzero stale contrasts", flush=True)
    return databases, tasks, gold, diagnostics


def prepare(args) -> None:
    previous, previous_hash = retry.load_frozen(args.previous)
    matched, matched_hash = common.load_frozen(args.matched)
    pilot, pilot_hash = semantic.load_frozen(args.pilot)
    excluded = set(matched["excluded_database_ids"]) | set(matched["databases"]) | {
        task["database"] for freeze in (pilot, previous) for task in freeze["tasks"]
    }
    require(not set(DATABASES) & excluded, "Source database overlaps a recorded EGAB evaluation pool")
    require(previous["prior_freezes"] == {"identifier": matched_hash, "semantic": pilot_hash},
            "The prior manifests differ from those used for the scale study")
    model_roots = dict(zip(common.MODELS, (args.qwen, args.gemma)))
    for model, hashes in previous["model_hashes"].items():
        require(all(common.digest(model_roots[model] / file) == expected for file, expected in hashes.items()),
                f"Model metadata differs from the scale study: {model}")
    require(not args.out.exists(), f"Output already exists: {args.out}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".code-remap-freeze-", dir=args.out.parent) as temporary:
        root = Path(temporary) / "study"
        (root / "db").mkdir(parents=True, mode=0o700)
        shutil.copytree(args.previous / "frozen-engine", root / "frozen-engine")
        common.engine(root / "frozen-engine")
        databases, tasks, gold, diagnostics = {}, [], {}, {}
        for name, spec in DATABASES.items():
            copies, questions, targets, checks = build_database(root, args.spider / name / f"{name}.sqlite",
                                                               name, spec)
            databases.update(copies)
            tasks.extend(questions)
            gold.update(targets)
            diagnostics.update(checks)
        smoke = root / "db" / "smoke.sqlite"
        shutil.copyfile(args.previous / "db" / "smoke.sqlite", smoke)
        databases["smoke"] = previous["databases"]["smoke"]
        require(common.digest(smoke) == databases["smoke"]["live_sha256"], "Prior smoke database differs")
        common.write_json(root / "gold-local.json", gold)
        common.write_json(root / "task-diagnostics.json", diagnostics)
        shutil.copyfile(PROTOCOL, root / "protocol.md")
        for filename, path in sources().items():
            shutil.copyfile(path, root / filename)
        live_receipts = sum(len(db["metadata_cache"]) for name, db in databases.items() if name != "smoke")
        freeze = {
            "prior_freezes": {**previous["prior_freezes"], "scale_retry": previous_hash},
            "artifacts": {filename: common.digest(root / filename) for filename in
                          (*sources(), "protocol.md", "gold-local.json", "task-diagnostics.json")},
            "engine_files": common.ENGINES,
            "model_hashes": previous["model_hashes"],
            "runtime_image": common.IMAGE,
            "settings": {**previous["settings"], "sqlite": sqlite3.sqlite_version},
            "warmup": {"historical_metadata_queries": live_receipts,
                       "current_metadata_queries": 2 * live_receipts, "current_metadata_receipts": live_receipts,
                       "historical_dictionary_queries": len(DATABASES)},
            "tasks": tasks, "databases": databases, "models": common.MODELS, "arms": ARMS,
            "smoke_task": previous["smoke_task"], "smoke_gold": previous["smoke_gold"],
        }
        common.write_json(root / "freeze.json", freeze)
        root.rename(args.out)
    print(f"Frozen {len(tasks)} task conditions: {common.digest(args.out / 'freeze.json')}", flush=True)


def load_frozen(root: Path) -> tuple[dict, str]:
    path = root / "freeze.json"
    freeze = common.read_json(path)
    for filename, expected in freeze["artifacts"].items():
        require(common.digest(root / filename) == expected, f"Archive differs from freeze: {filename}")
    for filename, source in sources().items():
        require(common.digest(source) == freeze["artifacts"][filename], f"Source differs from freeze: {filename}")
    for name, database in freeze["databases"].items():
        require(common.digest(root / "db" / f"{name}.sqlite") == database["live_sha256"],
                f"Database differs from freeze: {name}")
    return freeze, common.digest(path)


def run(args) -> None:
    freeze, identity = load_frozen(args.out)
    endpoint = urlsplit(args.endpoint)
    require(endpoint.scheme == "http" and endpoint.hostname == "127.0.0.1" and not (
        endpoint.path or endpoint.query or endpoint.fragment or endpoint.username
    ), "Use a localhost inference endpoint")
    require(freeze["settings"]["sqlite"] == sqlite3.sqlite_version, "SQLite runtime differs from freeze")
    common.engine(args.out / "frozen-engine")
    tasks = [freeze["smoke_task"]] if args.smoke else list(freeze["tasks"])
    destination = args.out / ("smoke" if args.smoke else "triplets") / args.model
    destination.mkdir(parents=True, exist_ok=True)
    random.Random(common.SEED).shuffle(tasks)

    def job(task):
        path = destination / f"{semantic.task_key(task)}.json"
        if path.exists():
            prior = common.read_json(path)
            require((prior["freeze_sha256"], prior["model"], prior["id"], prior["condition"])
                    == (identity, args.model, task["id"], task["condition"]), f"Cannot resume {path}")
            return
        row = retry.rollout(args.out, task, freeze["databases"][task["db_key"]], args.model,
                            lambda messages: common.complete(args.endpoint, args.model, messages))
        row["freeze_sha256"] = identity
        if args.smoke:
            require(all(common.terminal_match(ep["submitted"], freeze["smoke_gold"])
                        for ep in row["arms"].values()), "Smoke answer differs from reference")
        common.write_json(path, row)

    failures = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        pending = {pool.submit(job, task): task for task in tasks}
        for count, future in enumerate(as_completed(pending), 1):
            error = future.exception()
            if error is not None:
                failures.append({"task": semantic.task_key(pending[future]), "error": repr(error)})
            if count == len(tasks) or count % 8 == 0 or error is not None:
                print(f"{args.model}: {count}/{len(tasks)} processed, {len(failures)} errors", flush=True)
    if failures:
        common.write_json(destination / f"failures-{time.time_ns()}.json", failures)
        raise RuntimeError(f"{len(failures)} incomplete triplets")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare")
    for name in ("out", "previous", "matched", "pilot", "spider", "qwen", "gemma"):
        prep.add_argument(f"--{name}", required=True, type=Path)
    execute = commands.add_parser("run")
    execute.add_argument("--out", required=True, type=Path)
    execute.add_argument("--model", required=True, choices=common.MODELS)
    execute.add_argument("--endpoint", required=True)
    execute.add_argument("--workers", default=16, type=int)
    execute.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    (prepare if args.command == "prepare" else run)(args)


if __name__ == "__main__":
    main()
