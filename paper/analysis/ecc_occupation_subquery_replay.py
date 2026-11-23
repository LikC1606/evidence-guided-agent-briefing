#!/usr/bin/env python3
"""Development replay of an occupied code missed by the frozen checker."""

import argparse
from contextlib import closing
from copy import deepcopy
import hashlib
from pathlib import Path
import random

from sqlglot import exp

import ecc_domain_coverage as trial
from ecc_domain_coverage_results import database
from ecc_domain_followup_results import score
from ecc_retry_control import GENERIC, GUARD, TARGETED, common, require, semantic


def direct_select(query, table):
    if not isinstance(query, exp.Select) or len(query.expressions) != 1:
        return False
    source = query.args.get("from_")
    return (source is not None and isinstance(source.this, exp.Table) and source.this.name.casefold() == table and
            not any(value for key, value in query.args.items() if key not in ("expressions", "from_", "where")))


def review(conn, trace, answer, question, parse_receipt):
    check, journal = trial.review(conn, trace, answer, question, parse_receipt)
    if journal["status"] != "unsupported":
        return check, journal
    old = trial.OLD_OCCUPATION.search(question)
    query, _ = trial.scalar_witness(trace, answer, parse_receipt)
    if old is None or not direct_select(query, "people"):
        return None, journal
    count = query.expressions[0].unalias()
    where = query.args.get("where")
    if not isinstance(count, exp.Count) or not isinstance(count.this, exp.Star) or where is None:
        return None, journal
    equality = where.this.unnest()
    if not isinstance(equality, exp.EQ):
        return None, journal
    field, subtree = equality.this, equality.expression
    if isinstance(field, exp.Subquery):
        field, subtree = subtree, field
    if not isinstance(field, exp.Column) or field.name.casefold() != "occp" or not isinstance(subtree, exp.Subquery):
        return None, journal
    mapping = subtree.this
    if not direct_select(mapping, "occupation_crosswalk") or "where" not in mapping.args:
        return None, journal
    col = mapping.expressions[0].unalias()
    restriction = trial.code_set(mapping.args["where"].this)
    if not isinstance(col, exp.Column) or col.name.casefold() != "new_code" or not restriction:
        return None, journal
    if restriction[0].name.casefold() != "old_code" or restriction[1] != {old[1]}:
        return None, journal

    # These two statements read only the crosswalk and a simple count on the sample.
    conn.set_progress_handler(None, 0)
    metadata_sql = "SELECT DISTINCT new_code FROM occupation_crosswalk WHERE old_code = ? ORDER BY new_code"
    codes = [code for code, in conn.execute(metadata_sql, (old[1],))]
    journal["probes"].append({"sql": metadata_sql, "params": [old[1]]})
    if len(codes) < 2:
        journal["status"] = "no_scope_gap"
        return None, journal
    in_scope = exp.In(this=field.copy(), query=subtree.copy())
    expanded_sql = query.copy().where(in_scope, append=False).sql(dialect="sqlite")
    value = common.scalar(conn.execute(expanded_sql))
    journal["probes"].append({"sql": expanded_sql, "params": []})
    journal["expanded_scalar"] = value
    if common.terminal_match(answer, value):
        journal["status"] = "same_scalar"
        return None, journal
    journal["status"] = "changed_scalar"
    feedback = (f"The crosswalk lists multiple current codes for 2017 OCCP {old[1]}: {', '.join(codes)}. "
                "SQLite takes only the first row when the subquery is used with equality. "
                "Recount using membership in all successor codes. Submit ABSTAIN if the evidence cannot settle it.")
    return trial.Check("OCCUPATION_SCALAR_SUBQUERY", feedback, {"old_code": old[1], "expected": codes,
                                                                "witness": journal["witness"]}), journal


