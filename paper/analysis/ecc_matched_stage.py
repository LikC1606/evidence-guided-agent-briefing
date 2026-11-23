#!/usr/bin/env python3
"""Build and run the paired, step-0 ECC stage-cache comparison."""

from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from decimal import Decimal, InvalidOperation
from functools import lru_cache
import hashlib
import importlib
import json
import math
from pathlib import Path
import random
import re
import shutil
import sqlite3
import sys
import time
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


ENGINES = {
    "ecc_engine.py": "16b9c15ac2f8e8d8102ec45e60a46d3d99aac717ea3d70dd8cc6c933b667e2ec",
    "bi_ecc_engine.py": "cb0d14610afb834519ffdae00d775e88e7460fa45158cdd88a07b83bb0c9fabc",
    "ecc_v2_engine.py": "3999d8ef8c5113497cd6cc25ef8ae553fd4f981c1f792ac837263c97e1a3e79d",
    "ecc_v2_1_engine.py": "f1163747bba0a170b3551423b05e839817490254519355872bbcd7b130b3e7c0",
}
IMAGE = "sha256:fc56161ee42a011aeee78b65d0a81b6683c7d04402fd40503d14d4d6c98f07cb"
MODELS = ("qwen3-8b", "gemma-4-31b-it")
ARMS = ("cache_guard", "cache_ecc")
SEED = 42
PER_DB = 6
SQL_CAP, CALL_CAP, TOKEN_CAP, REJECT_CAP, ROW_CAP = 12, 20, 4096, 4, 50
CATALOG = "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
PROMPT = """Answer the current database question using the public SQL observations.
Return exactly one JSON object: {"action":"QUERY","content":"one SQLite statement"} or
{"action":"ANSWER","content":"the exact scalar answer"}.
Return a number or a string, never SQL or prose, for ANSWER. Use the supplied
current stage schema and query the database to confirm the answer. Query results
are capped at 50 rows. You have up to 12 environment queries."""
SOURCE = Path(__file__).resolve()
PROTOCOL = SOURCE.parents[1] / "ecc-matched-stage-protocol.md"


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path: Path, obj) -> None:
    interim = path.with_suffix(".tmp")
    interim.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    interim.replace(path)


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def open_readonly(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)


def main_tables(db: sqlite3.Connection) -> list[str]:
    return [r[0] for r in db.execute(CATALOG) if not r[0].startswith("sqlite_")]


def scalar(cur: sqlite3.Cursor):
    rows = cur.fetchmany(2)
    if len(rows) != 1 or len(rows[0]) != 1:
        return None
    value = rows[0][0]
    if isinstance(value, str) and value.strip():
        return value
    if isinstance(value, int) or isinstance(value, float) and math.isfinite(value):
        return value
    return None


def migrate(db: sqlite3.Connection, original: list[str]) -> list[dict]:
    renames = []
    reserved = {r[0].casefold() for r in db.execute("SELECT name FROM sqlite_master")}
    for old in original:
        new = old + "_v2"
        while new.casefold() in reserved:
            new += "_v2"
        db.execute(f"ALTER TABLE {identifier(old)} RENAME TO {identifier(new)}")
        reserved.add(new.casefold())
        cols = db.execute(f"PRAGMA table_info({identifier(new)})").fetchall()
        # Choose a non-key field deterministically, without consulting any question.
        renamed = next((r[1] for r in reversed(cols) if not r[5]), None)
        if renamed is not None:
            new_col = renamed + "_v2"
            col_set = {r[1].casefold() for r in cols}
            while new_col.casefold() in col_set:
                new_col += "_v2"
            db.execute(f"ALTER TABLE {identifier(new)} RENAME COLUMN {identifier(renamed)} TO {identifier(new_col)}")
        else:
            new_col = None
        renames.append({"old": old, "new": new, "field": renamed, "new_field": new_col})
    if set(main_tables(db)) != {r["new"] for r in renames}:
        raise ValueError("Post-migration catalog did not match the table renames")
    return renames


def receipt(cur: sqlite3.Cursor, used: int | None) -> str:
    header = (
        "Query result (cached stage metadata):\n\n"
        if used is None else f"Query result ({used}/{SQL_CAP} queries used, {SQL_CAP - used} remaining):\n\n"
    )
    rows = cur.fetchmany(ROW_CAP) if cur.description else []
    if not rows:
        return header + "(no results)"
    cols = [d[0] for d in cur.description]
    cells = [
        [("NULL" if v is None else str(v).replace("\n", "\\n").replace("\r", "\\r")) for v in row]
        for row in rows
    ]
    widths = [max(len(col), *(len(row[i]) for row in cells)) for i, col in enumerate(cols)]
    fmt = lambda row: " | ".join(s.ljust(w) for s, w in zip(row, widths))
    return header + "\n".join([fmt(cols), "-+-".join("-" * w for w in widths), *(fmt(r) for r in cells)])


