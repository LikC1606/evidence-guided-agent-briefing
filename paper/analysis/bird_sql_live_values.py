#!/usr/bin/env python3
"""Find question literals in the stored text of an authorized SQLite database."""

from __future__ import annotations

import argparse
from collections import defaultdict
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
from time import perf_counter


WORDS = re.compile(r"\w+(?:[’'./-]\w+)*")
QUOTED = re.compile(r'''(?<!\w)'([^'\n]+)'(?!\w)|"([^"\n]+)"|‘([^’\n]+)’|“([^”\n]+)”''')
IDENTIFIER = r'(?:[A-Za-z_]\w*|"[^"\n]+"|\[[^\]\n]+\]|\x60[^\x60\n]+\x60)'
PREDICATE = re.compile(
    rf"(?<![\w.])(?:(?P<table>{IDENTIFIER})\s*\.\s*)?(?P<column>{IDENTIFIER})"
    r"""\s*(?:[!<>]?=|<>|\bLIKE\b)\s*(?P<literal>'(?:''|[^'\n])+'|"[^"\n]+"|[\w+-]+)""",
    re.IGNORECASE,
)
STOP = frozenset("a an the on for in to at by as and or of from with is are was were be list show give what which who where how many name names find all count number".split())
MATCH_LIMIT = 12


def terms(question: str, evidence: str) -> tuple[dict, dict, dict]:
    """Collect exact spans and column references in the supplied evidence."""
    found = {}
    spans = defaultdict(list)
    tokens = list(WORDS.finditer(question))
    for i, start in enumerate(tokens):
        if start.group().lower() in STOP:
            continue
        for end in tokens[i:i + 6]:
            if end.group().lower() in STOP:
                continue
            phrase = question[start.start():end.end()]
            if 3 <= len(phrase) <= 100 and any(char.isalpha() for char in phrase):
                key = phrase.lower()
                found[key] = False
                spans[key].append((start.start(), end.end(), phrase))
    for source in (question, evidence):
        for match in QUOTED.finditer(source):
            value = next(part for part in match.groups() if part is not None).strip()
            if 1 <= len(value) <= 100:
                found[value.lower()] = True
    columns = defaultdict(set)
    for match in PREDICATE.finditer(evidence):
        literal = match["literal"]
        value = literal[1:-1].replace("''", "'") if literal.startswith(("'", '"')) else literal
        if 1 <= len(value) <= 100:
            key = value.lower()
            found[key] = found.get(key, False) or literal.startswith(("'", '"'))
            table = (match["table"] or "").strip('[]"\x60').lower()
            column = match["column"].strip('[]"\x60').lower()
            columns[key].add((table, column))
    return found, spans, columns


def identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def find_values(path: Path, candidates: set[str]) -> tuple[dict, int]:
    if not candidates:
        return {}, 0
    sql_queries = 0
    matches = defaultdict(list)
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("PRAGMA query_only=ON")
        columns = conn.execute("""
            SELECT s.name, p.name, p.type
            FROM sqlite_schema AS s CROSS JOIN pragma_table_xinfo(s.name) AS p
            WHERE s.type = 'table' AND s.name NOT GLOB 'sqlite_*' AND p.hidden = 0
            ORDER BY s.name, p.cid
        """).fetchall()
        sql_queries += 1
        keys = sorted(candidates)
        size = conn.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER)
        for table, column, declared_type in columns:
            if declared_type and not re.search(r"(?i)CHAR|TEXT|CLOB|DATE|TIME", declared_type):
                continue
            field = identifier(column)
            for start in range(0, len(keys), size):
                block = keys[start:start + size]
                placeholders = ",".join("?" for _ in block)
                query = (f"SELECT DISTINCT {field} COLLATE BINARY FROM {identifier(table)} "
                         f"WHERE typeof({field}) = 'text' AND {field} COLLATE NOCASE IN ({placeholders})")
                sql_queries += 1
                for (value,) in conn.execute(query, block):
                    matches[value.lower()].append((table, column, value))
    return matches, sql_queries


def prompt(search: tuple[dict, dict, dict], matches: dict) -> dict:
    candidates, spans, columns = search
    observed = {}
    for key in candidates:
        found = matches.get(key, ())
        named = columns.get(key, ())
        anchored = [
            (table, column, value) for table, column, value in found
            if (table.lower(), column.lower()) in named or ("", column.lower()) in named
        ]
        if anchored:
            observed[key] = anchored, True
        elif key in spans or candidates[key]:
            if not candidates[key] and len(WORDS.findall(key)) == 1:
                spellings = {phrase for _, _, phrase in spans[key]}
                if all(phrase.islower() for phrase in spellings):
                    found = [(table, column, value) for table, column, value in found
                             if "name" not in column.casefold() or value in spellings]
            if found:
                observed[key] = found, False
    phrases = [(start, end) for key in observed for start, end, _ in spans.get(key, ())]
    records = []
    for key, (found, anchored) in observed.items():
        if not anchored and not candidates[key] and all(
            any(left <= start and end <= right and (left, right) != (start, end)
                for left, right in phrases)
            for start, end, _ in spans[key]
        ):
            continue
        records.extend((-anchored, -candidates[key], -len(key), table, column, value)
                       for table, column, value in found)
    rows = []
    for anchored, _, _, table, column, value in sorted(records)[:MATCH_LIMIT]:
        row = {"table": table, "column": column, "value": value}
        if anchored:
            row["column_named_in_evidence"] = True
        rows.append(row)
    return {"matches": rows, "text": "\n".join(json.dumps(row, ensure_ascii=False) for row in rows)}


def prepare(tasks_path: Path, db_root: Path, out: Path) -> None:
    tasks_by_db = defaultdict(dict)
    for item in json.loads(tasks_path.read_text(encoding="utf-8")):
        tasks_by_db[item["db_id"]][str(item["question_id"])] = terms(item["question"], item["evidence"])
    prompts = {}
    by_database = {}
    for db_id, questions in sorted(tasks_by_db.items()):
        candidates = set().union(*(search[0] for search in questions.values()))
        start = perf_counter()
        matches, queries = find_values(db_root / db_id / f"{db_id}.sqlite", candidates)
        found = {qid: prompt(search, matches) for qid, search in questions.items()}
        prompts.update(found)
        covered = sum(bool(row["matches"]) for row in found.values())
        by_database[db_id] = {"matched_questions": covered, "questions": len(questions),
                              "read_queries": queries, "seconds": perf_counter() - start}
        print(f"{db_id}: {covered}/{len(questions)} questions with stored value matches", flush=True)
    out.write_text(json.dumps({"prompts": prompts, "preprocessing": by_database}, indent=2,
                              ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--db", type=Path)
    source.add_argument("--tasks", type=Path)
    parser.add_argument("--question")
    parser.add_argument("--evidence", default="")
    parser.add_argument("--db-root", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.db:
        if args.question is None:
            parser.error("--db requires --question")
        search = terms(args.question, args.evidence)
        matches, _ = find_values(args.db, set(search[0]))
        print(prompt(search, matches)["text"])
    else:
        if args.db_root is None or args.out is None:
            parser.error("--tasks requires --db-root and --out")
        prepare(args.tasks, args.db_root, args.out)


if __name__ == "__main__":
    main()
