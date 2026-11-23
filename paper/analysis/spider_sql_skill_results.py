#!/usr/bin/env python3
"""Score the full Spider test rollout on the original SQLite databases."""

from __future__ import annotations

import argparse
import ast
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from hashlib import sha256
from itertools import product
from pathlib import Path
import random
import re
import shutil
import sqlite3
from typing import List, Set, Tuple

import ecc_bird_full as bird
from ecc_bird_full_results import COSTS, ReadOnlyExecution, verify_trace
import ecc_matched_stage as common
from spider_sql_skill import DATASET_HASHES, QUESTIONS, db_file


OFFICIAL_REV = "e97acc546ecbee8fa27fa8dbf025ef61493a876c"
OFFICIAL_SHA256 = "29d034db28904490c28037537a14fbb0150b6e86cef0049076c0511d6b6b77f7"
OFFICIAL_SOURCE = f"https://raw.githubusercontent.com/taoyds/test-suite-sql-eval/{OFFICIAL_REV}/exec_eval.py"
CONDITIONS = ("plain", "grounded")
STAGES = {"proposal": bird.GUARD, "review": bird.PROBE}
TIMEOUT = 30


def init_scorer(official: Path, helper: Path) -> None:
    global evaluator, suggest
    if common.digest(official) != OFFICIAL_SHA256:
        raise ValueError("Unexpected Spider execution comparator source")
    names = {"permute_tuple", "unorder_row", "quick_rej", "multiset_eq",
             "get_constraint_permutation", "result_eq", "replace_cur_year", "postprocess"}
    functions = [node for node in ast.parse(official.read_bytes()).body
                 if isinstance(node, ast.FunctionDef) and node.name in names]
    evaluator = dict(List=List, Set=Set, Tuple=Tuple, defaultdict=defaultdict, product=product,
                     random=random.Random(bird.SEED), re=re)
    exec(compile(ast.Module(body=functions, type_ignores=[]), str(official), "exec"), evaluator)
    helper_globals = {"__name__": "frozen_review_order"}
    exec(compile(helper.read_bytes(), str(helper), "exec"), helper_globals)
    suggest = helper_globals["suggest"]


def load_inputs(run: Path):
    frozen, tasks, schemas = bird.load(run)
    dataset = Path(frozen["dataset"])
    if frozen["dataset_sha256"] != DATASET_HASHES or any(
        common.digest(dataset / name) != digest for name, digest in DATASET_HASHES.items()
    ):
        raise ValueError("Unexpected public Spider test release")
    paths = {db_id: db_file(dataset, db_id) for db_id in schemas}
    if any(common.digest(path) != schemas[db_id]["sha256"] for db_id, path in paths.items()):
        raise ValueError("An original SQLite snapshot changed")
    gold = [line.rsplit("\t", 1) for line in (dataset / "test_gold.sql").read_text(encoding="utf-8").splitlines()]
    if len(gold) != len(tasks) or len(tasks) != QUESTIONS:
        raise ValueError("Question and reference counts do not match")
    items = []
    for task, (sql, db_id) in zip(tasks, gold, strict=True):
        if db_id.strip() != task["db_id"]:
            raise ValueError(f"Reference database differs for {task['question_id']}")
        items.append((task, sql, paths[task["db_id"]]))
    return frozen, items


def denotation(sql: str, path: Path):
    execution = ReadOnlyExecution(TIMEOUT)
    try:
        execution.connect(path).cursor()
        execution.conn.text_factory = lambda value: value.decode(errors="ignore")
        execution.execute(evaluator["replace_cur_year"](evaluator["postprocess"](sql)))
        return execution.fetchall(), None
    except sqlite3.Error as error:
        return None, {"status": "timeout" if execution.timed_out else "error", "detail": str(error)}
    finally:
        execution.close()


def score_item(job):
    task, gold, path, receipt = job
    expected, bad_ref = denotation(gold, path)
    order_matters = "order by" in evaluator["postprocess"](gold).lower()
    grades = {}
    trials = {}
    policies = {}

    def grade(sql):
        if sql not in grades:
            if bad_ref:
                verdict = {"status": "reference_" + bad_ref["status"], "correct": False}
            elif sql is None:
                verdict = {"status": "no_submission", "correct": False}
            else:
                observed, error = denotation(sql, path)
                if error:
                    verdict = {"status": "prediction_" + error["status"], "correct": False}
                else:
                    correct = bool(evaluator["result_eq"](expected, observed, order_matters))
                    verdict = {"status": "correct" if correct else "wrong_result", "correct": correct}
            grades[sql] = {**verdict, "sql": sql}
        return grades[sql]

    for condition in CONDITIONS:
        for stage, arm in STAGES.items():
            proposal = receipt[condition]["arms"][arm]
            sql = proposal["sql"]
            costs = {key: proposal[key] for key in COSTS}
            name = f"{condition}_{stage}"
            policies[name] = {**grade(sql), **costs}
            candidate = None
            if sql and costs["environment_queries"] < bird.SQL_CAP:
                candidate = suggest(task["question"], sql)
            if candidate:
                history = bird.History([], {})
                if candidate not in trials:
                    with closing(common.open_readonly(path)) as conn:
                        conn.execute("PRAGMA query_only=ON")
                        conn.set_authorizer(common.read_only_action)
                        observation, _ = bird.execute(conn, history, candidate)
                    trials[candidate] = observation["status"]
                costs["environment_queries"] += 1
                if trials[candidate] == "ok":
                    sql = candidate
            policies[f"{name}_order"] = {**grade(sql), **costs, "suggestion": candidate,
                                          "suggestion_status": trials.get(candidate)}
    return {"question_id": task["question_id"], "db_id": task["db_id"], "value_context": receipt["value_context"],
            "policies": policies, "reference_failure": bad_ref}


