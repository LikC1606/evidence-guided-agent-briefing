"""Audit public receipt evidence, not an abstraction-learning performance test."""

from collections import Counter
import hashlib
import json
from pathlib import Path
import re


LANE = Path(__file__).resolve().parent
RECEIPTS = Path(
    "/home/lzh/workspace/projects/agents/research/egab/artifacts/"
    "notice-position-control-20261110/alfworld-notice-control-20261110-v3/run"
)
DENIAL = re.compile(
    r"nothing happens|\bcan(?:not|'t)\b|\binvalid\b|not possible|"
    r"\b(?:don't|do not) see\b|\bunable\b",
    re.IGNORECASE,
)


def main():
    files = sorted(RECEIPTS.glob("*--notice_absent.json"))
    assert files, "No receipts found"
    actions = Counter()
    fields = Counter()
    rewards = Counter()
    denial_matches = []
    samples = []
    inputs = []
    successes = 0
    steps = 0
    for path in files:
        raw = path.read_bytes()
        data = json.loads(raw)
        inputs.append(
            {"name": path.name, "sha256": hashlib.sha256(raw).hexdigest()}
        )
        successes += bool(data["row"]["success"])
        for index, item in enumerate(data["trace"]):
            steps += 1
            actions[item["action"].split()[0]] += 1
            fields.update(item.keys())
            rewards[str(item.get("reward"))] += 1
            if DENIAL.search(item["observation"]):
                denial_matches.append(
                    {"receipt": path.name, "step": index, **item}
                )
            if (
                data["row"]["task"] == "pick_cool_then_place-control-00"
                and item["action"].split()[0] in {"cool", "heat"}
            ):
                samples.append({"step": index, **item})
    result = {
        "kind": "existing_public_trace_evidence_audit",
        "receipt_root": str(RECEIPTS),
        "receipt_count": len(files),
        "successful_episodes": successes,
        "unsuccessful_episodes": len(files) - successes,
        "native_steps": steps,
        "action_verbs": dict(sorted(actions.items())),
        "step_field_presence": dict(sorted(fields.items())),
        "reward_distribution": dict(sorted(rewards.items())),
        "denial_pattern": DENIAL.pattern,
        "denial_pattern_matches": denial_matches,
        "natural_wrong_operator_example": {
            "receipt": "pick_cool_then_place-control-00--notice_absent.json",
            "goal": "put a cool tomato in microwave",
            "selected_transitions": samples,
            "interpretation": (
                "The public trace reports successful cooling followed by successful "
                "heating. This is a task/transition-choice failure, not evidence "
                "that a new predicate vocabulary is required."
            ),
        },
        "inputs": inputs,
        "limits": [
            "A fixed regex cannot prove absence of unsuccessful tool executions.",
            "Zero task reward is not a negative action-precondition label.",
            "No abstraction learner or model call was run; no method gain is measured.",
            "Positive public transitions do not identify unobserved preconditions.",
            "No private simulator state, invented negative labels, or oracle vocabulary was used.",
        ],
    }
    (LANE / "raw-result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    )
    print(
        json.dumps(
            {
                key: result[key]
                for key in [
                    "receipt_count", "successful_episodes", "unsuccessful_episodes",
                    "native_steps", "action_verbs", "reward_distribution",
                ]
            },
            ensure_ascii=False,
        )
    )
    print("denial_pattern_matches", len(denial_matches))


if __name__ == "__main__":
    main()