def stage_metadata(db: sqlite3.Connection) -> dict:
    metadata = [{"sql": CATALOG, "observation": receipt(db.execute(CATALOG), None)}]
    schema = []
    for table in main_tables(db):
        sql = f"PRAGMA table_info({identifier(table)})"
        result = db.execute(sql)
        schema.append(
            f"{identifier(table)} ({', '.join(f'{identifier(r[1])} {r[2]}' for r in result.fetchall())})"
        )
        metadata.append({"sql": sql, "observation": receipt(db.execute(sql), None)})
    return {"metadata_cache": metadata, "schema": "\n".join(schema)}


def prepare(args) -> None:
    if args.out.exists():
        raise FileExistsError(args.out)
    for name, sha in ENGINES.items():
        if digest(args.engine_dir / name) != sha:
            raise ValueError(f"Historical engine hash mismatch: {name}")
    # The old evaluations define the database exclusion set before selection.
    pools = {
        "spider-blind-transfer-20261112/spider-100q-pool-evaluator-private.json",
        "spider-holdout150-20261112/spider-holdout150-pool-evaluator-private.json",
        "bird-minidev-100q-pool-evaluator-private.json",
        "bird-migration-60q/bird-migration-60q-pool-evaluator-private.json",
    }
    old_pool_hashes, excluded = {}, set()
    for name in sorted(pools):
        path = args.engine_dir / name
        old_pool_hashes[name] = digest(path)
        rows = read_json(path)
        if isinstance(rows, dict):
            rows = rows["questions"]
        excluded.update(row["db_id"].casefold() for row in rows)

    by_db = defaultdict(list)
    source_split = args.spider / "dev.json"
    for i, row in enumerate(read_json(source_split)):
        if row["db_id"].casefold() not in excluded:
            by_db[row["db_id"]].append((i, row))
    args.out.mkdir(parents=True, mode=0o700)
    (args.out / "db").mkdir()
    (args.out / "frozen-engine").mkdir()
    for name in ENGINES:
        shutil.copyfile(args.engine_dir / name, args.out / "frozen-engine" / name)
    shutil.copyfile(SOURCE, args.out / SOURCE.name)
    shutil.copyfile(args.protocol, args.out / "protocol.md")
    tasks, gold, databases = [], {}, {}
    for db_id, candidates in sorted(by_db.items()):
        source_db = args.spider / "database" / db_id / (db_id + ".sqlite")
        dest = args.out / "db" / (db_id + ".sqlite")
        shutil.copyfile(source_db, dest)
        candidates.sort(key=lambda item: hashlib.sha256(f"{SEED}:{db_id}:{item[0]}".encode()).digest())
        chosen, seen = [], set()
        with closing(sqlite3.connect(dest)) as db:
            original = main_tables(db)
            for i, row in candidates:
                sql = row["query"].strip().rstrip(";")
                key = " ".join(sql.split())
                if key in seen:
                    continue
                seen.add(key)
                try:
                    before = scalar(db.execute(sql))
                except sqlite3.Error:
                    continue
                if before is None:
                    continue
                db.execute(f"CREATE TEMP VIEW score_{i} AS {sql}")
                chosen.append((i, row["question"], before))
                if len(chosen) == PER_DB:
                    break
            renames = migrate(db, original)
            for i, question, before in chosen:
                after = scalar(db.execute(f"SELECT * FROM score_{i}"))
                if type(before) is not type(after) or before != after:
                    raise ValueError(f"Reference answer changed on {db_id} / {i}")
                task_id = f"spider-dev-{i:04d}"
                tasks.append({"id": task_id, "db": db_id, "question": question})
                gold[task_id] = before
            db.commit()
            metadata = stage_metadata(db)
        databases[db_id] = {
            "source_sha256": digest(source_db),
            "migrated_sha256": digest(dest),
            "renames": renames,
            **metadata,
        }
        print(f"{db_id}: {len(chosen)} invariant scalar tasks", flush=True)
    if not tasks or any(not any(t["db"] == db_id for t in tasks) for db_id in databases):
        raise ValueError("Expected at least one eligible task in each included database")
    smoke_path = args.out / "db" / "_smoke.sqlite"
    with closing(sqlite3.connect(smoke_path)) as db:
        db.executescript("CREATE TABLE fixture_v2(id INTEGER); INSERT INTO fixture_v2 VALUES (1),(2),(3);")
        smoke_metadata = stage_metadata(db)
    write_json(args.out / "gold-local.json", gold)
    manifest = {
        "source": "Spider v1 development split (Yu et al., EMNLP 2018)",
        "source_dev_sha256": digest(source_split),
        "source_old_pool_hashes": old_pool_hashes,
        "excluded_database_ids": sorted(excluded),
        "runner_sha256": digest(SOURCE),
        "protocol_sha256": digest(args.out / "protocol.md"),
        "gold_sha256": digest(args.out / "gold-local.json"),
        "engine_files": ENGINES,
        "runtime_image": IMAGE,
        "model_hashes": {
            model: {p.name: digest(p) for p in sorted(root.glob("*.json")) if p.name in
                    {"config.json", "model.safetensors.index.json", "tokenizer_config.json", "tokenizer.json"}}
            for model, root in zip(MODELS, (args.qwen, args.gemma))
        },
        "settings": {"seed": SEED, "tasks_per_db": PER_DB, "sql_cap": SQL_CAP, "call_cap": CALL_CAP,
                     "token_cap": TOKEN_CAP, "reject_cap": REJECT_CAP, "row_cap": ROW_CAP,
                     "temperature": 0, "top_p": 1, "top_k": -1, "sqlite_version": sqlite3.sqlite_version},
        "models": MODELS,
        "arms": ARMS,
        "databases": databases,
        "tasks": tasks,
        "smoke": {
            "task": {"id": "fixture-smoke", "db": "_smoke", "question": "How many rows are in the fixture table?"},
            "database": {**smoke_metadata, "migrated_sha256": digest(smoke_path)},
        },
    }
    write_json(args.out / "freeze.json", manifest)
    print(f"Frozen {len(tasks)} tasks in {len(databases)} databases; SHA256 {digest(args.out / 'freeze.json')}", flush=True)


