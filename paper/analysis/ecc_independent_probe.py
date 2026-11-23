#!/usr/bin/env python3
"""Replay frozen execution-guard prefixes and run an independent probe reviewer."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
import hashlib
from pathlib import Path
import random
import shutil
import sqlite3
from urllib.parse import urlsplit

from ecc_retry_control import GUARD, common, require, semantic


SOURCE = Path(__file__).resolve()
PROTOCOL = SOURCE.parents[1] / "ecc-strong-baselines-protocol.md"
ARM = "independent_probe"
REVIEW = """Independently review the scalar proposed above against the original question and the live SQLite database. A successful SQL statement only establishes its observed result. Check whether the query used the requested quantity, unit, population and category. When those depend on how values are stored, use the live schema, small samples, related columns or current lookup tables to verify the interpretation. The historical schema and dictionaries may be stale. Use the receipts already available and issue a QUERY if further evidence could change the answer. Keep the proposed answer if supported, or submit a corrected scalar supported by the receipts.
Use the same QUERY or ANSWER JSON format. If an important discrepancy remains unresolved and you cannot support a scalar, use {"action":"ANSWER","content":"ABSTAIN"}.
Remaining executed SQL queries: {sql}. Remaining model calls: {calls}."""


def trace_path(root, model, task, smoke=False):
    return root / ("smoke" if smoke else "triplets") / model / f"{semantic.task_key(task)}.json"


def guard_episode(path, identity, model, task):
    row = common.read_json(path)
    require((row["freeze_sha256"], row["model"], row["id"], row["condition"], row["database"])
            == (identity, model, task["id"], task["condition"], task["database"]),
            f"Guard identity differs: {path}")
    return row["arms"][GUARD]


def guard_hash(episode):
    payload = common.json.dumps(episode, sort_keys=True, ensure_ascii=False).encode()
    return hashlib.sha256(payload).hexdigest()


def prepare(args):
    index = {}
    model_dirs = dict(zip(common.MODELS, (args.qwen, args.gemma)))
    for study, root in (("money", args.money.resolve()), ("codes", args.codes.resolve())):
        freeze_path = root / "freeze.json"
        freeze = common.read_json(freeze_path)
        identity = common.digest(freeze_path)
        require(tuple(freeze["models"]) == common.MODELS, f"Unexpected model list: {root}")
        for model, files in freeze["model_hashes"].items():
            require(files and all(common.digest(model_dirs[model] / name) == digest
                                  for name, digest in files.items()), f"Model files differ: {model}")
        for condition in freeze["databases"]:
            require(common.digest(root / "db" / f"{condition}.sqlite")
                    == freeze["databases"][condition]["live_sha256"], f"Snapshot differs: {condition}")
        inventory = {}
        for model in freeze["models"]:
            for task, smoke in [(t, False) for t in freeze["tasks"]] + [(freeze["smoke_task"], True)]:
                path = trace_path(root, model, task, smoke)
                inventory[str(path.relative_to(root))] = guard_hash(guard_episode(path, identity, model, task))
        index[study] = {"path": str(root), "freeze_sha256": identity, "guard_hashes": inventory}
    args.out.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(SOURCE, args.out / SOURCE.name)
    shutil.copyfile(PROTOCOL, args.out / "protocol.md")
    common.write_json(args.out / "freeze.json", {
        "studies": index, "runner_sha256": common.digest(SOURCE), "protocol_sha256": common.digest(PROTOCOL),
        "shared_code_sha256": {p.name: common.digest(p) for p in (common.SOURCE, semantic.SOURCE)},
        "review": REVIEW,
    })
    print(f"Frozen {sum(len(entry['guard_hashes']) - len(common.MODELS) for entry in index.values())} reviews", flush=True)


def inputs(out):
    manifest = common.read_json(out / "freeze.json")
    require(manifest["runner_sha256"] == common.digest(SOURCE) and manifest["review"] == REVIEW,
            "Reviewer differs from the freeze")
    require(manifest["protocol_sha256"] == common.digest(out / "protocol.md"), "Protocol differs from the freeze")
    for path in (common.SOURCE, semantic.SOURCE):
        require(common.digest(path) == manifest["shared_code_sha256"][path.name],
                f"Shared controller differs: {path.name}")
    for study, source in manifest["studies"].items():
        root = Path(source["path"])
        identity = source["freeze_sha256"]
        require(common.digest(root / "freeze.json") == identity, f"Original study differs: {study}")
        freeze = common.read_json(root / "freeze.json")
        require(freeze["settings"]["sqlite"] == sqlite3.sqlite_version, "SQLite runtime differs from freeze")
        yield study, root, freeze, source


def replay_prefix(task, database, guard, engines):
    question = task["question"]
    initial = semantic.prompt(task, database)
    engine = engines[2]
    prompt_hash = hashlib.sha256(initial.encode()).hexdigest()
    require(guard["initial_prompt_sha256"] == prompt_hash, "Original prompt changed")
    history = semantic.History([{"role": "system", "content": semantic.PROMPT},
                                {"role": "user", "content": initial}], {}, engine.empty_v2_store())
    for receipt in database["metadata_cache"]:
        history.cache[common.cache_key(receipt["sql"])] = receipt["observation"]
        engine.ingest_v2_receipt(receipt["sql"], receipt["observation"], "", history.store)
    for recorded in guard["trace"]:
        event = {key: recorded[key] for key in ("call", "reply", "usage", "finish", "action", "content")
                 if key in recorded}
        plan = semantic.decide(history, event, False, question, engines)
        require(event["call"] == len(history.trace) + 1 and plan["decision"] == recorded["decision"],
                "Original guard decision changed")
        if plan["decision"] != "environment_sql":
            semantic.apply(history, event, plan, None, question, engine)
            require(history.trace[-1] == recorded, "Original guard action changed")
            continue
        sql, observation = event["content"], recorded["observation"]
        history.trace.append(recorded)
        history.messages.extend([
            {"role": "assistant", "content": common.json.dumps(
                {"action": "QUERY", "content": sql}, ensure_ascii=False)},
            {"role": "user", "content": observation},
        ])
        history.used += 1
        history.consecutive = 0
        history.cache[common.cache_key(sql)] = observation
        history.raw.append({"sql": sql, "observation": observation})
        parsed = engine.ingest_v2_receipt(sql, observation, question, history.store)
        if parsed is not None:
            history.data.append(parsed)
    require(semantic.episode(history, GUARD, prompt_hash) == guard, "Guard prefix did not reproduce exactly")
    return history


def rollout(root, task, database, guard, engines, chat):
    history = replay_prefix(task, database, guard, engines)
    proposal = history.submitted
    prefix_calls = len(history.trace)
    if proposal is None or prefix_calls >= semantic.CALL_CAP:
        return {"submitted": proposal, "termination": "no_review_budget" if proposal else "no_proposal",
                "initial_review_sha256": None, "trace": []}
    history.submitted = None
    history.messages.append({"role": "user", "content": REVIEW.replace("{sql}", str(semantic.SQL_CAP - history.used))
                             .replace("{calls}", str(semantic.CALL_CAP - prefix_calls))})
    prompt_hash = hashlib.sha256(common.json.dumps(history.messages, ensure_ascii=False).encode()).hexdigest()
    termination = "review_call_limit"
    with closing(common.open_readonly(root / "db" / f"{task['db_key']}.sqlite")) as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.set_authorizer(common.read_only_action)
        while history.ready():
            event = semantic.propose(history, chat)
            if event.get("action") == "ANSWER" and event["content"] == "ABSTAIN":
                history.trace.append({**event, "decision": "withheld_by_reviewer"})
                termination = "withheld_by_reviewer"
                break
            plan = semantic.decide(history, event, False, task["question"], engines)
            semantic.apply(history, event, plan, conn, task["question"], engines[2])
            if plan["decision"] == "submitted":
                termination = "submitted"
    return {"submitted": proposal if termination == "review_call_limit" else history.submitted,
            "termination": termination, "initial_review_sha256": prompt_hash, "trace": history.trace[prefix_calls:]}


def jobs(out, model, smoke=False):
    for study, root, freeze, source in inputs(out):
        tasks = freeze["tasks"] if not smoke else ([freeze["smoke_task"]] if study == "money" else [])
        for task in tasks:
            path = trace_path(root, model, task, smoke)
            guard = guard_episode(path, source["freeze_sha256"], model, task)
            digest = guard_hash(guard)
            require(digest == source["guard_hashes"][str(path.relative_to(root))], f"Guard history differs: {path}")
            yield study, root, freeze, task, guard, digest


def review_path(out, study, model, task, smoke=False):
    return out / ("smoke" if smoke else "reviews") / study / model / f"{semantic.task_key(task)}.json"


def run(args):
    endpoint = urlsplit(args.endpoint)
    require(endpoint.scheme == "http" and endpoint.hostname == "127.0.0.1"
            and not (endpoint.path or endpoint.query or endpoint.fragment or endpoint.username),
            "Expected localhost inference endpoint")
    freeze_sha = common.digest(args.out / "freeze.json")
    work = list(jobs(args.out, args.model, args.smoke))
    random.Random(common.SEED).shuffle(work)
    engines = common.engine(work[0][1] / "frozen-engine")
    for root in {entry[1] for entry in work}:
        engine_hashes = work[0][2]["engine_files"]
        require(all(common.digest(root / "frozen-engine" / name) == digest
                    for name, digest in engine_hashes.items()), "Frozen engine differs between studies")
    for root, key, digest in {(root, task["db_key"], freeze["databases"][task["db_key"]]["live_sha256"])
                              for _, root, freeze, task, _, _ in work}:
        require(common.digest(root / "db" / f"{key}.sqlite") == digest, f"Snapshot differs: {key}")

    def job(entry):
        study, root, freeze, task, guard, digest = entry
        path = review_path(args.out, study, args.model, task, args.smoke)
        identity = {"freeze_sha256": freeze_sha, "guard_sha256": digest, "study": study, "model": args.model,
                    **{key: task[key] for key in ("id", "condition", "database")}}
        if path.exists():
            record = common.read_json(path)
            require(all(record[key] == value for key, value in identity.items()), f"Review identity differs: {path}")
            return
        review = rollout(root, task, freeze["databases"][task["db_key"]], guard, engines,
                         lambda messages: common.complete(args.endpoint, args.model, messages))
        if args.smoke:
            require(review["trace"] and common.terminal_match(review["submitted"], freeze["smoke_gold"]),
                    f"Smoke review returned {review['submitted']}")
        path.parent.mkdir(parents=True, exist_ok=True)
        common.write_json(path, {**identity, **review})

    failures = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        pending = {pool.submit(job, entry): entry for entry in work}
        for count, future in enumerate(as_completed(pending), 1):
            if error := future.exception():
                entry = pending[future]
                failures.append({"study": entry[0], "id": semantic.task_key(entry[3]), "error": repr(error)})
            if count % 8 == 0 or count == len(work) or error:
                print(f"{args.model}: {count}/{len(work)} processed, {len(failures)} errors", flush=True)
    if failures:
        common.write_json(args.out / f"failures-{args.model}.json", failures)
        raise RuntimeError(f"{len(failures)} incomplete reviews")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    command = actions.add_parser("prepare")
    for key in ("out", "money", "codes", "qwen", "gemma"):
        command.add_argument(f"--{key}", type=Path, required=True)
    command = actions.add_parser("run")
    command.add_argument("--out", type=Path, required=True)
    command.add_argument("--endpoint", required=True)
    command.add_argument("--model", choices=common.MODELS, required=True)
    command.add_argument("--workers", type=int, default=12)
    command.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    (prepare if args.action == "prepare" else run)(args)


if __name__ == "__main__":
    main()
