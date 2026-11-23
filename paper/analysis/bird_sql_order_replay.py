#!/usr/bin/env python3
"""Evaluate a ranking correction on a complete archived BIRD run."""

import argparse
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import shutil

import bird_sql_order_review as order_review
from bird_sql_skill_results import load_scores, measure, pair
import ecc_bird_full as bird
import ecc_bird_full_results as grader
import ecc_matched_stage as common


ARMS = (bird.GUARD, bird.PROBE)


def replay_row(job):
    question, task, path, receipt, old_scores = job
    scores = {**old_scores, "arms": old_scores["arms"].copy()}
    trials = {}
    for arm in ARMS:
        original = receipt["arms"][arm]
        sql = original["sql"]
        if not sql or original["environment_queries"] >= bird.SQL_CAP:
            continue
        candidate = order_review.suggest(question, sql)
        if not candidate:
            continue
        hist = bird.History([], {}, queries=original["environment_queries"])
        with closing(common.open_readonly(path)) as conn:
            conn.execute("PRAGMA query_only=ON")
            conn.set_authorizer(common.read_only_action)
            observation, _ = bird.execute(conn, hist, candidate)
        trial = {"sql": candidate, "observation": observation["display"], "accepted": observation["status"] == "ok"}
        trials[arm] = trial
        result = {**old_scores["arms"][arm], "environment_queries": hist.queries}
        if trial["accepted"]:
            verdict = grader.grade_sql(candidate, task["gold"], path)
            if "tie_gold" in task and verdict["status"] in ("wrong_result", "reference_error", "reference_timeout"):
                verdict["tie_alternative"] = grader.grade_sql(candidate, task["tie_gold"], path)
            result = {**verdict, **{key: result[key] for key in grader.COSTS},
                      "sql_sha256": sha256(candidate.encode()).hexdigest()}
        scores["arms"][arm] = result
    return {"scores": scores, "trials": trials}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "out", "dataset", "official"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    args.db_root = None
    args.timeout = 30
    summary, base = load_scores(args.source)
    tasks, files, _ = grader.dataset(args.dataset, args.db_root)
    provenance = grader.provenance(args, files)
    if any(summary[key] != value for key, value in provenance.items()):
        raise ValueError("Scoring inputs differ from the source run")
    frozen, identity = grader.load_run(args.source, provenance["database_sha256"])
    receipts = grader.ingest_rows(args.source, tasks, frozen, identity, allow_partial=False)
    questions = {row["question_id"]: row["question"] for row in common.read_json(args.source / "tasks.json")}
    args.out.mkdir(parents=True)
    for path in (Path(__file__), Path(order_review.__file__)):
        shutil.copyfile(path, args.out / path.name)
    common.write_json(args.out / "replay-inputs.json", {
        "source": str(args.source.resolve()), "source_freeze_sha256": identity,
        "source_score_sha256": summary["scored_rows_sha256"],
        "helper_sha256": common.digest(Path(order_review.__file__)),
        **provenance,
    })
    jobs = []
    for row in base:
        qid = row["question_id"]
        receipt = receipts[qid]
        if receipt["receipt_sha256"] != row["receipt_sha256"]:
            raise ValueError(f"Score and rollout receipt differ for {qid}")
        jobs.append((questions[qid], tasks[qid], files[row["db_id"]], receipt, row))
    replayed = grader.map_jobs(replay_row, jobs, args)
    scores = [row["scores"] for row in replayed]
    common.write_json(args.out / "order-replay-scored.json", replayed)
    comparisons = {arm: {
        "baseline": measure(base, arm), "review": measure(scores, arm), "paired": pair(base, arm, scores, arm),
        "attempts": sum(arm in row["trials"] for row in replayed),
        "kept": sum(row["trials"].get(arm, {}).get("accepted", False) for row in replayed),
    } for arm in ARMS}
    common.write_json(args.out / "paired-comparison.json", {"n": len(base), "comparisons": comparisons})
    for arm, result in comparisons.items():
        print(f"{arm}: {result['review']['correct']}/{len(base)}, "
              f"{result['paired']['wins']} wins, {result['paired']['losses']} losses, {result['attempts']} extra SQL")


if __name__ == "__main__":
    main()
