"""Static indentation sensitivity of two frozen function-continuation tasks.

No candidate is executed and no success endpoint is rescored. The hypothetical
edit prepends four spaces to the first stored line only. It does not reconstruct
the unretained original model response.
"""

import ast
import csv
import hashlib
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "paper/analysis/results"
RAW = ROOT / "plan/egab-multiframework-r2-20260929/ds1000"
ARMS = (
    "base", "prior", "free_text", "feedback", "free_text_feedback",
    "egab", "egab_v2", "free_text_v2",
)
PREFIXES = {950: "def Convert(a):\n", 977: "def solve(softmax_output):\n"}


def parseable(text):
    try:
        ast.parse(text)
        return True
    except SyntaxError:
        return False


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    rows = []
    sources = {}
    for arm in ARMS:
        path = RAW / f"runs_{arm}.jsonl"
        sources[str(path.relative_to(ROOT))] = sha256(path)
        selected = {}
        for line in path.read_text().splitlines():
            record = json.loads(line)
            pid = record["problem_id"]
            if pid in PREFIXES:
                if pid in selected:
                    raise ValueError(f"Duplicate record: {arm}, {pid}")
                selected[pid] = record
        if set(selected) != set(PREFIXES):
            raise ValueError(f"Missing task in {path}")
        for pid, record in sorted(selected.items()):
            codes = [a["code"] for a in record["attempts"] if "code" in a]
            rows.append({
                "problem_id": pid,
                "library": record["library"],
                "arm": arm,
                "attempts": len(record["attempts"]),
                "stored_code_attempts": len(codes),
                "original_parseable": sum(parseable(PREFIXES[pid] + c) for c in codes),
                "leading_indent_replay_parseable": sum(
                    parseable(PREFIXES[pid] + "    " + c) for c in codes
                ),
                "comment_first_attempts": sum(c.startswith("#") for c in codes),
                "observed_pass_at_budget": int(record["pass_at_budget"]),
            })

    # Reproduce the extraction function in isolation, without importing the
    # runner or its API client. This executes the extractor, never model code.
    runner = ROOT / "scripts/run_ds1000_egab.py"
    node = next(n for n in ast.parse(runner.read_text()).body
                if isinstance(n, ast.FunctionDef) and n.name == "extract_code")
    namespace = {"re": re}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(runner), "exec"), namespace)
    body = "    y = torch.argmax(softmax_output, dim=1, keepdim=True)\n    return y\n"
    extractor = namespace["extract_code"]
    examples = {
        "valid_body_before_extraction": parseable(PREFIXES[977] + body),
        "body_after_legacy_extraction": parseable(
            PREFIXES[977] + extractor("```python\n" + body + "```")),
        "comment_body_after_legacy_extraction": parseable(
            PREFIXES[977] + extractor("```python\n# neutral header\n" + body + "```")),
    }
    output = RESULTS / "ds1000_interface_parser_audit.csv"
    with output.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    manifest = {
        "analysis": "static_parse_sensitivity_only",
        "tasks": sorted(PREFIXES),
        "cells": len(rows),
        "transformation": "prepend four spaces to the first stored line only",
        "limits": ["raw model replies are unavailable", "no hidden scoring replay",
                   "parseability does not establish correctness or causal extraction failure"],
        "extractor_sha256": hashlib.sha256(ast.unparse(node).encode()).hexdigest(),
        "script_sha256": sha256(Path(__file__)),
        "raw_sha256": sources,
        "synthetic_parse_checks": examples,
        "output_sha256": sha256(output),
    }
    (RESULTS / "ds1000_interface_parser_audit_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({"cells": len(rows), "synthetic_parse_checks": examples,
                      "base_original_parseable": sum(r["original_parseable"] for r in rows if r["arm"] == "base"),
                      "base_replay_parseable": sum(r["leading_indent_replay_parseable"] for r in rows if r["arm"] == "base")}))


if __name__ == "__main__":
    main()
