#!/usr/bin/env python3
"""Validate added checks on saved probes and scoped controls; preserve native scores."""
import copy
import hashlib
import json
import platform
from pathlib import Path

import openpyxl

import check_input_correspondence as check

REPO = Path(__file__).resolve().parents[1]
AUDIT = REPO / "artifacts/semantic-verifier-audit-20261010"
OUTPUT = REPO / "artifacts/input-correspondence-repair-20261011"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(name, value):
    (OUTPUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def main():
    if OUTPUT.exists():
        raise RuntimeError("Output exists; preserve completed checks")
    income_path = AUDIT / "source/tasks/sales-pivot-analysis/environment/income.xlsx"
    event_path = AUDIT / "runs/azure-bgp-oscillation-route-leak/baseline/app/data/route_events.json"
    candidates = []
    for task in ["sales-pivot-analysis", "azure-bgp-oscillation-route-leak"]:
        for variant in ["baseline", "incorrect", "equivalent"]:
            base = AUDIT / "runs" / task / variant
            submitted = base / ("root/demographic_analysis.xlsx" if task == "sales-pivot-analysis" else "app/output/oscillation_report.json")
            candidates.append((task, variant, submitted, base / "native-tests.json"))
    sources = [income_path, event_path, Path(__file__).resolve(), Path(check.__file__).resolve()]
    for task in ["sales-pivot-analysis", "azure-bgp-oscillation-route-leak"]:
        sources += [AUDIT / "source/tasks" / task / name for name in ["task.md", "verifier/test_outputs.py"]]
    sources += [path for _, _, submitted, native in candidates for path in [submitted, native]]
    before = {str(path.relative_to(REPO)): digest(path) for path in sources}
    OUTPUT.mkdir(parents=True)
    save("manifest.json", {"purpose": "Development repair of two known input-correspondence omissions",
                           "source_commit": "9a1f4dd5f7659f75707435da3ce854b6e48321d1",
                           "expected_added_check": {"baseline": True, "incorrect": False, "equivalent": True},
                           "source_sha256": before, "python": platform.python_version(), "openpyxl": openpyxl.__version__,
                           "native_scores_reused_not_rerun": True, "new_model_calls": 0})
    income = check.income_records(income_path)
    events = json.loads(event_path.read_text())
    results = []
    for task, variant, submitted, native in candidates:
        if task == "sales-pivot-analysis":
            added = check.check_earner_records(income, check.income_records(submitted, "SourceData"))
        else:
            added = check.check_event_identities(events, json.loads(submitted.read_text()))
        saved_native = json.loads(native.read_text())
        assert added["passed"] == (variant != "incorrect")
        results.append({"task": task, "variant": variant, "native_accepted_saved": saved_native["returncode"] == 0,
                        "native_counts_saved": saved_native["counts"], "added_check": added,
                        "native_and_added": saved_native["returncode"] == 0 and added["passed"]})
    source_report = check.income_records(candidates[0][2], "SourceData")
    controls = []

    def control(name, result, expected, scope):
        assert result["passed"] == expected
        controls.append({"name": name, "expected_added_check_passed": expected, "added_check": result, "scope": scope})

    control("income_row_order_reversed", check.check_earner_records(income, list(reversed(source_report))), True,
            "In-memory records only; no new workbook or native score")
    changed_income, changed_report = copy.deepcopy(income), copy.deepcopy(source_report)
    changed_income[0]["EARNERS"] += 1
    key = check.identity(changed_income[0]["SA2_CODE"])
    next(r for r in changed_report if check.identity(r["SA2_CODE"]) == key)["EARNERS"] += 1
    control("updated_income_with_matching_report", check.check_earner_records(changed_income, changed_report), True,
            "Isolated EARNERS correspondence; derived Total and native checks not evaluated")
    control("updated_income_with_stale_report", check.check_earner_records(changed_income, source_report), False,
            "Same isolated correspondence control; not an independent task")
    original_report = json.loads(candidates[3][2].read_text())
    swapped = copy.deepcopy(original_report)
    leak = swapped["route_leaks"][0]
    leak["source_as"], leak["destination_as"] = leak["destination_as"], leak["source_as"]
    control("bgp_source_destination_roles_swapped", check.check_event_identities(events, swapped), False,
            "All AS values still occur in the real event; role correspondence is wrong")
    after = {str(path.relative_to(REPO)): digest(path) for path in sources}
    assert after == before
    assert len(results) == 6 and sum(r["native_accepted_saved"] for r in results) == 6
    assert sum(r["native_and_added"] for r in results) == 4
    save("results.json", {"cells": results, "controls": controls, "source_integrity_unchanged": True,
                          "known_incorrect_probes_rejected": 2, "saved_baselines_and_equivalents_retained": 4,
                          "native_scores_modified": False, "new_native_verifier_executions": 0, "new_model_calls": 0,
                          "scope": "Six saved outputs in two development tasks; four supplementary checker controls; not natural error rates or independent generalization"})
    (OUTPUT / "requirements.txt").write_text("openpyxl==3.1.5\n")
    print(json.dumps({"saved_outputs_checked": 6, "known_incorrect_rejected": 2, "baseline_and_equivalent_retained": 4,
                      "scoped_controls": 4, "source_integrity_unchanged": True, "new_model_calls": 0}))


if __name__ == "__main__":
    main()
