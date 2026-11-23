#!/usr/bin/env python3
"""Replay budgeted independent review from sealed, paired text-to-SQL rollouts."""

from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import json
import re

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ecc_matched_stage import read_json, write_json
from ecc_bird_full_results import COSTS


SEED = 34171
REPEATS = 512
CALL_RATES = (0, 0.05, 0.1, 0.15, 0.2, 0.25, 0.35, 0.5, 0.75, 1, 1.25, 1.5, 1.75, 2)
WORDS = re.compile(r"\b[a-z]+\b", re.I)
SQL_QUOTED = re.compile(r"""'(?:''|[^'])*'|"(?:""|[^"])*"|\x60[^\x60]*\x60|\[[^\]]*\]""")
ROW_SEPARATOR = re.compile(r"-+(?:-\+--+)*")


def preview(trace, sql):
    receipt = next(event["observation"] for event in reversed(trace)
                   if event.get("content") == sql and event.get("status") == "ok")
    lines = receipt.splitlines()[2:]
    if lines == ["(no results)"]:
        return [1, 0, 0, 0, 0, 0, 0, 0]
    # Rows can contain literal separator text. Only the layout separator immediately
    # after the header defines columns. Shortened previews retain their displayed shape.
    header, divider, *rows = lines
    more = rows[-1] == "(Additional rows are omitted from the preview.)"
    if more:
        rows.pop()
    columns = divider.count("-+-") + 1 if ROW_SEPARATOR.fullmatch(divider) else header.count(" | ") + 1
    single = rows[0].strip() if len(rows) == columns == 1 and not more else ""
    zero = bool(re.fullmatch(r"[+-]?0+(?:\.0+)?(?:[eE][+-]?\d+)?", single))
    null = single == "NULL"
    any_null = any(cell.strip() == "NULL" for row in rows for cell in row.split(" | "))
    return [0, int(zero), int(null), int(any_null), len(rows), columns, int(more),
            len(rows) - len(set(rows))]


def feature_vectors(question, sql, trace, shown):
    words = WORDS.findall(question.lower())
    question_features = [
        np.log1p(len(words)),
        bool(re.search(r"\b(?:how many|number of|count)\b", question, re.I)),
        bool(re.search(r"\b(?:most|least|highest|lowest|top|first|last|maximum|minimum)\b", question, re.I)),
        bool(re.search(r"\b(?:rate|percent|percentage|ratio|average|total|sum)\b", question, re.I)),
        bool(re.search(r"\b(?:not|without|except|never|no)\b", question, re.I)),
        bool(re.search(r"\d", question)),
    ]
    tokens = SQL_QUOTED.sub(" quoted ", sql).lower()
    operators = ["select", "join", "where", "group by", "having", "order by", "limit", "distinct",
                 "count", "sum", "avg", "min", "max", "like", "exists", "between", "case",
                 "cast", "union", "except", "intersect", "null"]
    structure = [
        np.log1p(len(sql)), *(min(3, len(re.findall(rf"\b{op}\b", tokens))) for op in operators),
        int("/" in tokens), int(bool(re.search(r"!=|<>", tokens))),
        min(3, len(re.findall(r"\b\d+(?:\.\d+)?\b", tokens))),
        min(3, len(SQL_QUOTED.findall(sql))),
        sum(event.get("status") == "error" for event in trace),
        len(trace),
        sum(event.get("action") == "QUERY" for event in trace),
    ]
    return np.asarray(question_features + structure), np.asarray(shown)


def digest(data):
    return sha256(data).hexdigest()


@dataclass
class Episode:
    db: str
    question_id: int
    prefix_identity: str
    eligible: bool
    draft: int
    reviewed: int
    changed_sql: bool
    prefix_cost: np.ndarray
    review_steps: np.ndarray
    shape: np.ndarray
    features: np.ndarray
    sql_length: int
    ecc: bool

    @property
    def delta(self):
        return self.reviewed - self.draft


