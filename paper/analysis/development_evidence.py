"""Reconstruct the fixed, known-development AppWorld table without new calls."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.appworld_content_analysis import ARMS, analyze

PLAN_SHA256 = "5b1c136243bdaba4286b6fb2ba296da704fb751ecbbb621e790fc86a1eada9c3"
METRICS = ("model_calls", "native_api_calls", "total_tokens")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(run: Path) -> dict:
    result = analyze(run, verify=True)
    if result["plan_sha256"] != PLAN_SHA256:
        raise ValueError("This table only describes the fixed October 17 development pilot")
    if result != json.loads((run / "analysis.json").read_text(encoding="utf-8")):
        raise ValueError("Recomputed raw evidence differs from the saved analysis")
    rows = []
    for row in result["records"]:
        rows.append({
            "episode_id": row["episode_id"], "task_id": row["task_id"],
            "task_group_id": row["task_group_id"], "arm": row["arm"],
            "complete": row["complete"], "task_success": row["task_success"],
            "tests_passed": row["score"].get("passed"),
            "tests_total": row["score"].get("total"),
            "same_source_scenario_exception": row["task_id"] == "692c77d_2",
            **{key: row["costs"][key] for key in METRICS},
        })
    summary_keys = ("episodes", "complete_episodes", "correct_episodes", *METRICS)
    arms = {arm: {key: result["arms"][arm][key] for key in summary_keys} for arm in ARMS}
    comparisons = []
    for reference in ("NO_MEMORY", "GENERIC_REMINDER", "DOC_STRATEGY"):
        left, right = arms["SOURCE_EXPERIENCE"], arms[reference]
        comparisons.append({
            "target": "SOURCE_EXPERIENCE", "reference": reference,
            "correct_episodes_delta": left["correct_episodes"] - right["correct_episodes"],
            **{key + "_delta": left[key] - right[key] for key in METRICS},
            "direction": "target minus reference",
        })
    return {
        "schema": "egab.paper_development_evidence.v1", "date": "2026-10-18",
        "source_run": "appworld-bulk-content-live-20261017/run-v1",
        "plan_sha256": result["plan_sha256"],
        "input_sha256": {name: digest(run / name) for name in ("plan.json", "run.json", "analysis.json")},
        "builder_sha256": digest(Path(__file__)), "raw_verification": result["verification_performed"],
        "status": result["status"], "new_model_calls": 0, "new_scorer_calls": 0,
        "scope": "Existing known-development continuations; not prospective or confirmation evidence",
        "distinct_tasks": len({row["task_id"] for row in rows}),
        "distinct_task_groups": len({row["task_group_id"] for row in rows}),
        "runs_per_task_arm": 1, "confirmation_tasks": 0,
        "rows": rows, "arms": arms, "source_comparisons": comparisons,
        "costs": {
            "continuation": {key: result["total"][key] for key in METRICS},
            "original_unique_prefix_tokens": result["historical"]["unique_original_total_tokens"],
            "logical_reused_prefix_tokens": result["historical"]["logical_reused_total_tokens"],
            "reconstruction_api_calls": result["total"]["reconstruction_native_api_calls"],
            "logical_total_tokens": result["total"]["logical_total_tokens"],
            "mean_observed_continuation_tokens": result["total"]["total_tokens"] / len(rows),
            "acquisition": None, "extraction": None, "retrieval": None, "dollars": None,
        },
        "limits": [
            "Two already inspected tasks, with one same-source-scenario exception",
            "One sample per task and arm; provider sampling not controlled",
            "Same-text documentation comparison identifies framing only",
            "No population inference, power estimate, or complete lifecycle cost",
            "No new experiment, world, scorer, or provider request",
        ],
    }


def markdown(data: dict) -> str:
    lines = [
        "# Existing Development Evidence", "", "Reconstructed on 2026-10-18 from the fixed October 17 pilot.",
        "These are eight old continuations on two known development tasks, not new results.", "",
        "| Task | Arm | Correct | Model calls | API calls | Continuation tokens |",
        "| --- | --- | --- | ---: | ---: | ---: |",
    ]
    for row in data["rows"]:
        score = f'{row["tests_passed"]}/{row["tests_total"]}'
        lines.append(f'| `{row["task_id"]}` | {row["arm"]} | {score} | '
                     f'{row["model_calls"]} | {row["native_api_calls"]} | {row["total_tokens"]:,} |')
    lines += ["", "## Aggregate Source-Experience Contrasts", "",
              "Differences are SOURCE_EXPERIENCE minus the reference, summed over the two tasks.", "",
              "| Reference | Additional correct tasks | Model-call delta | API delta | Token delta |",
              "| --- | ---: | ---: | ---: | ---: |"]
    for row in data["source_comparisons"]:
        lines.append(f'| {row["reference"]} | {row["correct_episodes_delta"]:+d} | '
                     f'{row["model_calls_delta"]:+d} | {row["native_api_calls_delta"]:+d} | '
                     f'{row["total_tokens_delta"]:+,d} |')
    costs = data["costs"]
    lines += ["", "## Cost And Interpretation", "",
              f'New continuation usage in the original run was {costs["continuation"]["total_tokens"]:,} '
              f'tokens over {costs["continuation"]["model_calls"]} model calls.',
              f'The observed mean was {costs["mean_observed_continuation_tokens"]:,.3f} tokens per continuation; '
              "this is not a forecast of a full task or a new campaign.",
              f'Unique original prefixes used {costs["original_unique_prefix_tokens"]:,} tokens. '
              f'Their logical debit across arms was {costs["logical_reused_prefix_tokens"]:,}; '
              "it is not new provider spend.",
              f'Physical reconstruction added {costs["reconstruction_api_calls"]} API calls, reported separately.',
              "Acquisition, extraction, retrieval, and currency costs remain unknown.", "",
              "All tasks passed in all arms. These data establish neither general equivalence nor a transferable benefit.",
              "Test assertions and repeated arms are not independent tasks. No confidence interval or power estimate is inferred here.",
              "", "Limits:", ""]
    lines += ["- " + item for item in data["limits"]]
    lines += ["", "The [JSON record](development.json) binds input and builder hashes. Full reconstruction requires external raw evidence.", ""]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if not args.check and args.out.exists():
        parser.error("Output directory must be new; use --check for read-only verification")
    data = build(args.run.resolve())
    outputs = {"development.json": json.dumps(data, indent=2, allow_nan=False) + "\n",
               "development.md": markdown(data)}
    if args.check:
        for name, content in outputs.items():
            if (args.out / name).read_text(encoding="utf-8") != content:
                raise ValueError("Committed development evidence differs: " + name)
    else:
        args.out.mkdir(parents=True, exist_ok=False)
        for name, content in outputs.items():
            (args.out / name).write_text(content, encoding="utf-8")
    print(json.dumps({"status": "ok", "raw_verified": data["raw_verification"],
                      "existing_episodes": len(data["rows"]), "distinct_tasks": data["distinct_tasks"],
                      "new_model_calls": 0, "mode": "check" if args.check else "build"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
