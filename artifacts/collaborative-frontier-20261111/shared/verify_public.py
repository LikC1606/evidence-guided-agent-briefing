"""Replay packaged CPU artifacts. No model, network, or original database access."""

import argparse
import ast
import hashlib
import json
import subprocess
import sys
import tempfile
from decimal import Decimal
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    replays = [
        ("p05-information", "probe.py", [], "result.json"),
        ("p06-verification", "probe.py", [], "probe-result.json"),
        ("p07-natural_evaluation", "audit.py", ["--public-input", str(root / "p07-natural_evaluation/public-pairs.json")], "audit-result.json"),
        ("p08-algorithm", "probe.py", ["--input", str(root / "p08-algorithm/public-q18-extract.json")], "result.json"),
        ("p08-algorithm", "consumer_probe.py", ["--input", str(root / "p08-algorithm/public-q25-extract.json")], "consumer-result.json"),
    ]
    results = []
    with tempfile.TemporaryDirectory(prefix="egab-frontier-check-") as tmp:
        for lane, script, options, expected in replays:
            output = Path(tmp) / (lane + "-" + expected)
            subprocess.run([sys.executable, "-I", "-B", str(root / lane / script), *options,
                            "--output", str(output)], check=True, capture_output=True, text=True)
            target = root / lane / expected
            if output.read_bytes() != target.read_bytes():
                raise AssertionError("Replay differs: " + lane)
            results.append({"lane": lane, "byte_identical": True,
                            "sha256": hashlib.sha256(target.read_bytes()).hexdigest()})

    public = json.loads((root / "p07-natural_evaluation/public-pairs.json").read_text())
    allowed_pair_fields = {"pair_id", "question_index", "stage", "task", "consultation_index",
                           "receipt_count_at_delivery", "advice_message", "next_receipt",
                           "actor_delivery_new", "reply_status"}
    allowed_receipt_fields = {"action", "error_kind", "evidence_id", "knowledge",
                              "observation", "outcome", "schema"}
    for pair in public["pairs"]:
        if set(pair) - allowed_pair_fields:
            raise AssertionError("Unexpected public projection field")
        if pair["next_receipt"] and set(pair["next_receipt"]) - allowed_receipt_fields:
            raise AssertionError("Unexpected public receipt field")
    audit = json.loads((root / "p07-natural_evaluation/audit-result.json").read_text())
    if len(public["source_manifest"]) != 40 or len(public["pairs"]) != 87:
        raise AssertionError("Unexpected development cohort size")
    if sum(audit["lexical_counts"].values()) != 87:
        raise AssertionError("Lexical denominator mismatch")

    extract = json.loads((root / "p03-semantics/public-q18-extract.json").read_text())
    observation = extract["receipts"][1]["observation"]
    numeric_pairs = []
    for line in observation.splitlines():
        cells = [cell.strip() for cell in line.split("|")]
        if len(cells) != 4 or cells[2] == "NULL" or cells[3] == "NULL":
            continue
        try:
            numeric_pairs.append([Decimal(cells[2]), Decimal(cells[3])])
        except ArithmeticError:
            continue
    if numeric_pairs != [[Decimal("7499"), Decimal("74.99")], [Decimal("2349"), Decimal("23.49")]]:
        raise AssertionError("q18 public witness changed")
    if "(no results)" not in extract["receipts"][0]["observation"]:
        raise AssertionError("q18 filtered receipt changed")

    native = json.loads((root / "p04-tool_evolution/native-result.json").read_text())
    fixture = root / "p04-tool_evolution/frozen-cases.json"
    if native["fixture_sha256"] != hashlib.sha256(fixture.read_bytes()).hexdigest():
        raise AssertionError("Native fixture hash mismatch")
    resets = actions = 0
    for case in native["cases"]:
        for arm in case["arms"].values():
            if not arm["prefix_all_match"]:
                raise AssertionError("Native prefix mismatch")
            if not arm["reused_identical_action_sequence"]:
                resets += 1
                actions += len(arm["prefix_matches"]) + int(arm["executed"])
    if (resets, actions) != (native["native_resets"], native["native_actions"]):
        raise AssertionError("Native accounting mismatch")

    python_files = [p for p in root.rglob("*.py") if "research" not in p.relative_to(root).parts]
    for path in python_files:
        ast.parse(path.read_text(), filename=str(path))
    result = {"scope": "Public CPU replays and receipt/accounting checks; no independent agent efficacy or native environment rerun.",
              "portable_replays": results,
              "public_cohort": {"source_files": 40, "pairs": 87, "lexical_counts": audit["lexical_counts"]},
              "q18_positive_numeric_pairs": [[str(x), str(y)] for x, y in numeric_pairs],
              "native_receipt_accounting": {"unique_resets": resets, "environment_actions": actions,
                                             "all_prefixes_match": True, "environment_rerun": False},
              "python_files_parsed": len(python_files)}
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"portable_replays": len(results), "public_pairs": 87,
                      "native_resets_accounted": resets, "python_files_parsed": len(python_files)}))


if __name__ == "__main__":
    main()
