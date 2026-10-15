#!/usr/bin/env python3
"""Audit existing source tables, without generating summaries or querying models."""
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "artifacts/idea-dataset-search-20261009"
TABLE_PATTERN = re.compile(r"(?m)(?:^\|[^\n]+\|[ \t]*\n){3,}")


def span(text, quote):
    start = text.index(quote)
    return {"character_span": [start, start + len(quote)], "quote": quote}


def numbers(text):
    return re.findall(r"(?<!\w)\d+(?:,\d{3})*(?:\.\d+)?(?!\w)", text)


def main():
    audit = json.loads((BASE / "policy-sample-audit.json").read_text())
    document_ids = sorted({doc for task in audit["records"]
                           if task["task_id"] in {"task_098", "task_099"}
                           for doc in task["required_documents"]})
    records = []
    for document_id in document_ids:
        path = BASE / (document_id + ".json")
        content = json.loads(path.read_text())["content"]
        blocks = list(TABLE_PATTERN.finditer(content))
        prose = TABLE_PATTERN.sub("", content)
        for block in blocks:
            if not re.search(r"tenure|account age|referrer eligibility", block.group(), re.I):
                continue
            rows = []
            for line in block.group().splitlines()[2:]:
                cells = [cell.strip() for cell in line.strip("|").split("|")]
                if len(cells) != 2:
                    continue
                values = numbers(cells[1])
                if not values:
                    continue
                candidates = [line for line in prose.splitlines() if all(value in numbers(line) for value in values)]
                rows.append({"label": cells[0], "value": cells[1], "numeric_literals": values,
                             "table_row_evidence": span(content, line),
                             "same_numeric_literals_in_prose": [span(content, candidate) for candidate in candidates],
                             "semantic_binding_validated_by_numeric_match": False})
            tenure_lines = [line for line in prose.splitlines()
                            if "checking" in line.casefold()
                            and re.search(r"day|duration|threshold", line, re.I)]
            assert tenure_lines, document_id
            tenure_rows = [row for row in rows if re.search(r"tenure|account age|referrer eligibility", row["label"], re.I)]
            assert len(tenure_rows) == 1
            assert any(all(value in numbers(line) for value in tenure_rows[0]["numeric_literals"]) for line in tenure_lines)
            oldest_lines = [line for line in tenure_lines if re.search(r"first|oldest|earliest", line, re.I)]
            records.append({"document_id": document_id, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                            "table_evidence": {"character_span": [block.start(), block.end()], "quote": block.group()},
                            "source_table_is_existing_material": True,
                            "table_numeric_rows": rows,
                            "tenure_numeric_value_also_in_checking_relationship_prose": True,
                            "tenure_prose_evidence": [span(content, line) for line in tenure_lines],
                            "earliest_account_anchor_explicit_in_same_document_prose": bool(oldest_lines),
                            "table_explicitly_names_checking_relationship": "checking" in block.group().casefold(),
                            "table_explicitly_names_earliest_account_anchor": bool(re.search(r"first|oldest|earliest", block.group(), re.I)),
                            "table_is_complete_policy_summary": False})
    assert len(records) == 7
    general = json.loads((BASE / "doc_bank_accounts_bank_accounts_(general)_047.json").read_text())["content"]
    global_quote = "This threshold is calculated from when you first became a Rho-Bank checking customer—specifically, the date your earliest checking account was opened."
    result = {"study_type": "source_material_representation_audit_not_agent_experiment",
              "scope": "all tenure-bearing Markdown tables in the required documents of audited tasks 098 and 099",
              "documents_in_scope": len(document_ids), "tenure_tables": len(records),
              "table_numeric_rows": sum(len(record["table_numeric_rows"]) for record in records),
              "table_numeric_rows_with_matching_literals_elsewhere_in_same_document": sum(bool(row["same_numeric_literals_in_prose"]) for record in records for row in record["table_numeric_rows"]),
              "tenure_values_also_in_checking_relationship_prose": sum(record["tenure_numeric_value_also_in_checking_relationship_prose"] for record in records),
              "tables_explicitly_naming_checking_relationship": sum(record["table_explicitly_names_checking_relationship"] for record in records),
              "tables_explicitly_naming_earliest_account_anchor": sum(record["table_explicitly_names_earliest_account_anchor"] for record in records),
              "documents_with_earliest_account_anchor_explicit_in_own_prose": sum(record["earliest_account_anchor_explicit_in_same_document_prose"] for record in records),
              "shared_policy_anchor_evidence": {"document_id": "doc_bank_accounts_bank_accounts_(general)_047", **span(general, global_quote)},
              "findings": "Existing table cells retain numeric literals but leave the checking-relationship and earliest-account interpretation to surrounding or shared policy text.",
              "limitations": ["Selected tasks, not a random sample of the 698-document corpus.",
                              "Tables are components embedded in source documents, not naturally generated complete policy summaries.",
                              "Matching numbers does not establish semantic fidelity or correct qualification.",
                              "No evidence that a model-generated summary would omit these relationships.",
                              "No model behavior, success effect, or independent task count inferred from these seven tables."],
              "model_requests": 0, "method_effect": None, "records": records}
    output = BASE / "source-table-binding-audit.json"
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({key: result[key] for key in ("documents_in_scope", "tenure_tables", "table_numeric_rows", "table_numeric_rows_with_matching_literals_elsewhere_in_same_document", "tenure_values_also_in_checking_relationship_prose", "tables_explicitly_naming_checking_relationship", "tables_explicitly_naming_earliest_account_anchor", "documents_with_earliest_account_anchor_explicit_in_own_prose", "model_requests", "method_effect")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