def replay(root, freeze, task, raw, endpoint):
    model = raw["model"]
    snapshot = freeze["databases"][task["db_key"]]
    v1, _, v2, _ = engines = common.engine(root / "frozen-engine")
    question = task["question"]
    prompt = trial.prior.prompt(task, snapshot)
    prompt_hash = hashlib.sha256(prompt.encode()).hexdigest()
    history = semantic.History([{"role": "system", "content": trial.PROMPT}, {"role": "user", "content": prompt}],
                              {}, v2.empty_v2_store())
    for receipt in snapshot["metadata_cache"]:
        history.cache[common.cache_key(receipt["sql"])] = receipt["observation"]
        v2.ingest_v2_receipt(receipt["sql"], receipt["observation"], "", history.store)
    original = raw["arms"][GUARD]
    prefix, proposal = original["trace"][:-1], original["trace"][-1]
    require(prompt_hash == original["initial_prompt_sha256"], "Original prompt differs")
    with closing(database(root, task["db_key"], snapshot["live_sha256"])) as conn:
        for event in prefix:
            semantic.apply(history, event, {"decision": event["decision"]}, conn, question, v2)
        require(history.trace == prefix, "Original receipts differ")
        check, initial = review(conn, prefix, proposal["content"], question, v1.parse_observation_table)
        require(check is not None and check.code == "OCCUPATION_SCALAR_SUBQUERY", "Missing replay trigger")
        order = [GENERIC, TARGETED]
        random.Random(f"{common.SEED}:{model}:{semantic.task_key(task)}").shuffle(order)
        arms, audit = {GUARD: original}, [{"arm": None, "call": proposal["call"], **initial}]
        for arm in order:
            branch = deepcopy(history)
            event, decision = proposal, trial.prior.review_plan(branch, proposal, check, arm)
            while True:
                if decision["decision"] in ("withheld", "actor_abstained"):
                    branch.trace.append({**event, **decision})
                    break
                semantic.apply(branch, event, decision, conn, question, v2)
                if not branch.ready():
                    break
                event = semantic.propose(branch, lambda messages: common.complete(endpoint, model, messages))
                decision = semantic.decide(branch, event, False, question, engines)
                if event.get("action") == "ANSWER" and event["content"].casefold() == "abstain":
                    decision = {"decision": "actor_abstained"}
                elif decision["decision"] == "submitted":
                    issue, journal = review(conn, branch.trace, event["content"], question, v1.parse_observation_table)
                    audit.append({"arm": arm, "call": event["call"], **journal})
                    if issue:
                        decision = trial.prior.review_plan(branch, event, issue, arm)
            result = semantic.episode(branch, arm, prompt_hash)
            if (end := branch.trace[-1]["decision"]) in ("withheld", "actor_abstained"):
                result["termination"] = end
            arms[arm] = result
    return {"task": task["id"], "model": model, "check": check.code, "evidence": check.evidence,
            "shared_calls": proposal["call"], "arms": arms, "coverage_audit": audit}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--endpoint", default="http://127.0.0.1:18773", choices=("http://127.0.0.1:18773",))
    args = parser.parse_args()
    root = args.run_dir
    freeze, identity = trial.load(root)
    task = next(t for t in freeze["tasks"] if t["id"] == "acs-ma-2018-4520")
    source = root / "triplets" / "qwen3-8b" / f"{semantic.task_key(task)}.json"
    original = common.read_json(source)
    require(original["freeze_sha256"] == identity and original["first_difference"] is None, "Wrong replay source")
    markers = {"freeze_sha256": identity, "original_receipt_sha256": common.digest(source),
               "replay_script_sha256": common.digest(Path(__file__))}
    dest = root / "occupation-subquery-replay.json"
    if dest.exists():
        row = common.read_json(dest)
        require(all(row[key] == value for key, value in markers.items()) and
                row["arms"][GUARD] == original["arms"][GUARD], "Replay provenance differs")
    else:
        row = {**replay(root, freeze, task, original, args.endpoint), **markers}
        common.write_json(dest, row)
    gold = common.read_json(root / "gold-local.json")[task["id"]]
    for arm, result in row["arms"].items():
        stats = score(result, gold, original["arms"][GUARD]["initial_prompt_sha256"])
        assert result["trace"][:row["shared_calls"] - 1] == original["arms"][GUARD]["trace"][:-1]
        print(arm, stats)


if __name__ == "__main__":
    main()
