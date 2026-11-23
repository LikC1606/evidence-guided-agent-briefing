#!/usr/bin/env python3
"""Regrade the paired trial and check controlled omissions on frozen snapshots."""

import argparse
from collections import Counter
from contextlib import closing
from pathlib import Path

import sqlglot
from sqlglot import exp

import ecc_domain_coverage as run
from ecc_domain_followup_results import collect, summarize
from ecc_retry_control import ARMS, GENERIC, GUARD, TARGETED, common, require, semantic


def database(root, key, digest=None):
    path = root / "db" / f"{key}.sqlite"
    if digest:
        require(common.digest(path) == digest, f"Database differs: {key}")
    conn = common.open_readonly(path)
    conn.execute("PRAGMA query_only=ON")
    conn.set_authorizer(common.read_only_action)
    return conn


def verify_audit(root, task, snapshot, row, parse_receipt, reviewer=run.review):
    path = root / "triplets" / row["model"] / f"{semantic.task_key(task)}.json"
    raw = common.read_json(path)
    traces = {a: raw["arms"][a]["trace"] for a in ARMS}
    expected = []
    guard = traces[GUARD]
    if guard[-1]["decision"] == "submitted":
        expected.append((None, guard, guard[-1]))
    if first := raw["first_difference"]:
        for arm in first["continuation"]:
            expected.extend((arm, traces[arm], event) for event in traces[arm][first["call"]:]
                            if "review_evidence" in event or event["decision"] == "submitted")
    audit = raw["coverage_audit"]
    require(len(audit) == len(expected), f"Unexpected reviewer call count: {path}")
    counts = Counter()
    with closing(database(root, task["db_key"], snapshot["live_sha256"])) as conn:
        for logged, (arm, trace, event) in zip(audit, expected):
            call = event["call"]
            check, log = reviewer(conn, trace[:call - 1], event["content"], task["question"], parse_receipt)
            require(logged == {"arm": arm, "call": call, **log} and len(log["probes"]) <= 2,
                    f"Coverage check does not replay: {path} call {call}")
            reviews = [traces[a][call - 1] for a in (GENERIC, TARGETED)] if arm is None else [event]
            for entry in reviews:
                if check:
                    require(entry["codes"] == [check.code] and entry["review_evidence"] == check.evidence and
                            entry["feedback"] in (run.prior.GENERIC_FEEDBACK, check.feedback),
                            f"Reviewer evidence or message differs: {path} call {call}")
                else:
                    require("review_evidence" not in entry, f"Unexpected review: {path} call {call}")
            counts[arm] += len(log["probes"])
    return {
        "first_check": audit[0]["status"] if audit else None,
        "checker_sql_executed": sum(counts.values()),
        "checker_sql": {GUARD: 0, **{a: counts[a] + counts[None] for a in (GENERIC, TARGETED)}},
    }


def summary(rows):
    stats = summarize(rows)
    stats["first_check"] = dict(Counter(r["first_check"] or "no_submission" for r in rows))
    stats["checker_sql_executed"] = sum(r["checker_sql_executed"] for r in rows)
    for arm in ARMS:
        arm_stats = stats["arms"][arm]
        arm_stats["checker_sql"] = sum(r["checker_sql"][arm] for r in rows)
        arm_stats["wrong_submissions"] = arm_stats["terminal_states"].get("submitted", 0) - arm_stats["correct"]
    for key in ("actor_calls", "environment_queries", "total_tokens"):
        stats[f"physical_{key}"] = sum(
            sum(value[key] for value in r["arms"].values()) - 2 * r["arms"][GUARD][key] for r in rows
        )
    return stats


def one_projection(sql, name):
    query = sqlglot.parse_one(sql, read="sqlite")
    expression, = [e for e in query.expressions if e.alias_or_name.casefold() == name.casefold()]
    query.set("expressions", [expression])
    query.set("group", None)
    return query.sql(dialect="sqlite")


def exercise(conn, question, sql, parse_receipt, params=()):
    answer = common.scalar(conn.execute(sql, params))
    observation = common.receipt(conn.execute(sql, params), 1)
    event = {"call": 1, "decision": "environment_sql", "content": sql, "observation": observation}
    check, log = run.review(conn, [event], str(answer), question, parse_receipt)
    return {"sql": sql, "scalar": answer, "code": check.code if check else None, **log}


