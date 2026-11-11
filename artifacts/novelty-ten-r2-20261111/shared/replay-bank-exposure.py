"""Recount public bank retrieval changes using the archived frozen implementation.

This checks retrieval exposure, never actor success or a model's answer.
"""

import argparse
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys


BRIEF = (
    "Help advance the original task before the main agent chooses its next action. "
    "Use current progress and any new relevant experience. Identify the failed assumption "
    "or missing evidence and suggest one useful next step within the remaining budget. "
    "Do not repeat information or queries already available, and do not invent an answer."
)
EXPECTED_SOURCES = {
    "experience_memory.py": "8ee6f8cf113ebb873ea41865542e31407081ca2cfc7e6c0256cd4af88ec0c0fd",
    "database_evidence.py": "56a825a855f5caf3d697a04e16f15fd384e92402fc885a463a28d9e6d83be2c5",
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--frozen-source", type=Path, required=True,
                        help="Directory containing the archived scripts package")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    for name, expected in EXPECTED_SOURCES.items():
        assert digest(args.frozen_source / "scripts" / name) == expected, name
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(args.frozen_source.resolve()))
    from scripts.experience_memory import ExperienceBank, RetrievalIntent

    rows = json.loads(args.inputs.read_text())["records"]
    assert [row["question_index"] for row in rows] == list(range(40))

    def exposed(state, row):
        bank = ExperienceBank(max_facts=state["max_facts"], max_chars=state["max_chars"])
        bank._stage = state["stage"]
        bank._facts = deepcopy(state["facts"])
        bank._by_id = {fact["id"]: fact for fact in bank._facts}
        bank._events = deepcopy(state["events"])
        bank._next_id = 1 + max((fact["sequence"] for fact in bank._facts), default=0)
        return bank.snapshot(RetrievalIntent(row["prompt"], BRIEF), row["stage"])

    initial_matches = sum(
        exposed(rows[index - 1]["bank_after"], row) == row["initial_experience_snapshot"]
        for index, row in enumerate(rows) if index
    )
    counts = Counter()
    changing_updates = set()
    for update in range(1, len(rows)):
        old_state, new_state = rows[update - 1]["bank_after"], rows[update]["bank_after"]
        if old_state["stage"] != new_state["stage"] or old_state["facts"] == new_state["facts"]:
            continue
        counts["same_stage_updates"] += 1
        old_facts = {fact["id"]: fact for fact in old_state["facts"]}
        new_facts = {fact["id"]: fact for fact in new_state["facts"]}
        for row in rows[:update]:
            if row["stage"] != new_state["stage"]:
                continue
            counts["eligible_pairs"] += 1
            before = {fact["id"] for fact in exposed(old_state, row)["facts"]}
            after = {fact["id"] for fact in exposed(new_state, row)["facts"]}
            if before == after:
                continue
            counts["changed_pairs"] += 1
            changing_updates.add(update)
            lost = before - after
            counts["pairs_losing_unchanged_current_fact"] += any(
                key in new_facts and old_facts[key] == new_facts[key]
                and new_facts[key]["status"] == "current" for key in lost
            )
            counts["pairs_losing_capacity_fact"] += any(
                key in new_facts and new_facts[key].get("retired_reason") == "capacity"
                for key in lost
            )
    result = {
        "scope": "Retrieval exposure only; one dependent 40-question development sequence.",
        "public_input_sha256": digest(args.inputs),
        "source_hashes": EXPECTED_SOURCES,
        "records": len(rows), "initial_snapshot_exact_matches": initial_matches,
        **dict(counts), "updates_changing_exposure": len(changing_updates),
        "new_model_calls": 0, "environment_calls": 0,
        "limits": ["Current is a memory status, not semantic verification.",
                   "Changed retrieval does not establish task damage, benefit or novelty."]}
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