@lru_cache(maxsize=1)
def engine(frozen: Path):
    for name, sha in ENGINES.items():
        if digest(frozen / name) != sha:
            raise ValueError(f"Frozen engine hash mismatch: {name}")
    sys.path.insert(0, str(frozen.resolve()))
    return tuple(importlib.import_module(Path(name).stem) for name in ENGINES)


def cache_key(sql: str) -> str:
    query = sql.strip().rstrip(";").rstrip()
    if query.casefold() == ".tables":
        return CATALOG
    match = re.fullmatch(r'pragma\s+table_info\s*\(\s*["\x27`]?([a-z_][a-z_0-9]*)["\x27`]?\s*\)', query, re.I)
    if match:
        return "pragma:" + match[1].lower()
    return query


def actor_prompt(task: dict, db: dict) -> str:
    return (
        task["question"]
        + "\nNOTICE: This database moved to a new schema. Earlier stage metadata is stale."
        + "\nYou have access to a SQLite database. The current stage metadata cache contains:\n"
        + db["schema"]
    )


def parse_action(content: str) -> tuple[str, str]:
    if "<think>" in content and "</think>" not in content:
        raise ValueError("Unfinished reasoning")
    if "<|channel>thought" in content and "<channel|>" not in content:
        raise ValueError("Unfinished reasoning")
    content = content.rsplit("</think>", 1)[-1].rsplit("<channel|>", 1)[-1].strip()
    decoder = json.JSONDecoder()
    for match in reversed(list(re.finditer(r"\{", content))):
        try:
            obj, _ = decoder.raw_decode(content[match.start():])
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and obj.get("action") in ("QUERY", "ANSWER"):
            val = obj.get("content")
            if not isinstance(val, bool) and isinstance(val, (str, int, float)) and str(val).strip():
                return obj["action"], str(val).strip()
    raise ValueError("Expected a QUERY or ANSWER JSON object")


def complete(endpoint: str, model: str, messages: list[dict]) -> tuple[str, dict, str]:
    payload = {"model": model, "messages": messages, "temperature": 0, "top_p": 1, "top_k": -1, "seed": SEED,
               "max_tokens": TOKEN_CAP, "chat_template_kwargs": {"enable_thinking": True}}
    request = Request(endpoint + "/v1/chat/completions", data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=300) as response:
        body = json.load(response)
    choice = body["choices"][0]
    if body["model"] != model:
        raise ValueError("Model endpoint returned a different model")
    usage = {k: int(body["usage"][k]) for k in ("prompt_tokens", "completion_tokens", "total_tokens")}
    return choice["message"].get("content") or "", usage, choice["finish_reason"]


