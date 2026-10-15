#!/usr/bin/env python3
"""Objective development metrics; semantic source support is reviewed separately."""
from collections import Counter
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "artifacts/browsecomp-plus-baseline-20261011-delivery-v2"


def read(path):
    return json.loads(path.read_text())


def normalize(value):
    if value is None:
        return None
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", value).casefold()).strip().rstrip(".")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    path = OUTPUT / "objective-analysis.json"
    if path.exists():
        raise ValueError("Analysis already exists; preserve completed results")
    results = read(OUTPUT / "results.json")
    reference = {r["query_id"]: r for r in read(OUTPUT / "private-reference.json")}
    if len(results) != len(reference) or {r["query_id"] for r in results} != set(reference):
        raise ValueError("Results/reference cohort differs")
    metrics = []
    for result in results:
        ref = reference[result["query_id"]]
        gold, evidence = set(ref["gold_docids"]), set(ref["evidence_docids"])
        searched, read_ids = set(result["retrieved_docids"]), set(result["read_docids"])
        observed = searched | read_ids
        first_gold = None
        cumulative = set()
        for i, step in enumerate(result["observations"], 1):
            observation = step["observation"]
            if observation["tool"] == "search":
                cumulative.update(h["docid"] for h in observation["hits"])
            elif "text" in observation:
                cumulative.add(observation["docid"])
            if first_gold is None and cumulative & gold:
                first_gold = i
        answered = result["status"] == "answered"
        metric = {"query_id": result["query_id"], "status": result["status"], "answer": result.get("answer"),
            "reference_answer": ref["answer"], "normalized_answer_match": answered and
                normalize(result.get("answer")) == normalize(ref["answer"]),
            "abstained": answered and result.get("answer") is None,
            "valid_observed_quotes": result.get("valid_observed_quotes", False),
            "gold_documents": len(gold), "evidence_documents": len(evidence),
            "searched_gold_documents": sorted(searched & gold), "read_gold_documents": sorted(read_ids & gold),
            "observed_gold_doc_recall": len(observed & gold) / len(gold),
            "observed_evidence_doc_recall": len(observed & evidence) / len(evidence),
            "first_gold_document_surface_action": first_gold,
            "actions_after_first_gold_surface": None if first_gold is None else result["tool_actions"] - first_gold,
            "tool_actions": result["tool_actions"], "search_actions": result["search_actions"],
            "read_actions": result["read_actions"], "read_characters": result["read_characters"],
            "snippet_characters": result["snippet_characters"], "generation_attempts": result["generation_attempts"],
            "usage": result["usage"], "elapsed_seconds": result["elapsed_seconds"],
            "semantic_answer_review": "pending", "condition_support_review": "pending"}
        metrics.append(metric)
    summary = {"questions": len(metrics), "statuses": dict(Counter(m["status"] for m in metrics)),
        "normalized_answer_matches": sum(m["normalized_answer_match"] for m in metrics),
        "abstentions": sum(m["abstained"] for m in metrics),
        "valid_observed_quote_outputs": sum(m["valid_observed_quotes"] for m in metrics),
        "questions_with_any_gold_document_surface": sum(m["first_gold_document_surface_action"] is not None for m in metrics),
        "mean_observed_gold_doc_recall": sum(m["observed_gold_doc_recall"] for m in metrics) / len(metrics),
        "mean_observed_evidence_doc_recall": sum(m["observed_evidence_doc_recall"] for m in metrics) / len(metrics),
        "tool_actions": sum(m["tool_actions"] for m in metrics),
        "search_actions": sum(m["search_actions"] for m in metrics), "read_actions": sum(m["read_actions"] for m in metrics),
        "generation_attempts": sum(m["generation_attempts"] for m in metrics),
        "reported_usage": {k: sum(m["usage"][k] for m in metrics) for k in ("prompt_tokens", "completion_tokens", "total_tokens")}}
    analysis = {"analyzed_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "development_only": True,
        "official_judge_run": False, "normalization": "Unicode NFKC, casefold, collapse whitespace, remove terminal periods; no substring acceptance or alias guessing",
        "metric_limit": "Document recall measures surfaced IDs, not whether observed text establishes each question condition. These metrics alone cannot identify premature stopping or semantic reasoning failure.",
        "source_sha256": {name: sha(OUTPUT / name) for name in ("results.json", "private-reference.json", "protocol.json", "private-obligations.json")},
        "analyzer_sha256": sha(Path(__file__)), "summary": summary, "questions": metrics}
    with path.open("x") as stream:
        json.dump(analysis, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(json.dumps(summary, ensure_ascii=False))
    for m in metrics:
        print(json.dumps({k: m[k] for k in ("query_id", "status", "normalized_answer_match", "abstained",
            "valid_observed_quotes", "first_gold_document_surface_action", "observed_evidence_doc_recall", "tool_actions")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
