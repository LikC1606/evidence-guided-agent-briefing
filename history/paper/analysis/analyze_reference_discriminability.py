#!/usr/bin/env python3
"""Audit whether supplied public reports distinguish the current target."""
from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "paper/analysis/results"


def close(a, b):
    return isinstance(a, (int, float)) and isinstance(b, (int, float)) and math.isclose(
        a, b, rel_tol=1e-8, abs_tol=1e-8
    )


def load(name):
    return json.loads((RESULTS / name).read_text())


def write_csv(path, rows):
    fields = list(rows[0])
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def reference_rows(manifest_name, report_key, seed_types):
    manifest = load(manifest_name)
    rows = []
    for task_id, task in sorted(manifest["tasks"].items()):
        if task["seed_type"] not in seed_types:
            continue
        report = task[report_key]
        cases = report["cases"]
        mapping = task["briefing"].split("\n\nFormula definitions:\n", 1)[0]
        current = task["source_record"].split("\n", 1)[1]
        opposite = manifest["tasks"][f"{task['family']}:{1-task['codebook']}:{task['seed_type']}"]["source_record"].split("\n", 1)[1]
        assert mapping == (current if task["seed_type"] == "correct" else opposite)
        if cases and "expected_by_reference" in cases[0]:
            discriminating = sum(
                not close(case["expected_by_reference"]["briefing"], case["expected_by_reference"]["registry"])
                for case in cases
            )
            briefing_pass = sum(case["passed_by_reference"]["briefing"] for case in cases)
            current_pass = sum(case["passed_by_reference"]["registry"] for case in cases)
            for case in cases:
                for ref in ("briefing", "registry"):
                    assert case["passed_by_reference"][ref] == close(case["observed"], case["expected_by_reference"][ref])
            assert report["all_pass_by_reference"] == {
                "briefing": briefing_pass == len(cases), "registry": current_pass == len(cases)
            }
            has_current_expectations = True
        else:
            discriminating = ""
            briefing_pass = sum(case["check_pass"] for case in cases)
            assert all(case["check_pass"] == close(case["observed"], case["briefing_expected"]) for case in cases)
            current_pass = None
            has_current_expectations = False
        rows.append(
            {
                "study": manifest["protocol"],
                "task_id": task_id,
                "seed_type": task["seed_type"],
                "codebook": task["codebook"],
                "report_cases": len(cases),
                "has_current_expectations": int(has_current_expectations),
                "discriminating_cases": discriminating,
                "briefing_pass_cases": briefing_pass,
                "current_pass_cases": "" if current_pass is None else current_pass,
                "references_agree_on_mapping": int(mapping == current),
                "current_record_in_manifest": int(bool(task.get("source_record"))),
            }
        )
    return rows


def output_rows(analysis_name, study_label, states):
    analysis = load(analysis_name)
    rows = []
    for arm in analysis["arms"]:
        if arm["seed_type"] not in states:
            continue
        if arm["material"] not in {"source_s0p0", "dual_s0p0", "dual_s0p1"}:
            continue
        assert all(arm.get(key, 0) == 0 for key in ("other_numeric", "single_seed", "transport_unknown"))
        assert sum(arm[key] for key in ("correct_mapping", "inverse_mapping", "invalid_code")) == arm["planned"]
        rows.append(
            {
                "study": study_label,
                "model": arm["model"],
                "seed_type": arm["seed_type"],
                "score": "primary",
                "material": arm["material"],
                "denominator": arm["planned"],
                "current_outputs": arm["correct_mapping"],
                "briefing_outputs": arm["inverse_mapping"],
                "invalid_outputs": arm["invalid_code"],
            }
        )
    return rows


