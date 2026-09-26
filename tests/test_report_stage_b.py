from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "report_stage_b.py"


def test_stage_b_report_exposes_paired_replicate_consistency(tmp_path: Path) -> None:
    for task in ("vectorization", "yelp", "whoandwhen"):
        for rep in (0, 1):
            for arm, score in (("NATIVE", 0.5), ("DIRECT_CONTENT", 0.4),
                               ("EGAB_STATIC", 0.6), ("EGAB_GENERIC_UPDATE", 0.3),
                               ("EGAB_DYNAMIC", 0.7)):
                path = tmp_path / task / f"rep{rep}" / f"{arm}_ws" / "normalized" / "outcome_result.json"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps({"valid": True, "best_score": score}))

    completed = subprocess.run([sys.executable, str(SCRIPT), str(tmp_path)], capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr
    report = json.loads((tmp_path / "stage_b_report.json").read_text())
    paired = report["summary"]["EGAB_STATIC - NATIVE paired_replicates"]
    assert len(paired["by_task"]["yelp"]["rep_deltas"]) == 2
    assert paired["by_task"]["yelp"]["win_tie_loss"] == {"win": 2, "tie": 0, "loss": 0}
    assert paired["by_task"]["yelp"]["direction_consistent"] is True
    assert paired["by_task"]["vectorization"]["direction_consistent"] is True
    assert paired["pooled_descriptive_win_tie_loss"] == {"win": 4, "tie": 0, "loss": 2}
