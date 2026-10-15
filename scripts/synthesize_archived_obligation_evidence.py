#!/usr/bin/env python3
"""Summarize two archived tasks without running agents or their generated code."""
import collections
import hashlib
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SOURCE = REPO / "artifacts/real-output-regrade-20261010"
OUTPUT = REPO / "artifacts/real-output-obligation-synthesis-20261011"


def load(name):
    return json.loads((SOURCE / name).read_text())


def main():
    if OUTPUT.exists():
        raise RuntimeError("Output exists; preserve the completed synthesis")
    cohort = load("cohort-frozen.json")
    source = load("regrade-evidence.json")
    coverage = load("sales-final-file-coverage.json")
    verifiers = load("selected-verifier-evidence.json")
    tasks = {"azure-bgp-oscillation-route-leak", "sales-pivot-analysis"}
    frozen = [r for c in cohort["conditions"] for r in c["trials"] if r["task"] in tasks]
    rows = [r for r in source["trials"] if r["task"] in tasks]
    assert len(frozen) == len(rows) == 60
    assert {r["path"] for r in frozen} == {r["trial"] for r in rows}
    coverage_by_trial = {r["trial"]: r for r in coverage}
    assert len(coverage_by_trial) == len(coverage) == 30
    assert set(coverage_by_trial) == {r["trial"] for r in rows if r["task"] == "sales-pivot-analysis"}
    compact = []
    for row in rows:
        item = {k: row[k] for k in ["trial", "task", "condition", "model", "native_reward", "task_checksum"]}
        if row["task"] == "sales-pivot-analysis":
            entry = coverage_by_trial[row["trial"]]
            assert not entry["final_workbook_paths"] and not entry.get("truncated", False)
            item.update(obligation_status="unknown_final_workbook_unarchived", archive_file_count=len(entry["files"]))
        elif "input_observation" not in row or "output_observation" not in row:
            item["obligation_status"] = "unknown_input_or_output_observation"
        else:
            events = json.loads(row["input_observation"]["content"])
            report = json.loads(row["output_observation"]["content"])
            expected = {(e["advertiser_asn"], e["source_asn"], e["destination_asn"]) for e in events
                        if e["source_type"] in ["provider", "peer"] and e["destination_type"] in ["provider", "peer"]}
            actual = {(e.get("leaker_as"), e.get("source_as"), e.get("destination_as")) for e in report["route_leaks"]}
            assert [list(x) for x in sorted(expected)] == row["required_event_ids"]
            assert expected.issubset(actual) == row["required_event_ids_present"]
            item.update(obligation_status="required_identity_present" if expected.issubset(actual) else "required_standard_identity_missing",
                        required_ids=[list(x) for x in sorted(expected)], claimed_ids=[list(x) for x in actual],
                        unexpected_ids=[list(x) for x in actual - expected],
                        input_observation_line=row["input_observation"]["line"], output_observation_line=row["output_observation"]["line"],
                        output_evidence_type=row["output_observation"]["evidence_type"])
        compact.append(item)
    passing = [r for r in rows if r["task"] == "azure-bgp-oscillation-route-leak" and r["native_reward"] == 1]
    assert len(passing) == 1
    passed = passing[0]
    transcript = REPO / passed["transcript_local"]
    events = [json.loads(line) for line in transcript.read_text().splitlines()]
    write = events[31]["message"]["content"][0]
    created = events[32]["tool_use_result"]
    recorded_input = events[21]["tool_use_result"]["file"]
    assert write["name"] == "Write" and created["type"] == "create" and created["filePath"] == "/app/output/oscillation_report.json"
    assert write["input"]["content"] == created["content"] == passed["output_observation"]["content"]
    assert recorded_input["content"] == passed["input_observation"]["content"]
    assert passed["required_event_ids_present"] and not passed["unexpected_ids"]
    assert any(b.get("tool_use_id") == write["id"] and not b.get("is_error", False) for b in events[32]["message"]["content"])
    later_tools = [b["name"] for e in events[33:] for b in (e.get("message") or {}).get("content", [])
                   if isinstance(b, dict) and b.get("type") == "tool_use"]
    assert all(name == "TodoWrite" for name in later_tools)
    raw_result = SOURCE / "trials" / passed["condition"] / passed["trial"].split("/")[-1] / "result.json"
    assert json.loads(raw_result.read_text())["verifier_result"]["rewards"]["reward"] == 1
    verifier = next(r for r in verifiers if r["trial"].endswith(passed["trial"].split("/")[-1]))
    assert verifier["summary"]["tests"] == verifier["summary"]["passed"] == 4
    counts = collections.Counter(r["obligation_status"] for r in compact)
    assert counts == {"unknown_input_or_output_observation": 15, "required_identity_present": 14,
                      "unknown_final_workbook_unarchived": 30, "required_standard_identity_missing": 1}
    groups = {}
    for row in compact:
        key = row["task"] + "/" + row["condition"]
        group = groups.setdefault(key, {"runs": 0, "native_passes": 0, "obligation_statuses": collections.Counter()})
        group["runs"] += 1
        group["native_passes"] += row["native_reward"] == 1
        group["obligation_statuses"][row["obligation_status"]] += 1
    unknown_passes = sum(r["native_reward"] == 1 and r["obligation_status"].startswith("unknown") for r in compact)
    false_acceptances = sum(r["native_reward"] == 1 and r["obligation_status"] == "required_standard_identity_missing" for r in compact)
    sources = [SOURCE / name for name in ["cohort-frozen.json", "regrade-evidence.json", "sales-final-file-coverage.json", "selected-verifier-evidence.json"]]
    sources += [transcript, raw_result, Path(__file__).resolve()]
    summary = {"source_repo": cohort["source_repo"], "source_commit": cohort["source_commit"], "selection": cohort["selection"],
               "runs": 60, "independent_tasks": 2, "groups": groups, "obligation_status_counts": counts,
               "unknown_obligation_runs": 45, "native_accepted_but_obligation_unknown": unknown_passes,
               "confirmed_wrong_identity_native_acceptances": false_acceptances,
               "confirmed_wrong_original_income_native_acceptances": 0, "absence_is_not_prevalence_estimate": True,
               "passing_bgp_trace_confirmation": {"trial": passed["trial"], "input_line": 22, "write_call_line": 32, "successful_write_line": 33,
                   "content_matches_saved_observations": True, "later_tool_names": later_tools, "native_tests": 4, "native_passed": 4,
                   "scope": "Successful logged write; final binary absent; only event identity checked"},
               "version_limit": "Historical task commit unavailable. Historical BGP verifier has 4 tests; constructed probe at a separate task revision has 22. Do not transfer scores across revisions.",
               "decision": "No confirmed natural false acceptance; preserve unknowns and stop repeating this archive screen",
               "new_model_calls": 0, "new_native_verifier_executions": 0, "new_sql_executions": 0,
               "source_sha256": {str(p.relative_to(REPO)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}}
    assert unknown_passes == 13 and false_acceptances == 0
    OUTPUT.mkdir(parents=True)
    for name, data in [("summary.json", summary), ("trials.json", compact)]:
        (OUTPUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"runs": 60, "tasks": 2, "statuses": counts, "accepted_unknown": unknown_passes,
                      "confirmed_natural_false_acceptance": false_acceptances, "new_model_calls": 0}, ensure_ascii=False))


if __name__ == "__main__":
    main()
