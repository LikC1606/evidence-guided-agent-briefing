#!/usr/bin/env python3
"""Render SQLite schema and column documentation in a single listing."""

from __future__ import annotations

import argparse
from collections import defaultdict
from contextlib import closing
import csv
import io
import json
from pathlib import Path
import re
import sqlite3


def identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def comparable(text: str) -> str:
    return re.sub(r"[\W_]+", "", text.casefold())


def column_docs(folder: Path | None) -> dict:
    tables = {}
    for path in sorted(folder.glob("*.csv")) if folder else ():
        raw = path.read_bytes()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("latin-1")
        columns = {}
        for row in csv.DictReader(io.StringIO(text)):
            column = (row.get("original_column_name") or "").strip()
            if column:
                columns[column.casefold()] = (column, [
                    " ".join((row.get(key) or "").split())
                    for key in ("column_name", "column_description", "data_format", "value_description")
                ])
        tables[path.stem.casefold()] = columns
    return tables


def notes(column: str, declared_type: str, fragments: list[str]) -> str:
    unique = {comparable(column), comparable(declared_type), ""}
    kept = []
    for fragment in fragments:
        key = comparable(fragment)
        if key not in unique:
            kept.append(fragment)
            unique.add(key)
    return " | ".join(kept)


def column_list(columns: list[str]) -> str:
    return "(" + ", ".join(map(identifier, columns)) + ")"


def read_schema(db: Path, docs: Path | None) -> tuple[str, str]:
    described = column_docs(docs)
    blocks, unplaced = [], []
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("PRAGMA query_only=ON")
        tables = conn.execute("""
            SELECT name, type FROM sqlite_schema
            WHERE type IN ('table', 'view') AND name NOT GLOB 'sqlite_*' AND sql IS NOT NULL
            ORDER BY name
        """).fetchall()
        for table, kind in tables:
            lines = [f"{kind.upper()} {identifier(table)}"]
            documented = described.pop(table.casefold(), {})
            columns = conn.execute(
                'SELECT name, type, "notnull", pk FROM pragma_table_xinfo(?) ORDER BY cid',
                (table,),
            ).fetchall()
            primary_key = sorted((pk, column) for column, _, _, pk in columns if pk)
            for column, declared_type, required, pk in columns:
                _, fragments = documented.pop(column.casefold(), (column, []))
                line = identifier(column)
                if declared_type:
                    line += f" {declared_type}"
                if required:
                    line += " NOT NULL"
                if pk and len(primary_key) == 1:
                    line += " PRIMARY KEY"
                annotation = notes(column, declared_type, fragments)
                if annotation:
                    line += " | " + annotation
                lines.append(line)
            if len(primary_key) > 1:
                lines.append("PRIMARY KEY " + column_list([column for _, column in primary_key]))
            for name, in conn.execute(
                """SELECT name FROM pragma_index_list(?)
                WHERE "unique" = 1 AND origin != 'pk' AND partial = 0 ORDER BY name""",
                (table,),
            ):
                members = [col for col, in conn.execute(
                    "SELECT name FROM pragma_index_info(?) ORDER BY seqno", (name,)
                )]
                if members and all(col is not None for col in members):
                    lines.append("UNIQUE " + column_list(members))
            foreign = defaultdict(list)
            for key, target, source, target_col in conn.execute(
                'SELECT id, "table", "from", "to" FROM pragma_foreign_key_list(?) ORDER BY id, seq',
                (table,),
            ):
                foreign[key].append((target, source, target_col))
            for entries in foreign.values():
                target, sources, targets = zip(*entries, strict=True)
                relation = "FOREIGN KEY " + column_list(sources) + " REFERENCES " + identifier(target[0])
                if all(col is not None for col in targets):
                    relation += column_list(targets)
                lines.append(relation)
            blocks.append("\n".join(lines))
            if documented:
                unplaced.append((table, documented))
    unplaced.extend(described.items())
    extra = []
    for table, columns in unplaced:
        lines = [f"{column} | {note}" for column, fragments in columns.values()
                 if (note := notes(column, "", fragments))]
        if lines:
            extra.append("\n".join([table, *lines]))
    return "\n\n".join(blocks), "\n\n".join(extra)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--db", type=Path)
    source.add_argument("--db-root", type=Path)
    parser.add_argument("--docs", type=Path, help="Directory of optional column description CSV files")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.db:
        schema, extra = read_schema(args.db, args.docs)
        print(schema)
        if extra:
            print("\nAdditional column documentation\n" + extra)
        return
    if args.out is None:
        parser.error("--db-root requires --out")
    schemas = {}
    for db in sorted(args.db_root.glob("*/*.sqlite")):
        schema, extra = read_schema(db, db.parent / "database_description")
        schemas[db.stem] = {"ddl": schema, "descriptions": extra}
        print(f"{db.stem} rendered with {len(schema) + len(extra)} characters", flush=True)
    if not schemas:
        raise ValueError(f"No SQLite databases found below {args.db_root}")
    args.out.write_text(json.dumps(schemas, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
