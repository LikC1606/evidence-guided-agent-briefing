#!/usr/bin/env python3
"""Verify and score the official statistics pilot from the frozen receipts."""

import argparse
from collections import Counter
import hashlib
from pathlib import Path

import ecc_domain_followup as run
from ecc_retry_control import ARMS, GENERIC, GUARD, TARGETED, common, require, semantic


def score(episode, expected, prompt_hash):
    trace = episode["trace"]
    decisions = Counter(e["decision"] for e in trace)
    require(episode["initial_prompt_sha256"] == prompt_hash, "Prompt does not match freeze")
    require(len(trace) == episode["actor_calls"] <= semantic.CALL_CAP and
            [e["call"] for e in trace] == list(range(1, len(trace) + 1)), "Actor call accounting")
    require(episode["environment_queries"] == decisions["environment_sql"] <= semantic.SQL_CAP and
            episode["answer_rejections"] == decisions["answer_rejected"] <= semantic.REJECT_CAP and
            episode["cache_hits"] == decisions["cache_hit"] and not episode["verifier_calls"],
            "Query or rejection accounting")
    require(not episode["forward_interventions"] and not decisions["query_intercepted"],
            "Unexpected forward intervention")
    require(all(episode["tokens"][key] == sum(e["usage"][key] for e in trace) for key in semantic.USAGE),
            "Token accounting")
    last = trace[-1]
    end = episode["termination"]
    result = episode["submitted"]
    require(end in ("submitted", "withheld", "actor_abstained", "actor_call_limit"), "Unknown terminal state")
    if end == "actor_call_limit":
        require(result is None and len(trace) == semantic.CALL_CAP, "Invalid call-limit termination")
    else:
        require(last["decision"] == end and (last["content"] if end == "submitted" else None) == result,
                "Unexpected terminal action")
    reviews = [e for e in trace if "review_evidence" in e]
    return {
        "correct": common.terminal_match(result, expected),
        "answer": result,
        "termination": end,
        **{key: episode[key] for key in ("actor_calls", "environment_queries", "cache_hits")},
        **episode["tokens"],
        "reviews": len(reviews),
        "correct_reviewed": sum(common.terminal_match(e["content"], expected) for e in reviews),
    }


def collect(root):
    freeze, identity = run.load(root)
    for filename, expected in freeze["scoring_artifacts"].items():
        require(common.digest(root / filename) == expected, f"Scoring identity differs: {filename}")
    gold = common.read_json(root / "gold-local.json")
    require(set(gold) == {t["id"] for t in freeze["tasks"]}, "Gold inventory differs")
    rows, inventory = [], set()
    for model in freeze["models"]:
        for task in freeze["tasks"]:
            path = root / "triplets" / model / f"{semantic.task_key(task)}.json"
            inventory.add(path)
            raw = common.read_json(path)
            require((raw["freeze_sha256"], raw["id"], raw["database"], raw["condition"], raw["model"]) ==
                    (identity, task["id"], task["database"], task["condition"], model),
                    f"Triplet identity differs: {path}")
            prompt = run.prompt(task, freeze["databases"][task["db_key"]])
            prompt_hash = hashlib.sha256(prompt.encode()).hexdigest()
            traces, scores = {}, {}
            for arm in ARMS:
                episode = raw["arms"][arm]
                require(episode["arm"] == arm, f"Arm mismatch: {path}")
                traces[arm] = episode["trace"]
                scores[arm] = score(episode, gold[task["id"]], prompt_hash)
                for event in (e for e in traces[arm] if "review_evidence" in e):
                    require(arm != GUARD and (event["feedback"] == run.GENERIC_FEEDBACK) == (arm == GENERIC),
                            f"Feedback mismatch: {path}")
            n = raw["shared_calls"]
            guard = traces[GUARD]
            require(0 < n == len(guard), f"Guard history extends beyond the shared trace: {path}")
            require(raw["shared_sql"] == scores[GUARD]["environment_queries"], f"Shared SQL mismatch: {path}")
            first = raw["first_difference"]
            if first:
                require(first["call"] == n and all(traces[arm][:n - 1] == guard[:n - 1] for arm in ARMS),
                        f"Shared history mismatch: {path}")
                for arm in ARMS:
                    event = traces[arm][n - 1]
                    require(all(event[k] == guard[-1][k] for k in ("call", "usage", "finish", "action", "content", "reply"))
                            and all(event[k] == v for k, v in first["plans"][arm].items()),
                            f"Shared proposal or recorded decision differs: {path}")
                parallel = [first["plans"][arm] for arm in (GENERIC, TARGETED)]
                require(guard[-1]["decision"] == "submitted" and parallel[0]["decision"] in ("answer_rejected", "withheld")
                        and all(parallel[0][key] == parallel[1][key] for key in ("decision", "codes", "review_evidence")),
                        f"Reviews differ at initial decision: {path}")
                codes = parallel[1]["codes"]
            else:
                require(all(traces[arm] == guard for arm in ARMS), f"Unrecorded divergence: {path}")
                codes = []
            rows.append({
                "id": task["id"], "database": task["database"], "condition": task["condition"], "model": model,
                "gold": gold[task["id"]], "fork_codes": codes, "receipt_sha256": common.digest(path),
                "arms": scores,
            })
    require(inventory == set((root / "triplets").glob("*/*--*.json")), "Triplet inventory differs from freeze")
    return freeze, identity, rows


