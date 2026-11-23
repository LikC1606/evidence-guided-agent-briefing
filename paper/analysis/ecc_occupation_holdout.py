#!/usr/bin/env python3
"""Evaluate the scalar-subquery review on new ACS occupation groups."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
import hashlib
from pathlib import Path
import shutil
import sqlite3

import sqlglot
from sqlglot import exp

import ecc_domain_coverage as coverage
from ecc_domain_coverage_results import database, exercise, summary, verify_audit
from ecc_domain_followup_results import collect, score
import ecc_occupation_subquery_replay as subquery
from ecc_retry_control import ARMS, GENERIC, GUARD, TARGETED, common, require, semantic

SOURCE = Path(__file__).resolve()
PROTOCOL = SOURCE.parents[1] / "ecc-occupation-holdout-protocol.md"
PREFIX_FILE = "controlled-prefixes.json"
CHECK = "OCCUPATION_SCALAR_SUBQUERY"
ENDPOINTS = {"qwen3-8b": "http://127.0.0.1:18773", "gemma-4-31b-it": "http://127.0.0.1:18774"}


def old_code(task):
    match = coverage.OLD_OCCUPATION.search(task["question"])
    require(match is not None, f'Cannot identify old group in {task["id"]}')
    return match[1]


def stress(root, tasks, databases):
    """Run paired equality and membership queries without actor inference."""
    engine, *_ = common.engine(root / "frozen-engine")
    parse = engine.parse_observation_table
    outcomes = []
    for task in tasks:
        key, question = task["db_key"], task["question"]
        old = old_code(task)
        literal = exp.Literal.string(old).sql(dialect="sqlite")
        query = "SELECT COUNT(*) FROM people WHERE OCCP {} " + (
            f"(SELECT new_code FROM occupation_crosswalk WHERE old_code = {literal})"
        )
        with closing(database(root, key, databases[key]["live_sha256"])) as conn:
            equal_sql, member_sql = (query.format(operator) for operator in ("=", "IN"))
            equal = exercise(conn, question, equal_sql, parse)
            correct = exercise(conn, question, member_sql, parse)
            raw = {"call": 1, "decision": "environment_sql", "content": equal_sql,
                   "observation": common.receipt(conn.execute(equal_sql), 1)}
            issue, journal = subquery.review(conn, [raw], str(equal["scalar"]), question, parse)
            require(equal["code"] is None and correct["code"] is None, task["id"])
            difference = correct["scalar"] != equal["scalar"]
            require((issue.code if issue else None) == (CHECK if difference else None), task["id"])
            if issue:
                require(journal["expanded_scalar"] == correct["scalar"], task["id"])
            member_raw = {**raw, "content": member_sql, "observation": common.receipt(conn.execute(member_sql), 1)}
            require(subquery.review(conn, [member_raw], str(correct["scalar"]), question, parse)[0] is None,
                    f'Complete membership query flagged on {task["id"]}')
        outcomes.append({"id": task["id"], "old_code": old, "equal": equal["scalar"],
                         "member": correct["scalar"], "query": equal_sql, "old_rule": equal["status"],
                         "trigger": issue.code if issue else None, "probe": journal})
    return outcomes


def prepare(root, parent):
    require(not (root / "freeze.json").exists(), "Holdout has already been frozen")
    prior = common.read_json(parent / "freeze.json")
    inputs = common.read_json(root / "acs" / "inputs.json")
    reference = common.read_json(root / "acs" / "gold.json")
    tasks = inputs["tasks"]
    used = {old_code(t) for t in prior["tasks"] if coverage.OLD_OCCUPATION.search(t["question"])} | {"4130"}
    require(len(tasks) == len({t["id"] for t in tasks}) == len(reference) and
            {t["id"] for t in tasks} == set(reference), "Holdout and gold inventories differ")
    require(not used.intersection(map(old_code, tasks)), "Previously used occupation in holdout")
    overlap = {t["id"] for t in prior["tasks"]} & {t["id"] for t in tasks}
    require(not overlap, "Previously used task in holdout")

    databases = {"smoke": prior["databases"]["smoke"], **inputs["databases"]}
    (root / "db").mkdir(exist_ok=True)
    for key, snapshot in databases.items():
        origin = parent if key == "smoke" else root / "acs"
        source = origin / "db" / f"{key}.sqlite"
        require(common.digest(source) == snapshot["live_sha256"], f"Source snapshot differs: {key}")
        shutil.copyfile(source, root / "db" / source.name)
    shutil.copytree(parent / "frozen-engine", root / "frozen-engine", dirs_exist_ok=True)

    suite = stress(root, tasks, databases)
    require(all(row["member"] == reference[row["id"]] for row in suite), "Independent gold differs from membership")
    with_effect = [row for row in suite if row["trigger"]]
    require(len({row["old_code"] for row in with_effect}) >= 4 and len(suite) - len(with_effect) >= 2,
            "Expected four new splits and at least two controls")
    prefixes = {row["id"]: [{"action": "QUERY", "content": row["query"]},
                           {"action": "ANSWER", "content": str(row["equal"])}] for row in with_effect}
    common.write_json(root / PREFIX_FILE, prefixes)
    common.write_json(root / "gold-local.json", reference)
    common.write_json(root / "offline-stress.json", suite)
    (root / "controlled").mkdir(exist_ok=True)
    db_link = root / "controlled" / "db"
    if not db_link.exists():
        db_link.symlink_to("../db", target_is_directory=True)
    code = {**coverage.sources(), SOURCE.name: SOURCE, Path(subquery.__file__).name: Path(subquery.__file__),
            "ecc_domain_coverage_results.py": SOURCE.with_name("ecc_domain_coverage_results.py"),
            "ecc_domain_followup_results.py": SOURCE.with_name("ecc_domain_followup_results.py")}
    for name, path in code.items():
        shutil.copyfile(path, root / name)
    shutil.copyfile(PROTOCOL, root / "protocol.md")
    freeze = {
        "parent_freeze_sha256": common.digest(parent / "freeze.json"),
        **{name: prior[name] for name in ("runtime_image", "engine_files", "model_hashes", "models", "arms",
                                         "smoke_task", "smoke_gold", "settings")},
        "sqlite": sqlite3.sqlite_version, "sqlglot": sqlglot.__version__,
        "actor_artifacts": {name: common.digest(root / name) for name in
                            (*code, "protocol.md", "acs/inputs.json", PREFIX_FILE)},
        "scoring_artifacts": {name: common.digest(root / name) for name in
                              ("gold-local.json", "acs/gold.json", "acs/references.json", "offline-stress.json")},
        "tasks": tasks, "databases": databases,
    }
    common.write_json(root / "freeze.json", freeze)
    print(f'Frozen {len(tasks)} tasks and {len(prefixes)} controlled prefixes: {common.digest(root / "freeze.json")}')


def run_controlled(args):
    root = args.run_dir
    freeze, identity = coverage.load(root)
    prefixes = common.read_json(root / PREFIX_FILE)
    target = root / "controlled" / "triplets" / args.model
    target.mkdir(parents=True, exist_ok=True)
    tasks = [t for t in freeze["tasks"] if t["id"] in prefixes]
    for key in {t["db_key"] for t in tasks}:
        require(common.digest(root / "db" / f"{key}.sqlite") == freeze["databases"][key]["live_sha256"],
                f"Database differs from freeze: {key}")

    def job(task):
        path = target / f"{semantic.task_key(task)}.json"
        if path.exists():
            raw = common.read_json(path)
            require((raw["freeze_sha256"], raw["model"], raw["id"]) == (identity, args.model, task["id"]),
                    f"Cannot resume {path}")
            return
        prefix = iter(prefixes[task["id"]])

        def complete(messages):
            if next_step := next(prefix, None):
                return common.json.dumps(next_step), dict.fromkeys(semantic.USAGE, 0), "scripted_prefix"
            return common.complete(args.endpoint, args.model, messages)

        raw = coverage.rollout(root, task, freeze["databases"][task["db_key"]], args.model, complete, subquery.review)
        require(raw["shared_calls"] == 2 and raw["shared_sql"] == 1 and raw["first_difference"] is not None,
                f'Controlled prefix failed to reach review: {task["id"]}')
        common.write_json(path, {**raw, "freeze_sha256": identity})

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        pending = {pool.submit(job, task): task["id"] for task in tasks}
        for future in as_completed(pending):
            future.result()
            print(f'{args.model}: controlled {pending[future]}', flush=True)


def audited(root, task, snapshot, row, parse, raw):
    row.update(verify_audit(root, task, snapshot, row, parse, reviewer=subquery.review))
    first = raw["coverage_audit"][0] if raw["coverage_audit"] else None
    shadow = row["arms"][GUARD]["answer"]
    if first and first["status"] == "changed_scalar":
        shadow = str(first["expanded_scalar"])
    row["rewrite"] = {"answer": shadow, "correct": common.terminal_match(shadow, row["gold"]),
                      "checker_sql": len(first["probes"]) if first else 0,
                      "trigger": row["fork_codes"][0] if first and first["status"] == "changed_scalar" else None}
    return row


def grade(root):
    freeze, identity = coverage.load(root)
    _, _, natural = collect(root)
    v1, *_ = common.engine(root / "frozen-engine")
    tasks = {t["id"]: t for t in freeze["tasks"]}
    prefixes = common.read_json(root / PREFIX_FILE)
    gold = common.read_json(root / "gold-local.json")
    reproduced = stress(root, freeze["tasks"], freeze["databases"])
    require(reproduced == common.read_json(root / "offline-stress.json"), "Offline SQL replay differs")
    for row in natural:
        task = tasks[row["id"]]
        raw = common.read_json(root / "triplets" / row["model"] / f"{semantic.task_key(task)}.json")
        audited(root, task, freeze["databases"][task["db_key"]], row, v1.parse_observation_table, raw)

    controlled, expected_paths = [], set()
    folder = root / "controlled"
    for model in freeze["models"]:
        for task_id, prefix in prefixes.items():
            task = tasks[task_id]
            snapshot = freeze["databases"][task["db_key"]]
            path = folder / "triplets" / model / f"{semantic.task_key(task)}.json"
            expected_paths.add(path)
            raw = common.read_json(path)
            require((raw["freeze_sha256"], raw["model"], raw["id"], raw["shared_sql"], raw["shared_calls"]) ==
                    (identity, model, task_id, 1, 2), f"Wrong controlled receipt {path}")
            expected_hash = hashlib.sha256(coverage.prior.prompt(task, snapshot).encode()).hexdigest()
            guard = raw["arms"][GUARD]["trace"]
            require(len(guard) == 2, f"Longer scripted guard trace in {path}")
            for arm in ARMS:
                traces = raw["arms"][arm]["trace"]
                require(traces[0] == guard[0], f"Controlled scope receipt differs in {path}")
                for step, event in zip(prefix, traces[:2]):
                    require({k: event[k] for k in step} == step and event["finish"] == "scripted_prefix" and
                            not any(event["usage"].values()), f"Changed controlled prefix in {path}")
            plans = raw["first_difference"]["plans"]
            require(plans[TARGETED]["codes"] == plans[GENERIC]["codes"] == [CHECK] and
                    plans[GENERIC]["feedback"] == coverage.prior.GENERIC_FEEDBACK, f"Wrong controlled trigger in {path}")
            row = {"id": task_id, "model": model, "gold": gold[task_id], "condition": task["condition"],
                   "database": task["database"], "fork_codes": [CHECK], "receipt_sha256": common.digest(path),
                   "arms": {arm: score(raw["arms"][arm], gold[task_id], expected_hash) for arm in ARMS}}
            controlled.append(audited(folder, task, snapshot, row, v1.parse_observation_table, raw))
    require(expected_paths == set((folder / "triplets").glob("*/*--*.json")), "Unexpected controlled receipt")

    groups = {}
    for name, rows in (("natural", natural), ("controlled", controlled)):
        stats = summary(rows)
        stats["rewrite"] = {"correct": sum(r["rewrite"]["correct"] for r in rows),
                            "probes": sum(r["rewrite"]["checker_sql"] for r in rows),
                            "rewrites": sum(r["rewrite"]["trigger"] is not None for r in rows)}
        scripted = 2 if name == "controlled" else 0
        for value in stats["arms"].values():
            value["model_requests"] = value["actor_calls"] - scripted * len(rows)
        stats["models"] = {model: {arm: sum(row["arms"][arm]["correct"] for row in rows if row["model"] == model)
                                   for arm in ARMS} for model in freeze["models"]}
        groups[name] = {"summary": stats, "details": rows}
    return {"freeze_sha256": identity, "groups": groups, "offline_stress": reproduced}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare")
    prep.add_argument("--parent", type=Path, required=True)
    run = commands.add_parser("run")
    run.add_argument("--model", choices=ENDPOINTS, required=True)
    mode = run.add_mutually_exclusive_group()
    mode.add_argument("--smoke", action="store_true")
    mode.add_argument("--controlled", action="store_true")
    run.add_argument("--workers", type=int, default=8)
    grading = commands.add_parser("score")
    grading.add_argument("--check", action="store_true")
    args = parser.parse_args()
    root = args.run_dir
    if args.command == "prepare":
        prepare(root, args.parent)
    elif args.command == "run":
        args.endpoint = ENDPOINTS[args.model]
        if args.controlled:
            run_controlled(args)
        else:
            coverage.run(args, reviewer=subquery.review)
    else:
        results = grade(root)
        path = root / "results.json"
        if args.check:
            require(results == common.read_json(path), "Stored results differ")
        else:
            common.write_json(path, results)
        for name, group in results["groups"].items():
            stats = group["summary"]
            print(name, stats["total"], {arm: stats["arms"][arm]["correct"] for arm in ARMS},
                  "rewrite", stats["rewrite"]["correct"], "triggers", stats["fork_codes"])


if __name__ == "__main__":
    main()
