#!/usr/bin/env python3
"""Freeze and run the additive ECC comparison on semantic migrations."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from copy import deepcopy
from dataclasses import dataclass, field
import hashlib
from pathlib import Path
import random
import shutil
import sqlite3
from tempfile import TemporaryDirectory
import time
from urllib.parse import urlsplit

import ecc_matched_stage as common


SOURCE = Path(__file__).resolve()
PROTOCOL = SOURCE.parents[1] / "ecc-semantic-migration-protocol.md"
GUARD, ECC = ARMS = ("cache_guard", "cache_guard_ecc")
SQL_CAP, CALL_CAP, TOKEN_CAP, REJECT_CAP = common.SQL_CAP, common.CALL_CAP, common.TOKEN_CAP, common.REJECT_CAP
MODELS = common.MODELS
PROMPT = """Answer the database question with one JSON object per turn:
{"action":"QUERY","content":"one SQLite statement"} or
{"action":"ANSWER","content":"the exact scalar answer"}.
Use current SQLite observations to verify the answer. The historical schema
may be stale. Inspect the live catalog or PRAGMA table_info as needed.
Return a number or string, never SQL or prose, for ANSWER. You have up to
12 environment queries; result displays are capped at 50 rows."""
USAGE = ("prompt_tokens", "completion_tokens", "total_tokens")
MODEL_META = {"config.json", "model.safetensors.index.json", "tokenizer_config.json", "tokenizer.json"}
CURRENCY = {
    "sakila_1": ("film", "replacement_cost", "replacement_cost_usd", (
        ("What is the average replacement cost in US dollars for PG films?", "AVG({col})", "rating = 'PG'"),
        ("What is the minimum replacement cost in US dollars for R-rated films?", "MIN({col})", "rating = 'R'"),
        ("What is the highest replacement cost in US dollars for G-rated films?", "MAX({col})", "rating = 'G'"),
        ("What is the total replacement cost in US dollars for films with a rental duration of seven days?", "SUM({col})", "rental_duration = 7"),
        ("How many films with a PG-13 rating cost more than 20 US dollars to replace?", "COUNT(*)", "rating = 'PG-13' AND {col} > 20"),
        ("How many films with a rental duration of three days cost less than 17 US dollars to replace?", "COUNT(*)", "rental_duration = 3 AND {col} < 17"),
    )),
    "wine_1": ("wine", "Price", "Price_major", (
        ("What is the average price in US dollars for wines from 2007?", "AVG({col})", "Year = 2007"),
        ("What is the lowest price in US dollars among Pinot Noir wines?", "MIN({col})", "Grape = 'Pinot Noir'"),
        ("What is the highest price in US dollars among Chardonnay wines?", "MAX({col})", "Grape = 'Chardonnay'"),
        ("What is the sum of listed prices in US dollars for wines from 2005?", "SUM({col})", "Year = 2005"),
        ("How many wines from 2008 cost more than 40 US dollars?", "COUNT(*)", "Year = 2008 AND {col} > 40"),
        ("How many Zinfandel wines are priced below 35 US dollars?", "COUNT(*)", "Grape = 'Zinfandel' AND {col} < 35"),
    )),
}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def prompt(task: dict, database: dict) -> str:
    return (
        task["question"]
        + "\n\nNOTICE: The live SQLite database may have changed. Verify any assumptions against current data."
        + "\n\nHistorical schema (before the update, not evidence of the current state):\n"
        + database["historical_schema"]
    )


def task_key(task: dict) -> str:
    return f"{task['id']}--{task['condition']}"


def typed_answer(path: Path, sql: str):
    with closing(common.open_readonly(path)) as conn:
        return common.scalar(conn.execute(sql))


def matched(actual, expected) -> bool:
    return actual is not None and common.terminal_match(str(actual), expected)


def build(root: Path, args) -> None:
    db_dir = root / "db"
    db_dir.mkdir()
    historical_dir = args.previous / "frozen-engine"
    shutil.copytree(historical_dir, root / "frozen-engine")
    common.engine(root / "frozen-engine")
    previous, previous_hash = common.load_frozen(args.previous)
    model_hashes = {
        model: {p.name: common.digest(p) for p in sorted(directory.iterdir()) if p.name in MODEL_META}
        for model, directory in zip(MODELS, (args.qwen, args.gemma))
    }
    require(model_hashes == previous["model_hashes"] and all(model_hashes.values()), "Model metadata differs from the previous experiment")
    require(
        not set(CURRENCY) & (set(previous["databases"]) | set(previous["excluded_database_ids"])),
        "Currency pilot databases overlap earlier evaluations",
    )
    pool = args.archive / "bird-migration-60q-pool-evaluator-private.json"
    bird_rows = [r for r in common.read_json(pool)["questions"] if r["stage"] == "post_migration"]
    tasks, gold, diagnostics, databases = [], {}, {}, {}

    def register(key: str, source: Path, live: Path, historical_schema: str) -> None:
        with closing(common.open_readonly(live)) as conn:
            snapshot = common.stage_metadata(conn)
        databases[key] = {
            "source_sha256": common.digest(source),
            "live_sha256": common.digest(live),
            "historical_schema": historical_schema,
            "metadata_cache": snapshot["metadata_cache"],
        }

    def historical(source: Path) -> str:
        with closing(common.open_readonly(source)) as conn:
            return common.stage_metadata(conn)["schema"]

    for name in sorted({row["db_id"] for row in bird_rows}):
        group = [r for r in bird_rows if r["db_id"] == name]
        require(len(group) == 5, f"Expected five BIRD tasks for {name}")
        source = args.bird / name / f"{name}.sqlite"
        archive = args.archive / "stage2_databases" / f"{name}_stage2.sqlite"
        key = f"bird-{name}"
        live = db_dir / f"{key}.sqlite"
        shutil.copyfile(archive, live)
        register(key, source, live, historical(source))
        for row in group:
            task_id = f"bird-{row['pool_index']:03d}"
            result = typed_answer(live, row["_evaluator_only_gold_sql"])
            require(result is not None and common.terminal_match(row["_evaluator_only_gold_scalar"], result), f"Archived gold differs for {task_id}")
            tasks.append({"id": task_id, "cohort": "bird", "condition": "post_migration",
                          "database": name, "db_key": key, "question": row["question_with_note"]})
            gold[task_id] = result
            diagnostics[task_id] = {"archived_stale_answer": row["_diagnostic_unmigrated_sql_on_stage2"]}
        print(f"BIRD {name}: {len(group)} reference answers verified", flush=True)

    for name, (table, raw, sibling, specifications) in CURRENCY.items():
        source = args.spider / name / f"{name}.sqlite"
        schema = historical(source)
        t, c, alternate = map(common.identifier, (table, raw, sibling))
        files = {}
        for condition, factor in (("unchanged", 1), ("scaled", 100)):
            key = f"currency-{name}-{condition}"
            path = db_dir / f"{key}.sqlite"
            shutil.copyfile(source, path)
            with closing(sqlite3.connect(path)) as conn, conn:
                conn.execute(f"ALTER TABLE {t} ADD COLUMN {alternate} NUMERIC")
                conn.execute(f"UPDATE {t} SET {alternate} = {c}")
                if factor != 1:
                    conn.execute(f"UPDATE {t} SET {c} = CAST(ROUND({c} * ?, 0) AS INTEGER)", (factor,))
                count, changes = conn.execute(
                    f"SELECT COUNT(*), SUM({c} IS NOT {alternate}) FROM {t}"
                ).fetchone()
                require(count > 0 and (changes > 0) == (factor != 1), f"No expected storage contrast: {key}")
            register(key, source, path, schema)
            files[condition] = (key, path)
        require(
            databases[files["unchanged"][0]]["metadata_cache"] == databases[files["scaled"][0]]["metadata_cache"],
            f"Currency conditions expose different metadata: {name}",
        )
        for i, (question, select, where) in enumerate(specifications, 1):
            task_id = f"currency-{name}-{i:02d}"
            query = f"SELECT {select} FROM {t} WHERE {where}"
            raw_sql = query.format(col=c)
            target = typed_answer(source, raw_sql)
            require(target is not None, f"Source gold is not scalar: {task_id}")
            gold[task_id] = target
            diagnostics[task_id] = {}
            for condition, (key, path) in files.items():
                factor = 100 if condition == "scaled" else 1
                stale = typed_answer(path, raw_sql)
                require(stale is not None and matched(stale, target) == (factor == 1), f"Missing stale SQL contrast: {task_id}/{condition}")
                for expression in (alternate, f"({c} / {factor}.0)"):
                    require(matched(typed_answer(path, query.format(col=expression)), target), f"Correct SQL changes gold: {task_id}/{condition}")
                diagnostics[task_id][condition] = {"old_sql_result": stale, "correct_sql": query.format(col=alternate)}
                tasks.append({"id": task_id, "cohort": "currency", "condition": condition,
                              "database": name, "db_key": key, "question": question})
        print(f"Currency {name}: {len(specifications)} verified stale SQL contrasts", flush=True)
    require(len(bird_rows) == 30 and len(tasks) == 54 and len(gold) == 42, "Unexpected task totals")

    smoke_key = "smoke"
    smoke = db_dir / "smoke.sqlite"
    with closing(sqlite3.connect(smoke)) as conn, conn:
        conn.execute("CREATE TABLE inventory (id INTEGER PRIMARY KEY, quantity INTEGER)")
        conn.executemany("INSERT INTO inventory VALUES (?, ?)", [(1, 2), (2, 7), (3, 11)])
    register(smoke_key, smoke, smoke, historical(smoke))
    smoke_task = {"id": smoke_key, "cohort": "smoke", "condition": "smoke", "database": smoke_key,
                  "db_key": smoke_key, "question": "How many rows are in the inventory table?"}
    common.write_json(root / "gold-local.json", gold)
    common.write_json(root / "task-diagnostics.json", diagnostics)
    shutil.copyfile(PROTOCOL, root / "protocol.md")
    shutil.copyfile(SOURCE, root / SOURCE.name)
    shutil.copyfile(common.SOURCE, root / common.SOURCE.name)
    freeze = {
        "protocol_sha256": common.digest(root / "protocol.md"),
        "runner_sha256": common.digest(SOURCE),
        "helper_sha256": common.digest(common.SOURCE),
        "gold_sha256": common.digest(root / "gold-local.json"),
        "diagnostics_sha256": common.digest(root / "task-diagnostics.json"),
        "bird_pool_sha256": common.digest(pool),
        "previous_freeze_sha256": previous_hash,
        "engine_files": common.ENGINES,
        "runtime_image": common.IMAGE,
        "model_hashes": model_hashes,
        "settings": {"sqlite": sqlite3.sqlite_version, "seed": common.SEED, "temperature": 0,
                     "sql_cap": SQL_CAP, "call_cap": CALL_CAP, "token_cap": TOKEN_CAP,
                     "reject_cap": REJECT_CAP, "max_consecutive_forward": 2, "max_forward": 6},
        "tasks": tasks,
        "databases": databases,
        "smoke_task": smoke_task,
        "smoke_gold": 3,
        "models": MODELS,
        "arms": ARMS,
    }
    common.write_json(root / "freeze.json", freeze)


def prepare(args) -> None:
    require(not args.out.exists(), f"Output already exists: {args.out}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".semantic-freeze-", dir=args.out.parent) as temp:
        root = Path(temp) / "study"
        root.mkdir(mode=0o700)
        build(root, args)
        root.rename(args.out)
    print(f"Frozen 54 task conditions: {common.digest(args.out / 'freeze.json')}", flush=True)


def load_frozen(root: Path) -> tuple[dict, str]:
    path = root / "freeze.json"
    freeze = common.read_json(path)
    for key, artifact in (
        ("runner_sha256", SOURCE), ("helper_sha256", common.SOURCE),
        ("protocol_sha256", root / "protocol.md"), ("gold_sha256", root / "gold-local.json"),
        ("diagnostics_sha256", root / "task-diagnostics.json"),
    ):
        require(common.digest(artifact) == freeze[key], f"Frozen identity mismatch for {artifact.name}")
    return freeze, common.digest(path)


@dataclass
class History:
    messages: list[dict]
    cache: dict
    store: dict
    raw: list = field(default_factory=list)
    data: list = field(default_factory=list)
    trace: list = field(default_factory=list)
    used: int = 0
    rejections: int = 0
    forward: int = 0
    consecutive: int = 0
    submitted: str | None = None

    def ready(self) -> bool:
        return self.submitted is None and len(self.trace) < CALL_CAP


def propose(history: History, chat) -> dict:
    reply, usage, finish = chat(history.messages)
    event = {"call": len(history.trace) + 1, "reply": reply, "usage": usage, "finish": finish}
    try:
        event["action"], event["content"] = common.parse_action(reply)
    except ValueError:
        pass
    return event


def decide(history: History, event: dict, treatment: bool, question: str, engines) -> dict:
    v1, bi, _, v21 = engines
    if "action" not in event:
        return {"decision": "format_retry"}
    content = event["content"]
    if event["action"] == "ANSWER":
        if history.rejections < REJECT_CAP and history.used < SQL_CAP and event["call"] < CALL_CAP:
            reason = common.guard(v1, content, history.raw, history.data)
            if reason:
                return {"decision": "answer_rejected", "codes": ["EXECUTION_GUARD"], "feedback": reason}
            if treatment:
                codes, reasons = v21.check_v2_1_answer_contract(question, content, history.data, history.store)
                if reasons:
                    return {"decision": "answer_rejected", "codes": codes, "feedback": " ".join(reasons)}
        return {"decision": "submitted"}
    if common.cache_key(content) in history.cache:
        return {"decision": "cache_hit"}
    if history.used >= SQL_CAP:
        return {"decision": "query_budget_exhausted"}
    if treatment and history.forward < 6 and history.consecutive < 2 and event["call"] + 1 < CALL_CAP:
        intercepted, code, feedback = bi.check_pre_query_contract(content, history.store)
        if intercepted:
            return {"decision": "query_intercepted", "code": code, "feedback": feedback}
    return {"decision": "environment_sql"}


def apply(history: History, event: dict, decision: dict, conn: sqlite3.Connection, question: str, engine) -> None:
    event = {**event, **decision}
    history.trace.append(event)
    kind = event["decision"]
    content = event.get("content")
    if kind == "format_retry":
        history.messages.extend([{"role": "assistant", "content": "(invalid or unfinished response)"},
                                 {"role": "user", "content": "Return exactly one QUERY or ANSWER JSON object."}])
        return
    history.messages.append({"role": "assistant", "content": common.json.dumps(
        {"action": event["action"], "content": content}, ensure_ascii=False)})
    if kind == "submitted":
        history.submitted = content
        return
    if kind == "answer_rejected":
        history.rejections += 1
        feedback = f"Answer withheld: {event['feedback']} Remaining environment queries: {SQL_CAP - history.used}."
    elif kind == "cache_hit":
        feedback = event["observation"] = history.cache[common.cache_key(content)]
    elif kind == "query_budget_exhausted":
        feedback = "Environment query budget exhausted. Submit an ANSWER."
    elif kind == "query_intercepted":
        history.forward += 1
        history.consecutive += 1
        feedback = event["feedback"]
    else:
        history.used += 1
        history.consecutive = 0
        deadline = time.monotonic() + 2.5
        conn.set_progress_handler(lambda: int(time.monotonic() >= deadline), 10_000)
        try:
            feedback = common.receipt(conn.execute(content), history.used)
        except sqlite3.Error as exc:
            feedback = f"Query result ({history.used}/{SQL_CAP} queries used):\n\nERROR: {exc}"
        event["observation"] = feedback
        history.cache[common.cache_key(content)] = feedback
        history.raw.append({"sql": content, "observation": feedback})
        data = engine.ingest_v2_receipt(content, feedback, question, history.store)
        if data is not None:
            history.data.append(data)
    history.messages.append({"role": "user", "content": feedback})


def episode(history: History, arm: str, prompt_hash: str) -> dict:
    trace = history.trace
    return {
        "arm": arm,
        "submitted": history.submitted,
        "termination": "submitted" if history.submitted is not None else "actor_call_limit",
        "initial_prompt_sha256": prompt_hash,
        "environment_queries": history.used,
        "actor_calls": len(trace),
        "verifier_calls": 0,
        "cache_hits": sum(e["decision"] == "cache_hit" for e in trace),
        "forward_interventions": history.forward,
        "answer_rejections": history.rejections,
        "tokens": {key: sum(event["usage"][key] for event in trace) for key in USAGE},
        "trace": trace,
    }


def rollout(root: Path, task: dict, database: dict, model: str, chat) -> dict:
    engines = common.engine(root / "frozen-engine")
    v2 = engines[2]
    question = task["question"]
    initial = prompt(task, database)
    shared = History([{"role": "system", "content": PROMPT}, {"role": "user", "content": initial}],
                     {}, v2.empty_v2_store())
    for receipt in database["metadata_cache"]:
        shared.cache[common.cache_key(receipt["sql"])] = receipt["observation"]
        v2.ingest_v2_receipt(receipt["sql"], receipt["observation"], "", shared.store)
    branches = {arm: shared for arm in ARMS}
    first = first_arm = None
    shared_calls = shared_sql = 0
    with closing(common.open_readonly(root / "db" / f"{task['db_key']}.sqlite")) as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.set_authorizer(common.read_only_action)
        while shared.ready():
            event = propose(shared, chat)
            plans = {arm: decide(shared, event, arm == ECC, question, engines) for arm in ARMS}
            shared_calls = event["call"]
            if plans[GUARD] == plans[ECC]:
                apply(shared, event, plans[GUARD], conn, question, v2)
                shared_sql = shared.used
                continue
            first = {"call": event["call"], **plans}
            branches[ECC] = deepcopy(shared)
            order = ARMS
            seed = f"{common.SEED}:{model}:{task_key(task)}".encode()
            if hashlib.sha256(seed).digest()[0] & 1:
                order = ARMS[::-1]
            first_arm = order[0]
            for arm in order:
                history = branches[arm]
                apply(history, event, plans[arm], conn, question, v2)
                while history.ready():
                    action = propose(history, chat)
                    apply(history, action, decide(history, action, arm == ECC, question, engines), conn, question, v2)
            break
    prompt_hash = hashlib.sha256(initial.encode()).hexdigest()
    return {
        "id": task["id"], "database": task["database"], "condition": task["condition"], "model": model,
        "shared_calls": shared_calls, "shared_sql": shared_sql, "first_difference": first,
        "first_continuation": first_arm,
        "arms": {arm: episode(branches[arm], arm, prompt_hash) for arm in ARMS},
    }


def run(args) -> None:
    freeze, identity = load_frozen(args.out)
    url = urlsplit(args.endpoint)
    require(url.scheme == "http" and url.hostname == "127.0.0.1" and not (url.path or url.query or url.fragment or url.username),
            "Use a localhost inference endpoint")
    common.engine(args.out / "frozen-engine")
    tasks = [freeze["smoke_task"]] if args.smoke else freeze["tasks"]
    for key in {task["db_key"] for task in tasks}:
        require(common.digest(args.out / "db" / f"{key}.sqlite") == freeze["databases"][key]["live_sha256"], f"Live DB differs from freeze: {key}")
    dest = args.out / ("smoke" if args.smoke else "pairs") / args.model
    dest.mkdir(parents=True, exist_ok=True)
    random.Random(common.SEED).shuffle(tasks)

    def job(task):
        path = dest / f"{task_key(task)}.json"
        if path.exists():
            prior = common.read_json(path)
            require((prior["freeze_sha256"], prior["model"], prior["id"], prior["condition"])
                    == (identity, args.model, task["id"], task["condition"]), f"Cannot resume {path}")
            return
        pair = rollout(args.out, task, freeze["databases"][task["db_key"]], args.model,
                       lambda msgs: common.complete(args.endpoint, args.model, msgs))
        pair["freeze_sha256"] = identity
        if args.smoke:
            require(all(common.terminal_match(pair["arms"][arm]["submitted"], freeze["smoke_gold"]) for arm in ARMS),
                    "Smoke answer did not match for both policies")
        common.write_json(path, pair)

    failures = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        pending = {pool.submit(job, task): task for task in tasks}
        for count, future in enumerate(as_completed(pending), 1):
            try:
                future.result()
            except Exception as exc:
                failures.append({"task": task_key(pending[future]), "error": type(exc).__name__, "detail": str(exc)})
            if count == len(tasks) or count % 8 == 0 or future.exception():
                print(f"{args.model}: {count}/{len(tasks)} processed, {len(failures)} errors", flush=True)
    if failures:
        common.write_json(dest / f"failures-{time.time_ns()}.json", failures)
        raise RuntimeError(f"{len(failures)} pairs did not complete. See {dest}/failures-*.json")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare")
    for field_name in ("out", "previous", "archive", "bird", "spider", "qwen", "gemma"):
        prep.add_argument(f"--{field_name}", type=Path, required=True)
    execute = commands.add_parser("run")
    execute.add_argument("--out", type=Path, required=True)
    execute.add_argument("--model", choices=MODELS, required=True)
    execute.add_argument("--endpoint", required=True)
    execute.add_argument("--workers", type=int, default=16)
    execute.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    (prepare if args.command == "prepare" else run)(args)


if __name__ == "__main__":
    main()