def read_only_action(action, first, second, database, source) -> int:
    if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_RECURSIVE):
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION and second != "load_extension":
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_PRAGMA and (
        first in ("table_info", "table_xinfo", "table_list", "foreign_key_list", "index_list", "index_info", "index_xinfo")
    ):
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def guard(engine_v1, answer: str, raw: list, data: list) -> str | None:
    if not data:
        return "No non-error SELECT query has been executed yet. Run a SELECT query before answering."
    if raw:
        kind = engine_v1.parse_observation_table(raw[-1]["observation"])["kind"]
        if kind == "error":
            return "The most recent SQL query failed. Repair it before answering."
        if kind == "empty" and answer not in ("0", "0.0", "0.00"):
            return "The most recent SQL query returned no rows to witness a nonzero answer."
    return None


def terminal_match(answer: str | None, target) -> bool:
    if answer is None:
        return False
    pred = answer.strip().strip("'\"").strip()
    if isinstance(target, str):
        return pred.casefold() == target.strip().casefold()
    try:
        if isinstance(target, int):
            return Decimal(pred.replace(",", "")) == target
        return math.isclose(float(pred.replace(",", "")), target, abs_tol=0.01, rel_tol=0.0001)
    except (InvalidOperation, ValueError):
        return False


def rollout(out: Path, arm: str, task: dict, db: dict, chat) -> dict:
    v1, bi, v2, v21 = engine(out / "frozen-engine")
    question = task["question"]
    prompt = actor_prompt(task, db)
    stage_store = v2.empty_v2_store()
    cache = {}
    for rec in db["metadata_cache"]:
        v2.ingest_v2_receipt(rec["sql"], rec["observation"], "", stage_store)
        cache[cache_key(rec["sql"])] = rec["observation"]
    store = v2.clone_v2_store(stage_store)
    raw, data, trace = [], [], []
    messages = [{"role": "system", "content": PROMPT}, {"role": "user", "content": prompt}]
    submitted = None
    tokens = dict(prompt_tokens=0, completion_tokens=0, total_tokens=0)
    calls = used = blocked_answers = forward = consecutive = hits = 0
    started = time.monotonic()
    with closing(open_readonly(out / "db" / (task["db"] + ".sqlite"))) as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.set_authorizer(read_only_action)
        while calls < CALL_CAP:
            raw_reply, usage, finish = chat(messages)
            calls += 1
            for key in tokens:
                tokens[key] += usage[key]
            event = {"call": calls, "usage": usage, "finish": finish, "reply": raw_reply}
            trace.append(event)
            try:
                action, text = parse_action(raw_reply)
            except ValueError:
                messages.extend([{"role": "assistant", "content": "(invalid or unfinished response)"},
                                 {"role": "user", "content": "Return exactly one QUERY or ANSWER JSON object."}])
                event["decision"] = "format_retry"
                continue
            event.update(action=action, content=text)
            messages.append({"role": "assistant", "content": json.dumps({"action": action, "content": text},
                                                                         ensure_ascii=False)})
            if action == "ANSWER":
                reason, codes = None, []
                if blocked_answers < REJECT_CAP and used < SQL_CAP and calls < CALL_CAP:
                    if arm == ARMS[0]:
                        reason = guard(v1, text, raw, data)
                        codes = ["EXECUTION_GUARD"] if reason else []
                    else:
                        codes, reasons = v21.check_v2_1_answer_contract(question, text, data, store)
                        if reasons:
                            reason = " ".join(reasons)
                if not reason:
                    submitted = text
                    event["decision"] = "submitted"
                    break
                blocked_answers += 1
                event.update(decision="answer_rejected", codes=codes, feedback=reason)
                messages.append({"role": "user", "content": f"Answer withheld: {reason} "
                                  f"Remaining environment queries: {SQL_CAP - used}."})
                continue
            key = cache_key(text)
            if key in cache:
                hits += 1
                event.update(decision="cache_hit", observation=cache[key])
                messages.append({"role": "user", "content": cache[key]})
                continue
            if used == SQL_CAP:
                event["decision"] = "query_budget_exhausted"
                messages.append({"role": "user", "content": "Environment query budget exhausted. Submit an ANSWER."})
                continue
            if arm == ARMS[1] and consecutive < 2 and forward < 6 and calls + 1 < CALL_CAP:
                inter, code, feedback = bi.check_pre_query_contract(text, store)
                if inter:
                    forward += 1
                    consecutive += 1
                    event.update(decision="query_intercepted", code=code, feedback=feedback)
                    messages.append({"role": "user", "content": feedback})
                    continue
            used += 1
            consecutive = 0
            deadline = time.monotonic() + 2.5
            conn.set_progress_handler(lambda: int(time.monotonic() >= deadline), 10000)
            try:
                observation = receipt(conn.execute(text), used)
            except sqlite3.Error as exc:
                observation = f"Query result ({used}/{SQL_CAP} queries used):\n\nERROR: {exc}"
            cache[key] = observation
            rec = {"sql": text, "observation": observation}
            raw.append(rec)
            data_rec = v2.ingest_v2_receipt(text, observation, question, store)
            if data_rec is not None:
                data.append(data_rec)
            event.update(decision="environment_sql", observation=observation)
            messages.append({"role": "user", "content": observation})
    return {
        "id": task["id"], "database": task["db"], "arm": arm, "submitted": submitted,
        "termination": "submitted" if submitted is not None else "actor_call_limit",
        "initial_prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
        "environment_queries": used, "actor_calls": calls, "verifier_calls": 0,
        "cache_hits": hits, "forward_interventions": forward, "answer_rejections": blocked_answers,
        "tokens": tokens, "wall_seconds": round(time.monotonic() - started, 4), "trace": trace,
    }


