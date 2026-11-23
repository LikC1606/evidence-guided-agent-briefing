#!/usr/bin/env python3
"""Freeze and score a preflight of answer-sensitive evidence selection."""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
from decimal import Decimal, ROUND_HALF_UP
from itertools import product
import math
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory

from ecc_matched_stage import digest, identifier, open_readonly, read_json, write_json


SOURCE = Path(__file__).resolve()
PROTOCOL = SOURCE.parents[1] / "answer-sensitive-evidence-protocol.md"
SOURCES = {
    "products_for_hire": ("Bookings", "amount_payable", "amount_of_discount"),
    "customers_and_invoices": ("Invoice_Line_Items", "product_price", "derived_product_cost"),
    "insurance_policies": ("Claims", "Amount_Claimed", "Amount_Settled"),
}
FACTORS = (1, 100)
WORLDS = tuple(product(FACTORS, repeat=2))
FIELDS = (0, 1)
POLICIES = {
    "stale": ("stale", FIELDS),
    "lookup_a_first": ("lookup_first", FIELDS),
    "lookup_b_first": ("lookup_first", FIELDS[::-1]),
    "fixed_a_first": ("fixed", FIELDS),
    "fixed_b_first": ("fixed", FIELDS[::-1]),
    "sensitive": ("sensitive", FIELDS),
}
Plan = tuple[str, int, int]
World = tuple[int, int]


