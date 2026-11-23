#!/usr/bin/env python3
"""Suggest a NULLS LAST correction for a simple ascending SQLite ranking."""

import argparse
import re


EXTREMUM = re.compile(
    r"\b(?:lowest|smallest|fewest|shortest|earliest|slowest|fastest|minimum|cheapest|youngest|oldest|"
    r"first(?!\s+name)|(?<!at\s)least)\b", re.IGNORECASE,
)
MISSING = re.compile(r"\b(?:null|missing|unknown)\b", re.IGNORECASE)
IDENTIFIER = r'(?:[a-z_]\w*|"(?:""|[^"\n])+"|\[[^\]\n]+\]|\x60[^\x60\n]+\x60)'
ORDER_LIMIT = re.compile(
    rf"\bORDER\s+BY\s+(?:{IDENTIFIER}\s*\.\s*)?{IDENTIFIER}(?:\s+ASC\b)?"
    r"(?P<limit>\s+LIMIT\s+[1-9]\d*\s*;?\s*)\Z",
    re.IGNORECASE,
)


def suggest(question: str, sql: str) -> str | None:
    """Return a query to check when the task calls for a minimum recorded value."""
    if not EXTREMUM.search(question) or MISSING.search(question):
        return None
    match = ORDER_LIMIT.search(sql)
    if match and re.match(r"\s*(?:SELECT|WITH)\b", sql, re.IGNORECASE):
        return sql[:match.start("limit")] + " NULLS LAST" + match["limit"]
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--question", required=True)
    parser.add_argument("--sql", required=True)
    args = parser.parse_args()
    if candidate := suggest(args.question, args.sql):
        print(candidate)


if __name__ == "__main__":
    main()
