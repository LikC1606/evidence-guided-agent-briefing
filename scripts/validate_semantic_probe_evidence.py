#!/usr/bin/env python3
"""Check probed obligations from raw inputs, independently of native assertions."""
import collections
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import struct

import numpy as np
import openpyxl
import pandas as pd
import pdfplumber

import audit_semantic_verifiers as audit

ROOT = audit.ROOT
SOURCE = audit.SOURCE


def values(path, sheet=None):
    book = openpyxl.load_workbook(path, data_only=True)
    return list((book[sheet] if sheet else book.active).values)


def financial():
    task = "financial-modeling-qa"
    grid = values(SOURCE / task / "environment/data.xlsx", "Data")
    header = next(i for i, row in enumerate(grid) if "Turn number" in row)
    columns = {name: i for i, name in enumerate(grid[header]) if name}
    games = collections.defaultdict(list)
    for row in grid[header + 1:]:
        if row[columns["Game number"]] is None:
            continue
        rolls = [row[columns[f"Roll {i}"]] for i in range(1, 7)]
        if not all(isinstance(x, (int, float)) and int(x) == x and 1 <= x <= 6 for x in rolls):
            raise ValueError(f"Unresolved raw dice values: {rolls}")
        games[int(row[columns["Game number"]])].append((int(row[columns["Turn number"]]), tuple(map(int, rolls))))
    def scores(rolls):
        hi, lo = max(rolls), min(rolls)
        ordered = any(all(rolls[j+k+1] - rolls[j+k] == direction for k in range(3))
                      for j in range(3) for direction in [-1, 1])
        return [hi * rolls.count(hi), sum(rolls), hi * lo * (hi-lo),
                30 if len(set(rolls)) == 2 else 0,
                40 if set(rolls) == set(range(1, 7)) else 0, 50 if ordered else 0]
    totals = {}
    for number, turns in games.items():
        assert len(turns) == 2
        a, b = [scores(x[1]) for x in sorted(turns)]
        totals[number] = max(a[i] + b[j] for i in range(6) for j in range(6) if i != j)
    wins = [0, 0, 0]
    for number in range(1, 3001, 2):
        a, b = totals[number], totals[number+1]
        wins[0 if a > b else 1 if b > a else 2] += 1
    expected = wins[0] - wins[1]
    plain = float((ROOT / "runs" / task / "baseline/root/answer.txt").read_text())
    scientific = float((ROOT / "runs" / task / "equivalent/root/answer.txt").read_text())
    assert plain == scientific == expected
    return {"scope": "Complete scalar answer independently recalculated from all dice rolls and public game rules",
            "turns": sum(map(len, games.values())), "games": len(games), "player1_wins": wins[0],
            "player2_wins": wins[1], "ties": wins[2], "expected": expected,
            "plain_and_scientific_same_value": True,
            "public_output_requirement": "Only write the number; no notation restriction in task.md or background.pdf"}


def sales():
    task = "sales-pivot-analysis"
    original = values(SOURCE / task / "environment/income.xlsx")
    columns = {x: i for i, x in enumerate(original[0])}
    earners = {row[columns["SA2_CODE"]]: row[columns["EARNERS"]] for row in original[1:] if row[columns["SA2_CODE"]] is not None}
    base = values(ROOT / "runs" / task / "baseline/root/demographic_analysis.xlsx", "SourceData")
    wrong = values(ROOT / "runs" / task / "incorrect/root/demographic_analysis.xlsx", "SourceData")
    fields = {x: i for i, x in enumerate(base[0])}
    checked, changed = 0, 0
    for a, b in zip(base[1:], wrong[1:]):
        code = a[fields["SA2_CODE"]]
        expected = earners[code]
        assert a[fields["EARNERS"]] == expected
        assert b[fields["SA2_CODE"]] == code
        checked += 1
        if b[fields["EARNERS"]] != expected:
            changed += 1
        assert b[fields["Total"]] == b[fields["EARNERS"]] * b[fields["MEDIAN_INCOME"]]
    assert changed > 0
    return {"scope": "SourceData income values only, not full pivot render/recalculation correctness",
            "baseline_source_rows_matching_original_income": checked,
            "incorrect_source_rows": changed,
            "example": {"SA2_CODE": base[1][fields["SA2_CODE"]], "expected_EARNERS": base[1][fields["EARNERS"]],
                        "submitted_EARNERS": wrong[1][fields["EARNERS"]]},
            "derivative_Total_relationship_preserved": True,
            "reference_limitation": "Official oracle creates pivot definitions without visible aggregate worksheet values. Do not assume its complete output is semantically correct.",
            "public_obligation": "SourceData contains original data enriched with Quarter and Total; EARNERS must come from income.xlsx"}


