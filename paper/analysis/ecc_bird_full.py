#!/usr/bin/env python3
"""Run four matched review policies on all original BIRD Dev questions."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from copy import deepcopy
import csv
from dataclasses import dataclass, field
import json
from pathlib import Path
import random
import re
import shutil
import sqlite3
import time
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

import ecc_matched_stage as common


SOURCE = Path(__file__).resolve()
PROTOCOL = SOURCE.parents[1] / "ecc-bird-full-protocol.md"
MODEL = "gemma-4-31b-it"
SEED, CALL_CAP, SQL_CAP, TOKEN_CAP = 42, 6, 5, 1024
PREVIEW, SQL_SECONDS = 8, 10
GUARD, GENERIC, TARGETED, PROBE = ARMS = ("guard", "generic_retry", "targeted_ecc", "independent_probe")
USAGE = ("prompt_tokens", "completion_tokens")
SYSTEM = """You solve BIRD text-to-SQL questions using SQLite. Use the exact question, the provided evidence, and the current database schema and descriptions. Return one JSON object only. To request a read-only data check, return {"action":"QUERY","content":"one SQLite statement"}. To submit your answer, return {"action":"ANSWER","content":"one SQLite SELECT statement that returns the full answer"}. Submit SQL rather than a scalar or prose. The tool previews up to eight rows. Do not add a row limit unless the question requires it. You have at most five executed SQL statements and six model calls, including the proposal."""
GENERIC_REVIEW = """Recheck the proposed SQL against the original question, evidence and current database. Query the database if needed. Return an ANSWER with revised SQL if it resolves a problem, or {"action":"ANSWER","content":"KEEP"} to retain the proposal."""
TARGETED_REVIEW = """Recheck the proposed SQL against the original question, evidence and current database. Inspect the following possible gaps in the proposal:
{issues}
Query the database if needed. Return an ANSWER with revised SQL if it resolves a problem, or {keep} to retain the proposal."""
PROBE_REVIEW = """Independently review the proposed SQL against the original question, evidence and current database. Successful execution only establishes the observed result. Check the requested output, filters, join grain, aggregation, units and value encodings. Use existing receipts, column descriptions and small data probes when they could change the answer. Return an ANSWER with revised SQL if supported, or {"action":"ANSWER","content":"KEEP"} to retain the proposal."""
EXPECTED_COUNTS = {"simple": 925, "moderate": 464, "challenging": 145}
EXPECTED_DEV_JSON = "630272f2b1c44d8cef2c3b246f623355cf0bbc1e832c81061df895530dfc2f06"


def read_text(path):
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def describe(paths):
    documented = []
    for path in paths:
        lines = [path.stem]
        for row in csv.DictReader(read_text(path).splitlines(keepends=True)):
            column = (row.get("original_column_name") or "").strip()
            phrases = []
            for key in ("column_name", "column_description", "data_format", "value_description"):
                phrase = " ".join((row.get(key) or "").split())
                if phrase and phrase.casefold() != column.casefold() and phrase not in phrases:
                    phrases.append(phrase)
            if column and phrases:
                lines.append(f"{column}: " + "; ".join(phrases))
        if len(lines) > 1:
            documented.append("\n".join(lines))
    return "\n\n".join(documented)


def db_file(dataset, db_id):
    return dataset / "dev_databases" / db_id / f"{db_id}.sqlite"


def prepare(args):
    from collections import Counter
    dataset = args.dataset.resolve()
    dev = dataset / "dev.json"
    if common.digest(dev) != EXPECTED_DEV_JSON:
        raise ValueError("Expected the official BIRD release dated 2024-06-27")
    original = common.read_json(dev)
    fields = ("question_id", "db_id", "question", "evidence", "difficulty")
    tasks = [{field: item[field] for field in fields} for item in original]
    if ([t["question_id"] for t in tasks] != list(range(1534))
            or Counter(t["difficulty"] for t in tasks) != EXPECTED_COUNTS):
        raise ValueError("The official split inventory differs")
    ids = sorted({t["db_id"] for t in tasks})
    if len(ids) != 11:
        raise ValueError("The official database inventory differs")
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / "engine").mkdir()
    for name in common.ENGINES:
        shutil.copyfile(args.engine / name, out / "engine" / name)
    common.engine(out / "engine")
    common.write_json(out / "tasks.json", tasks)
    databases = {}
    for db_id in ids:
        path = db_file(dataset, db_id)
        docs = sorted(path.parent.glob("database_description/*.csv"))
        with closing(common.open_readonly(path)) as conn:
            schema = conn.execute(
                "SELECT name, sql FROM sqlite_master WHERE type IN ('table', 'view') "
                "AND name NOT LIKE 'sqlite_%' AND sql IS NOT NULL ORDER BY name").fetchall()
            columns = {name.casefold(): [r[1].casefold() for r in conn.execute(
                        f"PRAGMA table_xinfo({common.identifier(name)})")] for name, _ in schema}
        databases[db_id] = {"ddl": "\n\n".join(sql.rstrip(";") + ";" for _, sql in schema),
                            "columns": columns, "descriptions": describe(docs), "sha256": common.digest(path),
                            "docs": {d.name: common.digest(d) for d in docs}}
    common.write_json(out / "schemas.json", databases)
    shutil.copyfile(SOURCE, out / SOURCE.name)
    shutil.copyfile(common.SOURCE, out / common.SOURCE.name)
    shutil.copyfile(PROTOCOL, out / "protocol.md")
    freeze_files = ("tasks.json", "schemas.json", "protocol.md", SOURCE.name, common.SOURCE.name)
    manifest = {
        "dataset": str(dataset), "release": "dev_20240627", "tasks": len(tasks), "databases": ids,
        "source_json_sha256": EXPECTED_DEV_JSON, "sqlite": sqlite3.sqlite_version,
        "model": MODEL, "thinking": False, "temperature": 0, "seed": SEED, "calls": CALL_CAP,
        "sql": SQL_CAP, "max_output_tokens_per_call": TOKEN_CAP, "preview": PREVIEW, "sql_seconds": SQL_SECONDS,
        "inference_image": args.image,
        "model_files": {name: common.digest(args.model_path / name) for name in
                        ("config.json", "tokenizer.json", "tokenizer_config.json", "model.safetensors.index.json")},
        "files": {name: common.digest(out / name) for name in freeze_files},
    }
    common.write_json(out / "freeze.json", manifest)
    print(f"Frozen {len(tasks)} official questions across {len(ids)} databases", flush=True)


def load(out):
    frozen = common.read_json(out / "freeze.json")
    for name, digest in frozen["files"].items():
        if common.digest(out / name) != digest:
            raise ValueError(f"Frozen file changed: {name}")
    for source in (SOURCE, common.SOURCE):
        if common.digest(source) != frozen["files"][source.name]:
            raise ValueError(f"Runner source changed: {source.name}")
    tasks, schemas = (common.read_json(out / name) for name in ("tasks.json", "schemas.json"))
    if sqlite3.sqlite_version != frozen["sqlite"]:
        raise ValueError("SQLite version differs")
    return frozen, tasks, schemas


def initial_messages(task, schema):
    content = (f"SQLite schema:\n{schema['ddl']}\n\nColumn documentation:\n{schema['descriptions']}\n\n"
               f"Question:\n{task['question']}\n\nProvided evidence:\n{task['evidence']}")
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": content}]


@dataclass
class History:
    messages: list[dict]
    store: dict
    trace: list[dict] = field(default_factory=list)
    cache: dict = field(default_factory=dict)
    queries: int = 0


def prompt_call(endpoint, messages):
    request = Request(
        endpoint + "/v1/chat/completions",
        data=json.dumps({"model": MODEL, "messages": messages, "temperature": 0, "top_p": 1,
                         "top_k": -1, "seed": SEED, "max_tokens": TOKEN_CAP,
                         "chat_template_kwargs": {"enable_thinking": False}}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=300) as response:
        body = json.load(response)
    if body["model"] != MODEL:
        raise ValueError(f"Unexpected model returned from {endpoint}")
    choice = body["choices"][0]
    return choice["message"].get("content") or "", {key: body["usage"][key] for key in USAGE}, choice["finish_reason"]


def preview_cell(value):
    if value is None:
        return "NULL"
    return str(value).replace("\n", "\\n").replace("\r", "\\r")[:140]


def legacy_observation(columns, rows):
    if not rows:
        return "Query result (read-only):\n\n(no results)"
    values = [[preview_cell(v) for v in row] for row in rows]
    widths = [max(len(col), *(len(row[i]) for row in values)) for i, col in enumerate(columns)]
    fmt = lambda row: " | ".join(text.ljust(w) for text, w in zip(row, widths))
    return "Query result (read-only):\n\n" + "\n".join(
        [fmt(columns), "-+-".join("-" * w for w in widths), *(fmt(row) for row in values)])


def execute(conn, hist, sql):
    key = common.cache_key(sql)
    if key in hist.cache:
        return hist.cache[key], False
    if hist.queries >= SQL_CAP:
        return {"status": "budget", "display": "SQL budget exhausted."}, False
    hist.queries += 1
    deadline = time.monotonic() + SQL_SECONDS
    conn.set_progress_handler(lambda: int(time.monotonic() > deadline), 10_000)
    try:
        cur = conn.execute(sql)
        if not cur.description:
            raise sqlite3.OperationalError("Expected a query with a result set")
        rows = cur.fetchmany(PREVIEW + 1)
        cols = [row[0] for row in cur.description]
        result = {"status": "ok", "columns": cols, "rows": rows[:PREVIEW], "more": len(rows) > PREVIEW}
        result["zero_scalar"] = len(rows) == 1 and len(cols) == 1 and rows[0][0] == 0
        receipt = legacy_observation(cols, result["rows"])
        result["legacy"] = receipt
        shortened = "\n".join(line[:1000] for line in receipt.splitlines())
        limitation = "\n(Additional rows are omitted from the preview.)" if result["more"] else ""
        result["display"] = shortened + limitation
        # Binary values are displayed as text to keep the trace JSON serializable.
        del result["rows"]
    except sqlite3.Error as error:
        result = {"status": "error", "display": f"SQLite execution failed: {error}"}
    hist.cache[key] = result
    return result, True


def propose(conn, hist, task, chat, engine, previous=None):
    while len(hist.trace) < CALL_CAP:
        raw, usage, finish = chat(hist.messages)
        event = {"reply": raw, "usage": usage, "finish": finish, "executed": False}
        hist.trace.append(event)
        try:
            action, content = common.parse_action(raw)
        except ValueError:
            hist.messages.extend([
                {"role": "assistant", "content": "(Invalid or unfinished response.)"},
                {"role": "user", "content": "Return exactly one QUERY or ANSWER JSON object."},
            ])
            continue
        event.update(action=action, content=content)
        hist.messages.append({"role": "assistant", "content": json.dumps({"action": action, "content": content})})
        if action == "ANSWER" and previous is not None and content == "KEEP":
            event["decision"] = "keep"
            return previous, None
        if action == "ANSWER" and not re.match(r"(?is)^\s*(?:SELECT|WITH)\b", content):
            observation, executed = {"status": "error", "display": "Submit one complete SELECT statement."}, False
        else:
            observation, executed = execute(conn, hist, content)
        status = observation["status"]
        event.update(executed=executed, status=status, observation=observation["display"])
        hist.messages.append({"role": "user", "content": observation["display"]})
        if action == "ANSWER" and status == "ok":
            event["decision"] = "submitted"
            return content, observation
        if status == "ok":
            engine.ingest_v2_receipt(content, observation["legacy"], task["question"], hist.store)
        if status == "budget" and previous is not None:
            break
    return previous, None


def check_proposal(question, sql, receipt, store, engines):
    v1, _, v2, v21 = engines
    tables, aliases = v1.extract_tables_and_aliases(sql)
    flags = {}

    if receipt["zero_scalar"] or not receipt["more"] and "(no results)" in receipt["legacy"]:
        missing = [f"{p['table']}.{p['col']}" for p in v1.extract_where_predicates(sql, tables, aliases)
                   if p["table"] and ((p["table"], p["col"]) not in store["nonnull_cols"] or p["op"] == "LIKE")]
        if missing:
            flags["C3_UNANCHORED_ZERO"] = ("The query returns zero or no rows under unverified filter values on "
                                          + ", ".join(dict.fromkeys(missing))
                                          + ". Inspect live values before accepting the empty or zero result.")
    unit_columns = v2.extract_unit_or_encoding_columns_in_sql(sql, tables, aliases)
    raw_columns = store["raw_sampled_cols"]
    for table, column in unit_columns:
        schema = store["schemas"].get(table, set())
        if column not in schema:
            continue
        if (table, column) not in raw_columns and re.search(r"prc|price|cost|ts|timestamp|epoch", column, re.I):
            flags.setdefault("C3b_UNANCHORED_UNIT_SCALE", []).append(f"{table}.{column}")
        for sibling in v2.find_sibling_columns(column, schema):
            if (table, sibling) not in raw_columns:
                flags.setdefault("C3b_UNINSPECTED_SIBLING_COLUMN", []).append(f"{table}.{column} and {table}.{sibling}")
    if "C3b_UNANCHORED_UNIT_SCALE" in flags:
        flags["C3b_UNANCHORED_UNIT_SCALE"] = ("Inspect raw values to confirm the scale of "
                                              + ", ".join(flags["C3b_UNANCHORED_UNIT_SCALE"]) + ".")
    if "C3b_UNINSPECTED_SIBLING_COLUMN" in flags:
        flags["C3b_UNINSPECTED_SIBLING_COLUMN"] = ("Compare values in related columns "
                                                 + ", ".join(flags["C3b_UNINSPECTED_SIBLING_COLUMN"]) + ".")
    outer = v1.detect_outer_scope_capture(sql, store["schemas"])
    if outer:
        flags["C4a_OUTER_SCOPE_CAPTURE"] = str(outer) + ". Check subquery column scope and qualify references."
    if v1.has_tautological_ratio(sql):
        flags["C4b_TAUTOLOGICAL_RATIO"] = "Check that the denominator WHERE clause includes the full denominator population."
    if v1.has_date_upper_bound_truncation(sql):
        flags["C4c_DATE_UPPER_BOUND_TRUNCATION"] = "Check whether the upper date bound includes the full final day."
    if v1.detect_join_fanout_grain_mismatch(question, sql):
        flags["C4d_JOIN_FANOUT_GRAIN_MISMATCH"] = "Check whether the joins multiply rows of the entity being counted."
    if v21.UNIVERSAL_EXCLUSION_RE.search(question) and re.search(r"!=|<>", sql) and not v21.ANTI_JOIN_SQL_RE.search(sql):
        flags["C4e_EXISTENTIAL_NEGATION_FALLACY"] = "Verify whether exclusion needs to hold for every related row."
    return flags


def arm(history, sql):
    return {"sql": sql, "model_calls": len(history.trace), "environment_queries": history.queries,
            **{key: sum(event["usage"][key] for event in history.trace) for key in USAGE}}


def rollout(path, task, schema, engines, chat):
    store = engines[2].empty_v2_store()
    store["schemas"].update({name: set(cols) for name, cols in schema["columns"].items()})
    store["tables"].update(schema["columns"])
    store["pragma_certified_tables"].update(schema["columns"])
    shared = History(initial_messages(task, schema), store)
    arms, continuations = {}, {}
    flags = {}
    with closing(common.open_readonly(path)) as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.set_authorizer(common.read_only_action)
        first, receipt = propose(conn, shared, task, chat, engines[2])
        arms[GUARD] = arm(shared, first)
        if first is not None and len(shared.trace) < CALL_CAP:
            flags = check_proposal(task["question"], first, receipt, store, engines)
        for policy in (GENERIC, TARGETED, PROBE):
            if first is None or len(shared.trace) >= CALL_CAP or policy != PROBE and not flags:
                arms[policy] = arms[GUARD]
                continue
            history = deepcopy(shared)
            if policy == TARGETED:
                text = TARGETED_REVIEW.format(issues="\n".join(f"- {msg}" for msg in flags.values()),
                                              keep='{"action":"ANSWER","content":"KEEP"}')
            else:
                text = GENERIC_REVIEW if policy == GENERIC else PROBE_REVIEW
            history.messages[-1] = {"role": "user", "content": history.messages[-1]["content"] + "\n\n"
                                    + text + f"\nRemaining SQL: {SQL_CAP - history.queries}. "
                                    f"Remaining calls: {CALL_CAP - len(history.trace)}."}
            final, _ = propose(conn, history, task, chat, engines[2], previous=first)
            arms[policy] = arm(history, final)
            continuations[policy] = history.trace[len(shared.trace):]
    return {"question_id": task["question_id"], "db_id": task["db_id"], "fork_trigger": list(flags),
            "rule_messages": flags, "arms": arms, "shared_trace": shared.trace, "continuations": continuations}


def run(args):
    out = args.out.resolve()
    frozen, tasks, schemas = load(out)
    identity = common.digest(out / "freeze.json")
    dataset = Path(frozen["dataset"])
    engines = common.engine(out / "engine")
    for endpoint in args.endpoint:
        url = urlsplit(endpoint)
        if url.scheme != "http" or url.hostname != "127.0.0.1" or url.path or url.query or url.fragment:
            raise ValueError("Use local inference endpoints")
    for db_id in frozen["databases"]:
        if common.digest(db_file(dataset, db_id)) != schemas[db_id]["sha256"]:
            raise ValueError(f"Database snapshot changed: {db_id}")
    if args.smoke:
        # Use a small unscored interface check without creating any new benchmark items.
        tasks = [tasks[0], tasks[600], tasks[1000], tasks[-1]]
    random.Random(SEED).shuffle(tasks)
    destination = out / ("smoke" if args.smoke else "rows")
    destination.mkdir(exist_ok=True)

    def job(task, endpoint):
        qid, db_id = task["question_id"], task["db_id"]
        row = destination / f"{qid}.json"
        if row.exists():
            old = common.read_json(row)
            if (old["freeze_sha256"], old["question_id"], old["db_id"]) != (identity, qid, db_id):
                raise ValueError(f"Existing row has the wrong identity: {row}")
            return
        result = rollout(db_file(dataset, db_id), task, schemas[db_id], engines,
                         lambda messages: prompt_call(endpoint, messages))
        common.write_json(row, {**result, "freeze_sha256": identity})

    failures = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        pending = {pool.submit(job, task, args.endpoint[i % len(args.endpoint)]): task
                   for i, task in enumerate(tasks)}
        for count, future in enumerate(as_completed(pending), 1):
            if error := future.exception():
                failures.append({"question_id": pending[future]["question_id"], "exception": repr(error)})
            if count % 50 == 0 or count == len(tasks) or error:
                print(f"{count}/{len(tasks)} processed, {len(failures)} errors", flush=True)
    if failures:
        common.write_json(out / f"failures-{time.time_ns()}.json", failures)
        raise RuntimeError(f"{len(failures)} incomplete episodes; rerun will resume missing items")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    build = actions.add_parser("prepare")
    for key in ("out", "dataset", "engine", "model-path"):
        build.add_argument(f"--{key}", type=Path, required=True)
    build.add_argument("--image", required=True)
    simulate = actions.add_parser("run")
    simulate.add_argument("--out", type=Path, required=True)
    simulate.add_argument("--endpoint", action="append", required=True)
    simulate.add_argument("--workers", type=int, default=80)
    simulate.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    (prepare if args.action == "prepare" else run)(args)


if __name__ == "__main__":
    main()
