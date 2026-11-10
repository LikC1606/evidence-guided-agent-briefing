"""Select the notice-position confirmation tasks without reading outcomes."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path


SELECTION_SALT = "egab-notice-control-20261110:"
FAMILIES = {
    "pick_and_place": "pick_and_place_simple",
    "look_at_obj": "look_at_obj_in_light",
    "pick_clean_then_place": "pick_clean_then_place_in_recep",
    "pick_heat_then_place": "pick_heat_then_place_in_recep",
    "pick_cool_then_place": "pick_cool_then_place_in_recep",
    "pick_two_obj": "pick_two_obj_and_place",
}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def exact_power(n, delta, discordance):
    """Illustrative paired-binomial power; task heterogeneity is not modeled."""
    probability_win = (1 + delta / discordance) / 2
    power = 0.0
    for discordant in range(n + 1):
        mass = (math.comb(n, discordant) * discordance ** discordant
                * (1 - discordance) ** (n - discordant))
        for wins in range(discordant + 1):
            losses = discordant - wins
            p = min(1., 2 * sum(math.comb(discordant, k)
                               for k in range(min(wins, losses) + 1)) / 2 ** discordant)
            if wins > losses and p <= .05:
                power += (mass * math.comb(discordant, wins)
                          * probability_win ** wins * (1 - probability_win) ** losses)
    return power


def prepare(pilot_root, exposure_path, per_family=6):
    if per_family < 1:
        raise ValueError("per_family must be positive")
    pilot_root, exposure_path = Path(pilot_root), Path(exposure_path)
    pilot_path = pilot_root / "pilot-plan.json"
    pilot = json.loads(pilot_path.read_text())
    if pilot["split"] != "valid_seen":
        raise ValueError("This protocol selects valid_seen targets")
    exposure = json.loads(exposure_path.read_text())
    excluded = set(exposure["excluded_valid_seen"])
    for source in exposure["exposure_manifest_files"]:
        if digest(source["path"]) != source["sha256"]:
            raise ValueError(f"Exposure source changed: {source['path']}")
    if not {task["gamefile"] for task in pilot["tasks"]} <= excluded:
        raise ValueError("Exposure inventory must include every original pilot task")
    data = pilot_root / "data"
    candidates = list((data / "json_2.1.1/valid_seen").glob("*/*/game.tw-pddl"))
    selected, eligible_counts = [], {}
    for family, prefix in FAMILIES.items():
        eligible = [p for p in candidates if p.parent.parent.name.startswith(prefix + "-")
                    and str(p.relative_to(data)) not in excluded]
        eligible.sort(key=lambda p: hashlib.sha256(
            (SELECTION_SALT + str(p.relative_to(data))).encode()).hexdigest())
        eligible_counts[family] = len(eligible)
        if len(eligible) < per_family:
            raise ValueError(f"Insufficient unlisted targets in {family}")
        for index, path in enumerate(eligible[:per_family]):
            selected.append({"id": f"{family}-control-{index:02d}", "family": family,
                             "gamefile": str(path.relative_to(data)), "sha256": digest(path),
                             "exposure": "not_listed_in_checked_prior_manifests"})
    n = len(selected)
    return {
        "schema": "egab.alfworld.notice_control_pool.v1",
        "split": pilot["split"], "train_eval": pilot["train_eval"],
        "selection": (f"First {per_family} per family by SHA256({SELECTION_SALT}relative-path), "
                      "after excluding all checked prior task manifests; no outcome filtering"),
        "selection_salt": SELECTION_SALT,
        "pilot_plan_sha256": digest(pilot_path),
        "exposure_manifest_sha256": digest(exposure_path),
        "excluded_valid_seen": sorted(excluded), "eligible_counts": eligible_counts,
        "scope": ("Known-exposure-excluded targets within the six existing valid_seen families; "
                  "not the official valid_unseen test, not a proof of no historical exposure, "
                  "and not cross-family transfer"),
        "confirmation_task_ids": [task["id"] for task in selected],
        "tasks": pilot["tasks"] + selected,
        "prospective_power": {
            "test": "two-sided exact McNemar, alpha .05, positive direction",
            "assumptions": "independent homogeneous task pairs; one greedy run per arm",
            "task_count": n,
            "scenarios": [{"success_difference": delta, "discordance_probability": q,
                           "power": exact_power(n, delta, q)}
                          for delta, q in ((.3, .5), (.4, .6), (.5, .6))],
            "interpretation": "Targets large placement effects; not powered to establish equivalence or small gains",
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot-root", type=Path, required=True)
    parser.add_argument("--exposure", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--per-family", type=int, default=6)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = prepare(args.pilot_root, args.exposure, args.per_family)
    if args.check:
        if json.loads(args.out.read_text()) != result:
            raise ValueError("Frozen selection differs from the inputs")
    else:
        with args.out.open("x") as handle:
            json.dump(result, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
    print(json.dumps({"status": "verified" if args.check else "selected",
                      "confirmation_tasks": len(result["confirmation_task_ids"]),
                      "sha256": digest(args.out)}))


if __name__ == "__main__":
    main()
