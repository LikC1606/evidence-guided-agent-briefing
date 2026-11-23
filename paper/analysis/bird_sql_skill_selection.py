#!/usr/bin/env python3
"""Compare two recorded SQL candidates using a generic or skill prompt."""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from pathlib import Path
import random
import re
import shutil

import ecc_bird_full as bird
import ecc_bird_full_results as grader
import ecc_matched_stage as common

POLICIES = ("incumbent", "generic_selection", "skill_selection")
CHOICE_SYSTEM = """Select a read-only SQLite answer to the given question. A is the incumbent and B is an independent alternative. Return exactly one JSON object.
To use A: {"action":"ANSWER","content":"KEEP"}
To use B: {"action":"ANSWER","content":"ALTERNATIVE"}
To repair a concrete error in both, put one complete SELECT statement in the content field of the same ANSWER object. Keep A when the choice is unclear. You have one model call."""
SOURCE = Path(__file__).resolve()


def submitted(events, sql):
    return next((event["observation"] for event in reversed(events)
                 if event.get("decision") == "submitted" and event["content"] == sql), None)


def draft_within_budget(trace, spent):
    current = spent.copy()
    for event in trace:
        if current["model_calls"] >= bird.CALL_CAP - 1:
            break
        current["model_calls"] += 1
        for key in bird.USAGE:
            current[key] += event["usage"][key]
        if event["executed"]:
            if current["environment_queries"] >= bird.SQL_CAP:
                break
            current["environment_queries"] += 1
        if event.get("decision") == "submitted":
            return current, event["content"], event["observation"]
    return current, None, None


def choose(db, endpoint, task, schema, skill, first, first_result, other, other_result, cost):
    messages = bird.initial_messages(task, schema)
    messages[0]["content"] = CHOICE_SYSTEM + skill
    messages[1]["content"] += (
        f"\n\nCandidate A:\n{first}\n{first_result}\n\nCandidate B:\n{other}\n{other_result}"
    )
    raw, usage, finish = bird.prompt_call(endpoint, messages)
    outcome = cost.copy()
    outcome["model_calls"] += 1
    for key in bird.USAGE:
        outcome[key] += usage[key]
    observation = None
    try:
        action, selection = common.parse_action(raw)
    except ValueError:
        action, selection = "", ""
    if action == "ANSWER":
        if selection == "ALTERNATIVE":
            outcome["sql"] = other
        elif outcome["environment_queries"] < bird.SQL_CAP and re.match(r"(?is)^\s*(SELECT|WITH)\b", selection):
            hist = bird.History([], {}, queries=outcome["environment_queries"])
            with closing(common.open_readonly(db)) as conn:
                conn.execute("PRAGMA query_only=ON")
                conn.set_authorizer(common.read_only_action)
                result, _ = bird.execute(conn, hist, selection)
            outcome["environment_queries"] = hist.queries
            observation = result["display"]
            if result["status"] == "ok":
                outcome["sql"] = selection
    return outcome, {"raw": raw, "usage": usage, "finish": finish, "observation": observation,
                     "parsed_answer": action == "ANSWER"}


def rollout(q, schema, db, endpoint, instruction, baseline, alternative):
    incumbent = baseline["arms"][bird.PROBE]
    first = incumbent["sql"]
    first_trace = baseline["shared_trace"] + baseline["continuations"].get(bird.PROBE, [])
    first_result = submitted(first_trace, first)
    alternative_trace = alternative["shared_trace"]
    cost, other, other_result = draft_within_budget(alternative_trace, incumbent)
    arms = {policy: cost.copy() for policy in POLICIES}
    arms["incumbent"] = incumbent
    traces = {}
    if first and other and first != other and first_result != other_result:
        for policy, guide in zip(POLICIES[1:], ("", "\n\n" + instruction), strict=True):
            arms[policy], traces[policy] = choose(db, endpoint, q, schema, guide,
                                                first, first_result, other, other_result, cost)
    return {"question_id": q["question_id"], "db_id": q["db_id"], "arms": arms,
            "candidate_b": other, "choice_traces": traces}