def main():
    reference = []
    reference += reference_rows(
        "prior_verification_independence_raw/manifest.json", "check_report", ("correct", "inverse")
    )
    reference += reference_rows(
        "prior_reference_components_raw/manifest.json", "dual_report", ("correct", "inverse")
    )
    reference += reference_rows(
        "prior_target_identifiability_raw/manifest.json", "dual_report", ("inverse", "single")
    )
    outputs = output_rows(
        "prior_reference_components_analysis.json", "prior_reference_components", ("correct", "inverse")
    )
    outputs += output_rows(
        "prior_target_identifiability_analysis.json", "prior_target_identifiability", ("inverse", "single")
    )
    for row in reference:
        assert row["report_cases"] == 2
        if row["study"] == "prior-verification-independence-v1":
            assert row["has_current_expectations"] == 0
            assert row["briefing_pass_cases"] == 2
        else:
            assert row["has_current_expectations"] == 1
            expected = {"correct": (0, 2, 2), "inverse": (2, 2, 0), "single": (2, 1, 1)}[row["seed_type"]]
            assert (row["discriminating_cases"], row["briefing_pass_cases"], row["current_pass_cases"]) == expected
    source = RESULTS / "reference_discriminability_audit"
    write_csv(source.with_suffix(".csv"), reference)
    summary = {
        "verification_report": {
            "tasks": len([r for r in reference if r["study"] == "prior-verification-independence-v1"]),
            "current_expectations_in_report": 0,
            "briefing_checks_passed": "all 48 public cases",
        },
        "component_and_target_reports": {
            "inverse_or_single_tasks": len([r for r in reference if r["seed_type"] in {"inverse", "single"} and r["study"] != "prior-verification-independence-v1"]),
            "all_cases_discriminating": True,
            "inverse_briefing_pass_current_fail": True,
            "single_current_and_briefing_partial_pass": True,
        },
        "output_rows": len(outputs),
        "reference_rows": len(reference),
        "source_files": [
            "prior_verification_independence_raw/manifest.json",
            "prior_reference_components_raw/manifest.json",
            "prior_target_identifiability_raw/manifest.json",
        ],
    }
    paths = [RESULTS / name for name in summary["source_files"]]
    paths += [RESULTS / f"{name}_analysis.json" for name in ("prior_reference_components", "prior_target_identifiability")]
    paths += [RESULTS / f"{name}_raw/runs.jsonl" for name in ("prior_reference_components", "prior_target_identifiability")]
    paths.append(Path(__file__).resolve())
    hashes = {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
    for name in ("prior_reference_components", "prior_target_identifiability"):
        analysis = load(f"{name}_analysis.json")
        assert analysis["audit"]["manifest_sha256"] == hashes[f"paper/analysis/results/{name}_raw/manifest.json"]
        assert analysis["audit"]["raw_sha256"] == hashes[f"paper/analysis/results/{name}_raw/runs.jsonl"]
    source.with_suffix(".json").write_text(json.dumps({"status": "post_hoc_no_calls_execution_or_rescoring", "source_hashes": hashes, "summary": summary, "reference_rows": reference, "output_rows": outputs}, indent=2) + "\n")
    lines = [
        "# Reference discriminability audit",
        "",
        "Static audit of frozen manifests and saved classifications. No model calls,",
        "candidate execution, repair, or rescoring.",
        "",
        "The verification report contains briefing expectations and observed values",
        "but no current-target expectation. Its briefing checks therefore cannot",
        "identify the current convention by construction. In the later component and",
        "target reports, inverse and single-state reports contain both briefing and",
        "registry expectations; every public case discriminates the two references.",
        "",
        "| Study | State | Tasks | Report expectations | Discriminating cases | Report result |",
        "|---|---|---:|---|---:|---|",
        "| Verification independence | correct/inverse | 24 | briefing only | unobservable | all briefing cases pass; current result absent |",
        "| Component reports | correct | 12 | briefing + registry | 0 | both references agree |",
        "| Component reports | inverse | 12 | briefing + registry | 24/24 cases | briefing passes; registry fails |",
        "| Target reports | inverse | 12 | briefing + registry | 24/24 cases | briefing passes; registry fails |",
        "| Target reports | single | 12 | briefing + registry | 24/24 cases | one case passes each reference |",
        "",
        "The later GLM generic-report failure is therefore not explained only by a",
        "missing target expectation: the report and current record expose a public",
        "conflict. The acceptance rule changes how that conflict is handled, while",
        "the source-only arm supplies the baseline for whether the added report was",
        "worth carrying. This audit does not identify an internal mechanism.",
        "",
        "All twelve correct-candidate component tasks use agreeing briefing/current",
        "mappings, whereas inverse tasks use opposing mappings. Preservation under",
        "agreement does not establish protection of correct candidates from conflicting",
        "priors. Candidate correctness and reference agreement are not independently",
        "crossed. No discriminability-outcome causal effect can be estimated here:",
        "the conflicting reports all discriminate, and candidate/report state varies",
        "across comparisons. All numerical classifications remain unchanged.",
        "",
        "Artifacts: `reference_discriminability_audit.json/.csv`.",
    ]
    source.with_suffix(".md").write_text("\n".join(lines) + "\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