def plans_for(rows: list) -> dict[str, Plan]:
    low_a, low_b = ((min(col) - 1) // 100 for col in zip(*rows))
    high_a, high_b = ((max(col) + 99) // 100 for col in zip(*rows))
    if not any(a > high_a and b > high_b for a, b in rows):
        raise ValueError("The two high predicates must jointly pass in some unscaled rows")
    return {
        "invariant_and": ("AND", low_a, low_b),
        "a_sensitive_and": ("AND", high_a, low_b),
        "b_sensitive_and": ("AND", low_a, high_b),
        "joint_and": ("AND", high_a, high_b),
        "joint_or": ("OR", high_a, high_b),
    }


def prepare(spider: Path, out: Path) -> None:
    if out.exists():
        raise FileExistsError(out)
    fixtures = {}
    for name, (table, a, b) in SOURCES.items():
        path = spider / name / f"{name}.sqlite"
        with closing(open_readonly(path)) as connection:
            original = connection.execute(
                f"SELECT {identifier(a)}, {identifier(b)} FROM {identifier(table)}"
            ).fetchall()
        rows = sorted(
            tuple(int((Decimal(str(x)) * 100).to_integral_value(rounding=ROUND_HALF_UP)) for x in pair)
            for pair in original
            if all(isinstance(x, (int, float)) and math.isfinite(x) and x > 0 for x in pair)
        )
        fixtures[name] = {
            "source_sha256": digest(path), "table": table, "columns": (a, b),
            "source_row_count": len(original), "rows": rows, "plans": plans_for(rows),
        }
    manifest = {
        "protocol_sha256": digest(PROTOCOL), "runner_sha256": digest(SOURCE),
        "sqlite_version": sqlite3.sqlite_version, "candidate_factors": FACTORS, "fixtures": fixtures,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".answer-evidence-", dir=out.parent) as temporary:
        root = Path(temporary) / "freeze"
        root.mkdir(mode=0o700)
        write_json(root / "freeze.json", manifest)
        shutil.copyfile(PROTOCOL, root / "protocol.md")
        shutil.copyfile(SOURCE, root / SOURCE.name)
        root.rename(out)
    print(f"Frozen {len(fixtures)} databases: {digest(out / 'freeze.json')}")


def sql_counts(connection: sqlite3.Connection, plan: Plan, worlds: tuple[World, ...]) -> dict[World, int]:
    op, a, b = plan
    if op not in ("AND", "OR"):
        raise ValueError(f"Unknown connective: {op}")
    expressions = ", ".join([f"COUNT(*) FILTER (WHERE a > ? {op} b > ?)"] * len(worlds))
    bounds = [boundary for x, y in worlds for boundary in (a * x, b * y)]
    counts = connection.execute(f"SELECT {expressions} FROM observed", bounds).fetchone()
    return dict(zip(worlds, counts, strict=True))


def gold_count(rows: list, plan: Plan, world: World) -> int:
    op, a, b = plan
    tests = ((x > a * world[0], y > b * world[1]) for x, y in rows)
    return sum(map(all if op == "AND" else any, tests))


def consensus(counts) -> int | None:
    values = set(counts)
    return next(iter(values)) if len(values) == 1 else None


def priority(vector: dict[World, int], field: int) -> int:
    # Compare mappings that disagree only on the field this lookup can settle.
    return sum(
        world[field] == FACTORS[0] and (other := tuple(
            FACTORS[1] if i == field else value for i, value in enumerate(world)
        )) in vector and result != vector[other]
        for world, result in vector.items()
    )


def answer(mode: str, order: tuple[int, int], budget: int, compute, lookup) -> int | None:
    if mode == "stale":
        return next(iter(compute((WORLDS[0],)).values()))
    if mode == "lookup_first":
        worlds = WORLDS
        for field in order[:budget]:
            observed = lookup(field)
            if observed is not None:
                worlds = tuple(w for w in worlds if w[field] == observed)
        return consensus(compute(worlds).values()) if worlds else None

    vector = compute(WORLDS)
    remaining = list(order)
    for _ in range(budget):
        known = consensus(vector.values())
        if known is not None or not vector:
            return known
        field = remaining[0]
        if mode == "sensitive":
            field = max(remaining, key=lambda i: priority(vector, i))
            if not priority(vector, field):
                return None
        remaining.remove(field)
        observed = lookup(field)
        if observed is not None:
            vector = {w: n for w, n in vector.items() if w[field] == observed}
    return consensus(vector.values())


def evaluate(connection, plan, mode, order, budget, current, availability) -> tuple[int | None, Counter]:
    costs = Counter(dict(sql_statements=0, candidate_counts=0, lookups=0, misses=0))

    def compute(worlds):
        costs["sql_statements"] += 1
        costs["candidate_counts"] += len(worlds)
        return sql_counts(connection, plan, worlds)

    def lookup(field):
        costs["lookups"] += 1
        if not availability[field]:
            costs["misses"] += 1
            return None
        return current[field]

    result = answer(mode, order, budget, compute, lookup)
    return result, costs


def evaluate_fixtures(fixtures: dict) -> dict:
    totals = {budget: {p: Counter() for p in POLICIES} for budget in (1, 2)}
    breakdown = {budget: {} for budget in totals}
    oracle = Counter()
    for fixture in fixtures.values():
        rows = fixture["rows"]
        with closing(sqlite3.connect(":memory:")) as connection:
            connection.execute("CREATE TABLE observed (a INTEGER NOT NULL, b INTEGER NOT NULL)")
            connection.executemany("INSERT INTO observed VALUES (?, ?)", rows)
            for name, plan in fixture["plans"].items():
                gold = {world: gold_count(rows, plan, world) for world in WORLDS}
                if sql_counts(connection, plan, WORLDS) != gold:
                    raise ValueError(f"Candidate SQL disagrees with the evaluator: {name}")
                for current, availability in product(WORLDS, product((False, True), repeat=2)):
                    implied = consensus(n for w, n in gold.items()
                                        if all(not availability[i] or w[i] == current[i] for i in FIELDS))
                    oracle.update(scenarios=1, answerable=implied is not None)
                    for budget in totals:
                        bins = breakdown[budget].setdefault(name, {p: Counter() for p in POLICIES})
                        for policy, (mode, order) in POLICIES.items():
                            result, costs = evaluate(connection, plan, mode, order, budget, current, availability)
                            if mode == "sensitive" and result is not None and result != implied:
                                raise ValueError("Sensitive check answered beyond the available evidence")
                            costs.update(
                                correct=result is not None and result == gold[current],
                                incorrect=result is not None and result != gold[current],
                                withheld=result is None,
                                withheld_but_answerable=result is None and implied is not None,
                            )
                            bins[policy].update(costs)
                            totals[budget][policy].update(costs)
    return {"oracle": oracle, "by_budget": {str(budget): {
        "total": totals[budget], "by_plan": breakdown[budget],
    } for budget in totals}}


def out_of_set() -> dict:
    rows = [(900, 200), (1200, 300), (2000, 700)]
    plan = ("AND", 8, 1)
    world = (1000, 1)
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute("CREATE TABLE observed (a INTEGER NOT NULL, b INTEGER NOT NULL)")
        connection.executemany("INSERT INTO observed VALUES (?, ?)", rows)
        actual, costs = evaluate(connection, plan, "sensitive", FIELDS, 2, world, (False, False))
    return {"fixture_rows": [list(row) for row in rows], "plan": list(plan), "true_factors": list(world),
            "submitted": actual, "gold": gold_count(rows, plan, world), **costs}


def run(root: Path) -> dict:
    path = root / "freeze.json"
    freeze = read_json(path)
    if freeze["runner_sha256"] != digest(SOURCE) or freeze["protocol_sha256"] != digest(root / "protocol.md"):
        raise ValueError("Runner or protocol differs from the freeze")
    return {"freeze_sha256": digest(path), "database_count": len(freeze["fixtures"]),
            **evaluate_fixtures(freeze["fixtures"]), "out_of_set": out_of_set()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    freeze = commands.add_parser("prepare")
    freeze.add_argument("--spider", type=Path, required=True, help="Path to Spider's database directory")
    freeze.add_argument("--out", type=Path, required=True)
    score = commands.add_parser("run")
    score.add_argument("--run-dir", type=Path, required=True)
    output = score.add_mutually_exclusive_group(required=True)
    output.add_argument("--output", type=Path)
    output.add_argument("--check", type=Path)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.spider, args.out)
        return
    result = run(args.run_dir)
    if args.output:
        write_json(args.output, result)
    elif result != read_json(args.check):
        raise ValueError(f"Result differs from {args.check}")
    for budget, stats in result["by_budget"].items():
        print(f"Lookup budget {budget}: {dict(stats['total']['sensitive'])}")


if __name__ == "__main__":
    main()