def run(args):
    base, tasks, schemas = bird.load(args.baseline)
    alternate, _, _ = bird.load(args.alternative)
    if alternate["baseline_freeze_sha256"] != common.digest(args.baseline / "freeze.json"):
        raise ValueError("The alternative must use the same frozen BIRD inputs")
    dataset = Path(base["dataset"])
    for db_id, record in schemas.items():
        if common.digest(bird.db_file(dataset, db_id)) != record["sha256"]:
            raise ValueError(f"Database differs from the frozen release: {db_id}")
    args.out.mkdir(parents=True, exist_ok=True)
    instruction_file = args.out / "selection-skill.md"
    manifest = {"baseline": common.digest(args.baseline / "freeze.json"),
                "alternative": common.digest(args.alternative / "freeze.json"),
                "source": common.digest(SOURCE), "skill": common.digest(args.skill)}
    frozen = args.out / "selection-freeze.json"
    if frozen.exists():
        if common.read_json(frozen) != manifest or common.digest(instruction_file) != manifest["skill"]:
            raise ValueError("Selection settings differ from the archived run")
    else:
        shutil.copyfile(args.skill, instruction_file)
        shutil.copyfile(SOURCE, args.out / SOURCE.name)
        common.write_json(frozen, manifest)
    instruction = instruction_file.read_text().split("## Compare the candidates\n", 1)[1].strip()
    folder = args.out / "rows"
    folder.mkdir(exist_ok=True)
    random.Random(bird.SEED).shuffle(tasks)

    def job(task, endpoint):
        qid, db_id = task["question_id"], task["db_id"]
        out = folder / f"{qid}.json"
        if out.exists():
            return
        baseline, alternative = [common.read_json(path / "rows" / f"{qid}.json")
                                 for path in (args.baseline, args.alternative)]
        row = rollout(task, schemas[db_id], bird.db_file(dataset, db_id), endpoint, instruction,
                      baseline, alternative)
        common.write_json(out, row)

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        jobs = [pool.submit(job, task, args.endpoint[idx % len(args.endpoint)])
                for idx, task in enumerate(tasks)]
        for count, future in enumerate(as_completed(jobs), 1):
            future.result()
            if count % 100 == 0 or count == len(tasks):
                print(f"{count}/{len(tasks)} questions processed", flush=True)


def score_row(job):
    task, path, row = job
    by_sql = {}
    arms = {}
    for policy, outcome in row["arms"].items():
        sql = outcome["sql"]
        if sql not in by_sql:
            by_sql[sql] = grader.grade_sql(sql, task["gold"], path)
        arms[policy] = {**outcome, **by_sql[sql]}
    return {"question_id": row["question_id"], "db_id": row["db_id"], "difficulty": task["difficulty"],
            "arms": arms, "reviewed": bool(row["choice_traces"])}


def score(args):
    tasks, files, _ = grader.dataset(args.dataset, None)
    jobs = []
    for qid, task in tasks.items():
        row = common.read_json(args.out / "rows" / f"{qid}.json")
        if row["question_id"] != qid or row["db_id"] != task["db_id"] or set(row["arms"]) != set(POLICIES):
            raise ValueError(f"Invalid prediction receipt at question {qid}")
        for answer in row["arms"].values():
            if answer["model_calls"] > bird.CALL_CAP or answer["environment_queries"] > bird.SQL_CAP:
                raise ValueError(f"Budget exceeded at question {qid}")
        jobs.append((task, files[task["db_id"]], row))
    rows = grader.map_jobs(score_row, jobs, args)
    report = {"n": len(rows), "reviewed": sum(row["reviewed"] for row in rows), "policies": {}, "paired": {}}
    for policy in POLICIES:
        outcomes = [row["arms"][policy] for row in rows]
        report["policies"][policy] = {
            "correct": sum(outcome["correct"] for outcome in outcomes),
            "cost": {name: sum(outcome[name] for outcome in outcomes) for name in grader.COSTS},
        }
        print(policy, report["policies"][policy], flush=True)
    for base, tested in ((POLICIES[0], POLICIES[1]), (POLICIES[0], POLICIES[2]), (POLICIES[1], POLICIES[2])):
        counts, databases = Counter(), Counter()
        for row in rows:
            delta = row["arms"][tested]["correct"] - row["arms"][base]["correct"]
            counts[delta] += 1
            databases[row["db_id"]] += delta
        report["paired"][f"{tested}_vs_{base}"] = {
            "wins": counts[1], "losses": counts[-1], "db_signflip_p": grader.cluster_signflip(databases),
            "database_deltas": dict(sorted(databases.items())),
        }
    common.write_json(args.out / "selection-scored.json", rows)
    common.write_json(args.out / "selection-summary.json", report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="operation", required=True)
    evaluate = commands.add_parser("run")
    for name in ("baseline", "alternative", "skill", "out"):
        evaluate.add_argument(f"--{name}", type=Path, required=True)
    evaluate.add_argument("--endpoint", action="append", required=True)
    evaluate.add_argument("--workers", type=int, default=80)
    grade = commands.add_parser("score")
    for name in ("dataset", "official", "out"):
        grade.add_argument(f"--{name}", type=Path, required=True)
    grade.add_argument("--workers", type=int, default=8)
    grade.set_defaults(timeout=30.0)
    args = parser.parse_args()
    (run if args.operation == "run" else score)(args)


if __name__ == "__main__":
    main()
