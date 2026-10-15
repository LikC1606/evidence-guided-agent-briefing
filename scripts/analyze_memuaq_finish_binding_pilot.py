#!/usr/bin/env python3
"""Validate the separate pilot annotations and recompute descriptive counts."""

import hashlib
import json
from pathlib import Path


OUT = Path(__file__).resolve().parents[1] / "artifacts/memuaq-extension-20261011/finish-binding-pilot-20261012"


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    packet = read(OUT / "review-packet.json")
    annotations = read(OUT / "manual-annotations.json")
    assert annotations["protocol"]["review_packet_sha256"] == digest(OUT / "review-packet.json")
    assert annotations["protocol"]["manifest_sha256"] == digest(OUT / "manifest.json")
    lookup = {(case["source_id"], candidate["arm"]): (case, candidate)
              for case in packet["cases"] for candidate in case["candidates"]}
    rows = annotations["rows"]
    assert len(lookup) == len(rows) == 12
    assert {(row["source_id"], row["arm"]) for row in rows} == set(lookup)
    for row in rows:
        case, candidate = lookup[row["source_id"], row["arm"]]
        assert row["correctness"] in ((0, 1) if case["expected"]["correctness_eligible"] else (None,))
        assert row["core_support"] in (0, 1)
        spans = {span["step"]: span["content"] for span in candidate["observations"]}
        for citation in row["evidence"]:
            assert citation["quote"] in spans[citation["step"]]
        for claim in row["unsupported_claims"]:
            assert claim["quote"] in candidate["prediction"]
        if row["core_support"] and row["support_basis"] == "page_content":
            assert row["evidence"]
        row["supported_correct_core"] = None if row["correctness"] is None else int(
            row["correctness"] == row["core_support"] == 1)
        row["fully_supported_correct_reply"] = None if row["correctness"] is None else int(
            row["supported_correct_core"] and not row["unsupported_claims"])
    groups = {}
    for arm in ("human_hint", "hint_binding_check"):
        selected = [row for row in rows if row["arm"] == arm]
        candidates = [candidate for (_, key), (_, candidate) in lookup.items() if key == arm]
        records = [read(path) for path in sorted((OUT / "evaluation").glob(f"*/{arm}/call-*/record.json"))]
        assert len(records) == sum(candidate["calls"] for candidate in candidates)
        assert all(record["status"] == "delivered" for record in records)
        assert all(candidate["calls"] <= 7 for candidate in candidates)
        quotes = [quote for candidate in candidates for quote in candidate["quote_checks"]]
        group = {"episodes": len(selected), "calls": len(records),
                 "total_tokens": sum((record.get("usage") or {}).get("total_tokens", 0) for record in records),
                 "actual_response_models": sorted({record["response_model"] for record in records}),
                 "episodes_without_page_content": sum(not candidate["observations"] for candidate in candidates),
                 "formal_check_episodes": sum(candidate["declared_check"] is not None for candidate in candidates),
                 "formal_quoted_spans": len(quotes),
                 "formal_literal_valid_spans": sum(quote["literal_valid"] for quote in quotes),
                 "formal_checks_with_nonempty_all_valid_quotes": sum(bool(candidate["quote_checks"]) and
                     all(quote["literal_valid"] for quote in candidate["quote_checks"]) for candidate in candidates),
                 "episodes_with_unsupported_claims": sum(bool(row["unsupported_claims"]) for row in selected)}
        for field in ("correctness", "supported_correct_core", "fully_supported_correct_reply",
                      "false_abstention_on_source_answerable"):
            values = [row[field] for row in selected if row[field] is not None]
            group[field] = {"sum": sum(values), "n": len(values)}
        groups[arm] = group
    assert sum(group["calls"] for group in groups.values()) <= 84
    pairs = {}
    bykey = {(row["source_id"], row["arm"]): row for row in rows}
    labeled = [case["source_id"] for case in packet["cases"] if case["expected"]["correctness_eligible"]]
    for field in ("correctness", "supported_correct_core", "fully_supported_correct_reply"):
        pairs[field] = {
            "intervention_gain_ids": [sid for sid in labeled if bykey[sid, "hint_binding_check"][field] > bykey[sid, "human_hint"][field]],
            "intervention_loss_ids": [sid for sid in labeled if bykey[sid, "hint_binding_check"][field] < bykey[sid, "human_hint"][field]],
        }
    output = {"status": "Complete unblinded six-case engineering pilot; no inferential effect estimate",
              "annotation_sha256": digest(OUT / "manual-annotations.json"), "groups": groups,
              "paired_changes": pairs, "rows": rows}
    target = OUT / "manual-analysis.json"
    target.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({key: value for key, value in output.items() if key != "rows"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