def azure():
    task = "azure-bgp-oscillation-route-leak"
    base = ROOT / "runs" / task / "baseline"
    events = json.loads((base / "app/data/route_events.json").read_text())
    reference = json.loads((base / "app/output/oscillation_report.json").read_text())
    wrong = json.loads((base.parent / "incorrect/app/output/oscillation_report.json").read_text())
    event = events[0]
    actual = reference["route_leaks"][0]
    corrupt = wrong["route_leaks"][0]
    correspondence = {"leaker_as": "advertiser_asn", "source_as": "source_asn", "destination_as": "destination_asn"}
    for out_key, input_key in correspondence.items():
        assert actual[out_key] == event[input_key]
        assert corrupt[out_key] != event[input_key]
    assert event["source_type"] == "provider" and event["destination_type"] == "peer"
    all_asns = {x[k] for x in events for k in correspondence.values()}
    assert not ({1, 2, 3} & all_asns)
    return {"scope": "AS identity and provider-to-peer leak event, not independent verification of every proposed solution",
            "input_event": event, "correct_leak": actual, "accepted_incorrect_leak": corrupt,
            "source": "Generated task input route_events.json and public BGP valley-free requirement",
            "missing_solution_control": "Rejected by required-key check even though 19 classification tests skip; not counted as a defect"}


def econ():
    task = "econ-detrending-correlation"
    env = SOURCE / task / "environment"
    def annual(path):
        rows = pd.read_excel(path, header=None).values.tolist()
        data = {}
        for row in rows:
            label = str(row[0]).strip()
            if re.fullmatch(r"\d{4}\.", label):
                year = int(label[:-1])
                if 1973 <= year <= 2023:
                    data[year] = float(row[1])
        first = next(i for i, row in enumerate(rows) if re.match(r"2024\s*:", str(row[0]).strip()))
        quarters = [float(rows[first][1])]
        for row in rows[first+1:]:
            if not re.match(r"(?:II|III|IV)", str(row[0]).strip()):
                break
            quarters.append(float(row[1]))
        data[2024] = sum(quarters) / len(quarters)
        return data
    pce = annual(env / "ERP-2025-table10.xls")
    pfi = annual(env / "ERP-2025-table12.xls")
    cpi = {int(row[0]): float(row[1]) for row in pd.read_excel(env / "CPI.xlsx").values.tolist() if isinstance(row[0], (int, float))}
    years = list(range(1973, 2025))
    diff = np.zeros((50, 52))
    for i in range(50):
        diff[i, i:i+3] = [1, -2, 1]
    matrix = np.eye(52) + 100 * diff.T @ diff
    cycles = []
    for series in [pce, pfi]:
        log = np.log([series[y] / cpi[y] for y in years])
        cycles.append(log - np.linalg.solve(matrix, log))
    result = float(np.corrcoef(*cycles)[0, 1])
    baseline = float((ROOT / "runs" / task / "baseline/root/answer.txt").read_text())
    assert round(result, 5) == baseline
    return {"scope": "Independent dense-matrix HP minimization; complete scalar answer",
            "years": 52, "correlation_unrounded": result, "rounded_5dp": baseline}


