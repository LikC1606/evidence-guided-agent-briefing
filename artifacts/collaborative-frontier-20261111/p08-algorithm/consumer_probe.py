"""Narrow consumer-literal extraction; it does not verify arbitrary JOIN semantics."""
import argparse
import hashlib
import json
from pathlib import Path
import re

IDENT = r"[A-Za-z_][A-Za-z_0-9]*"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    data = json.loads(args.input.read_text())
    pair = data["pair"]
    sql = data["consumer_receipt"]["action"]["content"]
    aliases = {}
    for match in re.finditer(rf"\b(?:FROM|JOIN)\s+({IDENT})\s+(?:AS\s+)?({IDENT})\b", sql, re.I):
        if match[2].upper() not in {"WHERE", "JOIN", "ON", "GROUP", "ORDER"}:
            aliases[match[2].lower()] = match[1]
    requirements = []
    for match in re.finditer(rf"\b({IDENT})\.({IDENT})\s*=\s*'((?:[^']|'')*)'", sql):
        if match[1].lower() in aliases:
            requirements.append({"table": aliases[match[1].lower()], "column": match[2],
                                 "literal": match[3].replace("''", "'"), "quantifier": "observed_exists",
                                 "purpose": "Literal has been observed; not proof of dataset identity or full predicate correctness."})
    observation = pair["next_receipt"]["observation"]
    lines = observation.splitlines()
    public_values = []
    for i, line in enumerate(lines[:-1]):
        if line.strip() == "main_cat" and re.fullmatch(r"-+", lines[i + 1].strip()):
            public_values = [x.strip() for x in lines[i + 2:] if x.strip()]
            break
    actual = pair["next_receipt"]["action"]["content"]
    origin = re.search(rf"\bFROM\s+({IDENT})\b", actual, re.I).group(1)
    for requirement in requirements:
        supported = (requirement["table"].lower() == origin.lower()
                     and requirement["column"].lower() == "main_cat"
                     and requirement["literal"] in public_values)
        requirement["status"] = "witnessed_true" if supported else "open"
        requirement["evidence_id"] = pair["next_receipt"]["evidence_id"] if supported else None
    suggested = re.findall(r"SELECT\s+DISTINCT\s+[^;]+;", pair["advice_message"], re.I)
    result = {"scope": "One natural public q25 suggestion/observation/consumer sequence; no actor continuation.",
              "input_sha256": hashlib.sha256(args.input.read_bytes()).hexdigest(),
              "consumer_sql": sql, "automatic_literal_requirements": requirements,
              "observed_values": public_values, "full_category_enumeration": "open; filtered DISTINCT is incomplete",
              "unobserved_advice_queries": [x for x in suggested if re.search(r"FROM\s+fdbk_g1", x, re.I)],
              "residual_execution_status": "not executed; must validate current schema and decision relevance",
              "not_verified": ["verified/unverified code semantics", "active predicate", "ONLY all reviews condition", "product rather than review count", "JOIN relation correctness"],
              "same_translator_completion_table_baseline": "identical result; no algorithm or cost advantage measured",
              "new_model_calls": 0, "new_sql_calls": 0}
    assert len(requirements) == 1 and requirements[0]["status"] == "witnessed_true"
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"consumer_literal_requirements": len(requirements), "witnessed": 1,
                      "full_category_enumeration_complete": False}))


if __name__ == "__main__":
    main()