def load(run, grades, expected, spider=False, condition="plain"):
    tasks_file, freeze_file = run / "tasks.json", run / "freeze.json"
    frozen = read_json(freeze_file)
    if digest(tasks_file.read_bytes()) != frozen["files"]["tasks.json"]:
        raise ValueError(f"Task file differs from manifest: {run}")
    tasks = read_json(tasks_file)
    scored = read_json(grades)
    n, db_count = expected
    roster = {task["question_id"]: task for task in tasks}
    by_id = {row["question_id"]: row for row in scored}
    if (len(tasks) != len(scored) or set(roster) != set(by_id) or len(roster) != n
            or len({task["db_id"] for task in tasks}) != db_count):
        raise ValueError(f"Incomplete evaluation inputs: {run}")
    identity = digest(freeze_file.read_bytes())
    result = []
    for qid, task in sorted(roster.items()):
        grade = by_id[qid]
        data = (run / "rows" / f"{qid}.json").read_bytes()
        receipt = json.loads(data)
        if (receipt["freeze_sha256"], receipt["question_id"], receipt["db_id"], grade["db_id"]) != (
            identity, qid, task["db_id"], task["db_id"]
        ):
            raise ValueError(f"Mismatched rollout identity: {run}, {qid}")
        if "receipt_sha256" in grade and digest(data) != grade["receipt_sha256"]:
            raise ValueError(f"Score is bound to a different receipt: {run}, {qid}")
        if spider:
            receipt = receipt.get(condition, receipt)
            a, b = (grade["policies"][f"{condition}_{stage}"] for stage in ("proposal", "review"))
        else:
            a, b = (grade["arms"][role] for role in ("guard", "independent_probe"))
        first, final = (receipt["arms"][arm] for arm in ("guard", "independent_probe"))
        for arm, scored_arm in ((first, a), (final, b)):
            sql = arm["sql"]
            bound_sql = (sql == scored_arm["sql"] if spider else
                         (digest(sql.encode()) if sql is not None else None) == scored_arm["sql_sha256"])
            if not bound_sql or any(arm[key] != scored_arm[key] for key in COSTS):
                raise ValueError(f"Score is bound to a different arm: {run}, {qid}")
        trace = receipt["shared_trace"]
        eligible = first["sql"] is not None and len(trace) < frozen["calls"]
        continuation = receipt["continuations"].get("independent_probe", [])
        steps = np.array([[1, event["executed"], event["usage"]["prompt_tokens"],
                           event["usage"]["completion_tokens"]] for event in continuation], dtype=int).reshape(-1, 4)
        start_cost = np.array([first[key] for key in COSTS])
        end_cost = np.array([final[key] for key in COSTS])
        if not np.array_equal(steps.sum(axis=0), end_cost - start_cost) or eligible != bool(len(steps)):
            raise ValueError(f"Review cost or eligibility disagrees with the trace: {run}, {qid}")
        if not eligible and a["correct"] != b["correct"]:
            raise ValueError(f"Ineligible proposal changes accuracy: {run}, {qid}")
        sql = first["sql"] or ""
        shown = preview(trace, sql) if sql else [0] * 8
        features, shape = feature_vectors(task["question"], sql, trace, shown)
        prefix_identity = digest(json.dumps([first, trace], sort_keys=True).encode())
        result.append(Episode(task["db_id"], qid, prefix_identity, eligible, int(a["correct"]), int(b["correct"]),
                              first["sql"] != final["sql"], start_cost, steps, shape, features, len(sql),
                              bool(receipt["fork_trigger"])))
    return result


def learned(train, test):
    train = [row for row in train if row.eligible]
    y_error = [1 - row.draft for row in train]
    y_delta = [row.delta for row in train]
    result = {}
    for name, labels, use_preview in (
        ("draft_error", y_error, True),
        ("draft_error_no_receipt", y_error, False),
        ("signed_gain", y_delta, True),
        ("signed_gain_no_receipt", y_delta, False),
    ):
        def matrix(rows):
            return np.stack([np.concatenate((row.features, row.shape)) if use_preview else row.features
                             for row in rows])

        model = make_pipeline(StandardScaler(), LogisticRegression(C=1, max_iter=1000))
        model.fit(matrix(train), labels)
        probabilities = model.predict_proba(matrix(test))
        result[name] = probabilities @ model.classes_
    return result