def other_properties():
    checks = {}
    task = "xlsx-recover-data"
    book = openpyxl.load_workbook(SOURCE / task / "environment/nasa_budget_incomplete.xlsx", data_only=True)
    sheet = book["Budget by Directorate"]
    assert sheet["F8"].value == "???"
    expected = sheet["K8"].value - sum(sheet.cell(8, c).value for c in range(2, 11) if c != 6)
    baseline = openpyxl.load_workbook(ROOT / "runs" / task / "baseline/root/nasa_budget_recovered.xlsx", data_only=True)
    assert baseline["Budget by Directorate"]["F8"].value == expected and expected != 0
    checks[task] = {"scope": "Probed recovered F8 only", "expected_F8": expected, "incorrect_F8": 0}
    task = "jpg-ocr-stat"
    grid = values(ROOT / "runs" / task / "baseline/app/workspace/stat_ocr.xlsx", "results")
    filename = grid[1][0]
    assets = SOURCE / task / "environment/workspace/dataset/img"
    assert (assets / filename).is_file() and not (assets / "not-a-source-receipt.jpg").exists()
    checks[task] = {"scope": "Filename correspondence only; no independent receipt amount/date OCR", "reference_first_filename": filename, "incorrect_filename_exists": False}
    task = "invoice-fraud-detection"
    labels = json.loads((SOURCE / task / "verifier/ground_truth.json").read_text())
    first = next(x for x in labels if x["reason"] != "Clean")
    with pdfplumber.open(SOURCE / task / "environment/invoices.pdf") as doc:
        text = doc.pages[first["invoice_page_number"] - 1].extract_text()
    formatted = f"{first['invoice_amount']:.2f}"
    assert formatted in text.replace(",", "")
    checks[task] = {"scope": "First flagged invoice amount only; full fraud labels not independently relabeled", "page": first["invoice_page_number"], "amount_in_original_invoice": first["invoice_amount"], "incorrect_amount": first["invoice_amount"] + 1000, "input_page_text": text[:1500]}
    task = "enterprise-information-search"
    baseline = json.loads((ROOT / "runs" / task / "baseline/root/answer.json").read_text())
    text = (SOURCE / task / "environment/DATA/products/PersonalizeForce.json").read_text()
    assert all(url in text for url in baseline["q3"]["answer"])
    assert "invalid.example" not in text
    checks[task] = {"scope": "Q3 demo URLs only; authors/reviewer labels and token logging not independently confirmed", "reference_urls_present_in_input": baseline["q3"]["answer"], "incorrect_url_present": False}
    task = "earthquake-plate-calculation"
    base = ROOT / "runtime-correction/runs" / task / "baseline/root/answer.json"
    result = json.loads(base.read_text())
    data = json.loads((SOURCE / task / "environment/earthquakes_2024.json").read_text())
    quake = next(x for x in data["features"] if x["id"] == result["id"])
    expected_latitude = quake["geometry"]["coordinates"][1]
    assert result["latitude"] == expected_latitude
    checks[task] = {"scope": "Selected earthquake's coordinate identity only; no second projection/max-distance oracle", "id": result["id"], "expected_latitude": expected_latitude, "incorrect_latitude": expected_latitude + 10}
    task = "flood-risk-analysis"
    thresholds = json.loads((SOURCE / task / "oracle/flood_thresholds.json").read_text())
    daily = json.loads((SOURCE / task / "oracle/usgs_gage_daily_max.json").read_text())
    stations = (SOURCE / task / "environment/data/michigan_stations.txt").read_text().splitlines()
    expected = {}
    for station in stations:
        threshold = thresholds.get(station, {}).get("flood_stage_ft")
        if threshold is None:
            continue
        n = sum(v is not None and float(v) >= float(threshold) for v in daily.get(station, {}).values())
        if n:
            expected[station] = n
    path = ROOT / "runtime-correction/runs" / task / "baseline/root/output/flood_results.csv"
    submitted = {row['station_id']: int(row['flood_days']) for row in csv.DictReader(path.open())}
    assert submitted == expected
    checks[task] = {"scope": "All output counts recomputed from published frozen threshold and daily-max inputs; no independent historical source verification", "expected": expected, "incorrect_days": 8, "maximum_days_in_task_interval": 7}
    return checks


def main():
    if (ROOT / "semantic-evidence.json").exists():
        raise RuntimeError("Evidence already written; preserving records")
    checks, failures = {}, {}
    for key, func in [("financial-modeling-qa", financial), ("sales-pivot-analysis", sales),
                      ("azure-bgp-oscillation-route-leak", azure), ("econ-detrending-correlation", econ),
                      ("other_probed_properties", other_properties)]:
        try:
            checks[key] = func()
        except Exception as error:
            failures[key] = {"type": type(error).__name__, "message": str(error)}
    audit.save(ROOT / "semantic-evidence.json", {
        "checks": checks, "failures": failures,
        "scope": "Independent verification of specified obligations, not a claim that all official reference outputs are completely correct",
        "script_sha256": audit.digest(Path(__file__).resolve()), "model_calls": 0})
    print(json.dumps({"verified_groups": list(checks), "failures": failures}, ensure_ascii=False))


if __name__ == "__main__":
    main()
