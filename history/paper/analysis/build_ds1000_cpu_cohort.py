#!/usr/bin/env python3
"""Freeze an outcome-blind, CPU-compatible DS-1000 cohort.

Eligibility is determined only by library availability and whether every
public test case can be materialized in the current evaluator environment.
Model outcomes are never read. The seeded sample is therefore auditable as a
pre-treatment cohort selection rule.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.metadata
import io
import json
import random
import warnings
import sys
from pathlib import Path


LIBRARIES = ("Numpy", "Pandas", "Scipy", "Sklearn")


def static_check(row: dict) -> tuple[bool, str]:
    namespace: dict = {}
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                exec(compile(row["code_context"], "<ds1000-context>", "exec"), namespace)
                for test_id in range(1, int(row["metadata"]["test_case_cnt"]) + 1):
                    namespace["generate_test_case"](test_id)
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"
    return True, ""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, default=Path("/tmp/ds1000.jsonl"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--per-library", type=int, default=4)
    parser.add_argument("--seed", type=int, default=20261003)
    parser.add_argument("--exclude-cohort", type=Path, action="append", default=[],
                        help="JSON cohort report whose selected IDs are excluded; repeatable")
    parser.add_argument("--validate-references", action="store_true")
    parser.add_argument("--eval-python", default=sys.executable)
    args = parser.parse_args()

    rows = [json.loads(line) for line in args.dataset.read_text().splitlines() if line.strip()]
    excluded_ids: set[int] = set()
    for excluded_path in args.exclude_cohort:
        excluded_report = json.loads(excluded_path.read_text(encoding="utf-8"))
        excluded_ids.update(int(x) for x in excluded_report["selected_ids"])
    candidates: dict[str, list[int]] = {library: [] for library in LIBRARIES}
    exclusions: dict[str, list[dict]] = {library: [] for library in LIBRARIES}
    for row in rows:
        metadata = row["metadata"]
        library = metadata["library"]
        if library not in candidates:
            continue
        problem_id = int(metadata["problem_id"])
        if problem_id in excluded_ids:
            exclusions[library].append({"problem_id": problem_id, "reason": "excluded_by_prior_frozen_cohort"})
            continue
        ok, reason = static_check(row)
        if ok:
            candidates[library].append(problem_id)
        else:
            exclusions[library].append({"problem_id": problem_id, "reason": reason})

    rng = random.Random(args.seed)
    reference_checks = []
    if args.validate_references:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
        from ds1000_eval import evaluate_solution
        by_id = {int(row["metadata"]["problem_id"]): row for row in rows}
        selected = {}
        for library, ids in candidates.items():
            order = sorted(ids)
            rng.shuffle(order)
            chosen = []
            for problem_id in order:
                row = by_id[problem_id]
                result = evaluate_solution(row["reference_code"], row, python=args.eval_python, timeout=90)
                reference_checks.append({"problem_id": problem_id, **result})
                if result["all_passed"]:
                    chosen.append(problem_id)
                else:
                    exclusions[library].append({"problem_id": problem_id,
                                                "reason": "reference_failed", "errors": result["errors"]})
                if len(chosen) == args.per_library:
                    break
            if len(chosen) != args.per_library:
                raise ValueError(f"insufficient reference-compatible tasks in {library}")
            selected[library] = sorted(chosen)
    else:
        selected = {library: sorted(rng.sample(sorted(ids), args.per_library))
                    for library, ids in candidates.items()}
    selected_ids = [problem_id for library in LIBRARIES for problem_id in selected[library]]
    versions = {}
    for package in ("numpy", "pandas", "scipy", "scikit-learn"):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = None

    report = {
        "schema": "egab.ds1000_cpu_cohort.v1",
        "dataset": str(args.dataset),
        "seed": args.seed,
        "selection_rule": "seeded uniform sample from statically executable IDs, independently within each library",
        "reference_gate": args.validate_references,
        "reference_replacement_rule": "seeded shuffled candidate order; accept first reference-passing IDs" if args.validate_references else None,
        "reference_checks": reference_checks,
        "outcome_blind": True,
        "libraries": list(LIBRARIES),
        "per_library": args.per_library,
        "excluded_ids": sorted(excluded_ids),
        "selected": selected,
        "selected_ids": selected_ids,
        "candidate_counts": {library: len(ids) for library, ids in candidates.items()},
        "exclusion_counts": {library: len(items) for library, items in exclusions.items()},
        "exclusion_examples": {
            library: items[:20] for library, items in exclusions.items()
        },
        "exclusions": exclusions,
        "environment_versions": versions,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