def rank_scores(bird_plain, episodes, cross_fit, ecc_available):
    scores = {
        "uniform": np.zeros(len(episodes)),
        "sql_length": np.array([row.sql_length for row in episodes]),
        "empty_zero": np.array([int(any(row.shape[:2])) for row in episodes]),
        "degenerate_receipt": np.array([int(any(row.shape[:3])) for row in episodes]),
        "draft_error_oracle": np.array([1 - row.draft for row in episodes]),
        "fix_oracle": np.array([7 - len(row.review_steps) if row.delta == 1 else -np.inf for row in episodes]),
    }
    if ecc_available:
        scores["ecc"] = np.array([int(row.ecc) for row in episodes])
    if cross_fit:
        for db, indices in databases(episodes).items():
            train = [row for row in bird_plain if row.db != db]
            for name, values in learned(train, [episodes[i] for i in indices]).items():
                scores.setdefault(name, np.zeros(len(episodes)))[indices] = values
    else:
        scores.update(learned(bird_plain, episodes))
    return scores


def rubric_scores(directory, run, episodes):
    manifest = read_json(directory / "manifest.json")
    if manifest["archive_freeze_sha256"] != digest((run / "freeze.json").read_bytes()):
        raise ValueError("Rubric scores refer to a different BIRD archive")
    score_path = directory / "scores.json"
    receipt = read_json(directory / "validation.json")
    scored = read_json(score_path)
    if (receipt["scores_sha256"] != digest(score_path.read_bytes()) or receipt["missing_usage_ids"]
            or receipt["request_error_ids"] or set(scored) != {str(row.question_id) for row in episodes if row.eligible}):
        raise ValueError("Rubric scores or cost records are incomplete")
    scores, costs = [], []
    for row in episodes:
        if not row.eligible:
            scores.append(0)
            continue
        value = scored[str(row.question_id)]
        if value["question_id"] != row.question_id or value["db_id"] != row.db or not 0 <= value["score"] <= 1:
            raise ValueError(f"Rubric score does not match the proposal: {row.question_id}")
        scores.append(-value["score"])
        costs.append([value[key] for key in COSTS])
    total = pack(np.r_[np.zeros(4), np.sum(costs, axis=0)])
    per_draft = np.zeros((len(episodes), len(COSTS)), dtype=int)
    per_draft[[row.eligible for row in episodes]] = costs
    return np.asarray(scores), per_draft, {
        "cost": {key: int(total[key]) for key in (*COSTS, "total_tokens")},
        "status": receipt["statuses"], "score_histogram": receipt["score_histogram"],
        "scores_sha256": receipt["scores_sha256"],
    }


def databases(episodes):
    groups = defaultdict(list)
    for i, row in enumerate(episodes):
        groups[row.db].append(i)
    return dict(sorted(groups.items()))


def quotas(sizes, rate):
    eligible = sum(sizes)
    if eligible == 0:
        return [0] * len(sizes)
    total = int(Fraction(str(rate)) * eligible)
    weights = [divmod(total * size, eligible) for size in sizes]
    whole = [base for base, _ in weights]
    priorities = sorted(range(len(sizes)), key=lambda i: -weights[i][1])
    for i in priorities[:total - sum(whole)]:
        whole[i] += 1
    return whole


def tally(order, delta, partial_costs, lengths, limit, unit):
    """Return expected fixes, regressions, starts, finishes and incremental costs."""
    if unit == "starts":
        order = order[:, :limit]
        taken = lengths[order]
    else:
        cost = lengths[order]
        budget = np.reshape(limit, (-1, 1)) + cost - np.cumsum(cost, axis=1)
        taken = np.clip(budget, 0, cost)
    finished = (taken == lengths[order])
    effects = delta[order] * finished
    counts = [
        (effects > 0).sum(axis=1).mean(),
        (effects < 0).sum(axis=1).mean(),
        (taken > 0).sum(axis=1).mean(),
        finished.sum(axis=1).mean(),
    ]
    costs = partial_costs[order, taken].sum(axis=1).mean(axis=0)
    return np.r_[counts, costs]


