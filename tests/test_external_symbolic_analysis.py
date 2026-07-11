import csv
import copy
import json
import subprocess
import sys
from pathlib import Path

from scripts.analyze_external_symbolic_experiment import (
    analyze_rows,
    solved_auc4,
    write_analysis,
)


ROOT = Path(__file__).resolve().parents[1]


def _known_effect_rows() -> list[dict]:
    rows = []
    for framework in ["deepscientist", "autoresearch"]:
        for repetition in [0, 1, 2]:
            for problem in ["p000", "p001"]:
                for round_index in [1, 2, 3, 4]:
                    rows.append(
                        {
                            "framework": framework,
                            "repetition": repetition,
                            "problem": problem,
                            "round": round_index,
                            "arm": "FREE_TEXT_BRIEF",
                            "solved": round_index >= 4,
                        }
                    )
                    rows.append(
                        {
                            "framework": framework,
                            "repetition": repetition,
                            "problem": problem,
                            "round": round_index,
                            "arm": "VERIFIED_POLICY_BRIEF",
                            "solved": round_index >= 2,
                        }
                    )
    audits: dict[tuple[str, int, str, int], dict] = {}
    for row in rows:
        key = (row["framework"], row["repetition"], row["arm"], row["round"])
        if key in audits:
            continue
        selected = "route-a"
        if row["arm"] == "VERIFIED_POLICY_BRIEF" and row["round"] >= 2:
            selected = "route-b"
        verified = row["arm"] == "VERIFIED_POLICY_BRIEF"
        audits[key] = {
            "decision_trace_status": "compliant",
            "trace_valid": True,
            "checked_decision_count": 2,
            "required_decision_count": 2,
            "violation_codes": [],
            "violations": [],
            "rule_adoption_count": 2 if verified else 0,
            "policy_adoption_rate": 1.0 if verified else None,
            "guard_violation_count": 0,
            "unsupported_pivot_count": 0,
            "uncertainty_decision_count": 0,
            "incumbent_retention_under_uncertainty_count": 0,
            "incumbent_retention_rate_under_uncertainty": None,
            "exception_count": 0,
            "exception_rate": 0.0,
            "decision_records": [
                {
                    "unit_id": problem,
                    "selected_route_id": selected,
                    "action": "select" if row["round"] == 1 else "retain",
                    "compliant": True,
                    "uncertain": False,
                }
                for problem in ["p000", "p001"]
            ],
        }
    for row in rows:
        key = (row["framework"], row["repetition"], row["arm"], row["round"])
        row["decision_trace"] = copy.deepcopy(audits[key])
    return rows


def test_solved_auc4_uses_best_so_far_across_four_rounds() -> None:
    rows = [
        {"round": 1, "solved": False},
        {"round": 2, "solved": True},
        {"round": 3, "solved": False},
        {"round": 4, "solved": False},
    ]

    assert solved_auc4(rows) == 3


def test_analysis_computes_auc4_primary_and_secondary_pairs() -> None:
    report = analyze_rows(
        _known_effect_rows(), bootstrap_samples=500, randomization_samples=500, seed=7
    )

    primary = report["primary_comparison"]
    assert primary["control_arm"] == "FREE_TEXT_BRIEF"
    assert primary["treatment_arm"] == "VERIFIED_POLICY_BRIEF"
    assert primary["paired_units"] == 12
    assert primary["auc4_delta"] > 0
    assert primary["bootstrap_ci95"][0] > 0
    assert primary["randomization_p_value"] < 0.05
    assert report["supporting_comparison"]["control_arm"] == "NO_BRIEF"


def test_analysis_supports_frozen_two_round_development_contract() -> None:
    rows = [row for row in _known_effect_rows() if row["round"] in {1, 2}]

    report = analyze_rows(
        rows,
        bootstrap_samples=100,
        randomization_samples=100,
        seed=7,
        rounds=(1, 2),
    )

    assert report["analysis_parameters"]["rounds"] == [1, 2]
    assert report["analysis_parameters"]["primary_metric"] == "best_so_far_solved_count_auc2"
    assert report["primary_comparison"]["metric"] == "best_so_far_solved_count_auc2"
    assert report["primary_comparison"]["paired_units"] == 12
    assert report["primary_comparison"]["auc_delta"] > 0
    assert report["trajectory_completion"]["incomplete_trajectories"] == 0
    assert all("auc" in unit and "auc4" not in unit for unit in report["units"])


