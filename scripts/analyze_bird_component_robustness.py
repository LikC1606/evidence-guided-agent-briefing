#!/usr/bin/env python3
"""Post-hoc local sensitivity checks; no API calls or changes to primary scores."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import run_bird_dictionary_pilot as pilot

ROOT = pilot.ROOT
OUTPUT = ROOT / "artifacts/bird-component-ablation-20261009"


def main():
    results = json.loads((OUTPUT / "results.json").read_text())
    tasks = {r["question_id"]: r for r in json.loads((OUTPUT / "tasks.json").read_text())}
    reports = []
    with sqlite3.connect(pilot.DATABASE.resolve().as_uri() + "?mode=ro", uri=True) as source:
        for qid, tables in ((92, ("district", "client")), (98, ("account", "loan"))):
            with sqlite3.connect(":memory:") as variant:
                for table in tables:
                    schema = source.execute("SELECT sql FROM sqlite_master WHERE name=?", (table,)).fetchone()[0]
                    variant.execute(schema)
                    rows = source.execute(f'SELECT * FROM "{table}"').fetchall()
                    marks = ",".join("?" for _ in rows[0])
                    variant.executemany(f'INSERT INTO "{table}" VALUES ({marks})', rows)
                reference_sql = tasks[qid]["source_sql"]
                before = variant.execute(reference_sql).fetchall()
                if qid == 92:
                    district_id = variant.execute(
                        "SELECT d.district_id FROM district d JOIN client c ON c.district_id=d.district_id "
                        "WHERE d.A11>6000 AND d.A11<10000 AND c.gender='F' ORDER BY d.district_id LIMIT 1"
                    ).fetchone()[0]
                    changed = variant.execute("UPDATE client SET gender='M' WHERE district_id=? AND gender='F'", (district_id,)).rowcount
                    intervention = {"description": "Change every female client in one qualifying district to male; the district's average salary is unchanged.", "district_id": district_id, "changed_client_rows": changed}
                else:
                    account_id = before[0][0]
                    status = variant.execute("SELECT status FROM loan WHERE account_id=?", (account_id,)).fetchone()[0]
                    assert status == "A"
                    changed = variant.execute("UPDATE loan SET status='C' WHERE account_id=?", (account_id,)).rowcount
                    assert changed == 1
                    intervention = {"description": "Change the winning loan's repayment status from A to C while preserving approval date, amount, frequency and account ID.", "account_id": account_id, "changed_loan_rows": changed}
                after = variant.execute(reference_sql).fetchall()
                if qid == 92:
                    assert before == [(69,)] and after == [(68,)]
                else:
                    assert before == after == [(176,)]
                variants = []
                for row in results:
                    if row["question_id"] != qid:
                        continue
                    before_prediction = source.execute(row["sql"]).fetchall()
                    after_prediction = variant.execute(row["sql"]).fetchall()
                    variants.append({"arm": row["arm"], "original_result": before_prediction,
                                     "original_primary_correct": row["correct"], "perturbed_result": after_prediction,
                                     "matches_perturbed_reference": after_prediction == after})
                reports.append({"question_id": qid, "intervention": intervention,
                                "original_reference": before, "perturbed_reference": after, "conditions": variants})
    body = {"analysis_type": "post_hoc_generated_query_sensitivity_on_synthetic_variants",
            "model_requests": 0, "original_database_read_only": True, "primary_scores_unchanged": True,
            "scope": "Two selected diagnostics; queries are not regenerated for altered data, no population estimate.",
            "database_sha256": pilot.digest(pilot.DATABASE), "source_results_sha256": pilot.digest(OUTPUT / "results.json"),
            "analyzer_sha256": pilot.digest(Path(__file__)), "cases": reports}
    pilot.write_json(OUTPUT / "robustness-analysis.json", body)
    print(json.dumps(body, indent=2))


if __name__ == "__main__":
    main()
