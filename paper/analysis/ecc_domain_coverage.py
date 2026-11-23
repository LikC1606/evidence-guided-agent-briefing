#!/usr/bin/env python3
"""Freeze and run paired coverage reviews on official statistics."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from copy import deepcopy
import hashlib
from pathlib import Path
import random
import re
import shutil
import sqlite3
import time
from urllib.parse import urlsplit

import sqlglot
from sqlglot import exp

import ecc_domain_followup as prior
from ecc_domain_evidence import Check, code_set, numeric_match, terms
from ecc_retry_control import ARMS, GENERIC, GUARD, TARGETED, common, require, semantic

SOURCE = Path(__file__).resolve()
PROTOCOL = SOURCE.parents[1] / "ecc-domain-coverage-protocol.md"
PROMPT = prior.PROMPT.replace("Use the value ABSTAIN if the\navailable evidence cannot settle the answer. ", "")
YEAR_SPAN = re.compile(
    r"\b(?:between\s+([12][0-9]{3})\s+and|(?:from|years?)\s+([12][0-9]{3})\s+to)\s+([12][0-9]{3})\b",
    re.I,
)
OLD_OCCUPATION = re.compile(r"\bcode\s+([0-9]{4})\s*\([^\n]*\)\s+in the 2017 ACS PUMS occupation codebook\b", re.I)
COHORT_FILES = {
    "locust": ("locust-inputs.json", "locust-gold.json", "locust-reference.json"),
    "acs": ("inputs.json", "gold.json", "references.json"),
}


def scalar_witness(trace, answer, parse_receipt):
    for event in reversed(trace):
        if event["decision"] not in ("environment_sql", "cache_hit"):
            continue
        receipt = parse_receipt(event["observation"])
        if receipt["kind"] != "rows" or len(receipt["rows"]) != 1 or len(receipt["rows"][0]) != 1:
            continue
        if not numeric_match(receipt["rows"][0][0], answer):
            continue
        try:
            query = sqlglot.parse_one(event["content"], read="sqlite")
        except sqlglot.errors.ParseError:
            continue
        if any(t.name.casefold().startswith("stat_") or t.name.casefold() == "people"
               for t in query.find_all(exp.Table)):
            return query, event["call"]
    return None, None


def predicates(query, field):
    matches, rest = [], []
    for term in terms(query.args["where"].this):
        columns = {c.name.casefold() for c in term.find_all(exp.Column)}
        if field.casefold() in columns:
            if columns != {field.casefold()}:
                return [], []
            matches.append(term)
        else:
            rest.append(term)
    return matches, rest


def annual_candidate(question, filters, probe):
    spans = {(int(a or b), int(end)) for a, b, end in YEAR_SPAN.findall(question)}
    if len(spans) != 1 or not filters:
        return None
    start, end = spans.pop()
    if not 0 < end - start <= 100:
        return None
    expected = {f"{year}JJ00" for year in range(start, end + 1)}
    # The dictionary column and fact period column both have TEXT affinity.
    period_filter = exp.and_(*filters).transform(
        lambda node: exp.column("code") if isinstance(node, exp.Column) else node
    )
    rows = probe(f"SELECT DISTINCT code, ({period_filter.sql(dialect='sqlite')}) "
                 "FROM dimension_dictionary WHERE dimension = 'Periods'")
    active = {code for code, included in rows if included}
    if not active or not active < expected or not expected <= {code for code, _ in rows}:
        return None
    missing = sorted(expected - active)
    return (expected, "ANNUAL_RANGE_GAP", {"expected": sorted(expected), "missing": missing},
            f"The question covers {start} through {end}, inclusive. The period filter omits "
            f"{', '.join(missing)} from the annual codes in dimension_dictionary. "
            "Use the complete annual interval while checking the other filters against the question.")


def occupation_candidate(question, filters, probe):
    old = OLD_OCCUPATION.search(question)
    restriction = code_set(filters[0]) if len(filters) == 1 else None
    if old is None or restriction is None:
        return None
    old_code, selected = old[1], restriction[1]
    current = {code for code, in probe(
        "SELECT DISTINCT new_code FROM occupation_crosswalk WHERE old_code = ?", (old_code,)
    )}
    missing = sorted(current - selected)
    if len(current) < 2 or not missing or not selected <= current | {old_code}:
        return None
    return (current, "OCCUPATION_SPLIT_GAP", {"old_code": old_code, "expected": sorted(current), "missing": missing},
            f"In occupation_crosswalk, 2017 OCCP {old_code} covers current codes {', '.join(sorted(current))}. "
            f"The count omits {', '.join(missing)}. Verify the count using all current codes for the old group.")


def review(conn, trace, answer, question, parse_receipt):
    query, witness = scalar_witness(trace, answer, parse_receipt)
    log = {"witness": witness, "status": "unsupported", "probes": []}
    if witness is None:
        if any("review_evidence" in event for event in trace):
            log["status"] = "missing_replacement_witness"
            return prior.NO_WITNESS, log
        return None, log
    if not isinstance(query, exp.Select) or len(query.expressions) != 1 or any(
        query.args.get(key) for key in ("joins", "with_", "group", "having", "limit", "offset", "qualify")
    ) or any(select is not query for select in query.find_all(exp.Select)):
        return None, log
    source, where = query.args.get("from_"), query.args.get("where")
    if source is None or not isinstance(source.this, exp.Table) or where is None:
        return None, log
    projection = query.expressions[0].unalias()
    if not isinstance(projection, (exp.Sum, exp.Avg, exp.Count, exp.Min, exp.Max)):
        return None, log
    table = source.this

    def probe(sql, params=()):
        row = {"sql": sql, "params": list(params)}
        log["probes"].append(row)
        deadline = time.monotonic() + 2.5
        conn.set_progress_handler(lambda: int(time.monotonic() >= deadline), 10_000)
        try:
            return conn.execute(sql, params).fetchall()
        except sqlite3.Error as exc:
            row["error"] = str(exc)
            raise
        finally:
            conn.set_progress_handler(None, 0)

    try:
        if table.name.casefold().startswith("stat_"):
            field = "Periods"
            filters, rest = predicates(query, field)
            candidate = annual_candidate(question, filters, probe)
        elif table.name.casefold() == "people" and isinstance(projection, exp.Count):
            field = "OCCP"
            filters, rest = predicates(query, field)
            candidate = occupation_candidate(question, filters, probe)
        else:
            return None, log
        log["status"] = "no_scope_gap"
        if candidate is None:
            return None, log
        expected, code, detail, feedback = candidate
        complete_scope = exp.column(field, table=table.alias_or_name, quoted=True).isin(*sorted(expected))
        expanded = query.copy().where(exp.and_(*rest, complete_scope), append=False)
        rows = probe(expanded.sql(dialect="sqlite"))
    except (sqlite3.Error, sqlglot.errors.SqlglotError):
        log["status"] = "probe_error"
        return None, log
    value = rows[0][0] if len(rows) == 1 and len(rows[0]) == 1 else None
    if not isinstance(value, (int, float)):
        log["status"] = "scope_unresolved"
        return Check("COVERAGE_UNRESOLVED", feedback + " The available rows did not settle the scalar. "
                     "Submit ABSTAIN if you cannot verify it.", {**detail, "witness": witness}), log
    log["expanded_scalar"] = value
    if common.terminal_match(answer, value):
        log["status"] = "same_scalar"
        return None, log
    log["status"] = "changed_scalar"
    return Check(code, feedback + " The scalar changes when you include the missing codes. "
                 "Run a new query and submit ABSTAIN if the evidence cannot settle the answer.",
                 {**detail, "witness": witness}), log


def sources():
    return {**prior.sources(), SOURCE.name: SOURCE}


def prepare(root, parent):
    require(not (root / "freeze.json").exists(), "Inputs are already frozen")
    previous = common.read_json(parent / "freeze.json")
    first_pilot = common.read_json(parent.with_name("egab-acl-domain-pilot-20261118") / "freeze.json")
    databases = {"smoke": previous["databases"]["smoke"]}
    (root / "db").mkdir(exist_ok=True)
    shutil.copyfile(parent / "db" / "smoke.sqlite", root / "db" / "smoke.sqlite")
    tasks, gold, input_files, scoring_files = [], {}, [], []
    seen = {task["id"] for cohort in (previous, first_pilot) for task in cohort["tasks"]}
    for cohort, (inputs_name, gold_name, refs_name) in COHORT_FILES.items():
        directory = root / cohort
        inputs = common.read_json(directory / inputs_name)
        cohort_gold = common.read_json(directory / gold_name)
        ids = {task["id"] for task in inputs["tasks"]}
        require(not (ids & seen) and ids == set(cohort_gold) and len(ids) == len(inputs["tasks"]),
                f"Questions and gold inventory differ or include repeats: {cohort}")
        seen.update(ids)
        tasks.extend(inputs["tasks"])
        gold.update(cohort_gold)
        input_files.append(f"{cohort}/{inputs_name}")
        scoring_files.extend(f"{cohort}/{name}" for name in (gold_name, refs_name))
        for key, metadata in inputs["databases"].items():
            path = directory / "db" / f"{key}.sqlite"
            require(common.digest(path) == metadata["live_sha256"] and key not in databases, f"Snapshot identity: {key}")
            shutil.copyfile(path, root / "db" / path.name)
            databases[key] = metadata
    require(len(tasks) == 18, "Expected 12 new LOCuST questions and six ACS diagnostics")
    shutil.copytree(parent / "frozen-engine", root / "frozen-engine", dirs_exist_ok=True)
    for name, filename in sources().items():
        shutil.copyfile(filename, root / name)
    shutil.copyfile(PROTOCOL, root / "protocol.md")
    common.write_json(root / "gold-local.json", gold)
    freeze = {
        "parent_freeze_sha256": common.digest(parent / "freeze.json"),
        **{key: previous[key] for key in ("locust_question_commit", "locust_questions_sha256", "runtime_image",
                                         "engine_files", "model_hashes", "models", "arms", "smoke_task", "smoke_gold")},
        "sqlite": sqlite3.sqlite_version, "sqlglot": sqlglot.__version__,
        "settings": {**previous["settings"], "system_prompt": PROMPT, "max_probes_per_review": 2},
        "actor_artifacts": {name: common.digest(root / name) for name in (*sources(), "protocol.md", *input_files)},
        "scoring_artifacts": {name: common.digest(root / name) for name in ("gold-local.json", *scoring_files)},
        "tasks": tasks, "databases": databases,
    }
    common.write_json(root / "freeze.json", freeze)
    print(f'Frozen {len(tasks)} tasks: {common.digest(root / "freeze.json")}', flush=True)


def load(root):
    path = root / "freeze.json"
    freeze = common.read_json(path)
    require(freeze["sqlite"] == sqlite3.sqlite_version and freeze["sqlglot"] == sqlglot.__version__,
            "Runner versions differ from the frozen experiment")
    for name, expected in freeze["actor_artifacts"].items():
        filename = sources().get(name, root / name)
        require(common.digest(filename) == expected, f"Actor artifact differs: {name}")
    for name, expected in freeze["engine_files"].items():
        require(common.digest(root / "frozen-engine" / name) == expected, f"Engine differs: {name}")
    return freeze, common.digest(path)


def rollout(root, task, database, model, complete, reviewer=review):
    v1, _, v2, _ = engines = common.engine(root / "frozen-engine")
    question = task["question"]
    initial = prior.prompt(task, database)
    shared = semantic.History([{"role": "system", "content": PROMPT}, {"role": "user", "content": initial}],
                              {}, v2.empty_v2_store())
    for receipt in database["metadata_cache"]:
        shared.cache[common.cache_key(receipt["sql"])] = receipt["observation"]
        v2.ingest_v2_receipt(receipt["sql"], receipt["observation"], "", shared.store)
    branches = dict.fromkeys(ARMS, shared)
    first, audit = None, []

    def propose(history, arm=None):
        event = semantic.propose(history, complete)
        base = semantic.decide(history, event, False, question, engines)
        if event.get("action") == "ANSWER" and event["content"].casefold() == "abstain":
            return event, {"decision": "actor_abstained"}, None
        if base["decision"] != "submitted":
            return event, base, None
        check, log = reviewer(conn, history.trace, event["content"], question, v1.parse_observation_table)
        audit.append({"arm": arm, "call": event["call"], **log})
        if check is not None and arm is not None:
            return event, prior.review_plan(history, event, check, arm), None
        return event, base, check

    def apply(history, event, decision):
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
                apply(shared, event, base)
                continue
            plans = {GUARD: base, **{arm: prior.review_plan(shared, event, check, arm) for arm in (GENERIC, TARGETED)}}
            order = [GENERIC, TARGETED]
            random.Random(f"{common.SEED}:{model}:{semantic.task_key(task)}").shuffle(order)
            first = {"call": event["call"], "plans": plans, "continuation": order}
            for arm in [GUARD, *order]:
                history = branches[arm] = deepcopy(shared)
                apply(history, event, plans[arm])
                while ready(history):
                    followup, decision, _ = propose(history, arm)
                    apply(history, followup, decision)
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
        "first_difference": first, "arms": episodes, "coverage_audit": audit,
    }


def run(args, reviewer=review):
    root = args.run_dir
    freeze, identity = load(root)
    endpoint = urlsplit(args.endpoint)
    require(endpoint.scheme == "http" and endpoint.hostname == "127.0.0.1" and not (
        endpoint.path or endpoint.query or endpoint.fragment or endpoint.username
    ), "Use a localhost inference endpoint")
    tasks = [freeze["smoke_task"]] if args.smoke else list(freeze["tasks"])
    output = root / ("smoke" if args.smoke else "triplets") / args.model
    output.mkdir(parents=True, exist_ok=True)
    for key in {t["db_key"] for t in tasks}:
        require(common.digest(root / "db" / f"{key}.sqlite") == freeze["databases"][key]["live_sha256"],
                f"Database differs from freeze: {key}")
    random.Random(common.SEED).shuffle(tasks)

    def job(task):
        path = output / f"{semantic.task_key(task)}.json"
        if path.exists():
            row = common.read_json(path)
            require((row["freeze_sha256"], row["model"], row["id"], row["condition"]) ==
                    (identity, args.model, task["id"], task["condition"]), f"Cannot resume {path}")
            return
        row = rollout(root, task, freeze["databases"][task["db_key"]], args.model,
                      lambda messages: common.complete(args.endpoint, args.model, messages), reviewer)
        if args.smoke:
            require(all(common.terminal_match(result["submitted"], freeze["smoke_gold"])
                        for result in row["arms"].values()), "Smoke answer differs from reference")
        common.write_json(path, {**row, "freeze_sha256": identity})

    errors = {}
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        pending = {pool.submit(job, task): task for task in tasks}
        for index, future in enumerate(as_completed(pending), 1):
            task = semantic.task_key(pending[future])
            if (exc := future.exception()) is not None:
                errors[task] = repr(exc)
            print(f"{args.model}: {index}/{len(tasks)} {task}, {len(errors)} errors", flush=True)
    if errors:
        common.write_json(output / "failures.json", errors)
        raise RuntimeError(f"Read {output / 'failures.json'} for {len(errors)} incomplete triplets")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare")
    prep.add_argument("--parent", type=Path, required=True)
    execute = commands.add_parser("run")
    execute.add_argument("--endpoint", required=True)
    execute.add_argument("--model", choices=common.MODELS, required=True)
    execute.add_argument("--smoke", action="store_true")
    execute.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.run_dir, args.parent)
    else:
        run(args)


if __name__ == "__main__":
    main()
