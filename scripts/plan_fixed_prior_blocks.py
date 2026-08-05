#!/usr/bin/env python3
"""Create deterministic randomized arm order for independent model replicates."""

from __future__ import annotations

import argparse
import json
import random
from typing import Sequence


def build_randomized_replicate_blocks(
    *,
    arms: Sequence[str],
    replicate_ids: Sequence[str],
    randomization_seed: int,
) -> list[dict[str, object]]:
    normalized_arms = [str(value).strip() for value in arms]
    normalized_replicates = [str(value).strip() for value in replicate_ids]
    if not normalized_arms or not all(normalized_arms):
        raise ValueError("at least one non-empty arm is required")
    if len(normalized_arms) != len(set(normalized_arms)):
        raise ValueError("arms must be unique")
    if not normalized_replicates or not all(normalized_replicates):
        raise ValueError("at least one non-empty replicate ID is required")
    if len(normalized_replicates) != len(set(normalized_replicates)):
        raise ValueError("replicate IDs must be unique")
    if isinstance(randomization_seed, bool) or not isinstance(randomization_seed, int):
        raise ValueError("randomization seed must be an integer")

    rng = random.Random(randomization_seed)
    rows: list[dict[str, object]] = []
    for replicate_id in normalized_replicates:
        block = list(normalized_arms)
        rng.shuffle(block)
        rows.extend(
            {
                "replicate_id": replicate_id,
                "block_id": replicate_id,
                "block_position": position,
                "arm": arm,
                "randomization_seed": randomization_seed,
                "model_sampling_seed": None,
                "paired_model_seeds": False,
                "common_random_numbers": False,
            }
            for position, arm in enumerate(block, start=1)
        )
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arms", nargs="+", required=True)
    parser.add_argument("--replicate-ids", nargs="+", required=True)
    parser.add_argument("--randomization-seed", required=True, type=int)
    args = parser.parse_args(argv)
    rows = build_randomized_replicate_blocks(
        arms=args.arms,
        replicate_ids=args.replicate_ids,
        randomization_seed=args.randomization_seed,
    )
    print(
        json.dumps(
            {
                "contract_version": "egab.fixed_prior_randomized_blocks.v1",
                "randomization_seed": args.randomization_seed,
                "model_sampling_seed": None,
                "model_calls": "independent",
                "paired_model_seeds": False,
                "common_random_numbers": False,
                "rows": rows,
            },
            ensure_ascii=True,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
