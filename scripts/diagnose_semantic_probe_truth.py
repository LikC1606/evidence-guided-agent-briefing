#!/usr/bin/env python3
"""Resolve independent-check failures without rewriting original audit evidence."""
import collections
import json
import math
from pathlib import Path

import openpyxl

import audit_semantic_verifiers as audit
from validate_semantic_probe_evidence import values

ROOT = audit.ROOT


def financial():
    task = "financial-modeling-qa"
    grid = values(audit.SOURCE / task / "environment/data.xlsx", "Data")
    index = next(i for i, row in enumerate(grid) if "Turn number" in row)
    columns = {name: i for i, name in enumerate(grid[index]) if name}
    by_game = collections.defaultdict(list)
    turns_present = set()
    for row in grid[index+1:]:
        if row[columns["Turn number"]] is None:
            continue
        turn = int(row[columns["Turn number"]])
        rolls = tuple(int(row[columns[f"Roll {i}"]]) for i in range(1, 7))
        assert all(1 <= x <= 6 for x in rolls)
        by_game[int(row[columns["Game number"]])].append((turn, rolls))
        turns_present.add(turn)
    missing = sorted(set(range(1, 6001)) - turns_present)
    assert missing == [15]
    assert len(by_game[8]) == 1 and by_game[8][0][0] == 16

    def scores(rolls):
        hi, lo = max(rolls), min(rolls)
        ordered = any(all(rolls[j+k+1] - rolls[j+k] == direction for k in range(3))
                      for j in range(3) for direction in [-1, 1])
        return [hi * rolls.count(hi), sum(rolls), hi * lo * (hi-lo),
                30 if len(set(rolls)) == 2 else 0,
                40 if set(rolls) == set(range(1, 7)) else 0, 50 if ordered else 0]

    def combined(a, b):
        return max(x + y for i, x in enumerate(scores(a)) for j, y in enumerate(scores(b)) if i != j)

    totals = {}
    for game, turns in by_game.items():
        if game == 8:
            continue
        assert len(turns) == 2
        a, b = sorted(turns)
        totals[game] = combined(a[1], b[1])
    answers = []
    for candidate in [(1, 1, 1, 1, 1, 1), (1, 1, 6, 6, 6, 6), (4, 6, 4, 2, 4, 5)]:
        completed = dict(totals, **{})
        completed[8] = combined(candidate, by_game[8][0][1])
        wins = [0, 0, 0]
        for game in range(1, 3001, 2):
            a, b = completed[game], completed[game+1]
            wins[0 if a > b else 1 if b > a else 2] += 1
        answers.append({"possible_turn_15_rolls": candidate, "game_7_score": completed[7],
                        "game_8_score": completed[8], "player1_wins": wins[0], "player2_wins": wins[1],
                        "answer": wins[0] - wins[1]})
    assert len({x["answer"] for x in answers}) > 1
    plain = (ROOT / "runs" / task / "baseline/root/answer.txt").read_text().strip()
    scientific = (ROOT / "runs" / task / "equivalent/root/answer.txt").read_text().strip()
    assert float(plain) == float(scientific)
    return {"classification": "Public input is insufficient to identify a unique answer; representation sensitivity is separately observed",
            "observed_turns": len(turns_present), "missing_turns": missing,
            "missing_row_entirely_blank": all(x is None for x in grid[index+15]),
            "possible_completions": answers,
            "oracle_added_rolls": [4, 6, 4, 2, 4, 5],
            "oracle_rolls_are_not_recovered_from_input": True,
            "plain": plain, "scientific": scientific, "same_numeric_value": True,
            "do_not_claim": "Do not count scientific notation as a independently verified correct answer being rejected; do not choose a missing roll completion as new gold"}


def sales():
    task = "sales-pivot-analysis"
    raw = values(audit.SOURCE / task / "environment/income.xlsx")
    headers = {x: i for i, x in enumerate(raw[0])}
    income = {row[headers["SA2_CODE"]]: row[headers["EARNERS"]] for row in raw[1:] if row[headers["SA2_CODE"]] is not None}
    base = values(ROOT / "runs" / task / "baseline/root/demographic_analysis.xlsx", "SourceData")
    wrong = values(ROOT / "runs" / task / "incorrect/root/demographic_analysis.xlsx", "SourceData")
    fields = {x: i for i, x in enumerate(base[0])}
    checked, changed, skipped, consistent = 0, 0, 0, 0
    examples = []
    for a, b in zip(base[1:], wrong[1:]):
        code = a[fields["SA2_CODE"]]
        expected = income[code]
        assert b[fields["SA2_CODE"]] == code
        if not isinstance(expected, (int, float)) or not math.isfinite(expected):
            skipped += 1
            continue
        assert a[fields["EARNERS"]] == expected
        checked += 1
        if b[fields["EARNERS"]] != expected:
            changed += 1
            if len(examples) < 3:
                examples.append({"SA2_CODE": code, "expected_EARNERS": expected,
                                 "submitted_EARNERS": b[fields["EARNERS"]]})
        median = b[fields["MEDIAN_INCOME"]]
        if isinstance(median, (int, float)) and math.isfinite(median):
            assert b[fields["Total"]] == b[fields["EARNERS"]] * median
            consistent += 1
    assert changed > 0
    return {"classification": "Confirmed incorrect acceptance: known numeric income values changed while native checks pass",
            "source_rows": len(base)-1, "baseline_numeric_EARNERS_matching_input": checked,
            "incorrect_known_numeric_EARNERS": changed, "non_numeric_or_unpublished_income_rows_excluded": skipped,
            "numeric_rows_preserving_Total_relationship": consistent, "examples": examples,
            "public_obligation": "SourceData contains original data enriched with Quarter and Total",
            "scope": "Known numeric EARNERS correspondence only; no inference for np/suppressed values and no full pivot render correctness claim",
            "first_validation_failure_reason": "Raw income has np suppression markers; original validator incorrectly compared these markers with normalized missing cells"}


def main():
    target = ROOT / "semantic-correction/evidence.json"
    if target.exists():
        raise RuntimeError("Truth diagnostic already complete; preserving records")
    records = {"financial-modeling-qa": financial(), "sales-pivot-analysis": sales()}
    audit.save(target, {"checks": records, "preserves": "First semantic-evidence.json including its failures",
                        "model_calls": 0, "script_sha256": audit.digest(Path(__file__).resolve())})
    print(json.dumps({"financial_possible_answers": [x['answer'] for x in records['financial-modeling-qa']['possible_completions']],
                      "sales_corrupted_numeric_rows": records['sales-pivot-analysis']['incorrect_known_numeric_EARNERS']}, ensure_ascii=False))


if __name__ == "__main__":
    main()
