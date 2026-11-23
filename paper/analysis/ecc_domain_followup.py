#!/usr/bin/env python3
"""Freeze, replay, run, and grade the EGAB official statistics pilot."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from copy import deepcopy
import hashlib
from pathlib import Path
import random
import shutil
import sqlite3
from urllib.parse import urlsplit
from urllib.request import urlopen

import sqlglot

import ecc_domain_evidence as evidence
import ecc_retry_control as retry
from ecc_retry_control import ARMS, GENERIC, GUARD, TARGETED, common, require, semantic

SOURCE = Path(__file__).resolve()
PROTOCOL = SOURCE.parents[1] / "ecc-domain-followup-protocol.md"
CHECK = Path(evidence.__file__)
PROMPT = """Answer the database question with one JSON object per turn:
{"action":"QUERY","content":"one SQLite statement"} or
{"action":"ANSWER","content":"the exact scalar answer"}.
Use SQLite observations to verify the answer. Use the value ABSTAIN if the
available evidence cannot settle the answer. You have up to 12 environment
queries; result displays are capped at 50 rows."""
GENERIC_FEEDBACK = (
    "Recheck your answer against the question and the database. "
    "If you need more evidence, run a query. Submit ABSTAIN if the evidence cannot settle the answer."
)
NO_WITNESS = evidence.Check(
    "MISSING_REPLACEMENT_WITNESS",
    "Verify the new proposed answer with a fact-table query. If the evidence cannot settle the answer, submit ABSTAIN.",
    {},
)


def prompt(task, database):
    return task["question"] + "\n\nAvailable schema and documentation:\n" + database["historical_schema"]


def checked_fields(db, metadata_dir):
    # Load each dictionary once; online checks use the same frozen snapshot for both reviewers.
    tables = common.main_tables(db)
    if "occupation_dictionary" in tables:
        pairs = db.execute("SELECT DISTINCT OCCP, SOCP FROM occupation_dictionary").fetchall()
        fields = {
            column: {"dictionary": "occupation_dictionary", "codes": sorted({r[i].strip() for r in pairs if r[i]})}
            for i, column in enumerate(("occp", "socp"))
        }
        return {"facts": ["people"], "fields": {"occupation_dictionary": fields, "people": {"occp": fields["occp"]}},
                "initialization_queries": 2}
    stats = [table for table in tables if table.startswith("stat_")]
    if not stats:
        return {"facts": [], "fields": {}, "initialization_queries": 1}
    if len(stats) == 1:
        entries = db.execute("SELECT ?, dimension, code FROM dimension_dictionary", (stats[0],)).fetchall()
    else:
        entries = db.execute("SELECT fact_table, dimension, code FROM dimension_dictionary").fetchall()
    fields = {}
    for table, dimension, code in entries:
        detail = fields.setdefault(table.casefold(), {}).setdefault(
            dimension, {"dictionary": "dimension_dictionary", "codes": [], "overlaps": []}
        )
        detail["codes"].append(code)
    for table in stats:
        folder = table.removeprefix("stat_")
        groups_path = metadata_dir / f"{folder}-CategoryGroups.json"
        if not groups_path.exists():
            fetch_groups(groups_path, folder)
        groups = common.read_json(groups_path)["records"]
        dimensions = fields.get(table.casefold(), {})
        for dimension, detail in dimensions.items():
            rows = common.read_json(metadata_dir / f"{folder}-{dimension}.json")["records"]
            detail["overlaps"] = evidence.make_overlaps(rows, [g for g in groups if g["DimensionKey"] == dimension])
        fields[table.casefold()] = {dim.casefold(): detail for dim, detail in dimensions.items()}
    return {"facts": [t.casefold() for t in stats], "fields": fields, "initialization_queries": 2}


def fetch_groups(path, identifier):
    url = f"https://opendata.cbs.nl/ODataApi/OData/{identifier}/CategoryGroups"
    page_url = url
    records = []
    while page_url:
        with urlopen(page_url, timeout=20) as response:
            page = common.json.load(response)
        records.extend(page["value"])
        page_url = page.get("odata.nextLink")
    common.write_json(path, {"source": url, "records": records})


def sources():
    return {**retry.source_files(), SOURCE.name: SOURCE, CHECK.name: CHECK}


def prepare(root, pilot):
    require(not (root / "freeze.json").exists(), "Inputs are already frozen")
    prior = common.read_json(pilot / "freeze.json")
    selected = common.read_json(root / "locust-inputs.json")
    tasks, databases = selected["tasks"], selected["databases"]
    require(len(tasks) == 12 and not {t["id"] for t in tasks} & {t["id"] for t in prior["tasks"]},
            "Expected twelve new LOCuST questions")
    gold = common.read_json(root / "locust-gold.json")
    replay_gold = common.read_json(pilot / "gold-local.json")
    for old in prior["tasks"]:
        if old["condition"].startswith("acs_"):
            task = {**old, "condition": "diagnostic_" + old["condition"]}
            tasks.append(task)
            gold[task["id"]] = replay_gold[task["id"]]
    for key in [t["db_key"] for t in tasks if t["condition"].startswith("diagnostic_")] + ["smoke"]:
        shutil.copyfile(pilot / "db" / f"{key}.sqlite", root / "db" / f"{key}.sqlite")
        databases[key] = prior["databases"][key]
    shutil.copytree(pilot / "frozen-engine", root / "frozen-engine", dirs_exist_ok=True)
    metadata_dir = root / "cbs-metadata"
    for key, database in databases.items():
        path = root / "db" / f"{key}.sqlite"
        require(common.digest(path) == database["live_sha256"], f"Database identity mismatch: {key}")
        with closing(common.open_readonly(path)) as db:
            database["review_metadata"] = checked_fields(db, metadata_dir)
    for name, filename in sources().items():
        shutil.copyfile(filename, root / name)
    shutil.copyfile(PROTOCOL, root / "protocol.md")
    common.write_json(root / "gold-local.json", gold)
    freeze = {
        "parent_freeze_sha256": common.digest(pilot / "freeze.json"),
        "locust_question_commit": prior["locust_question_commit"],
        "locust_questions_sha256": prior["locust_questions_sha256"],
        "sqlite": sqlite3.sqlite_version, "sqlglot": sqlglot.__version__,
        "settings": {**prior["settings"], "generic_feedback": GENERIC_FEEDBACK, "system_prompt": PROMPT},
        **{name: prior[name] for name in ("runtime_image", "engine_files", "model_hashes", "models", "arms",
                                             "smoke_task", "smoke_gold")},
        "actor_artifacts": {name: common.digest(root / name) for name in (*sources(), "protocol.md")},
        "scoring_artifacts": {name: common.digest(root / name) for name in
                              ("gold-local.json", "locust-reference.json", "locust-gold.json")},
        "cbs_metadata_sha256": {p.name: common.digest(p) for p in sorted(metadata_dir.glob("*.json"))},
        "tasks": tasks, "databases": databases,
    }
    common.write_json(root / "freeze.json", freeze)
    print(f'Frozen {len(tasks)} tasks: {common.digest(root / "freeze.json")}', flush=True)


def load(root):
    path = root / "freeze.json"
    freeze = common.read_json(path)
    require(freeze["sqlite"] == sqlite3.sqlite_version and freeze["sqlglot"] == sqlglot.__version__,
            "Runner versions differ from the frozen experiment")
    for name, filename in sources().items():
        require(common.digest(filename) == freeze["actor_artifacts"][name], f"Code differs from freeze: {name}")
    return freeze, common.digest(path)


def check_answer(history, event, database, parsereceipt):
    check, witness = evidence.review(history.trace, event["content"], database["review_metadata"], parsereceipt)
    if witness is None and any("review_evidence" in e for e in history.trace):
        return NO_WITNESS
    return check


def review_plan(history, event, check, arm):
    remaining = (history.rejections < semantic.REJECT_CAP and history.used < semantic.SQL_CAP
                 and event["call"] < semantic.CALL_CAP)
    return {
        "decision": "answer_rejected" if remaining else "withheld",
        "codes": [check.code],
        "feedback": GENERIC_FEEDBACK if arm == GENERIC else check.feedback,
        "review_evidence": check.evidence,
    }


def rollout(root, task, database, model, complete):
    v1, _, v2, _ = engines = common.engine(root / "frozen-engine")
    question = task["question"]
    initial = prompt(task, database)
    shared = semantic.History([{"role": "system", "content": PROMPT}, {"role": "user", "content": initial}],
                              {}, v2.empty_v2_store())
    for receipt in database["metadata_cache"]:
        shared.cache[common.cache_key(receipt["sql"])] = receipt["observation"]
        v2.ingest_v2_receipt(receipt["sql"], receipt["observation"], "", shared.store)
    branches = dict.fromkeys(ARMS, shared)
    first = None

    def propose(history, arm=None):
        event = semantic.propose(history, complete)
        base = semantic.decide(history, event, False, question, engines)
        if event.get("action") == "ANSWER" and event["content"].casefold() == "abstain":
            return event, {"decision": "actor_abstained"}, None
        if arm != GUARD and base["decision"] == "submitted":
            check = check_answer(history, event, database, v1.parse_observation_table)
            if check and arm is not None:
                return event, review_plan(history, event, check, arm), None
            return event, base, check
        return event, base, None

    def apply(history, event, decision, conn):
        if decision["decision"] in ("withheld", "actor_abstained"):
            history.trace.append({**event, **decision})
        else:
            semantic.apply(history, event, decision, conn, question, v2)

    def ready(history):
        return history.ready() and (not history.trace or history.trace[-1]["decision"] not in
                                    ("withheld", "actor_abstained"))

    with closing(common.open_readonly(root / "db" / f"{task['db_key']}.sqlite")) as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.set_authorizer(common.read_only_action)
        while ready(shared):
            event, base, check = propose(shared)
            if check is None:
                apply(shared, event, base, conn)
                continue
            proposed = {GUARD: base, **{arm: review_plan(shared, event, check, arm) for arm in (GENERIC, TARGETED)}}
            order = [GENERIC, TARGETED]
            random.Random(f"{common.SEED}:{model}:{semantic.task_key(task)}").shuffle(order)
            first = {"call": event["call"], "plans": proposed, "continuation": order}
            for arm in [GUARD, *order]:
                history = branches[arm] = deepcopy(shared)
                apply(history, event, proposed[arm], conn)
                while ready(history):
                    followup, decision, _ = propose(history, arm)
                    apply(history, followup, decision, conn)
            break
    prompt_hash = hashlib.sha256(initial.encode()).hexdigest()
    episodes = {}
    for arm, history in branches.items():
        result = semantic.episode(history, arm, prompt_hash)
        last = history.trace[-1]["decision"]
        if last in ("withheld", "actor_abstained"):
            result["termination"] = last
        episodes[arm] = result
    return {
        "id": task["id"], "model": model, "database": task["database"], "condition": task["condition"],
        "shared_calls": len(shared.trace) + int(first is not None), "shared_sql": shared.used,
        "first_difference": first, "arms": episodes,
    }


def run(args):
    root = args.run_dir
    freeze, identity = load(root)
    endpoint = urlsplit(args.endpoint)
    require(endpoint.scheme == "http" and endpoint.hostname == "127.0.0.1" and not (
        endpoint.path or endpoint.query or endpoint.fragment or endpoint.username
    ), "Use a localhost inference endpoint")
    common.engine(root / "frozen-engine")
    tasks = [freeze["smoke_task"]] if args.smoke else list(freeze["tasks"])
    target = root / ("smoke" if args.smoke else "triplets") / args.model
    target.mkdir(parents=True, exist_ok=True)
    for key in {t["db_key"] for t in tasks}:
        require(common.digest(root / "db" / f"{key}.sqlite") == freeze["databases"][key]["live_sha256"],
                f"Database differs from freeze: {key}")
    random.Random(common.SEED).shuffle(tasks)

    def job(task):
        key = semantic.task_key(task)
        path = target / f"{key}.json"
        if path.exists():
            row = common.read_json(path)
            require((row["freeze_sha256"], row["model"], row["id"], row["condition"]) ==
                    (identity, args.model, task["id"], task["condition"]), f"Cannot resume {path}")
            return
        row = rollout(root, task, freeze["databases"][task["db_key"]], args.model,
                      lambda messages: common.complete(args.endpoint, args.model, messages))
        if args.smoke:
            require(all(common.terminal_match(episode["submitted"], freeze["smoke_gold"])
                        for episode in row["arms"].values()), "Smoke answer differs from reference")
        common.write_json(path, {**row, "freeze_sha256": identity})

    errors = {}
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        pending = {pool.submit(job, task): task for task in tasks}
        for index, future in enumerate(as_completed(pending), 1):
            if (exc := future.exception()) is not None:
                errors[semantic.task_key(pending[future])] = repr(exc)
            print(f"{args.model}: {index}/{len(tasks)} processed, {len(errors)} errors", flush=True)
    if errors:
        common.write_json(target / "failures.json", errors)
        raise RuntimeError(f"Read {target / 'failures.json'} for {len(errors)} incomplete triplets")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare")
    prep.add_argument("--pilot", type=Path, required=True)
    execute = commands.add_parser("run")
    execute.add_argument("--endpoint", required=True)
    execute.add_argument("--model", choices=common.MODELS, required=True)
    execute.add_argument("--smoke", action="store_true")
    execute.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.run_dir, args.pilot)
    else:
        run(args)


if __name__ == "__main__":
    main()
