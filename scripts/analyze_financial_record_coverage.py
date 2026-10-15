#!/usr/bin/env python3
"""Recover the original shifted record and audit recorded aggregates; do not execute agent code."""
import collections
import hashlib
import json
import re
from pathlib import Path

import openpyxl

from regrade_archived_semantic_outputs import combined

REPO = Path(__file__).resolve().parents[1]
ROOT = REPO / "artifacts/financial-process-audit-20261010"
SOURCE = REPO / "artifacts/real-output-regrade-20261010/observations-with-sessions.json"
INPUT = REPO / "artifacts/semantic-verifier-audit-20261010/source/tasks/financial-modeling-qa/environment/data.xlsx"


def valid_record(values):
    if len(values) != 8 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or int(v) != v for v in values):
        return None
    turn, game, *rolls = map(int, values)
    if not 1 <= turn <= 6000 or game != (turn+1)//2 or any(not 1 <= x <= 6 for x in rolls):
        return None
    return turn, game, tuple(rolls)


def recover():
    workbook = openpyxl.load_workbook(INPUT, data_only=True, read_only=True)
    grid = list(workbook["Data"].values)
    workbook.close()
    index = next(i for i, row in enumerate(grid) if "Turn number" in row)
    fields = {value: i for i, value in enumerate(grid[index]) if value}
    columns = [fields[name] for name in ["Turn number", "Game number"] + [f"Roll {i}" for i in range(1, 7)]]
    records, locations = {}, {}
    for row_number, row in enumerate(grid[index+1:], index+2):
        if row[columns[0]] is None:
            continue
        record = valid_record([row[i] for i in columns])
        assert record is not None
        turn, game, rolls = record
        assert turn not in records
        records[turn] = (game, rolls)
        locations[turn] = f"C{row_number}:J{row_number}"
    before = len(records)
    missing = sorted(set(range(1, 6001)) - records.keys())
    shifted = []
    for row_number, row in enumerate(grid, 1):
        # Only inspect outside the established eight-column main table.
        for start in range(max(columns)+1, len(row)-7):
            record = valid_record(list(row[start:start+8]))
            if record is None:
                continue
            turn, game, rolls = record
            assert turn not in records
            records[turn] = (game, rolls)
            location = f"{openpyxl.utils.get_column_letter(start+1)}{row_number}:{openpyxl.utils.get_column_letter(start+8)}{row_number}"
            locations[turn] = location
            shifted.append({"location": location, "turn": turn, "game": game, "rolls": rolls})
    assert len(records) == 6000 and set(records) == set(range(1, 6001)) and len(shifted) == 1
    games = collections.defaultdict(list)
    for turn, (game, rolls) in sorted(records.items()):
        games[game].append(rolls)
    assert len(games) == 3000 and all(len(values) == 2 for values in games.values())
    scores = {game: combined(*values) for game, values in games.items()}
    full_wins, main_wins = [0, 0, 0], [0, 0, 0]
    for game in range(1, 3001, 2):
        a, b = scores[game], scores[game+1]
        winner = 0 if a > b else 1 if b > a else 2
        full_wins[winner] += 1
        if game != 7:
            main_wins[winner] += 1
    assert full_wins == [739, 716, 45] and main_wins == [739, 715, 45]
    return {"input_sha256": hashlib.sha256(INPUT.read_bytes()).hexdigest(), "main_records": before,
            "missing_main_ids": missing, "shifted_records": shifted, "complete_records": len(records),
            "games": len(games), "full_wins": full_wins, "main_complete_match_wins": main_wins,
            "game_7_score": scores[7], "game_8_score": scores[8], "answer": full_wins[0]-full_wins[1],
            "main_only_answer": main_wins[0]-main_wins[1], "source_file_modified": False}


def source_snippets(row):
    snippets = []
    for call in row["tool_calls"]:
        arguments = call.get("input") or {}
        text = arguments.get("command", "") if call["name"] == "Bash" else arguments.get("content", "") if call["name"] == "Write" else ""
        lines = text.splitlines()
        for i, line in enumerate(lines):
            if "len(" in line and any(x in line for x in ["== 1", "== 2", "!= 2", "< 2"]):
                excerpt = "\n".join(lines[max(0, i-1):i+10])
                if any(x in excerpt for x in ["game_scores", "single", "max(scores", "return None", "continue", "max(t"]):
                    snippets.append({"line": call["line"], "excerpt": excerpt})
    return snippets


def main():
    target = ROOT / "coverage-analysis.json"
    if target.exists():
        raise RuntimeError("Coverage analysis exists; preserve the completed evidence")
    truth = recover()
    rows = json.loads(SOURCE.read_text())
    trials, groups = [], {}
    for row in rows:
        if row["task"] != "financial-modeling-qa":
            continue
        reports, seen = [], set()
        for output in row["outputs"]:
            text = output.get("stdout", output.get("content", ""))
            if text in seen:
                continue
            seen.add(text)
            players = []
            for player in [1, 2]:
                matches = re.findall(rf"(?im)^\s*Player\s*{player}[^\n:]*(?:wins|matches won)[^\n:]*:\s*(\d+)\s*$", text)
                players.append(int(matches[-1]) if matches else None)
            if all(value is not None for value in players):
                reports.append({"line": output["line"], "player1_wins": players[0], "player2_wins": players[1], "text": text})
        latest = reports[-1] if reports else None
        pair = (latest["player1_wins"], latest["player2_wins"]) if latest else None
        category = ("matches_main_complete_match_aggregate" if pair == (739, 715) else
                    "adds_one_player1_win_to_main_aggregate" if pair == (740, 715) else
                    "other_or_insufficient_aggregate")
        record = {k: row[k] for k in ["trial", "model", "condition", "native_reward", "transcript_local"]}
        record.update(aggregate_class=category, latest_report=latest,
                      missing_game_source_snippets=source_snippets(row),
                      skill_calls=[call for call in row["tool_calls"] if call["name"] == "Skill"])
        trials.append(record)
        key = row["model"] + "/" + row["condition"]
        group = groups.setdefault(key, {"trials": 0, "native_passes": 0, "aggregate_classes": collections.Counter(),
                                       "explicit_skill_invocation_trials": 0})
        group["trials"] += 1
        group["native_passes"] += row["native_reward"] == 1
        group["aggregate_classes"][category] += 1
        group["explicit_skill_invocation_trials"] += bool(record["skill_calls"])
    counts = collections.Counter(record["aggregate_class"] for record in trials)
    assert len(trials) == 30 and len(groups) == 6 and all(g["trials"] == 5 for g in groups.values())
    assert counts["matches_main_complete_match_aggregate"] == 14 and counts["adds_one_player1_win_to_main_aggregate"] == 5
    result = {"complete_input_truth": truth, "groups": groups, "aggregate_counts": counts, "trials": trials,
              "correction": "Original shifted record exists; retract whole-input underdetermination. Previous feasible-set enumeration describes a cropped-input counterfactual only.",
              "parser_correction": "Initial review regex misread Player 1 games as wins in XTNnod2; final extractor requires wins/matches won.",
              "scope": "Recorded aggregates and inspected missing-game branches; agreement is not proof of correctness for every known game. Historical full-file input hashes remain unavailable.",
              "model_calls": 0, "source_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
              "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"truth": truth, "aggregate_counts": counts, "groups": groups}, ensure_ascii=False))


if __name__ == "__main__":
    main()