def paired(rows: list[dict], baseline: str, treatment: str) -> dict:
    counts = Counter()
    databases = Counter()
    for row in rows:
        policies = row["policies"]
        delta = policies[treatment]["correct"] - policies[baseline]["correct"]
        counts[delta] += 1
        databases[row["db_id"]] += delta
    # Count the exact distribution of signed sums without enumerating 2**40 assignments.
    signed = Counter({0: 1})
    for delta in databases.values():
        updated = Counter()
        for total, occurrences in signed.items():
            updated[total - delta] += occurrences
            updated[total + delta] += occurrences
        signed = updated
    observed = abs(sum(databases.values()))
    return {"n": len(rows), "wins": counts[1], "losses": counts[-1], "ties": counts[0],
            "delta_pp": 100 * (counts[1] - counts[-1]) / len(rows),
            "db_signflip_p": sum(count for value, count in signed.items() if abs(value) >= observed) / signed.total(),
            "database_net_correct": dict(sorted(databases.items()))}


def summarize(rows: list[dict]):
    policies = {}
    for policy in rows[0]["policies"]:
        affected = [row["policies"][policy] for row in rows]
        correct = sum(record["correct"] for record in affected)
        costs = {key: sum(record[key] for record in affected) for key in COSTS}
        costs["total_tokens"] = costs["prompt_tokens"] + costs["completion_tokens"]
        policies[policy] = {"correct": correct, "execution_accuracy_pct": 100 * correct / len(rows),
                            "cost": costs, "status": dict(Counter(record["status"] for record in affected))}
        print(f"{policy}: {correct}/{len(rows)} ({100*correct/len(rows):.2f}% EX)", flush=True)
    comparisons = {}
    for stage in STAGES:
        plain, grounded = f"plain_{stage}", f"grounded_{stage}"
        comparisons[f"value_lookup_{stage}"] = paired(rows, plain, grounded)
        comparisons[f"lookup_and_order_{stage}"] = paired(rows, plain, f"{grounded}_order")
        comparisons[f"lookup_with_order_{stage}"] = paired(rows, f"{plain}_order", f"{grounded}_order")
        for policy in (plain, grounded):
            comparisons[f"{policy}_ordering"] = paired(rows, policy, f"{policy}_order")
    return policies, comparisons


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("run", "out", "official"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    frozen, items = load_inputs(args.run)
    identity = common.digest(args.run / "freeze.json")
    context = common.read_json(args.run / "value-bindings.json")
    rows_dir = args.run / "rows"
    if {p.stem for p in rows_dir.glob("*.json")} != {str(t["question_id"]) for t, _, _ in items}:
        raise ValueError("Scoring requires all Spider test rollouts")
    jobs = []
    for task, gold, path in items:
        receipt_path = rows_dir / f"{task['question_id']}.json"
        receipt = common.read_json(receipt_path)
        has_context = bool(context["prompts"][str(task["question_id"])]["text"])
        if (receipt["question_id"], receipt["db_id"], receipt["freeze_sha256"], receipt["value_context"]) != (
            task["question_id"], task["db_id"], identity, has_context
        ):
            raise ValueError(f"Wrong Spider receipt identity in {receipt_path}")
        for condition in CONDITIONS:
            verify_trace(receipt[condition], frozen, receipt_path)
        if not has_context and receipt["plain"] != receipt["grounded"]:
            raise ValueError(f"Identical prompts use different trajectories in {receipt_path}")
        jobs.append((task, gold, path, receipt))
    helper = args.run / "review_order.py"
    args.out.mkdir(parents=True)
    shutil.copyfile(Path(__file__), args.out / Path(__file__).name)
    shutil.copyfile(args.official, args.out / "official-exec-eval.py")
    with ProcessPoolExecutor(max_workers=args.workers, initializer=init_scorer,
                             initargs=(args.official, helper)) as executor:
        rows = []
        for row in executor.map(score_item, jobs, chunksize=4):
            rows.append(row)
            if len(rows) % 200 == 0 or len(rows) == len(jobs):
                print(f"Scored {len(rows)}/{len(jobs)} questions", flush=True)
    policies, comparisons = summarize(rows)
    common.write_json(args.out / "scores.json", rows)
    common.write_json(args.out / "summary.json", {
        "n": len(rows), "databases": len(frozen["databases"]), "freeze_sha256": identity,
        "scores_sha256": common.digest(args.out / "scores.json"),
        "official_source": OFFICIAL_SOURCE, "official_sha256": OFFICIAL_SHA256,
        "metric": "execution_accuracy_on_original_spider_test_databases", "per_sql_timeout_seconds": TIMEOUT,
        "value_context_questions": sum(row["value_context"] for row in rows),
        "reference_failures": [row["question_id"] for row in rows if row["reference_failure"]],
        "lookup_cost": context["preprocessing"], "policies": policies, "paired": comparisons,
    })


if __name__ == "__main__":
    main()
