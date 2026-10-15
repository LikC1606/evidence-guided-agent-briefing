#!/usr/bin/env python3
"""Offline, fixed-query corpus retrieval audit; never invokes a model."""
import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "artifacts/idea-dataset-search-20261009"
OUTPUT = SOURCE / "retrieval-gap-screen"
PROTOCOL = ROOT / "docs/tau-policy-retrieval-gap-protocol-20261009.md"
K_VALUES = (5, 10, 20, 40)


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalized(text):
    return " ".join(re.findall(r"[^\W_]+", text.casefold()))


def tokenize(text, mode):
    return text.lower().split() if mode == "content_whitespace" else normalized(text).split()


def build_index(documents, mode):
    counts = [Counter(tokenize(d["content"] if mode == "content_whitespace" else d["title"] + "\n" + d["content"], mode)) for d in documents]
    df = Counter(term for count in counts for term in count)
    lengths = [sum(count.values()) for count in counts]
    mean_length = sum(lengths) / len(lengths)
    return counts, df, lengths, mean_length


def rank(query, documents, index, mode):
    counts, df, lengths, mean_length = index
    scores = []
    for document, count, length in zip(documents, counts, lengths):
        score = 0.0
        for term in tokenize(query, mode):
            frequency = count.get(term, 0)
            if not frequency:
                continue
            idf = math.log(1 + (len(documents) - df[term] + 0.5) / (df[term] + 0.5))
            score += idf * frequency * 2.5 / (frequency + 1.5 * (0.25 + 0.75 * length / mean_length))
        scores.append({"document_id": document["id"], "score": round(score, 9)})
    return sorted(scores, key=lambda item: (-item["score"], item["document_id"]))


def prepare():
    # Freeze queries before examining any retrieval ranking.
    fixtures_path = SOURCE / "paired-screen/manifest.json"
    queries = []
    for fixture in read(fixtures_path)["fixtures"]:
        original = fixture["initial_message"]
        query = original
        for delimiter in (" Research checkpoint", " This checkpoint"):
            query = query.split(delimiter)[0]
        queries.append({"task_id": fixture["task_id"], "query": query,
                        "excluded_research_scaffolding": original[len(query):]})
    manifest = {"study_type": "offline_static_query_gap_audit_not_agent_evaluation", "queries": queries,
                "modes": ["content_whitespace", "title_content_normalized"], "top_k": K_VALUES,
                "model_requests": 0, "bm25": {"k1": 1.5, "b": 0.75, "idf": "log(1+(N-df+0.5)/(df+0.5))"},
                "frozen_sha256": {str(p.relative_to(ROOT)): digest(p) for p in
                                  (Path(__file__), PROTOCOL, fixtures_path, SOURCE / "policy-sample-audit.json", SOURCE / "tau-current-tree.json")}}
    OUTPUT.mkdir(exist_ok=True)
    (OUTPUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    return manifest


def main():
    import sys
    manifest_path = OUTPUT / "manifest.json"
    manifest = read(manifest_path) if manifest_path.exists() else prepare()
    for path, expected in manifest["frozen_sha256"].items():
        assert digest(ROOT / path) == expected, "Frozen diagnostic changed: " + path
    if "--run" not in sys.argv:
        print(json.dumps({"status": "queries_frozen", "queries": len(manifest["queries"]), "model_requests": 0}))
        return
    provenance = read(OUTPUT / "corpus-provenance.json")
    assert provenance["verified"] == provenance["expected"] == 698 and provenance["failed"] == 0
    documents = []
    for entry in provenance["records"]:
        path = OUTPUT / "corpus" / Path(entry["source_path"]).name
        assert digest(path) == entry["sha256"]
        document = read(path)
        assert document["id"] == path.stem
        documents.append(document)
    documents.sort(key=lambda document: document["id"])
    by_id = {d["id"]: d for d in documents}
    assert len(by_id) == 698
    audit = {r["task_id"]: r for r in read(SOURCE / "policy-sample-audit.json")["records"]}
    rows, rankings = [], {}
    for mode in manifest["modes"]:
        index = build_index(documents, mode)
        for task in manifest["queries"]:
            tid = task["task_id"]
            ranking = rank(task["query"], documents, index, mode)
            rankings[tid + "/" + mode] = ranking
            gold = set(audit[tid]["required_documents"])
            rules = audit[tid]["rules"]
            for k in K_VALUES:
                selected = {r["document_id"] for r in ranking[:k]}
                retained, missing, duplicates = [], [], []
                for i, rule in enumerate(rules):
                    evidence = rule["evidence"]
                    source_id, quote = evidence["document_id"], evidence["quote"]
                    assert quote in by_id[source_id]["content"]
                    label = {"rule_index": i, "binding": rule["binding_to_preserve"], "source_document": source_id}
                    # Allow identical normalized text in another selected document.
                    matches = sorted(did for did in selected if normalized(quote) in normalized(by_id[did]["content"]))
                    if matches:
                        retained.append(label)
                        if source_id not in selected:
                            duplicates.append({**label, "duplicate_evidence_documents": matches})
                    else:
                        missing.append(label)
                rows.append({"task_id": tid, "policy_family": audit[tid]["policy_family"], "mode": mode, "k": k,
                             "reference_documents": len(gold), "reference_documents_retrieved": len(gold & selected),
                             "reference_recall": len(gold & selected) / len(gold),
                             "annotated_rules": len(rules), "literal_rule_evidence_covered": len(retained),
                             "literal_rule_evidence_missing": len(missing), "missing_rules": missing,
                             "duplicate_evidence_matches": duplicates, "top_documents": ranking[:k]})
    aggregate = []
    for mode in manifest["modes"]:
        for k in K_VALUES:
            group = [r for r in rows if r["mode"] == mode and r["k"] == k]
            aggregate.append({"mode": mode, "k": k, "tasks": len(group),
                              "tasks_with_all_annotated_rule_evidence": sum(r["literal_rule_evidence_missing"] == 0 for r in group),
                              "reference_documents_retrieved": sum(r["reference_documents_retrieved"] for r in group),
                              "reference_documents": sum(r["reference_documents"] for r in group),
                              "literal_rule_evidence_covered": sum(r["literal_rule_evidence_covered"] for r in group),
                              "annotated_rules": sum(r["annotated_rules"] for r in group)})
    report = {"study_type": manifest["study_type"], "model_requests": 0, "corpus_documents": len(documents),
              "aggregate": aggregate, "records": rows, "rankings": rankings,
              "source_sha256": {"manifest": digest(manifest_path), "corpus_provenance": digest(OUTPUT / "corpus-provenance.json")},
              "limits": ["Static initial queries, not official agent queries or scores", "Eight selected derived tasks, not a representative sample",
                         "Literal quote evidence coverage, not semantic sufficiency", "A retrieval omission is not an observed agent failure"]}
    (OUTPUT / "retrieval-gap-results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"corpus_documents": len(documents), "model_requests": 0, "aggregate": aggregate}))


if __name__ == "__main__":
    main()
