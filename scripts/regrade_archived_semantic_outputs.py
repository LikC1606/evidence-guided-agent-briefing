#!/usr/bin/env python3
"""Audit observed real outputs and enumerate missing-data uncertainty; never run agent code."""
import collections
import hashlib
import itertools
import json
import re
from pathlib import Path

import openpyxl

REPO = Path(__file__).resolve().parents[1]
ROOT = REPO / "artifacts/real-output-regrade-20261010"
AUDIT = REPO / "artifacts/semantic-verifier-audit-20261010"


def turn_scores(rolls):
    high, low = max(rolls), min(rolls)
    ordered = any(all(rolls[j+k+1] - rolls[j+k] == direction for k in range(3))
                  for j in range(3) for direction in (-1, 1))
    return (high * rolls.count(high), sum(rolls), high * low * (high-low),
            30 if len(set(rolls)) == 2 else 0,
            40 if set(rolls) == set(range(1, 7)) else 0, 50 if ordered else 0)


def combined(a, b):
    return max(x+y for i, x in enumerate(turn_scores(a)) for j, y in enumerate(turn_scores(b)) if i != j)


def enumerate_financial():
    path = AUDIT / "source/tasks/financial-modeling-qa/environment/data.xlsx"
    workbook = openpyxl.load_workbook(path, data_only=True, read_only=True)
    grid = list(workbook["Data"].values)
    workbook.close()
    index = next(i for i, row in enumerate(grid) if "Turn number" in row)
    fields = {value: i for i, value in enumerate(grid[index]) if value}
    games = collections.defaultdict(list)
    turns = set()
    for row in grid[index+1:]:
        if row[fields["Turn number"]] is None:
            continue
        turn = int(row[fields["Turn number"]])
        rolls = tuple(int(row[fields[f"Roll {i}"]]) for i in range(1, 7))
        assert all(1 <= x <= 6 for x in rolls)
        games[int(row[fields["Game number"]])].append((turn, rolls))
        turns.add(turn)
    missing = sorted(set(range(1, 6001)) - turns)
    assert missing == [15] and len(games[8]) == 1 and games[8][0][0] == 16
    totals = {}
    for game, records in games.items():
        if game != 8:
            assert len(records) == 2
            a, b = sorted(records)
            totals[game] = combined(a[1], b[1])
    known_wins = [0, 0, 0]
    for game in range(1, 3001, 2):
        if game == 7:
            continue
        a, b = totals[game], totals[game+1]
        known_wins[0 if a > b else 1 if b > a else 2] += 1
    counts, examples, score_counts = collections.Counter(), {}, collections.Counter()
    for rolls in itertools.product(range(1, 7), repeat=6):
        score = combined(rolls, games[8][0][1])
        contribution = 1 if totals[7] > score else -1 if totals[7] < score else 0
        answer = known_wins[0] - known_wins[1] + contribution
        counts[answer] += 1
        score_counts[score] += 1
        examples.setdefault(answer, {"turn_15": rolls, "game_7_score": totals[7], "game_8_score": score})
    assert sum(counts.values()) == 6**6 and sum(known_wins) == 1499
    previous = json.loads((AUDIT / "semantic-correction/evidence.json").read_text())
    for example in previous["checks"]["financial-modeling-qa"]["possible_completions"]:
        score = combined(tuple(example["possible_turn_15_rolls"]), games[8][0][1])
        answer = known_wins[0] - known_wins[1] + (1 if totals[7] > score else -1 if totals[7] < score else 0)
        assert score == example["game_8_score"] and answer == example["answer"]
    return {"input_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "observed_turns": len(turns),
            "missing_turns": missing, "known_turn_16": games[8][0][1], "game_7_score": totals[7],
            "known_match_wins": {"player1": known_wins[0], "player2": known_wins[1], "ties": known_wins[2]},
            "legal_completions_checked": sum(counts.values()), "possible_answers": sorted(counts),
            "completion_counts": counts, "witnesses": examples, "possible_game_8_scores": sorted(score_counts),
            "counts_are_not_probabilities": True, "new_gold_selected": False,
            "scope": "Audited pinned input; full byte identity of historical trial input is not established"}


def observed_files(row):
    files = [dict(f, evidence_type="recorded_read") for f in row["observed_files"]]
    tools = {c["id"]: c for c in row["tool_calls"]}
    for response in row["outputs"]:
        call = tools.get(response.get("tool_use_id"))
        if not call:
            continue
        arguments = call.get("input") or {}
        if call["name"] == "Read" and not any(f["line"] == response["line"] for f in files):
            raw = response.get("content", "").split("<system-reminder>")[0]
            text = "\n".join(re.sub(r"^\s*\d+→", "", line) for line in raw.splitlines()).strip()
            files.append({"filePath": arguments.get("file_path"), "content": text,
                          "line": response["line"], "evidence_type": "recorded_numbered_read"})
        if call["name"] == "Write" and "File created successfully at:" in response.get("content", ""):
            files.append({"filePath": arguments.get("file_path"), "content": arguments.get("content"),
                          "line": response["line"], "evidence_type": "successful_write_without_binary_artifact"})
        if call["name"] == "Bash":
            command = arguments.get("command", "").strip()
            if re.fullmatch(r"cat\s+/root/answer\.txt", command):
                text = response.get("content", "").strip()
                if re.fullmatch(r"[-+]?\d+", text):
                    files.append({"filePath": "/root/answer.txt", "content": text,
                                  "line": response["line"], "evidence_type": "recorded_cat"})
    # Do not use reads before a later possible modification as final-output evidence.
    return files


