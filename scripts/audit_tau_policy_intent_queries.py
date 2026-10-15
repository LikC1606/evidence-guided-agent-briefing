#!/usr/bin/env python3
"""Post-hoc development comparator using explicit, visible customer needs."""
import hashlib
import json
from pathlib import Path

import audit_tau_policy_retrieval_gap as retrieval

QUERIES = {
    "task_001": "credit card everyday purchases highest cash back no annual fee",
    "task_002": "credit card highest everyday cash back effective annual fee rebate at most 100 no premium subscription",
    "task_003": "credit card travel highest cash back lowest annual fee no foreign transaction fee purchase protection credit limit 100000 premium subscription",
    "task_006": "credit card credit score 540 foreign transaction fee minimum payment percentage virtual card",
    "task_024": "business credit card new customer truck purchase 40000 best total cash back rewards promotion",
    "task_010": "credit card referral bonus rejected retry in progress history",
    "task_098": "checking account referral bonus combined referrer referred first job deposit 600 roommate",
    "task_099": "business checking account referral bonus referrer reward initial deposit 30000 consulting business partner LLC",
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    output = retrieval.OUTPUT
    manifest_path = output / "intent-query-development-manifest.json"
    protocol = retrieval.ROOT / "docs/tau-policy-intent-query-development-20261009.md"
    if not manifest_path.exists():
        manifest = {"analysis_type": "posthoc_human_query_development_not_independent_evaluation",
                    "queries": QUERIES, "model_requests": 0, "no_family_filter": True,
                    "frozen_sha256": {str(p.relative_to(retrieval.ROOT)): sha(p) for p in
                                      (Path(__file__), protocol, output / "manifest.json", output / "retrieval-gap-results.json")}}
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    manifest = retrieval.read(manifest_path)
    for path, expected in manifest["frozen_sha256"].items():
        assert sha(retrieval.ROOT / path) == expected
    documents = sorted((retrieval.read(p) for p in (output / "corpus").glob("*.json")), key=lambda d: d["id"])
    assert len(documents) == 698
    by_id = {d["id"]: d for d in documents}
    audit = {r["task_id"]: r for r in retrieval.read(retrieval.SOURCE / "policy-sample-audit.json")["records"]}
    mode = "title_content_normalized"
    index = retrieval.build_index(documents, mode)
    rows, rankings = [], {}
    for tid, query in manifest["queries"].items():
        ranking = retrieval.rank(query, documents, index, mode)
        rankings[tid] = ranking
        for k in retrieval.K_VALUES:
            selected = {r["document_id"] for r in ranking[:k]}
            covered, missing = [], []
            for i, rule in enumerate(audit[tid]["rules"]):
                quote = retrieval.normalized(rule["evidence"]["quote"])
                matches = [did for did in selected if quote in retrieval.normalized(by_id[did]["content"])]
                item = {"rule_index": i, "binding": rule["binding_to_preserve"], "source_document": rule["evidence"]["document_id"]}
                (covered if matches else missing).append(item)
            gold = set(audit[tid]["required_documents"])
            rows.append({"task_id": tid, "k": k, "query": query,
                         "literal_rule_evidence_covered": len(covered), "annotated_rules": len(covered) + len(missing),
                         "missing_rules": missing, "reference_documents_retrieved": len(gold & selected),
                         "reference_documents": len(gold), "top_documents": ranking[:k]})
    aggregate = []
    for k in retrieval.K_VALUES:
        group = [r for r in rows if r["k"] == k]
        aggregate.append({"k": k, "tasks": len(group), "literal_rule_evidence_covered": sum(r["literal_rule_evidence_covered"] for r in group),
                          "annotated_rules": sum(r["annotated_rules"] for r in group),
                          "tasks_with_all_annotated_rule_evidence": sum(not r["missing_rules"] for r in group)})
    report = {"analysis_type": manifest["analysis_type"], "model_requests": 0,
              "manifest_sha256": sha(manifest_path), "aggregate": aggregate, "records": rows, "rankings": rankings}
    (output / "intent-query-development-results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"model_requests": 0, "aggregate": aggregate}))


if __name__ == "__main__":
    main()
