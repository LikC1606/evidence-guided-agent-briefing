#!/usr/bin/env python3
"""Continue two review policies from three archived pilot mistakes."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from copy import deepcopy
import hashlib
from pathlib import Path
import random

import ecc_domain_followup as trial
from ecc_retry_control import GENERIC, GUARD, TARGETED, common, require, semantic


def replay(task, old_db, live_db, root, db_path, original, model, endpoint):
    v1, _, v2, _ = engines = common.engine(root / "frozen-engine")
    question = task["question"]
    prompt = semantic.prompt(task, old_db)
    initial_hash = hashlib.sha256(prompt.encode()).hexdigest()
    episode = original["arms"][GUARD]
    require(episode["initial_prompt_sha256"] == initial_hash, "Original prompt differs")
    history = semantic.History(
        [{"role": "system", "content": semantic.PROMPT}, {"role": "user", "content": prompt}],
        {}, v2.empty_v2_store(),
    )
    for receipt in old_db["metadata_cache"]:
        history.cache[common.cache_key(receipt["sql"])] = receipt["observation"]
        v2.ingest_v2_receipt(receipt["sql"], receipt["observation"], "", history.store)
    with closing(common.open_readonly(db_path)) as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.set_authorizer(common.read_only_action)
        for event in episode["trace"][:-1]:
            semantic.apply(history, event, {"decision": event["decision"]}, conn, question, v2)
        require(history.trace == episode["trace"][:-1], "Original SQL receipts differ")
        proposal = episode["trace"][-1]
        check = trial.check_answer(history, proposal, live_db, v1.parse_observation_table)
        require(check is not None, "Original mistake is outside the checked shapes")
        order = [GENERIC, TARGETED]
        random.Random(f"{common.SEED}:{model}:{semantic.task_key(task)}").shuffle(order)
        arms = {GUARD: episode}
        for arm in order:
            branch = deepcopy(history)
            event = proposal
            decision = trial.review_plan(branch, event, check, arm)
            while True:
                if decision["decision"] in ("withheld", "actor_abstained"):
                    branch.trace.append({**event, **decision})
                    break
                semantic.apply(branch, event, decision, conn, question, v2)
                if not branch.ready():
                    break
                event = semantic.propose(branch, lambda messages: common.complete(endpoint, model, messages))
                if event.get("action") == "ANSWER" and event["content"].casefold() == "abstain":
                    decision = {"decision": "actor_abstained"}
                    continue
                decision = semantic.decide(branch, event, False, question, engines)
                if decision["decision"] == "submitted":
                    issue = trial.check_answer(branch, event, live_db, v1.parse_observation_table)
                    if issue:
                        decision = trial.review_plan(branch, event, issue, arm)
            result = semantic.episode(branch, arm, initial_hash)
            if (end := branch.trace[-1]["decision"]) in ("withheld", "actor_abstained"):
                result["termination"] = end
            arms[arm] = result
    return {"id": task["id"], "model": model, "check": check.code, "evidence": check.evidence,
            "shared_calls": proposal["call"], "arms": arms}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--pilot", type=Path, required=True)
    parser.add_argument("--endpoint", choices=("http://127.0.0.1:18773",), required=True)
    args = parser.parse_args()
    root, pilot = args.run_dir, args.pilot
    frozen, identity = trial.load(root)
    prior = common.read_json(pilot / "freeze.json")
    gold = common.read_json(pilot / "gold-local.json")
    model = "qwen3-8b"
    selected = {"locust-004", "acs-ma-2018", "acs-co-2018"}
    require(common.digest(pilot / "freeze.json") == frozen["parent_freeze_sha256"], "Prior identity mismatch")
    tasks = [task for task in prior["tasks"] if task["id"] in selected]
    require(len(tasks) == len(selected), "Diagnostic cases missing")
    target = root / "replay-continuations"
    target.mkdir(exist_ok=True)

    def case(task):
        source = pilot / "triplets" / model / f"{semantic.task_key(task)}.json"
        key = task["db_key"]
        old_db = prior["databases"][key]
        db_path = pilot / "db" / f"{key}.sqlite"
        require(common.digest(db_path) == old_db["live_sha256"], f"Prior database differs: {key}")
        original = common.read_json(source)
        require(original["freeze_sha256"] == frozen["parent_freeze_sha256"], "Original receipt identity differs")
        dest = target / f'{task["id"]}.json'
        anchors = {"freeze_sha256": identity, "original_receipt_sha256": common.digest(source)}
        if dest.exists():
            row = common.read_json(dest)
            require(all(row[k] == value for k, value in anchors.items()) and
                    row["arms"][GUARD] == original["arms"][GUARD], f"Cannot resume {dest}")
        else:
            with closing(common.open_readonly(db_path)) as conn:
                live_db = {"review_metadata": trial.checked_fields(conn, root / "cbs-metadata")}
            row = replay(task, old_db, live_db, root, db_path, original, model, args.endpoint)
            common.write_json(dest, {**row, **anchors})
        expected = gold[task["id"]]
        return {
            "task": task["id"], "reference": expected, "check": row["check"],
            "arms": {arm: {
                "answer": ep["submitted"], "termination": ep["termination"],
                "correct": common.terminal_match(ep["submitted"], expected), "sql": ep["environment_queries"],
            } for arm, ep in row["arms"].items()},
        }

    with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
        rows = list(pool.map(case, tasks))
    common.write_json(root / "replay-continuations.json", {"freeze_sha256": identity, "cases": rows})
    for row in rows:
        print(row, flush=True)


if __name__ == "__main__":
    main()
