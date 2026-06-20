#!/usr/bin/env python3
"""Build a profile-indexed bank of route outcome memories."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


CONTRACT_VERSION = "egab.route_outcome_memory_bank.v1"
ROOT = Path(__file__).resolve().parents[1]


def read_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return payload


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def parse_float(value: object) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_int(value: object) -> int:
    if value in (None, ""):
        return 0
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


def display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(ROOT))
    except ValueError:
        return str(resolved)


def profile_key(memory: dict[str, Any]) -> dict[str, Any]:
    key = memory.get("profile_key")
    return key if isinstance(key, dict) else {}


def route_families(memory: dict[str, Any]) -> list[str]:
    families: list[str] = []
    rows = memory.get("route_family_outcomes")
    if not isinstance(rows, list):
        return families
    for row in rows:
        if isinstance(row, dict) and row.get("family"):
            families.append(str(row["family"]))
    return sorted(set(families))


def route_mechanisms(memory: dict[str, Any]) -> list[str]:
    mechanisms: list[str] = []
    rows = memory.get("route_family_outcomes")
    if not isinstance(rows, list):
        return mechanisms
    for row in rows:
        if not isinstance(row, dict):
            continue
        values = row.get("mechanisms")
        if isinstance(values, list):
            mechanisms.extend(str(value) for value in values if str(value).strip())
    return sorted(set(mechanisms))


def memory_entry(path: Path, index: int) -> dict[str, Any]:
    memory = read_json(path)
    if memory.get("contract_version") != "egab.route_outcome_memory.v1":
        raise ValueError(f"Unsupported route outcome memory contract in {path}")
    provenance = memory.get("provenance") if isinstance(memory.get("provenance"), dict) else {}
    return {
        "memory_id": f"M{index:03d}",
        "source_path": display_path(path),
        "profile_key": profile_key(memory),
        "provenance": provenance,
        "route_families": route_families(memory),
        "route_mechanisms": route_mechanisms(memory),
        "memory": memory,
    }


def mechanism_index(entries: list[dict[str, Any]]) -> dict[str, Any]:
    stats: dict[str, dict[str, Any]] = {}
    for entry in entries:
        memory = entry["memory"]
        rows = memory.get("route_family_outcomes")
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            mechanisms = row.get("mechanisms")
            if not isinstance(mechanisms, list):
                continue
            outcome = str(row.get("aggregate_outcome") or "").lower()
            weighted_mean = parse_float(row.get("weighted_mean_improvement"))
            matched_seed_count = parse_int(row.get("matched_seed_count_total"))
            for mechanism in sorted({str(item) for item in mechanisms if str(item).strip()}):
                item = stats.setdefault(
                    mechanism,
                    {
                        "mechanism": mechanism,
                        "source_memory_ids": set(),
                        "route_outcome_count": 0,
                        "positive_count": 0,
                        "negative_count": 0,
                        "mixed_count": 0,
                        "insufficient_count": 0,
                        "matched_seed_count_total": 0,
                        "weighted_values": [],
                    },
                )
                item["source_memory_ids"].add(entry["memory_id"])
                item["route_outcome_count"] += 1
                item["matched_seed_count_total"] += matched_seed_count
                if "positive" in outcome:
                    item["positive_count"] += 1
                elif "negative" in outcome:
                    item["negative_count"] += 1
                elif "insufficient" in outcome:
                    item["insufficient_count"] += 1
                else:
                    item["mixed_count"] += 1
                if weighted_mean is not None:
                    item["weighted_values"].append(weighted_mean)

    output: dict[str, Any] = {}
    for mechanism, item in sorted(stats.items()):
        total = max(1, int(item["route_outcome_count"]))
        weighted_values = item.pop("weighted_values")
        item["source_memory_ids"] = sorted(item["source_memory_ids"])
        item["positive_rate"] = round(item["positive_count"] / total, 3)
        item["negative_rate"] = round(item["negative_count"] / total, 3)
        item["reliability_score"] = round((item["positive_count"] - item["negative_count"]) / total, 3)
        item["mean_weighted_improvement"] = round(sum(weighted_values) / len(weighted_values), 6) if weighted_values else None
        output[mechanism] = item
    return output


def build_bank(memory_paths: list[Path]) -> dict[str, Any]:
    entries = [memory_entry(path, index) for index, path in enumerate(memory_paths, start=1)]
    return {
        "contract_version": CONTRACT_VERSION,
        "memory_count": len(entries),
        "profile_index": [
            {
                "memory_id": entry["memory_id"],
                "source_path": entry["source_path"],
                "profile_key": entry["profile_key"],
                "route_families": entry["route_families"],
                "route_mechanisms": entry["route_mechanisms"],
                "leakage_safe": entry["provenance"].get("leakage_safe") is True,
            }
            for entry in entries
        ],
        "mechanism_index": mechanism_index(entries),
        "memories": entries,
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--memory", type=Path, action="append", required=True, help="route_outcome_memory.json path. Repeat to build a bank.")
    parser.add_argument("--output", type=Path, required=True, help="Write route_outcome_memory_bank.json here.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    memory_paths = [path.expanduser().resolve() for path in args.memory]
    payload = build_bank(memory_paths)
    output = args.output.expanduser().resolve()
    write_json(output, payload)
    print(json.dumps({"status": "ok", "output": str(output), "memory_count": payload["memory_count"]}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
