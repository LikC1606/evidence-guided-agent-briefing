"""Search feedback for subsequent runs; leaves the frozen baseline unchanged."""
import audit_tau_policy_retrieval_gap as retrieval


def excerpt(text, query, limit):
    lower = text.casefold()
    start = 0
    for term in retrieval.normalized(query).split():
        if len(term) > 2 and lower.find(term) >= 0:
            start = max(0, lower.find(term) - 150)
            break
    return text[start:start + limit]


def search(query, documents, index, k=5, excerpt_chars=650):
    if not isinstance(query, str) or not retrieval.normalized(query):
        return {"tool": "search", "status": "invalid_query", "results": []}
    if type(k) is not int or not 1 <= k <= 5:
        return {"tool": "search", "status": "invalid_k", "requested_k": k,
                "allowed_k": {"minimum": 1, "maximum": 5}, "results": []}
    ranked = retrieval.rank(query, documents, index, "title_content_normalized")
    positive = [r for r in ranked if r["score"] > 0]
    by_id = {d["id"]: d for d in documents}
    results = []
    for hit in positive[:k]:
        document = by_id[hit["document_id"]]
        results.append({"document_id": document["id"], "title": document["title"],
                        "score": hit["score"], "excerpt": excerpt(document["content"], query, excerpt_chars),
                        "excerpt_truncated": len(document["content"]) > excerpt_chars})
    return {"tool": "search", "status": "matches" if results else "no_matches",
            "requested_k": k, "returned_k": len(results),
            "positive_score_documents": len(positive), "results": results}