def test_analysis_reports_decision_mechanisms_and_compliance_strata() -> None:
    report = analyze_rows(
        _known_effect_rows(), bootstrap_samples=100, randomization_samples=100, seed=11
    )

    mechanism = report["mechanism_metrics"]
    assert mechanism["audited_cell_count"] == 48
    assert mechanism["valid_decision_trace_rate"] == 1.0
    assert mechanism["policy_adoption_rate_by_arm"]["VERIFIED_POLICY_BRIEF"] == 1.0
    assert mechanism["guard_violation_count"] == 0
    assert mechanism["unsupported_pivot_count"] == 0
    assert mechanism["exception_rate"] == 0.0
    assert mechanism["route_decision_changes_by_round"] == {"2": 12}
    assert mechanism["endpoint_delta_by_verified_compliance"]["compliant"]["paired_units"] == 12
    assert mechanism["endpoint_delta_by_verified_compliance"]["compliant"]["mean_auc_delta"] > 0
    assert mechanism["endpoint_delta_by_verified_compliance"]["compliant"]["mean_auc4_delta"] > 0
    noncompliant = mechanism["endpoint_delta_by_verified_compliance"]["noncompliant"]
    assert noncompliant["paired_units"] == 0
    assert noncompliant["mean_auc_delta"] is None
    assert noncompliant["mean_auc4_delta"] is None
    assert report["promotion_gate"]["criteria"]["zero_decision_trace_contract_failures"] is True
    assert report["promotion_gate"]["criteria"]["zero_decision_compliance_violations"] is True


def test_positive_endpoint_effect_fails_gate_on_one_noncompliant_decision() -> None:
    rows = _known_effect_rows()
    for row in rows:
        if (
            row["framework"] == "deepscientist"
            and row["repetition"] == 0
            and row["arm"] == "VERIFIED_POLICY_BRIEF"
            and row["round"] == 1
        ):
            trace = row["decision_trace"]
            trace["decision_trace_status"] = "noncompliant"
            trace["guard_violation_count"] = 1
            trace["violation_codes"] = ["selected_failed_guard_without_exception"]
            trace["violations"] = [
                {"code": "selected_failed_guard_without_exception", "unit_id": "p000"}
            ]
            trace["decision_records"][0]["compliant"] = False
            trace["rule_adoption_count"] = 1
            trace["policy_adoption_rate"] = 0.5

    report = analyze_rows(rows, bootstrap_samples=100, randomization_samples=100, seed=12)

    assert report["primary_comparison"]["auc4_delta"] > 0
    assert report["mechanism_metrics"]["compliance_violation_count"] == 1
    assert report["mechanism_metrics"]["endpoint_delta_by_verified_compliance"][
        "noncompliant"
    ]["paired_units"] == 1
    assert report["promotion_gate"]["criteria"]["zero_decision_compliance_violations"] is False
    assert report["promotion_gate"]["passed"] is False


def test_analysis_keeps_missing_cells_in_completion_table() -> None:
    report = analyze_rows(
        [], bootstrap_samples=10, randomization_samples=10, seed=1, expected_cells=72
    )

    assert report["completion"]["expected_cells"] == 72
    assert report["completion"]["completed_cells"] == 0
    assert report["completion"]["missing_cells"] == 72
    assert report["promotion_gate"]["passed"] is False


def test_incomplete_four_round_trajectory_is_not_zero_filled_into_pair() -> None:
    rows = _known_effect_rows()
    rows = [
        row
        for row in rows
        if not (
            row["framework"] == "deepscientist"
            and row["repetition"] == 0
            and row["problem"] == "p000"
            and row["arm"] == "FREE_TEXT_BRIEF"
            and row["round"] == 3
        )
    ]

    report = analyze_rows(rows, bootstrap_samples=100, randomization_samples=100, seed=2)

    assert report["primary_comparison"]["paired_units"] == 11
    assert report["trajectory_completion"]["incomplete_trajectories"] == 1


def test_write_analysis_emits_valid_json_csv_and_paper_boundaries(tmp_path: Path) -> None:
    result = write_analysis(
        _known_effect_rows(),
        tmp_path,
        bootstrap_samples=100,
        randomization_samples=100,
        seed=3,
    )

    report = json.loads((tmp_path / "symbolic_analysis.json").read_text(encoding="utf-8"))
    assert report["contract_version"] == "egab.symbolic_analysis.v1"
    unit_rows = list(csv.DictReader((tmp_path / "symbolic_analysis_units.csv").open(encoding="utf-8")))
    assert len(unit_rows) == 24
    markdown = (tmp_path / "symbolic_analysis.md").read_text(encoding="utf-8")
    for heading in ["Stable Support", "Mixed Findings", "Failures and Completion", "Cost", "Claim Boundaries"]:
        assert f"## {heading}" in markdown
    assert result["report_path"] == str(tmp_path / "symbolic_analysis.json")


def test_cli_accepts_utf8_bom_json_from_powershell(tmp_path: Path) -> None:
    input_path = tmp_path / "rows.json"
    input_path.write_text("[]\n", encoding="utf-8-sig")
    completed = subprocess.run(
        [
            sys.executable,
            "scripts/analyze_external_symbolic_experiment.py",
            "--input",
            str(input_path),
            "--output-dir",
            str(tmp_path / "analysis"),
            "--bootstrap-samples",
            "10",
            "--randomization-samples",
            "10",
            "--expected-cells",
            "72",
            "--rounds",
            "1",
            "2",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    report = json.loads(
        (tmp_path / "analysis" / "symbolic_analysis.json").read_text(encoding="utf-8")
    )
    assert report["analysis_parameters"]["rounds"] == [1, 2]
