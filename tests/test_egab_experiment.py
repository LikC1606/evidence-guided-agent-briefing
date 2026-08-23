from __future__ import annotations

import json
import csv
from pathlib import Path

from scripts.run_egab_experiment import main


ROOT = Path(__file__).resolve().parents[1]


def test_matched_runner_executes_three_arms(tmp_path, capsys) -> None:
    input_path = ROOT / "examples/minimal/egab_demo_input.json"
    output = tmp_path / "runs"
    assert main([str(input_path), "--output", str(output)]) == 0
    payload = json.loads((output / "experiment.json").read_text(encoding="utf-8"))
    assert payload["run_count"] == 3
    assert payload["arms"] == ["Base", "EGAB", "No-reflection"]
    by_arm = {row["arm"]: row for row in payload["runs"]}
    assert by_arm["EGAB"]["best_score"] == 2.0
    assert by_arm["EGAB"]["baseline_score"] == 0.0
    assert by_arm["EGAB"]["gain_over_baseline"] == 2.0
    assert by_arm["EGAB"]["cost_to_success"] == 2.0
    assert by_arm["EGAB"]["stop_reason"] == "budget_exhausted"
    assert by_arm["Base"]["stop_reason"] == "budget_exhausted"
    assert by_arm["Base"]["budget_remaining"] == 0.0
    with (output / "summary.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 3
    assert {row["arm"] for row in rows} == {"Base", "EGAB", "No-reflection"}
    assert json.loads(capsys.readouterr().out)["run_count"] == 3
