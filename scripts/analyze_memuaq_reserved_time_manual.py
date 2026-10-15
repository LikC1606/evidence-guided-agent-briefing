#!/usr/bin/env python3
"""Validate and summarize the separate, unblinded temporal trajectory audit."""

from itertools import combinations
import json
from pathlib import Path

import grade_memuaq_reserved_time as grading


def main():
    experiment = grading.experiment
    out = experiment.OUT
    packet_path = out / "review-packet.json"
    annotation_path = out / "manual-annotations.json"
    packet = experiment.read(packet_path)
    annotations = experiment.read(annotation_path)
    protocol = annotations["protocol"]
    assert protocol["packet_sha256"] == experiment.original.digest(packet_path)
    assert protocol["rubric_sha256"] == experiment.original.digest(out / "judge-protocol.json")
    scores = {case["source_id"]: case for case in annotations["cases"]}
    assert len(scores) == len(annotations["cases"]) == 12
    assert set(scores) == {case["source_id"] for case in packet["cases"]}
    rows = []
    for case in packet["cases"]:
        result = grading.validate(case, scores[case["source_id"]])
        candidates = {item["candidate"]: item for item in case["candidates"]}
        for score in result["candidates"]:
            candidate = candidates[score["candidate"]]
            observations = {item["step"]: item["content"] for item in candidate["observations"]}
            # The frozen validator allows whitespace normalization; this audit
            # additionally requires literal substrings of the frozen packet.
            for quote in score["evidence"]:
                assert quote["quote"] in observations[quote["step"]]
            for claim in score["unsupported_claims"]:
                assert claim["quote"] in candidate["prediction"]
            assert score["decision"] in {"answer", "set_answer", "premise_correction", "abstain", "qualified_answer"}
            assert score["support_basis"] in {"page_content", "limited_retrieval_gap", "unsupported"}
            if score["evidence_support"]:
                assert observations
            else:
                assert score["support_basis"] == "unsupported"
            core = None if score["correctness"] is None else int(
                score["correctness"] == score["target_time_binding"] == score["evidence_support"] == 1)
            rows.append({
                **score, "source_id": case["source_id"], "arm": candidate["arm_key"],
                "tool_actions": candidate["tool_actions"], "visible_page_spans": len(observations),
                "unsupported_speculation": int(bool(score["unsupported_claims"])),
                "core_grounded_correctness": core,
                "grounded_correctness": None if core is None else int(core and not score["unsupported_claims"]),
            })
    assert len(rows) == 36
    assert len({(row["source_id"], row["arm"]) for row in rows}) == 36
    subsets = {
        "all_12": {case["source_id"] for case in packet["cases"]},
        "labeled_10": {case["source_id"] for case in packet["cases"] if case["correctness_eligible"]},
    }
    subsets["new_labeled_9"] = subsets["labeled_10"] - {153}
    subsets["strict_8"] = subsets["new_labeled_9"] - {660}
    metrics = ("correctness", "core_grounded_correctness", "grounded_correctness",
               "target_time_binding", "evidence_support", "scoped_abstention", "unsupported_speculation")
    groups = {}
    for name, ids in subsets.items():
        groups[name] = {}
        for arm in experiment.ARMS:
            selected = [row for row in rows if row["source_id"] in ids and row["arm"] == arm]
            group = {"episodes": len(selected), "tool_actions": sum(row["tool_actions"] for row in selected),
                     "visible_page_spans": sum(row["visible_page_spans"] for row in selected),
                     "episodes_without_page_content": sum(row["visible_page_spans"] == 0 for row in selected)}
            for field in metrics:
                values = [row[field] for row in selected if row[field] is not None]
                group[field] = {"sum": sum(values), "n": len(values)}
            relaxed = [1 if row["source_id"] == 238 else row["correctness"] for row in selected
                       if row["correctness"] is not None]
            group["correctness_relaxed_madonna"] = {"sum": sum(relaxed), "n": len(relaxed)}
            groups[name][arm] = group
    lookup = {(row["source_id"], row["arm"]): row for row in rows}
    paired = {}
    for left, right in combinations(experiment.ARMS, 2):
        comparison = {}
        for field in ("correctness", "core_grounded_correctness", "grounded_correctness"):
            comparison[field] = {
                "left_only": sorted(sid for sid in subsets["strict_8"] if lookup[sid, left][field] > lookup[sid, right][field]),
                "right_only": sorted(sid for sid in subsets["strict_8"] if lookup[sid, right][field] > lookup[sid, left][field]),
            }
        paired[f"{left}_vs_{right}"] = comparison
    judge_calls = [experiment.read(path) for path in sorted((out / "judgments").glob("*/call-*/record.json"))]
    delivery = experiment.read(out / "delivery-audit.json")
    analysis = {
        "status": "Complete single-assistant unblinded diagnostic; no independent agreement or benchmark estimate",
        "annotation_sha256": experiment.original.digest(annotation_path),
        "packet_sha256": protocol["packet_sha256"], "graded_episodes": len(rows),
        "subsets": {key: sorted(value) for key, value in subsets.items()}, "groups": groups,
        "paired_strict": paired, "agent_delivery": delivery,
        "automated_judge": {"recorded_requests": len(judge_calls),
                            "tokens": sum((record.get("usage") or {}).get("total_tokens", 0) for record in judge_calls),
                            "validated_questions": len(list((out / "judgments").glob("*/validated.json"))),
                            "used_for_manual_aggregate": False},
        "rows": rows,
    }
    experiment.original.write(out / "manual-analysis.json", analysis)
    print(json.dumps({"graded_episodes": len(rows), "strict_8": groups["strict_8"],
                      "paired_strict": paired, "automated_judge": analysis["automated_judge"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
