import csv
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
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
