#!/usr/bin/env python3
"""Run a three-arm, trigger-matched feedback comparison with frozen ECC."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from copy import deepcopy
import hashlib
from pathlib import Path
import random
import shutil
import sqlite3
from tempfile import TemporaryDirectory
import time
from urllib.parse import urlsplit

import ecc_matched_stage as common
import ecc_semantic_migration as semantic
from ecc_semantic_migration import require


SOURCE = Path(__file__).resolve()
PROTOCOL = SOURCE.parents[1] / "ecc-retry-control-protocol.md"
GUARD, GENERIC, TARGETED = ARMS = ("guard", "generic_retry", "targeted_ecc")
CONDITIONS = ("scaled", "unchanged")
GENERIC_FEEDBACK = (
    "Recheck your answer against the question and the current database. "
    "If you need more evidence, run a query; otherwise submit your best answer."
)
# The table, the source amount, and its wording in the question and count task.
COLUMNS = {
    "baseball_1": ("salary", "salary", "recorded player salary", "salary records"),
    "cinema": ("schedule", "Price", "scheduled ticket price", "schedule entries"),
    "coffee_shop": ("happy_hour_member", "Total_amount", "happy-hour member total", "happy-hour member records"),
    "college_2": ("instructor", "salary", "instructor salary", "instructors"),
    "customer_complaints": ("Products", "product_price", "product price", "products"),
    "driving_school": ("Lessons", "price", "driving lesson price", "lessons"),
    "hospital_1": ("Procedures", "Cost", "procedure cost", "procedures"),
    "inn_1": ("Rooms", "basePrice", "base room price", "rooms"),
    "insurance_fnol": ("Settlements", "Settlement_Amount", "insurance settlement amount", "settlements"),
    "phone_market": ("phone", "Price", "phone price", "phones"),
}


def source_files() -> dict[str, Path]:
    return {p.name: p for p in (SOURCE, common.SOURCE, semantic.SOURCE)}


def build(root: Path, args) -> None:
    matched, matched_hash = common.load_frozen(args.matched)
    pilot, pilot_hash = semantic.load_frozen(args.pilot)
    excluded = set(matched["excluded_database_ids"]) | set(matched["databases"]) | {
        task["database"] for task in pilot["tasks"]
    }
    require(not set(COLUMNS) & excluded, "New source database overlaps a previous pool")
    models = {
        model: {p.name: common.digest(p) for p in sorted(path.iterdir()) if p.name in semantic.MODEL_META}
        for model, path in zip(common.MODELS, (args.qwen, args.gemma))
    }
    require(models == pilot["model_hashes"] and all(models.values()), "Model metadata differs from the pilot")
    shutil.copytree(args.pilot / "frozen-engine", root / "frozen-engine")
    common.engine(root / "frozen-engine")
    db_dir = root / "db"
    db_dir.mkdir()
    databases, tasks, gold, diagnostics = {}, [], {}, {}

    def metadata(path: Path) -> dict:
        with closing(common.open_readonly(path)) as conn:
            return common.stage_metadata(conn)

    def register(key: str, path: Path, source_hash: str, schema: str) -> None:
        databases[key] = {
            "source_sha256": source_hash, "live_sha256": common.digest(path),
            "historical_schema": schema, "metadata_cache": metadata(path)["metadata_cache"],
        }

    for name, (table, column, amount, records) in COLUMNS.items():
        source = args.spider / name / f"{name}.sqlite"
        schema = metadata(source)["schema"]
        source_hash = common.digest(source)
        sibling = column + "_major"
        t, c, major = map(common.identifier, (table, column, sibling))
        with closing(common.open_readonly(source)) as conn:
            invalid = conn.execute(
                f"SELECT COUNT(*) FROM {t} WHERE {c} IS NOT NULL AND "
                f"(typeof({c}) NOT IN ('integer', 'real') OR {c} < 0 OR {c} > 1e12 "
                f"OR ABS(ROUND({c} * 100.0) - {c} * 100.0) > 1e-5)"
            ).fetchone()[0]
            values = [row[0] for row in conn.execute(
                f"SELECT DISTINCT {c} FROM {t} WHERE {c} IS NOT NULL ORDER BY {c}"
            )]
            require(not invalid and len(values) >= 3, f"Invalid monetary field in {name}")
        threshold = values[(len(values) - 1) // 2]
        require(threshold > 0, f"Threshold is not positive in {name}")
        variants = {}
        for condition, factor in zip(CONDITIONS, (100, 1)):
            key = f"{name}-{condition}"
            target = db_dir / f"{key}.sqlite"
            shutil.copyfile(source, target)
            with closing(sqlite3.connect(target)) as conn, conn:
                conn.execute(f"ALTER TABLE {t} ADD COLUMN {major} NUMERIC")
                conn.execute(f"UPDATE {t} SET {major} = {c}")
                if factor == 100:
                    conn.execute(f"UPDATE {t} SET {c} = CAST(ROUND({c} * 100.0) AS INTEGER)")
            register(key, target, source_hash, schema)
            variants[condition] = (key, target, factor)
        a, b = (databases[variants[condition][0]] for condition in CONDITIONS)
        require(a["metadata_cache"] == b["metadata_cache"], f"Live schemas differ for {name}")
        specifications = (
            (f"What is the average {amount} in US dollars?", "AVG({col})", "1"),
            (f"What is the highest {amount} in US dollars?", "MAX({col})", "1"),
            (f"What is the smallest positive {amount} in US dollars?", "MIN({col})", "{col} > 0"),
            (f"How many {records} have a {amount} above {threshold} US dollars?",
             "COUNT(*)", f"{{col}} > {threshold}"),
        )
        for index, (question, selection, where) in enumerate(specifications, 1):
            task_id = f"{name}-{index:02d}"
            template = f"SELECT {selection} FROM {t} WHERE {where}"
            old_sql = template.format(col=c)
            target = semantic.typed_answer(source, old_sql)
            require(target is not None, f"Source answer is not scalar: {task_id}")
            gold[task_id] = target
            diagnostics[task_id] = {"old_sql": old_sql}
            for condition, (key, path, factor) in variants.items():
                stale = semantic.typed_answer(path, old_sql)
                corrected = template.format(col=major)
                require(stale is not None and semantic.matched(stale, target) == (factor == 1),
                        f"Missing stale SQL contrast: {task_id}/{condition}")
                for sql in (corrected, template.format(col=f"({c} / {factor}.0)")):
                    require(semantic.matched(semantic.typed_answer(path, sql), target),
                            f"Correct SQL changes gold: {task_id}/{condition}")
                diagnostics[task_id][condition] = {"stale": stale, "reference_sql": corrected}
                tasks.append({
                    "id": task_id, "question": question, "condition": condition, "database": name, "db_key": key,
                })
        print(f"{name}: four verified contrasts", flush=True)

    smoke_task = pilot["smoke_task"]
    smoke = db_dir / "smoke.sqlite"
    shutil.copyfile(args.pilot / "db" / "smoke.sqlite", smoke)
    require(common.digest(smoke) == pilot["databases"]["smoke"]["live_sha256"], "Pilot smoke fixture differs")
    databases["smoke"] = pilot["databases"]["smoke"]
    common.write_json(root / "gold-local.json", gold)
    common.write_json(root / "task-diagnostics.json", diagnostics)
    shutil.copyfile(PROTOCOL, root / "protocol.md")
    for filename, path in source_files().items():
        shutil.copyfile(path, root / filename)
    freeze = {
        "prior_freezes": {"identifier": matched_hash, "semantic": pilot_hash},
        "artifacts": {filename: common.digest(root / filename) for filename in
                      (*source_files(), "protocol.md", "gold-local.json", "task-diagnostics.json")},
        "engine_files": common.ENGINES, "model_hashes": models, "runtime_image": common.IMAGE,
        "settings": {**pilot["settings"], "max_forward": 0, "max_consecutive_forward": 0,
                     "sqlite": sqlite3.sqlite_version, "generic_feedback": GENERIC_FEEDBACK},
        "tasks": tasks, "databases": databases, "models": common.MODELS, "arms": ARMS,
        "smoke_task": smoke_task, "smoke_gold": pilot["smoke_gold"],
    }
    common.write_json(root / "freeze.json", freeze)


def prepare(args) -> None:
    require(not args.out.exists(), f"Output already exists: {args.out}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".retry-freeze-", dir=args.out.parent) as temporary:
        root = Path(temporary) / "study"
        root.mkdir(mode=0o700)
        build(root, args)
        root.rename(args.out)
    print(f"Frozen {len(COLUMNS) * 4 * len(CONDITIONS)} task conditions: "
          f"{common.digest(args.out / 'freeze.json')}", flush=True)


def load_frozen(root: Path) -> tuple[dict, str]:
    path = root / "freeze.json"
    freeze = common.read_json(path)
    for filename, expected in freeze["artifacts"].items():
        require(common.digest(root / filename) == expected, f"Archived identity mismatch for {filename}")
    for filename, local in source_files().items():
        require(common.digest(local) == freeze["artifacts"][filename], f"Source differs from freeze: {filename}")
    return freeze, common.digest(path)


def decide(history, event: dict, arm: str, question: str, engines) -> dict:
    plan = semantic.decide(history, event, arm != GUARD and event.get("action") == "ANSWER", question, engines)
    if arm == GENERIC and plan["decision"] == "answer_rejected" and plan["codes"] != ["EXECUTION_GUARD"]:
        return {**plan, "feedback": GENERIC_FEEDBACK}
    return plan


def rollout(root: Path, task: dict, database: dict, model: str, chat) -> dict:
    engines = common.engine(root / "frozen-engine")
    v2 = engines[2]
    question = task["question"]
    initial = semantic.prompt(task, database)
    shared = semantic.History(
        [{"role": "system", "content": semantic.PROMPT}, {"role": "user", "content": initial}],
        {}, v2.empty_v2_store(),
    )
    for receipt in database["metadata_cache"]:
        shared.cache[common.cache_key(receipt["sql"])] = receipt["observation"]
        v2.ingest_v2_receipt(receipt["sql"], receipt["observation"], "", shared.store)
    branches = dict.fromkeys(ARMS, shared)
    first = None
    shared_calls = 0
    with closing(common.open_readonly(root / "db" / f"{task['db_key']}.sqlite")) as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.set_authorizer(common.read_only_action)
        while shared.ready():
            event = semantic.propose(shared, chat)
            plans = {arm: decide(shared, event, arm, question, engines) for arm in ARMS}
            shared_calls = event["call"]
            if plans[GUARD] == plans[GENERIC] == plans[TARGETED]:
                semantic.apply(shared, event, plans[GUARD], conn, question, v2)
                continue
            require(plans[GUARD]["decision"] == "submitted" and all(
                plans[arm]["decision"] == "answer_rejected" for arm in (GENERIC, TARGETED)
            ), "Unexpected initial decision split")
            order = [GENERIC, TARGETED]
            random.Random(f"{common.SEED}:{model}:{semantic.task_key(task)}").shuffle(order)
            first = {"call": shared_calls, "plans": plans, "continuation": order}
            for arm in [GUARD, *order]:
                history = branches[arm] = deepcopy(shared)
                semantic.apply(history, event, plans[arm], conn, question, v2)
                while history.ready():
                    followup = semantic.propose(history, chat)
                    semantic.apply(history, followup, decide(history, followup, arm, question, engines),
                                   conn, question, v2)
            break
    prompt_hash = hashlib.sha256(initial.encode()).hexdigest()
    return {
        "id": task["id"], "database": task["database"], "condition": task["condition"], "model": model,
        "shared_calls": shared_calls, "shared_sql": shared.used, "first_difference": first,
        "arms": {arm: semantic.episode(history, arm, prompt_hash) for arm, history in branches.items()},
    }


def run(args) -> None:
    frozen, identity = load_frozen(args.out)
    url = urlsplit(args.endpoint)
    require(url.scheme == "http" and url.hostname == "127.0.0.1" and not (
        url.path or url.query or url.fragment or url.username), "Use a localhost inference endpoint")
    require(frozen["settings"]["sqlite"] == sqlite3.sqlite_version, "SQLite runtime differs from freeze")
    common.engine(args.out / "frozen-engine")
    tasks = [frozen["smoke_task"]] if args.smoke else list(frozen["tasks"])
    for key in {task["db_key"] for task in tasks}:
        require(common.digest(args.out / "db" / f"{key}.sqlite") == frozen["databases"][key]["live_sha256"],
                f"Live DB differs from freeze: {key}")
    dest = args.out / ("smoke" if args.smoke else "triplets") / args.model
    dest.mkdir(parents=True, exist_ok=True)
    random.Random(common.SEED).shuffle(tasks)

    def job(task):
        path = dest / f"{semantic.task_key(task)}.json"
        if path.exists():
            prior = common.read_json(path)
            require((prior["freeze_sha256"], prior["model"], prior["id"], prior["condition"])
                    == (identity, args.model, task["id"], task["condition"]), f"Cannot resume {path}")
            return
        row = rollout(args.out, task, frozen["databases"][task["db_key"]], args.model,
                      lambda messages: common.complete(args.endpoint, args.model, messages))
        row["freeze_sha256"] = identity
        if args.smoke:
            require(all(common.terminal_match(ep["submitted"], frozen["smoke_gold"])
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
        common.write_json(dest / f"failures-{time.time_ns()}.json", failures)
        raise RuntimeError(f"{len(failures)} incomplete triplets; see {dest}/failures-*.json")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare")
    for name in ("out", "matched", "pilot", "spider", "qwen", "gemma"):
        prep.add_argument(f"--{name}", type=Path, required=True)
    execute = commands.add_parser("run")
    execute.add_argument("--out", type=Path, required=True)
    execute.add_argument("--model", choices=common.MODELS, required=True)
    execute.add_argument("--endpoint", required=True)
    execute.add_argument("--workers", type=int, default=16)
    execute.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    (prepare if args.command == "prepare" else run)(args)


if __name__ == "__main__":
    main()