def summarize(rows):
    guard_bad = [r for r in rows if r["arms"][GUARD]["answer"] is not None and not r["arms"][GUARD]["correct"]]
    guard_good = [r for r in rows if r["arms"][GUARD]["correct"]]
    forks = [r for r in rows if r["fork_codes"]]
    return {
        "total": len(rows),
        "guard_wrong_submissions": len(guard_bad),
        "wrong_guard_reached_review": sum(bool(r["fork_codes"]) for r in guard_bad),
        "correct_guard_reached_review": sum(bool(r["fork_codes"]) for r in guard_good),
        "fork_codes": dict(Counter(code for r in forks for code in r["fork_codes"])),
        "arms": {
            arm: {
                **{key: sum(r["arms"][arm][key] for r in rows) for key in (
                    "correct", "actor_calls", "environment_queries", "total_tokens", "reviews", "correct_reviewed"
                )},
                "terminal_states": dict(Counter(r["arms"][arm]["termination"] for r in rows)),
                "wrong_to_correct": sum(r["arms"][arm]["correct"] for r in guard_bad),
                "correct_to_wrong_or_withheld": sum(not r["arms"][arm]["correct"] for r in guard_good),
            }
            for arm in ARMS
        },
        "targeted_vs_generic": {
            "wins": sum(r["arms"][TARGETED]["correct"] and not r["arms"][GENERIC]["correct"] for r in rows),
            "losses": sum(r["arms"][GENERIC]["correct"] and not r["arms"][TARGETED]["correct"] for r in rows),
        },
    }


def grade(root):
    freeze, identity, rows = collect(root)
    groups = {}
    for condition in sorted({r["condition"] for r in rows}):
        subset = [r for r in rows if r["condition"] == condition]
        groups[condition] = {
            **summarize(subset),
            "models": {m: summarize([r for r in subset if r["model"] == m]) for m in freeze["models"]},
        }
    setup = {
        "sqlite_dictionary_index_and_catalog_queries": sum(
            r["review_metadata"]["initialization_queries"] for key, r in freeze["databases"].items() if key != "smoke"
        ),
        "cached_metadata_receipts": sum(
            len(r["metadata_cache"]) for key, r in freeze["databases"].items() if key != "smoke"
        ),
        "cbs_metadata_responses": len(freeze["cbs_metadata_sha256"]),
        "online_checker_sql": 0,
    }
    return {"freeze_sha256": identity, "groups": groups, "setup": setup, "details": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--check", type=Path)
    args = parser.parse_args()
    result = grade(args.run_dir)
    if args.check:
        require(result == common.read_json(args.check), "Archived results differ")
    else:
        common.write_json(args.run_dir / "results.json", result)
    for condition, group in result["groups"].items():
        print(condition, group["total"],
              {arm: (value["correct"], value["environment_queries"]) for arm, value in group["arms"].items()},
              f'triggered wrong {group["wrong_guard_reached_review"]}/{group["guard_wrong_submissions"]}',
              f'correct interrupted {group["correct_guard_reached_review"]}')


if __name__ == "__main__":
    main()