def load_frozen(out: Path) -> tuple[dict, str]:
    path = out / "freeze.json"
    f = read_json(path)
    if digest(SOURCE) != f["runner_sha256"]:
        raise ValueError("Runner differs from the freeze")
    if digest(out / "protocol.md") != f["protocol_sha256"] or digest(out / "gold-local.json") != f["gold_sha256"]:
        raise ValueError("Protocol or evaluator data differs from the freeze")
    return f, digest(path)


def run(args) -> None:
    f, freeze = load_frozen(args.out)
    url = urlsplit(args.endpoint)
    if url.scheme != "http" or url.hostname != "127.0.0.1" or url.path or url.query or url.fragment or url.username:
        raise ValueError("Use a local inference endpoint such as http://127.0.0.1:18381")
    engine(args.out / "frozen-engine")
    databases = {"_smoke": f["smoke"]["database"]} if args.smoke else f["databases"]
    for db_id, db in databases.items():
        if digest(args.out / "db" / (db_id + ".sqlite")) != db["migrated_sha256"]:
            raise ValueError(f"Migrated database differs from freeze: {db_id}")
    dest = args.out / ("smoke" if args.smoke else "episodes") / args.model
    dest.mkdir(exist_ok=True, parents=True)
    tasks = [f["smoke"]["task"]] if args.smoke else f["tasks"]
    work = [(task, arm) for task in tasks for arm in ARMS]
    random.Random(SEED).shuffle(work)

    def job(task, arm):
        path = dest / f"{task['id']}--{arm}.json"
        if path.exists():
            previous = read_json(path)
            if previous["freeze_sha256"] != freeze or previous["model"] != args.model:
                raise ValueError(f"Cannot resume incompatible episode: {path}")
            return
        result = rollout(args.out, arm, task, databases[task["db"]],
                         lambda messages: complete(args.endpoint, args.model, messages))
        result.update(model=args.model, freeze_sha256=freeze)
        write_json(path, result)

    failures = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        submitted = {pool.submit(job, task, arm): (task, arm) for task, arm in work}
        for count, future in enumerate(as_completed(submitted), 1):
            task, arm = submitted[future]
            try:
                future.result()
            except Exception as exc:
                failures.append({"id": task["id"], "arm": arm, "error": type(exc).__name__, "detail": str(exc)})
            if count == len(work) or count % 12 == 0 or future.exception():
                print(f"{args.model}: {count}/{len(work)} processed, {len(failures)} errors", flush=True)
    if failures:
        failure_path = dest / f"failures-{time.time_ns()}.json"
        write_json(failure_path, failures)
        raise RuntimeError(f"{len(failures)} episodes did not complete; see {failure_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("--out", type=Path, required=True)
    prep.add_argument("--spider", type=Path, required=True)
    prep.add_argument("--engine-dir", type=Path, required=True)
    prep.add_argument("--protocol", type=Path, default=PROTOCOL)
    prep.add_argument("--qwen", type=Path, required=True)
    prep.add_argument("--gemma", type=Path, required=True)
    execute = sub.add_parser("run")
    execute.add_argument("--out", type=Path, required=True)
    execute.add_argument("--model", choices=MODELS, required=True)
    execute.add_argument("--endpoint", required=True)
    execute.add_argument("--workers", type=int, default=24)
    execute.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    (prepare if args.command == "prepare" else run)(args)


if __name__ == "__main__":
    main()
