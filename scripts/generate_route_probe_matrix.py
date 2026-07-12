#!/usr/bin/env python3
"""Generate an isolated frozen-route probe manifest."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from scripts.task_prior_contracts import atomic_write_json


CONTRACT_VERSION = "egab.route_probe_manifest.v1"
SHA256_RE = re.compile(r"[0-9a-f]{64}")


def _sha256(value: object, field: str) -> str:
    if not isinstance(value, str) or SHA256_RE.fullmatch(value) is None:
        raise ValueError(f"{field} must be a lowercase SHA-256")
    return value


def build_route_probe_matrix(
    prior: dict[str, object],
    *,
    task_id: str,
    seeds: list[int],
    budget: int,
    evaluator_sha256: str,
    prior_canonical_sha256: str,
    artifact_bundle_sha256: str,
) -> dict[str, object]:
    """Build deterministic route-by-seed jobs without exposing probe data downstream."""
    if prior.get("contract_version") != "egab.bayesian_prior.v2":
        raise ValueError("route probes require an egab.bayesian_prior.v2 prior")
    if not isinstance(task_id, str) or not task_id.strip():
        raise ValueError("task_id must be non-empty")
    if isinstance(budget, bool) or not isinstance(budget, int) or budget <= 0:
        raise ValueError("probe budget must be a positive integer")
    if (
        not isinstance(seeds, list)
        or not seeds
        or any(isinstance(seed, bool) or not isinstance(seed, int) for seed in seeds)
    ):
        raise ValueError("probe seeds must be a non-empty integer list")
    if len(seeds) != len(set(seeds)):
        raise ValueError("duplicate probe seeds")
    evaluator_sha256 = _sha256(evaluator_sha256, "evaluator_sha256")
    prior_canonical_sha256 = _sha256(
        prior_canonical_sha256, "prior_canonical_sha256"
    )
    artifact_bundle_sha256 = _sha256(
        artifact_bundle_sha256, "artifact_bundle_sha256"
    )

    routes = prior.get("routes")
    if not isinstance(routes, list) or not routes:
        raise ValueError("frozen prior routes are missing")
    route_ids: list[str] = []
    for route in routes:
        if not isinstance(route, dict):
            raise ValueError("every frozen route must be an object")
        route_id = route.get("route_id")
        if not isinstance(route_id, str) or not route_id:
            raise ValueError("every frozen route requires route_id")
        route_ids.append(route_id)
    if len(route_ids) != len(set(route_ids)):
        raise ValueError("duplicate route_id")

    ordered_seeds = sorted(seeds)
    jobs = [
        {
            "job_id": f"{task_id}:{route_id}:seed{seed}",
            "task_id": task_id,
            "route_id": route_id,
            "seed": seed,
            "budget": budget,
            "automatic_retry": False,
            "downstream_mount_allowed": False,
            "mounted_artifacts": [],
            "status": "planned",
        }
        for route_id in sorted(route_ids)
        for seed in ordered_seeds
    ]
    return {
        "contract_version": CONTRACT_VERSION,
        "task_id": task_id,
        "probe_seeds": ordered_seeds,
        "probe_budget": budget,
        "evaluator_sha256": evaluator_sha256,
        "prior_canonical_sha256": prior_canonical_sha256,
        "artifact_bundle_sha256": artifact_bundle_sha256,
        "automatic_retry": False,
        "probe_outputs_may_enter_prior": False,
        "probe_outputs_may_enter_downstream_context": False,
        "jobs": jobs,
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prior", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--seed", action="append", type=int, dest="seeds", required=True)
    parser.add_argument("--budget", type=int, required=True)
    parser.add_argument("--evaluator-sha256", required=True)
    parser.add_argument("--prior-canonical-sha256", required=True)
    parser.add_argument("--artifact-bundle-sha256", required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    prior = json.loads(args.prior.read_text(encoding="utf-8"))
    if not isinstance(prior, dict):
        raise ValueError("prior must be a JSON object")
    matrix = build_route_probe_matrix(
        prior,
        task_id=args.task_id,
        seeds=args.seeds,
        budget=args.budget,
        evaluator_sha256=args.evaluator_sha256,
        prior_canonical_sha256=args.prior_canonical_sha256,
        artifact_bundle_sha256=args.artifact_bundle_sha256,
    )
    atomic_write_json(args.output, matrix)
    print(json.dumps({"status": "ok", "output": str(args.output), "job_count": len(matrix["jobs"])}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
