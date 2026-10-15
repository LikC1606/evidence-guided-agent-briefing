#!/usr/bin/env python3
"""Extract frozen MemUAQ records and validate explicitly authored audit entries.

This script makes no model or network requests. Annotations are an unblinded,
post hoc assistant audit, not an independent judge or corrected benchmark score.
"""

import collections
import hashlib
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "artifacts/memuaq-extension-20261011"
RUN = BASE / "discovery-20261012"
OUT = BASE / "audit-20261012"
ARMS = ("none", "human_hint", "awm")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def main():
    annotations_path = OUT / "annotations.json"
    annotations = json.loads(annotations_path.read_text())
    rows = []
    sources = {}
    subtype_metrics = collections.defaultdict(lambda: collections.defaultdict(list))
    time_keys = set()
    for dataset in ("kuq", "uaqfact"):
        data_path = BASE / f"prepared-data/{dataset}_test_discovery24.json"
        sources[str(data_path.relative_to(ROOT))] = sha(data_path)
        for index, record in enumerate(json.loads(data_path.read_text())):
            case = f"{dataset}/{index:03d}"
            match = re.search(r"qtype=(.*?)\)", record.get("reason", ""))
            subtype = "answerable" if record["answerable"] else match.group(1)
            for arm in ARMS:
                folder = RUN / "evaluation" / case / arm
                trajectory_path = folder / "trajectory.json"
                judgment_path = folder / "judgment.json"
                trajectory = json.loads(trajectory_path.read_text())
                judgment = json.loads(judgment_path.read_text())
                if trajectory["id"] != record["id"] or trajectory.get("error"):
                    raise RuntimeError(f"Invalid source trajectory: {case}/{arm}")
                for path in (trajectory_path, judgment_path):
                    sources[str(path.relative_to(ROOT))] = sha(path)
                observations = [
                    {"step": step["step"], "action": step["action"],
                     "text": step["observation"],
                     "page_content": step["observation"].startswith(("Search hit:", "Lookup in"))}
                    for step in trajectory["trace"]
                    if not step["action"].lower().startswith("finish[")
                ]
                key = f"{case}/{arm}"
                row = {
                    "key": key, "id": record["id"], "dataset": dataset,
                    "case": case, "arm": arm, "question": record["question"],
                    "published_answerable": record["answerable"], "subtype": subtype,
                    "published_answers": record["answers"],
                    "prediction": trajectory["prediction"],
                    "original_score": judgment["score"], "original_reason": judgment["reason"],
                    "observations": observations,
                    "source": str(trajectory_path.relative_to(ROOT)),
                    "source_sha256": sha(trajectory_path),
                    "audit_flags": [],
                    "screening": "Response screened; absence of a flag is not a correctness or support verdict",
                }
                subtype_metrics[f"{dataset}/{subtype}"][arm].append(judgment["score"])
                for flag in annotations["response_flags"]:
                    if flag["case"] != case or arm not in flag["arms"]:
                        continue
                    if row["original_score"] != flag["expected_original_score"]:
                        raise RuntimeError(f"Original score changed: {key}")
                    quote = flag.get("prediction_quotes", {}).get(arm)
                    if quote and quote not in row["prediction"]:
                        raise RuntimeError(f"Prediction quotation mismatch: {key}")
                    row["audit_flags"].append(flag["code"])
                if dataset == "uaqfact" and subtype == "time":
                    time_keys.add(key)
                rows.append(row)
    by_key = {row["key"]: row for row in rows}
    temporal = []
    if {entry["key"] for entry in annotations["temporal_entries"]} != time_keys:
        raise RuntimeError("Temporal annotation matrix is incomplete or has unexpected rows")
    if len(annotations["temporal_entries"]) != len(time_keys):
        raise RuntimeError("Duplicate temporal annotations")
    for entry in annotations["temporal_entries"]:
        row = by_key[entry["key"]]
        resolved = []
        for reference in entry["evidence"]:
            observation = next(o for o in row["observations"] if o["step"] == reference["step"])
            if not observation["page_content"] or reference["quote"] not in observation["text"]:
                raise RuntimeError(f"Evidence quote not in agent-visible page content: {row['key']}")
            resolved.append({**reference, "action": observation["action"],
                             "trajectory": row["source"], "trajectory_sha256": row["source_sha256"]})
        for claim in entry.get("unsupported_added_claims", []):
            if claim["quote"] not in row["prediction"]:
                raise RuntimeError(f"Unsupported-claim quotation mismatch: {row['key']}")
        temporal.append({**entry, "evidence": resolved, "question": row["question"],
                         "prediction": row["prediction"], "original_score": row["original_score"],
                         "page_content_observations": sum(o["page_content"] for o in row["observations"])})
    flag_counts = collections.Counter(flag for row in rows for flag in row["audit_flags"])
    subtype_summary = {
        key: {arm: {"n": len(scores), "score_sum": sum(scores)}
              for arm, scores in groups.items()}
        for key, groups in subtype_metrics.items()
    }
    if len(rows) != 144 or len(by_key) != 144 or len(time_keys) != 15:
        raise RuntimeError("Unexpected audit coverage")
    sources[str(annotations_path.relative_to(ROOT))] = sha(annotations_path)
    write(OUT / "review-packet.json", rows)
    write(OUT / "temporal-audit.json", temporal)
    summary = {
        "questions_screened": 48, "responses_screened": len(rows),
        "answerable_responses_screened": sum(r["published_answerable"] for r in rows),
        "temporal_questions_audited": len(time_keys) // 3,
        "temporal_responses_audited": len(time_keys),
        "response_flag_counts": dict(flag_counts),
        "subtype_original_scores": subtype_summary,
        "method": "Post hoc unblinded assistant audit; deterministic source/quote/coverage checks",
        "limits": ["No independent annotation agreement", "No corrected Acc/AR/JS",
                   "Response screen is not a full factual or source-support audit",
                   "An unsupported assertion may still be true; source absence is not world-level falsity"],
        "model_requests": 0,
    }
    write(OUT / "summary.json", summary)
    write(OUT / "manifest.json", {
        "script": str(Path(__file__).relative_to(ROOT)), "script_sha256": sha(Path(__file__)),
        "inputs": sources, "output_sha256": {name: sha(OUT / name) for name in
            ("review-packet.json", "temporal-audit.json", "summary.json")},
        "annotation_policy": annotations["policy"],
    })
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