def main():
    target = ROOT / "regrade-evidence.json"
    if target.exists():
        raise RuntimeError("Regrade already complete; preserve evidence")
    rows = json.loads((ROOT / "observations-with-sessions.json").read_text())
    uncertainty = enumerate_financial()
    evidence, groups = [], {}
    for row in rows:
        record = {k: row.get(k) for k in ["condition", "task", "trial", "model", "native_reward", "task_checksum", "transcript_local"]}
        files = observed_files(row)
        if row["task"] == "financial-modeling-qa":
            answers = [f for f in files if f["filePath"] == "/root/answer.txt"]
            if answers:
                final = max(answers, key=lambda x: x["line"])
                text = final["content"].strip()
                record["answer_observation"] = final
                record["observed_answer"] = int(text) if re.fullmatch(r"[-+]?\d+", text) else text
                record["in_audited_input_possible_set"] = record["observed_answer"] in uncertainty["possible_answers"]
            record["missing_data_observations"] = []
            for output in row["outputs"]:
                text = output.get("stdout", output.get("content", ""))
                if any(s in text for s in ["5999", "5,999", "Missing game numbers: [8]", "Games with incomplete data: 1",
                                            "Game 8 missing", "Games with only 1 turn: [8]", "Game number\n8    1",
                                            "Row 22: Turn=nan, Game=nan", "Skipped: [(7, 8)]"]):
                    item = {"line": output["line"], "text": text}
                    if item not in record["missing_data_observations"]:
                        record["missing_data_observations"].append(item)
            record["independent_verdict"] = "Underdetermined audited input; do not convert set membership into correctness or reward"
        elif row["task"] == "azure-bgp-oscillation-route-leak":
            inputs = [f for f in files if f["filePath"] == "/app/data/route_events.json"]
            outputs = [f for f in files if f["filePath"] == "/app/output/oscillation_report.json"]
            if inputs and outputs:
                source, submitted = max(inputs, key=lambda f: f["line"]), max(outputs, key=lambda f: f["line"])
                try:
                    events, report = json.loads(source["content"]), json.loads(submitted["content"])
                    expected = {(e["advertiser_asn"], e["source_asn"], e["destination_asn"])
                                for e in events if e["source_type"] in ["provider", "peer"] and e["destination_type"] in ["provider", "peer"]}
                    claimed = {(e.get("leaker_as"), e.get("source_as"), e.get("destination_as")) for e in report["route_leaks"]}
                    record.update(input_observation=source, output_observation=submitted,
                                  required_event_ids=sorted(expected), claimed_event_ids=list(claimed),
                                  required_event_ids_present=expected.issubset(claimed),
                                  unexpected_ids=list(claimed-expected),
                                  post_observation_tools=[c for c in row["tool_calls"] if c["line"] > submitted["line"] and c["name"] not in ["TodoWrite", "Read", "Glob"]])
                    record["independent_verdict"] = "Checked required event identities only; not full report correctness"
                except (ValueError, KeyError, TypeError) as exc:
                    record["observation_error"] = str(exc)
            else:
                record["independent_verdict"] = "Insufficient recorded input/output observations"
        else:
            record["independent_verdict"] = "Final XLSX binary unavailable; do not infer values by executing agent code"
        evidence.append(record)
        key = row["condition"] + "/" + row["task"]
        group = groups.setdefault(key, {"trials": 0, "native_passes": 0, "answer_observations": collections.Counter(),
                                       "missing_data_observed_trials": 0, "bgp_identity_checkable": 0,
                                       "bgp_required_identity_present": 0})
        group["trials"] += 1
        group["native_passes"] += row.get("native_reward") == 1
        if "observed_answer" in record:
            group["answer_observations"][str(record["observed_answer"])] += 1
        group["missing_data_observed_trials"] += bool(record.get("missing_data_observations"))
        group["bgp_identity_checkable"] += "required_event_ids_present" in record
        group["bgp_required_identity_present"] += record.get("required_event_ids_present", False)
    result = {"financial_uncertainty": uncertainty, "groups": groups, "trials": evidence,
              "selection_correction": "Directory cohort spans three Claude models, five trials per task/model/condition; folder names do not denote a single model",
              "historical_task_commit_unavailable": True, "current_leaderboard_impact_measured": False,
              "model_calls": 0, "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"possible_answers": uncertainty["possible_answers"], "completions": uncertainty["legal_completions_checked"],
                      "witnesses": uncertainty["witnesses"], "groups": groups}, ensure_ascii=False))


if __name__ == "__main__":
    main()