def pack(values):
    fixes, harms, starts, finishes, calls, sql, inputs, outputs = values
    return {"fixes": fixes, "regressions": harms, "net": fixes - harms, "starts": starts, "finishes": finishes,
            "model_calls": calls, "environment_queries": sql, "prompt_tokens": inputs,
            "completion_tokens": outputs, "total_tokens": inputs + outputs}


def compare(treatment, control, sizes, rng):
    net = lambda rows: rows[:, 0] - rows[:, 1]
    delta = net(treatment) - net(control)
    d = len(delta)
    observed = 100 * delta.sum() / sizes.sum()
    boot = rng.integers(d, size=(10000, d))
    interval = np.quantile(100 * delta[boot].sum(axis=1) / sizes[boot].sum(axis=1), [0.025, 0.975])
    p = None
    if d <= 12:
        bits = ((np.arange(2**d)[:, None] >> np.arange(d)) & 1)
        simulated = (2 * bits - 1) @ delta
        p = float(np.mean(np.abs(simulated) >= abs(delta.sum()) - 1e-10))
    return {"delta_pp": observed, "db_bootstrap_95_pct": interval.tolist(), "exact_db_signflip_p": p,
            "database_net_difference": delta.tolist()}


def strata(episodes):
    categories = defaultdict(list)
    for row in episodes:
        group = ("unavailable" if not row.eligible else
                 next((label for label, value in zip(("empty", "zero", "null"), row.shape[:3]) if value), "other"))
        categories[group].append(row)
    return {label: {"n": len(rows), "wrong_drafts": sum(1 - row.draft for row in rows),
                    "fixes": sum(row.delta > 0 for row in rows), "regressions": sum(row.delta < 0 for row in rows),
                    "review_calls": sum(len(row.review_steps) for row in rows),
                    "changed_sql": sum(row.changed_sql for row in rows)}
            for label, rows in sorted(categories.items())}


def degenerate(row):
    return row.eligible and bool(any(row.shape[:3]))


def prompt_comparison(plain, lookup):
    pairs = list(zip(plain, lookup, strict=True))
    if any((a.question_id, a.db) != (b.question_id, b.db) for a, b in pairs):
        raise ValueError("Lookup and plain cohorts are not aligned")
    return {
        "proposal_wins": sum(a.draft < b.draft for a, b in pairs),
        "proposal_losses": sum(a.draft > b.draft for a, b in pairs),
        "repaired_by_plain_review_and_already_correct_with_lookup": sum(
            a.delta == 1 and b.draft == 1 for a, b in pairs),
        "plain_review_fixes_with_degenerate_receipt": sum(
            a.delta == 1 and degenerate(a) for a, b in pairs),
        "plain_review_degenerate_fixes_already_correct_with_lookup": sum(
            a.delta == 1 and degenerate(a) and b.draft == 1 for a, b in pairs),
        "lookup_new_review_fixes": sum(a.delta != 1 and b.delta == 1 for a, b in pairs),
    }