def controlled(root, freeze, parse_receipt):
    locust = common.read_json(root / "locust" / "locust-reference.json")["questions"]
    acs = common.read_json(root / "acs" / "references.json")["cases"]
    gold = common.read_json(root / "gold-local.json")
    out = []
    for task in freeze["tasks"]:
        key, question, task_id = task["db_key"], task["question"], task["id"]
        with closing(database(root, key, freeze["databases"][key]["live_sha256"])) as conn:
            if task_id in locust:
                ref = locust[task_id]
                full = exercise(conn, question, one_projection(ref["sqlite_sql"], ref["answer_column"]), parse_receipt)
                case = ref.get("omit_last_year")
                perturbation = exercise(conn, question, one_projection(case["sqlite_sql"], ref["answer_column"]),
                                        parse_receipt) if case else None
                if case:
                    require(common.terminal_match(str(perturbation["scalar"]), case["answer"]) and
                            perturbation["code"] == ("ANNUAL_RANGE_GAP" if case["answer_changed"] else None) and
                            perturbation["status"] == ("changed_scalar" if case["answer_changed"] else "same_scalar"), task_id)
            else:
                ref = acs[task_id]
                count = "SELECT COUNT(*) FROM people WHERE OCCP "
                codes = exp.column("OCCP").isin(*ref["current_codes"]).sql(dialect="sqlite")
                full = exercise(conn, question, "SELECT COUNT(*) FROM people WHERE " + codes, parse_receipt)
                value = exp.Literal.string(ref["partial_params"][0]).sql(dialect="sqlite")
                perturbation = exercise(conn, question, count + "= " + value, parse_receipt)
                changes = ref["partial_count"] != gold[task_id] and len(ref["current_codes"]) > 1
                require(perturbation["scalar"] == ref["partial_count"] and
                        perturbation["code"] == ("OCCUPATION_SPLIT_GAP" if changes else None), task_id)
            require(common.terminal_match(str(full["scalar"]), gold[task_id]) and full["code"] is None, task_id)
            if perturbation and perturbation["code"]:
                require(common.terminal_match(str(perturbation["expanded_scalar"]), gold[task_id]), task_id)
            out.append({"id": task_id, "complete": full, "perturbed": perturbation})
    return out


def grade(root):
    freeze, identity = run.load(root)
    _, _, rows = collect(root)
    v1, *_ = common.engine(root / "frozen-engine")
    tasks = {t["id"]: t for t in freeze["tasks"]}
    for row in rows:
        task = tasks[row["id"]]
        row.update(verify_audit(root, task, freeze["databases"][task["db_key"]], row, v1.parse_observation_table))
    cohorts = {"LOCuST": [r for r in rows if r["id"].startswith("locust-")],
               "ACS": [r for r in rows if r["id"].startswith("acs-")]}
    summaries = {name: {**summary(subset), "models": {
        m: summary([r for r in subset if r["model"] == m]) for m in freeze["models"]
    }} for name, subset in cohorts.items()}
    return {"freeze_sha256": identity, "total": summary(rows), "cohorts": summaries, "details": rows,
            "controlled_queries": controlled(root, freeze, v1.parse_observation_table)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--controlled-only", action="store_true")
    args = parser.parse_args()
    if args.controlled_only:
        freeze, _ = run.load(args.run_dir)
        v1, *_ = common.engine(args.run_dir / "frozen-engine")
        rows = controlled(args.run_dir, freeze, v1.parse_observation_table)
        common.write_json(args.run_dir / "controlled-queries.json", rows)
        for row in rows:
            changed = row["perturbed"]
            print(row["id"], row["complete"]["scalar"], changed and (changed["scalar"], changed["code"]))
        return
    result = grade(args.run_dir)
    path = args.run_dir / "results.json"
    if args.check:
        require(result == common.read_json(path), "Archived results differ")
    else:
        common.write_json(path, result)
    for name, summary in result["cohorts"].items():
        print(name, summary["total"], {arm: (stats["correct"], stats["checker_sql"])
                                     for arm, stats in summary["arms"].items()},
              f'triggered wrong {summary["wrong_guard_reached_review"]}/{summary["guard_wrong_submissions"]}',
              f'correct interrupted {summary["correct_guard_reached_review"]}')


if __name__ == "__main__":
    main()
