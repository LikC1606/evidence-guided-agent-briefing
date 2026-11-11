"""Public development-log projection and lexical pairing audit, without outcome labels."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re


def norm(sql):
    # Lexical convenience only: never used to label semantic equivalence.
    return re.sub(r"\s+", " ", sql.strip().rstrip(";")).casefold()


def sql_snippets(message):
    """Extract terminated/inline SQL. Untyped prose plans remain in the cohort."""
    snippets, pos = [], 0
    pattern = re.compile(r"\bSELECT\s+|\bPRAGMA\s+|\bWITH\s+[A-Za-z_]\w*\s+AS\s*\(", re.I)
    while (match := pattern.search(message, pos)) is not None:
        start = match.start()
        pragma = re.match(r"(?is)PRAGMA\s+[A-Za-z_]\w*\s*\([^)]*\)", message[start:])
        if pragma:
            snippets.append(pragma[0])
            pos = start + pragma.end()
            continue
        i, quote, depth = match.end(), None, int(message[match.start():match.end()].rstrip().endswith("("))
        while i < len(message):
            char = message[i]
            if quote:
                if char == quote:
                    if i + 1 < len(message) and message[i + 1] == quote:
                        i += 1
                    else:
                        quote = None
            elif char in "'\"":
                quote = char
            elif char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
            elif char == ";":
                i += 1
                break
            elif char == "`" or (char == "\n" and depth == 0):
                break
            i += 1
        value = message[start:i].strip()
        # An unterminated prose sentence isn't silently treated as executable SQL.
        if value and re.match(r"(?is)^(select|pragma|with)\s", value):
            snippets.append(value)
        pos = max(i + 1, match.end())
    return snippets


def table_names(sql):
    return sorted(set(re.findall(r"\b(?:FROM|JOIN)\s+([A-Za-z_][A-Za-z_0-9]*)", sql, re.I)))


def projection(receipt):
    if receipt is None:
        return None
    return {key: receipt.get(key) for key in
            ("evidence_id", "action", "observation", "outcome", "error_kind", "schema", "knowledge")}


def audit(public):
    classifications = Counter()
    table_sets, stages, sequence_errors = set(), Counter(), []
    rows = []
    for item in public["pairs"]:
        message, receipt = item["advice_message"], item["next_receipt"]
        snippets = sql_snippets(message)
        actual = (receipt or {}).get("action") or {}
        sql = str(actual.get("content", "")) if actual.get("action") == "QUERY" else ""
        if not receipt:
            relation = "no_next_receipt"
        elif actual.get("action") != "QUERY":
            relation = "next_action_not_query"
        elif not snippets:
            relation = "prose_plan_no_explicit_sql"
        elif any(norm(s) == norm(sql) for s in snippets):
            relation = "lexically_matches_one_suggested_sql"
        else:
            relation = "different_sql_requires_semantic_review"
        classifications[relation] += 1
        stages[item["stage"]] += 1
        tables = table_names(sql)
        table_sets.update(tables)
        rows.append({"pair_id": item["pair_id"], "lexical_class": relation,
                     "suggested_sql": snippets, "actual_sql": sql, "actual_tables": tables,
                     "outcome": (receipt or {}).get("outcome"),
                     "empty_marker": "(no results)" in (receipt or {}).get("observation", "").lower(),
                     "receipt_id": (receipt or {}).get("evidence_id")})
    return {"scope": "Lexical index of all consultation/next-receipt pairs in one exposed development freeze; no semantic error or efficacy rate.",
            "input_scope": public["scope"], "source_files": len(public["source_manifest"]),
            "consultation_pairs": len(rows), "stages": dict(stages),
            "delivered_new_advice_pairs": sum(item.get("actor_delivery_new") is True for item in public["pairs"]),
            "reply_status_counts": dict(Counter(item.get("reply_status") for item in public["pairs"])),
            "lexical_counts": dict(classifications), "actual_sql_tables": sorted(table_sets),
            "outcome_labels_used": False, "rows": rows}


def extract(index_path):
    index = json.loads(index_path.read_text())
    sources, pairs = [], []
    for source in index["ordered_fixes"]:
        path = Path(source["path"])
        blob = path.read_bytes()
        digest = hashlib.sha256(blob).hexdigest()
        if digest != source["sha256"]:
            raise ValueError("Frozen source changed: " + path.name)
        data = json.loads(blob)
        sources.append({"file": path.name, "sha256": digest,
                        "question_index": data["question_index"]})
        receipts = data["receipts"]
        for number, consultation in enumerate(data["consultations"]):
            count = consultation["receipt_count"]
            following = receipts[count] if count < len(receipts) else None
            pairs.append({"pair_id": f"q{data['question_index']:02d}-c{number}",
                          "question_index": data["question_index"], "stage": data["stage"],
                          "task": data["prompt"], "consultation_index": number,
                          "receipt_count_at_delivery": count,
                          "actor_delivery_new": consultation.get("actor_delivery_new"),
                          "reply_status": consultation.get("reply", {}).get("status"),
                          "advice_message": consultation.get("reply", {}).get("message", ""),
                          "next_receipt": projection(following)})
    return {"scope": "Public task/advice/next executed action and receipt only, including displayed dataset values and submitted answers. No hidden answer, grading label, task-success outcome, billing or private model configuration. One previously exposed development run.",
            "pairing": "consultation.receipt_count is the number of receipts already observed; next_receipt = receipts[receipt_count] (zero-based). No claim that the advice caused that action.",
            "source_manifest": sources, "pairs": pairs}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--index", type=Path)
    parser.add_argument("--public-input", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--extract-output", type=Path)
    args = parser.parse_args()
    if bool(args.index) == bool(args.public_input):
        parser.error("Choose exactly one of --index and --public-input")
    public = extract(args.index) if args.index else json.loads(args.public_input.read_text())
    if args.extract_output:
        args.extract_output.write_text(json.dumps(public, ensure_ascii=False, indent=2) + "\n")
    result = audit(public)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: result[k] for k in ("source_files", "consultation_pairs", "lexical_counts", "actual_sql_tables")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