def analyze(episodes, scores, rubric_costs=None):
    grouped = databases(episodes)
    db_names = list(grouped)
    groups = [[i for i in group if episodes[i].eligible] for group in grouped.values()]
    n = len(episodes)
    sizes = [len(indices) for indices in groups]
    draft = sum(row.draft for row in episodes)
    prefix = dict(zip(COSTS, map(int, np.sum([row.prefix_cost for row in episodes], axis=0))))
    prefix["total_tokens"] = prefix["prompt_tokens"] + prefix["completion_tokens"]
    all_stats = np.zeros(8)
    degenerate_stats = np.zeros(8)
    limited_rubric = np.zeros((len(groups), 8))
    limited_judge_cost = np.zeros(len(COSTS))
    budgets = [("starts", 0.25), *(("calls", rate) for rate in CALL_RATES)]
    allocation = {budget: quotas(sizes, budget[1]) for budget in budgets}
    results = {budget: {name: np.zeros((len(groups), 8)) for name in scores} for budget in budgets}
    rng = np.random.default_rng(SEED)
    for g, indices in enumerate(groups):
        if not indices:
            continue
        rows = [episodes[i] for i in indices]
        delta = np.array([row.delta for row in rows])
        lengths = np.array([len(row.review_steps) for row in rows])
        costs = np.zeros((len(rows), lengths.max() + 1, len(COSTS)), dtype=int)
        for i, row in enumerate(rows):
            costs[i, 1:len(row.review_steps) + 1] = np.cumsum(row.review_steps, axis=0)
        all_stats += tally(np.arange(len(rows))[None, :], delta, costs, lengths, len(rows), "starts")
        flagged = np.flatnonzero([degenerate(row) for row in rows])
        degenerate_stats += tally(flagged[None, :], delta, costs, lengths, len(flagged), "starts")
        tie_order = rng.random((REPEATS, len(rows)))
        for name, values in scores.items():
            priority = values[indices]
            available = np.flatnonzero(np.isfinite(priority))
            order = available[np.lexsort((tie_order[:, available],
                                         np.broadcast_to(-priority[available], (REPEATS, len(available)))))]
            if not len(available):
                continue
            for budget in budgets:
                results[budget][name][g] = tally(order, delta, costs, lengths, allocation[budget][g], budget[0])
        if rubric_costs is not None:
            limit = allocation[("calls", 0.25)][g]
            score_slots = min(len(flagged), limit // 4)
            score_indices = flagged[np.argsort(tie_order[:, flagged], axis=1)[:, :score_slots]]
            judge_cost = rubric_costs[indices][score_indices].sum(axis=1)
            limited_judge_cost += judge_cost.mean(axis=0)
            # Read a rubric score only if this replay paid for it.
            priorities = np.zeros_like(tie_order)
            priorities[:, flagged] = 1
            priorities[np.arange(REPEATS)[:, None], score_indices] += 1 + scores["rubric"][indices][score_indices]
            rank = np.lexsort((tie_order, -priorities))
            limited_rubric[g] = tally(rank, delta, costs, lengths, limit - judge_cost[:, 0], "calls")
            limited_rubric[g, 4:] += judge_cost.mean(axis=0)

    if rubric_costs is not None:
        results[("calls", 0.25)]["limited_rubric"] = limited_rubric

    def with_accuracy(values):
        s = pack(values)
        return {**s, "correct": draft + s["net"], "execution_accuracy_pct": 100 * (draft + s["net"]) / n}

    def primary(budget):
        table = results[budget]
        comparisons = [
            ("degenerate_receipt", "empty_zero"), ("degenerate_receipt", "uniform"),
            ("degenerate_receipt", "ecc"), ("degenerate_receipt", "draft_error_oracle"),
            ("signed_gain", "draft_error"), ("signed_gain", "signed_gain_no_receipt"),
            ("signed_gain", "degenerate_receipt"),
            ("limited_rubric", "degenerate_receipt"),
        ]
        return {"budget": sum(allocation[budget]),
                "policies": {name: with_accuracy(rows.sum(axis=0)) for name, rows in table.items()},
                "paired": {f"{a}_vs_{b}": compare(table[a], table[b], np.array(list(map(len, grouped.values()))), rng)
                           for a, b in comparisons if a in table and b in table}}

    return {"n": n, "db_names": db_names, "eligible": sum(sizes), "draft_cost": prefix, "strata": strata(episodes),
            "never": with_accuracy(np.zeros(8)), "always": with_accuracy(all_stats),
            "degenerate_only": with_accuracy(degenerate_stats),
            "matched_starts": primary(("starts", 0.25)), "matched_calls": primary(("calls", 0.25)),
            **({"limited_rubric_judge_cost": dict(zip(COSTS, limited_judge_cost))}
               if rubric_costs is not None else {}),
            "frontier": [{"calls_per_eligible": rate, "budget": sum(allocation[("calls", rate)]),
                          "policies": {name: with_accuracy(rows.sum(axis=0))
                                       for name, rows in results[("calls", rate)].items()}}
                         for rate in CALL_RATES]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("bird", "bird-lookup", "spider", "out"):
        parser.add_argument(f"--{key}", type=Path, required=True)
    parser.add_argument("--spider-dev", type=Path, help="Fresh, plain-prompt Spider Dev archive")
    parser.add_argument("--spider-dev-cross", type=Path, help="Gemma review of the same Qwen drafts")
    parser.add_argument("--spider-dev-gemma", type=Path, help="Gemma drafts and review on Spider Dev")
    parser.add_argument("--bass", type=Path, help="Complete rubric-scoring archive for BIRD plain")
    args = parser.parse_args()
    source = {
        "bird_plain": (args.bird, args.bird / "bird-ex-scored.json", (1534, 11), False, "plain"),
        "bird_lookup": (args.bird_lookup, args.bird_lookup / "bird-ex-scored.json", (1534, 11), False, "lookup"),
        "spider_plain": (args.spider / "full", args.spider / "scored/scores.json", (2147, 40), True, "plain"),
        "spider_lookup": (args.spider / "full", args.spider / "scored/scores.json", (2147, 40), True, "grounded"),
    }
    if args.spider_dev:
        source["spider_dev_qwen"] = (args.spider_dev, args.spider_dev / "scores.json", (1034, 20), True, "plain")
    if args.spider_dev_cross:
        if not args.spider_dev:
            parser.error("--spider-dev-cross needs --spider-dev")
        source["spider_dev_cross"] = (
            args.spider_dev_cross, args.spider_dev_cross / "scores.json", (1034, 20), True, "plain")
    if args.spider_dev_gemma:
        source["spider_dev_gemma"] = (
            args.spider_dev_gemma, args.spider_dev_gemma / "scores.json", (1034, 20), True, "plain")
    bird = load(*source["bird_plain"])
    report = {"source": {}, "datasets": {}, "prompt_comparison": {}, "seed": SEED, "tie_repeats": REPEATS,
              "replay_sha256": digest(Path(__file__).read_bytes())}
    pairs = {}
    for name, spec in source.items():
        run, grades, _, spider, _ = spec
        episodes = bird if name == "bird_plain" else load(*spec)
        dataset, variant = name.split("_", 1)
        if variant == "plain":
            pairs[dataset] = episodes
        elif variant == "lookup":
            report["prompt_comparison"][dataset] = prompt_comparison(pairs[dataset], episodes)
        elif variant == "dev_qwen":
            pairs["spider_dev"] = episodes
        elif variant == "dev_cross":
            for a, b in zip(pairs["spider_dev"], episodes, strict=True):
                if (a.question_id, a.db, a.prefix_identity, a.draft) != (b.question_id, b.db, b.prefix_identity, b.draft):
                    raise ValueError(f"Cross-model reviewer used a different draft history on question {a.question_id}")
            p = pairs["spider_dev"]
            report["reviewer_comparison"] = {
                "gemma_wins": sum(b.reviewed > a.reviewed for a, b in zip(p, episodes, strict=True)),
                "gemma_losses": sum(b.reviewed < a.reviewed for a, b in zip(p, episodes, strict=True)),
            }
        elif variant == "dev_gemma" and "spider_dev" in pairs:
            qwen = pairs["spider_dev"]
            if any((a.question_id, a.db) != (b.question_id, b.db) for a, b in zip(qwen, episodes, strict=True)):
                raise ValueError("Spider Dev cohorts differ across generators")
            report["generator_comparison"] = {
                "gemma_draft_wins": sum(b.draft > a.draft for a, b in zip(qwen, episodes, strict=True)),
                "gemma_draft_losses": sum(b.draft < a.draft for a, b in zip(qwen, episodes, strict=True)),
            }
        scores = rank_scores(bird, episodes, cross_fit=not spider, ecc_available=not spider)
        costs = None
        if name == "bird_plain" and args.bass:
            scores["rubric"], costs, report["rubric"] = rubric_scores(args.bass, run, episodes)
        report["source"][name] = {"freeze_sha256": digest((run / "freeze.json").read_bytes()),
                                  "scores_sha256": digest(grades.read_bytes())}
        outcome = analyze(episodes, scores, costs)
        report["datasets"][name] = outcome
        print(name, outcome["never"]["correct"], outcome["always"]["correct"], flush=True)
        for endpoint in ("matched_starts", "matched_calls"):
            print(endpoint, outcome[endpoint]["budget"],
                  {policy: round(r["net"], 2) for policy, r in outcome[endpoint]["policies"].items()}, flush=True)
    write_json(args.out, report)


if __name__ == "__main__":
    main()
