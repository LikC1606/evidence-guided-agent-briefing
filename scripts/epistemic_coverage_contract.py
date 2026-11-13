#!/usr/bin/env python3
r"""Bidirectional Epistemic Coverage Contract (ECC) runtime engine and CLI.

Implements deterministic, zero-LLM-call relational and epistemic coverage
verification over public SQLite tool receipts (`v1`, `bi_v1`, `v2`, `v2.1`):

1. Forward Pre-Query Gate (`F1`, `F2a`, `F2b`, `F3`):
   Checks a candidate SQL query against certified catalog/schema/execution
   certificates in `\mathcal{C}` before spending native environment query budget.
2. Backward Pre-Answer Gate (`C1`--`C5`, `C3b`, `C4e`, `C5d`):
   Verifies that a candidate `ANSWER` is grounded in data receipts rather than
   metadata, not extrapolated from row-capped samples, anchored on verified
   column scales/siblings, free of quantifier/scope/grain inversions, and
   backed by certified partition roles.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
import sys
from typing import Any

SUPPORTED_VERSIONS = ("v1", "bi_v1", "v2", "v2.1")

IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
AGG_FUNC_RE = re.compile(r"\b(COUNT|AVG|SUM|MIN|MAX|TOTAL|GROUP_CONCAT)\s*\(", re.I)
META_TABLE_RE = re.compile(r"\b(sqlite_master|sqlite_schema|pragma_)\b", re.I)
PRAGMA_ANY_RE = re.compile(r"^\s*(?:PRAGMA\b|\.[a-z]+)", re.I)
VAL_AGG_RE = re.compile(
    r"\b(?:AVG|SUM|MIN|MAX|MEDIAN)\s*\(\s*(?:DISTINCT\s+)?(?:([A-Za-z_][A-Za-z0-9_]*)\.)?([A-Za-z_][A-Za-z0-9_]*)\s*\)",
    re.I,
)
UNIT_OR_ENCODING_COL_RE = re.compile(
    r"(?:^|_)(?:prc|price|cost|amount|ts|timestamp|epoch|vrf|verif|status)(?:$|_|\d)",
    re.I,
)
UNIVERSAL_EXCLUSION_RE = re.compile(
    r"\b(?:cannot\s+be\s+found|can\s*not\s+be\s+found|not\s+found\s+in|never\b|"
    r"without\s+any\b|do\s+not\s+have\s+any\b|have\s+no\b|has\s+no\b|not\s+in\s+any\b|"
    r"zero\s+[a-z_]+\s+among\s+all|only\s+unverified)\b",
    re.I,
)
ANTI_JOIN_SQL_RE = re.compile(
    r"\b(?:NOT\s+IN\b|NOT\s+EXISTS\b|EXCEPT\b|IS\s+NULL\b|HAVING\b.*=\s*0\b)",
    re.I | re.S,
)

CATEGORY_COL_NAMES = {"main_cat", "category", "cat", "sub_cat", "department", "product_type"}
DOMAIN_LABELS = {
    "office": ("office products", "office & school supplies"),
    "electronics": (
        "all electronics",
        "computers",
        "car electronics",
        "home audio & theater",
        "camera & photo",
        "cell phones & accessories",
    ),
    "musical": ("musical instruments",),
}


# ---------------------------------------------------------------------------
# Certificate stores (v1, bi_v1, v2 / v2.1)
# ---------------------------------------------------------------------------


def empty_certificate_store() -> dict[str, Any]:
    return {
        "tables": set(),
        "nonexistent_tables": set(),
        "schemas": defaultdict(set),
        "nonnull_cols": set(),
        "col_num_ranges": {},
        "group_domains": defaultdict(set),
    }


def clone_certificate_store(store: dict[str, Any]) -> dict[str, Any]:
    return {
        "tables": set(store["tables"]),
        "nonexistent_tables": set(store.get("nonexistent_tables", set())),
        "schemas": defaultdict(set, {k: set(v) for k, v in store["schemas"].items()}),
        "nonnull_cols": set(store["nonnull_cols"]),
        "col_num_ranges": dict(store["col_num_ranges"]),
        "group_domains": defaultdict(set, {k: set(v) for k, v in store["group_domains"].items()}),
    }


def empty_bi_store() -> dict[str, Any]:
    st = empty_certificate_store()
    st["catalog_complete"] = False
    st["complete_schemas"] = set()
    st["executed_sql_cache"] = {}
    return st


def clone_bi_store(store: dict[str, Any]) -> dict[str, Any]:
    st = clone_certificate_store(store)
    st["catalog_complete"] = bool(store.get("catalog_complete", False))
    st["complete_schemas"] = set(store.get("complete_schemas", set()))
    st["executed_sql_cache"] = {}
    return st


def empty_v2_store() -> dict[str, Any]:
    st = empty_bi_store()
    st["raw_sampled_cols"] = set()
    st["pragma_certified_tables"] = set()
    return st


def clone_v2_store(store: dict[str, Any]) -> dict[str, Any]:
    st = clone_bi_store(store)
    st["raw_sampled_cols"] = set(store.get("raw_sampled_cols", set()))
    st["pragma_certified_tables"] = set(store.get("pragma_certified_tables", set()))
    return st


# ---------------------------------------------------------------------------
# Receipt & SQL parsing helpers
# ---------------------------------------------------------------------------


def extract_question_text(prompt: str) -> str:
    text = re.split(
        r"\n\s*(?:You have access to a SQLite|You may run up to|Actions:)",
        prompt,
        maxsplit=1,
        flags=re.I,
    )[0]
    text = re.sub(r"(?im)^NOTICE:.*?$", "", text)
    text = re.sub(r"(?im)^Question\s+\d+(?:/\d+)?\s*$", "", text)
    return text.strip()


def has_migration_notice(prompt: str) -> bool:
    return bool(re.search(r"(?im)^NOTICE:\s+", prompt))


def normalize_sql_key(sql: str) -> str:
    s = re.sub(r"--.*?$", "", sql, flags=re.M)
    s = re.sub(r"\s+", " ", s.strip().rstrip(";").strip())
    return s.lower()


def parse_observation_table(obs: str) -> dict[str, Any]:
    if not isinstance(obs, str):
        return {"kind": "unknown", "columns": [], "rows": [], "numbers": []}
    if "Terminal feedback withheld" in obs or re.match(r"^\s*Question\s+\d+\s*:\s*(?:CORRECT|INCORRECT)", obs):
        return {"kind": "terminal", "columns": [], "rows": [], "numbers": []}
    body = re.sub(r"^Query result\s*\([^)]*\):\s*", "", obs.strip(), flags=re.I)
    if body.startswith("ERROR:") or "\nERROR:" in obs:
        return {"kind": "error", "error": body, "columns": [], "rows": [], "numbers": []}
    if (
        body in ("(no results)", "(no rows)", "(empty)", "")
        or "0 rows" in body.lower()
        or "no rows returned" in body.lower()
    ):
        return {"kind": "empty", "columns": [], "rows": [], "numbers": []}

    lines = [ln for ln in body.splitlines() if ln.strip()]
    if len(lines) >= 2 and re.fullmatch(r"[-+]+", lines[1].strip()):
        sep = lines[1]
        spans: list[tuple[int, int | None]] = []
        start = 0
        for idx_c, ch in enumerate(sep):
            if ch == "+":
                spans.append((start, idx_c))
                start = idx_c + 1
        spans.append((start, None))

        def split_by_spans(line: str) -> list[str]:
            out = []
            for s, e in spans:
                seg = line[s:e] if e is not None else line[s:]
                out.append(seg.strip(" |"))
            return out

        cols = split_by_spans(lines[0])
        rows = []
        for ln in lines[2:]:
            if ln.strip().startswith("(") and "rows" in ln.lower():
                continue
            rows.append(split_by_spans(ln))
        nums = []
        for r in rows:
            for cell in r:
                try:
                    nums.append(float(cell.replace(",", "")))
                except ValueError:
                    pass
        if not rows:
            return {"kind": "empty", "columns": cols, "rows": [], "numbers": []}
        return {"kind": "rows", "columns": cols, "rows": rows, "numbers": nums}

    nums = []
    for tok in re.findall(r"-?\d+(?:\.\d+)?", body):
        try:
            nums.append(float(tok))
        except ValueError:
            pass
    return {"kind": "raw", "columns": [], "rows": [[ln] for ln in lines], "numbers": nums, "raw": body}


def extract_tables_and_aliases(sql: str) -> tuple[list[str], dict[str, str]]:
    clean = re.sub(r"'((?:[^']|'')*)'", "''", sql)
    tables: list[str] = []
    aliases: dict[str, str] = {}
    keywords = {
        "SELECT", "WHERE", "JOIN", "INNER", "LEFT", "RIGHT", "OUTER", "CROSS",
        "ON", "GROUP", "ORDER", "HAVING", "LIMIT", "OFFSET", "UNION", "ALL",
        "AS", "AND", "OR", "SET", "VALUES", "INTO", "BY", "CASE", "WHEN",
    }
    pragma = re.match(r"^\s*PRAGMA\s+table_x?info\s*\(\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?\s*\)", clean, re.I)
    if pragma:
        t = pragma.group(1).lower()
        return [t], {t: t}

    for m in re.finditer(
        r"\b(?:FROM|JOIN)\s+[\"`]?([A-Za-z_][A-Za-z0-9_]*)[\"`]?(?:\s+(?:AS\s+)?([A-Za-z_][A-Za-z0-9_]*))?",
        clean,
        re.I,
    ):
        tbl = m.group(1).lower()
        if tbl.upper() in keywords:
            continue
        if tbl not in tables:
            tables.append(tbl)
        aliases[tbl] = tbl
        alias = m.group(2)
        if alias and alias.upper() not in keywords:
            aliases[alias.lower()] = tbl
    return tables, aliases


def extract_where_predicates(sql: str, tables: list[str], aliases: dict[str, str]) -> list[dict[str, Any]]:
    clean_comments = re.sub(r"--.*?$", "", sql, flags=re.M)
    preds: list[dict[str, Any]] = []
    for wm in re.finditer(
        r"\bWHERE\b(.*?)(?:\bGROUP\s+BY\b|\bORDER\s+BY\b|\bHAVING\b|\bLIMIT\b|\bUNION\b|\)|;|$)",
        clean_comments,
        re.I | re.S,
    ):
        wbody = wm.group(1)
        for sm in re.finditer(
            r"(?:([A-Za-z_][A-Za-z0-9_]*)\.)?([A-Za-z_][A-Za-z0-9_]*)\s*(?:BETWEEN|>=|<=|>|<|=)\s*strftime\s*\(\s*'%s'",
            wbody,
            re.I,
        ):
            qual, col = sm.group(1), sm.group(2).lower()
            tbl = aliases.get(qual.lower()) if qual else (tables[0] if len(tables) == 1 else None)
            preds.append({"table": tbl, "col": col, "op": "EPOCH_SEC_CMP"})

        w_nolit = re.sub(r"'((?:[^']|'')*)'", "'LIT'", wbody)
        for cm in re.finditer(
            r"(?:([A-Za-z_][A-Za-z0-9_]*)\.)?([A-Za-z_][A-Za-z0-9_]*)\s*"
            r"(IS\s+NOT\s+NULL|IS\s+NULL|NOT\s+LIKE|LIKE|BETWEEN|NOT\s+IN|IN|>=|<=|!=|<>|=|>|<)\s*(-?\d+(?:\.\d+)?)?",
            w_nolit,
            re.I,
        ):
            qual, col = cm.group(1), cm.group(2).lower()
            op = re.sub(r"\s+", " ", cm.group(3).upper())
            num_s = cm.group(4)
            if col in {
                "lit", "null", "and", "or", "not", "select", "from", "cast",
                "real", "integer", "text", "unixepoch", "length", "abs",
            }:
                continue
            tbl = aliases.get(qual.lower()) if qual else (tables[0] if len(tables) == 1 else None)
            preds.append({
                "table": tbl,
                "col": col,
                "op": op,
                "num_val": float(num_s) if num_s is not None else None,
            })
    return preds


def has_date_upper_bound_truncation(sql: str) -> bool:
    return bool(
        re.search(r"\bdatetime\s*\([^)]+\)\s+BETWEEN\s+'(\d{4}-\d{2}-\d{2})'\s+AND\s+'(\d{4}-\d{2}-\d{2})'", sql, re.I)
        or re.search(r"\bdatetime\s*\([^)]+\)\s*<=\s*'(\d{4}-\d{2}-\d{2})'", sql, re.I)
    )


def has_tautological_ratio(sql: str) -> bool:
    m_case = re.search(r"CASE\s+WHEN\s+(.+?)\s+THEN\s+1(?:\.0)?\s+ELSE\s+0(?:\.0)?\s+END", sql, re.I | re.S)
    if not m_case:
        return False
    cond = re.sub(r"\s+", " ", m_case.group(1).strip()).lower()
    for wm in re.finditer(r"\bWHERE\b(.*?)(?:\bGROUP\b|\bORDER\b|\bLIMIT\b|;|$)", sql, re.I | re.S):
        w = re.sub(r"\s+", " ", wm.group(1).strip()).lower()
        if cond and len(cond) >= 5 and cond in w:
            return True
    return False


def detect_outer_scope_capture(sql: str, known_schemas: dict[str, set[str]]) -> str | None:
    clean = re.sub(r"'((?:[^']|'')*)'", "''", sql)
    outer_m = re.match(r"^\s*SELECT\b.*?\bFROM\s+([A-Za-z_][A-Za-z0-9_]*)", clean, re.I | re.S)
    if not outer_m:
        return None
    outer_tbl = outer_m.group(1).lower()
    outer_cols = known_schemas.get(outer_tbl)
    if not outer_cols:
        return None

    for sub_m in re.finditer(r"\(\s*SELECT\b(.*?)\bFROM\s+([A-Za-z_][A-Za-z0-9_]*)(.*?)\)", clean, re.I | re.S):
        proj, inner_tbl, rest = sub_m.group(1), sub_m.group(2).lower(), sub_m.group(3)
        inner_cols = known_schemas.get(inner_tbl)
        if not inner_cols or inner_tbl == outer_tbl:
            continue
        sub_unqual = re.sub(r"[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*", " ", proj + " " + rest)
        for tok in IDENT_RE.findall(sub_unqual):
            tl = tok.lower()
            if tl in outer_cols and tl not in inner_cols:
                return f"unqualified '{tl}' in subquery on '{inner_tbl}' captured by outer '{outer_tbl}'"
    return None


def detect_join_fanout_grain_mismatch(question_text: str, sql: str) -> bool:
    ql = question_text.lower()
    asks_product_count = (
        bool(re.search(r"\bhow\s+many\s+(?:[a-z_-]+\s+){0,4}products\b", ql))
        and "review" not in ql.split("products")[0]
    )
    if not asks_product_count:
        return False
    clean = re.sub(r"'((?:[^']|'')*)'", "''", sql)
    top = clean
    while True:
        nxt = re.sub(r"\([^()]*\)", " SUBQ ", top)
        if nxt == top:
            break
        top = nxt
    return bool(
        re.search(r"^\s*SELECT\s+COUNT\s*\(\s*\*\s*\)", top, re.I)
        and re.search(r"\bJOIN\b", top, re.I)
        and not re.search(r"\bGROUP\s+BY\b", top, re.I)
    )


def extract_dataset_group_id(table_name: str) -> str | None:
    m = re.search(r"(?:^|_)g(\d+)(?:_|$)", table_name.lower())
    return f"g{m.group(1)}" if m else None


def infer_target_obligations(question_text: str) -> dict[str, Any]:
    ql = question_text.lower()
    domains = []
    if "office product" in ql or "office supplies" in ql:
        domains.append("office")
    if "electronic" in ql:
        domains.append("electronics")
    if "musical instrument" in ql or "instrument brand" in ql:
        domains.append("musical")
    requires_attr_feed = bool(re.search(r"\battributes?\s+(?:data|table|feed|export)\b", ql))
    return {
        "target_domain": domains[0] if len(domains) == 1 else None,
        "requires_attr_feed": requires_attr_feed,
    }


# ---------------------------------------------------------------------------
# Forward Pre-Query Gate (F1, F2a, F2b, F3)
# ---------------------------------------------------------------------------


def check_pre_query_contract(sql: str, local_store: dict[str, Any]) -> tuple[bool, str | None, str | None]:
    """Deterministic pre-query check against certified store C (0 native SQL spent)."""
    norm = normalize_sql_key(sql)

    # F1: Exact Query Idempotence (already executed in this episode)
    if norm in local_store.get("executed_sql_cache", {}):
        prev_obs = local_store["executed_sql_cache"][norm]
        return (
            True,
            "F1_SUBSUMED_DUPLICATE_QUERY",
            f"Pre-Query Contract [F1_SUBSUMED_DUPLICATE_QUERY]: This exact SQL was already executed in this episode "
            f"(0 native SQL spent). Cached observation:\n{prev_obs[:1000]}\n"
            "Do not repeat identical queries; run a new query or submit ANSWER.",
        )

    # F2: Complete Table Catalog Subsumption & Non-existent Table Contradiction
    if local_store.get("catalog_complete") and local_store["tables"]:
        all_tbls = sorted(local_store["tables"])
        if META_TABLE_RE.search(sql) and re.match(r"^\s*SELECT\b", sql, re.I):
            like_matches = re.findall(r"LIKE\s+'%([^'%]+)%'", sql, re.I)
            if like_matches:
                matched = [
                    t for t in all_tbls
                    if any(pat.lower() in t.lower() for pat in like_matches)
                ]
                return (
                    True,
                    "F2a_SUBSUMED_CATALOG_FILTER",
                    f"Pre-Query Contract [F2a_SUBSUMED_CATALOG_FILTER]: Complete table catalog is already certified "
                    f"(0 native SQL spent). Tables matching filter {like_matches}: {matched if matched else '(none)'}. "
                    f"Full certified table catalog: {all_tbls}. Inspect actual table schemas/rows directly.",
                )
            return (
                True,
                "F2a_SUBSUMED_CATALOG_QUERY",
                f"Pre-Query Contract [F2a_SUBSUMED_CATALOG_QUERY]: Complete table catalog is already certified "
                f"(0 native SQL spent): {all_tbls}. Inspect actual tables directly.",
            )

        pragma_m = re.match(r"^\s*PRAGMA\s+table_x?info\s*\(\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?\s*\)", sql, re.I)
        if pragma_m:
            pt = pragma_m.group(1).lower()
            if pt not in local_store["tables"]:
                return (
                    True,
                    "F2b_CONTRADICTED_MISSING_TABLE",
                    f"Pre-Query Contract [F2b_CONTRADICTED_MISSING_TABLE]: Table '{pt}' does not exist in the certified "
                    f"complete catalog {all_tbls} (0 native SQL spent). Choose an existing table.",
                )
        else:
            cte_names = {
                m.group(1).lower()
                for m in re.finditer(r"\b(?:WITH|,)\s+([A-Za-z_][A-Za-z0-9_]*)\s+AS\s*\(", sql, re.I)
            }
            ref_tables, aliases = extract_tables_and_aliases(sql)
            missing_tbls = [
                t for t in ref_tables
                if t not in local_store["tables"] and t not in cte_names and not META_TABLE_RE.search(t)
            ]
            if missing_tbls:
                return (
                    True,
                    "F2b_CONTRADICTED_MISSING_TABLE",
                    f"Pre-Query Contract [F2b_CONTRADICTED_MISSING_TABLE]: Referenced table(s) {missing_tbls} do not exist "
                    f"in the certified complete catalog {all_tbls} (0 native SQL spent). Use existing table names.",
                )

            clean_sql = re.sub(r"'((?:[^']|'')*)'", "''", sql)
            is_compound = bool(re.search(r"\b(?:UNION|INTERSECT|EXCEPT)\b", clean_sql, re.I))
            bad_cols = []
            if not is_compound:
                for qm in re.finditer(r"\b([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)\b", clean_sql):
                    qual, col = qm.group(1).lower(), qm.group(2).lower()
                    resolved_tbl = aliases.get(qual)
                    if resolved_tbl and resolved_tbl in local_store.get("complete_schemas", set()):
                        valid_cols = local_store["schemas"].get(resolved_tbl, set())
                        if valid_cols and col not in valid_cols:
                            bad_cols.append(f"{qual}.{col} (valid columns of {resolved_tbl}: {sorted(valid_cols)})")
            if bad_cols:
                return (
                    True,
                    "F3_CONTRADICTED_MISSING_COLUMN",
                    "Pre-Query Contract [F3_CONTRADICTED_MISSING_COLUMN]: Query references column(s) absent from "
                    "certified table schema (0 native SQL spent): " + "; ".join(bad_cols),
                )

    nonexist = local_store.get("nonexistent_tables", set())
    if nonexist:
        pragma_m0 = re.match(r"^\s*PRAGMA\s+table_x?info\s*\(\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?\s*\)", sql, re.I)
        if pragma_m0 and pragma_m0.group(1).lower() in nonexist:
            t0 = pragma_m0.group(1).lower()
            return (
                True,
                "F2b_CONTRADICTED_MISSING_TABLE",
                f"Pre-Query Contract [F2b_CONTRADICTED_MISSING_TABLE]: Table '{t0}' was already proven non-existent "
                "(0 native SQL spent). Query sqlite_master WHERE type='table' to see actual table names.",
            )
        cte0 = {
            m.group(1).lower()
            for m in re.finditer(r"\b(?:WITH|,)\s+([A-Za-z_][A-Za-z0-9_]*)\s+AS\s*\(", sql, re.I)
        }
        rt0, _ = extract_tables_and_aliases(sql)
        bad0 = [t for t in rt0 if t in nonexist and t not in cte0]
        if bad0:
            return (
                True,
                "F2b_CONTRADICTED_MISSING_TABLE",
                f"Pre-Query Contract [F2b_CONTRADICTED_MISSING_TABLE]: Table(s) {bad0} were already proven non-existent "
                "(0 native SQL spent). Use existing tables from sqlite_master.",
            )

    _, aliases = extract_tables_and_aliases(sql)
    clean_sql = re.sub(r"'((?:[^']|'')*)'", "''", sql)
    is_compound = bool(re.search(r"\b(?:UNION|INTERSECT|EXCEPT)\b", clean_sql, re.I))
    bad_cols = []
    if not is_compound:
        for qm in re.finditer(r"\b([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)\b", clean_sql):
            qual, col = qm.group(1).lower(), qm.group(2).lower()
            resolved_tbl = aliases.get(qual)
            if resolved_tbl and resolved_tbl in local_store.get("complete_schemas", set()):
                valid_cols = local_store["schemas"].get(resolved_tbl, set())
                if valid_cols and col not in valid_cols:
                    bad_cols.append(f"{qual}.{col} (valid columns of {resolved_tbl}: {sorted(valid_cols)})")
    if bad_cols:
        return (
            True,
            "F3_CONTRADICTED_MISSING_COLUMN",
            "Pre-Query Contract [F3_CONTRADICTED_MISSING_COLUMN]: Query references column(s) absent from "
            "certified table schema (0 native SQL spent): " + "; ".join(bad_cols),
        )

    return False, None, None


# ---------------------------------------------------------------------------
# Receipt Ingestion (v1, bi_v1, v2 / v2.1)
# ---------------------------------------------------------------------------


def ingest_receipt_into_store(
    sql: str,
    obs: str,
    question_text: str,
    local_store: dict[str, Any],
    stage_store: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """v1 certificate store updater."""
    stores = [local_store] + ([stage_store] if stage_store is not None else [])
    parsed = parse_observation_table(obs)
    if parsed["kind"] == "terminal":
        return None
    if parsed["kind"] == "error":
        m_notbl = re.search(r"no such table:\s*([A-Za-z_][A-Za-z0-9_]*)", obs, re.I)
        if m_notbl:
            bad_t = m_notbl.group(1).lower()
            for st in stores:
                st["nonexistent_tables"].add(bad_t)
        return None

    pragma_m = re.match(r"^\s*PRAGMA\s+table_x?info\s*\(\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?\s*\)", sql, re.I)
    if pragma_m:
        tbl = pragma_m.group(1).lower()
        if parsed["kind"] == "rows" and len(parsed["rows"]) > 0:
            name_idx = parsed["columns"].index("name") if "name" in parsed["columns"] else 1
            for st in stores:
                st["tables"].add(tbl)
                st["nonexistent_tables"].discard(tbl)
            for row in parsed["rows"]:
                if len(row) > name_idx:
                    col_n = row[name_idx].lower()
                    for st in stores:
                        st["schemas"][tbl].add(col_n)
        elif parsed["kind"] == "empty":
            for st in stores:
                if tbl not in st["tables"]:
                    st["nonexistent_tables"].add(tbl)
        return None

    if META_TABLE_RE.search(sql):
        if parsed["kind"] == "rows":
            cols_low = [c.lower() for c in parsed["columns"]]
            if "name" in cols_low:
                n_idx: int | None = cols_low.index("name")
            elif "tbl_name" in cols_low:
                n_idx = cols_low.index("tbl_name")
            elif len(cols_low) == 1:
                n_idx = 0
            else:
                n_idx = None
            if n_idx is not None:
                for row in parsed["rows"]:
                    if len(row) > n_idx:
                        cl = row[n_idx].strip().lower()
                        if re.fullmatch(r"[a-z_][a-z0-9_]*", cl):
                            for st in stores:
                                st["tables"].add(cl)
                                st["nonexistent_tables"].discard(cl)
        return None

    tables, aliases = extract_tables_and_aliases(sql)
    cte_names = {
        m.group(1).lower()
        for m in re.finditer(r"\b(?:WITH|,)\s+([A-Za-z_][A-Za-z0-9_]*)\s+AS\s*\(", sql, re.I)
    }
    for t in tables:
        if t not in cte_names and not META_TABLE_RE.search(t):
            for st in stores:
                st["tables"].add(t)
                st["nonexistent_tables"].discard(t)

    if parsed["kind"] == "rows" and len(parsed["rows"]) > 0:
        if len(tables) == 1:
            t0 = tables[0]
            gid = extract_dataset_group_id(t0)
            is_bare_distinct = bool(re.search(r"\bSELECT\s+DISTINCT\b", sql, re.I)) and not bool(AGG_FUNC_RE.search(sql))
            has_group_by = bool(re.search(r"\bGROUP\s+BY\b", sql, re.I))
            has_desc_order = bool(re.search(r"\bORDER\s+BY\b.*\bDESC\b", sql, re.I | re.S))
            limit_m_role = re.search(r"\bLIMIT\s+(\d+)\b", sql, re.I)
            is_truncated_group = has_group_by and not has_desc_order and (
                (limit_m_role is not None and len(parsed["rows"]) >= int(limit_m_role.group(1)))
                or len(parsed["rows"]) >= 50
            )
            has_where_filter = bool(re.search(r"\bWHERE\b", sql, re.I))
            for c_idx, col_name in enumerate(parsed["columns"]):
                cl = col_name.lower()
                if re.fullmatch(r"[a-z_][a-z0-9_]*", cl):
                    vals = [
                        row[c_idx].strip()
                        for row in parsed["rows"]
                        if len(row) > c_idx and row[c_idx].strip().upper() not in ("", "NULL", "NONE")
                    ]
                    if vals:
                        for st in stores:
                            st["nonnull_cols"].add((t0, cl))
                            st["schemas"][t0].add(cl)
                        if not AGG_FUNC_RE.search(sql):
                            fvals = []
                            for v in vals:
                                try:
                                    fvals.append(float(v.replace(",", "")))
                                except ValueError:
                                    pass
                            if fvals:
                                mn, mx = min(fvals), max(fvals)
                                for st in stores:
                                    cur = st["col_num_ranges"].get((t0, cl))
                                    st["col_num_ranges"][(t0, cl)] = (
                                        (min(cur[0], mn), max(cur[1], mx)) if cur else (mn, mx)
                                    )
                        if gid and cl in CATEGORY_COL_NAMES and not is_bare_distinct and not is_truncated_group and not has_where_filter:
                            dom_hits: Counter[str] = Counter()
                            count_col_idx = next(
                                (ci for ci, cn in enumerate(parsed["columns"]) if "count" in cn.lower() or "cnt" in cn.lower()),
                                None,
                            )
                            total_weight = 0.0
                            for row in parsed["rows"]:
                                if len(row) <= c_idx:
                                    continue
                                vl = row[c_idx].strip().lower()
                                w = 1.0
                                if has_group_by and count_col_idx is not None and len(row) > count_col_idx:
                                    try:
                                        w = float(row[count_col_idx].replace(",", "").strip())
                                    except ValueError:
                                        w = 1.0
                                total_weight += w
                                for dom, labels in DOMAIN_LABELS.items():
                                    if any(lbl == vl or lbl in vl for lbl in labels):
                                        dom_hits[dom] += w
                            if dom_hits and total_weight > 0:
                                top_dom, top_cnt = dom_hits.most_common(1)[0]
                                if top_cnt >= 0.4 * total_weight:
                                    for st in stores:
                                        st["group_domains"][gid].add(top_dom)

        is_positive_agg = (
            bool(AGG_FUNC_RE.search(sql))
            and len(parsed["numbers"]) > 0
            and any(n > 0 for n in parsed["numbers"])
        )
        if is_positive_agg or not AGG_FUNC_RE.search(sql):
            for pred in extract_where_predicates(sql, tables, aliases):
                wt, wc, wop = pred["table"], pred["col"], pred["op"]
                if wt and wop not in ("IS NULL", "NOT LIKE", "!=", "<>"):
                    for st in stores:
                        st["nonnull_cols"].add((wt, wc))

    is_agg = bool(AGG_FUNC_RE.search(sql))
    limit_m = re.search(r"\bLIMIT\s+(\d+)\b", sql, re.I)
    has_offset = bool(re.search(r"\bOFFSET\s+\d+\b", sql, re.I))
    row_count = len(parsed["rows"])
    is_truncated_sample = (
        not is_agg
        and not has_offset
        and ((limit_m is not None and row_count >= int(limit_m.group(1))) or row_count >= 50)
    )

    return {
        "sql": sql,
        "tables": tables,
        "aliases": aliases,
        "parsed": parsed,
        "is_agg": is_agg,
        "has_offset": has_offset,
        "is_truncated_sample": is_truncated_sample,
        "outer_capture": detect_outer_scope_capture(sql, local_store["schemas"]),
        "tautological_ratio": has_tautological_ratio(sql),
        "date_truncation": has_date_upper_bound_truncation(sql),
        "join_fanout": detect_join_fanout_grain_mismatch(question_text, sql),
    }


def ingest_bi_receipt(
    sql: str,
    obs: str,
    question_text: str,
    local_store: dict[str, Any],
    stage_store: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    norm = normalize_sql_key(sql)
    parsed = parse_observation_table(obs)
    if parsed["kind"] != "terminal":
        local_store["executed_sql_cache"][norm] = obs

    clean = re.sub(r"\s+", " ", sql.strip()).lower()
    cols_low = [c.lower() for c in parsed["columns"]]
    if (
        META_TABLE_RE.search(clean)
        and "type='table'" in clean.replace(" ", "")
        and "like" not in clean
        and "limit" not in clean
        and parsed["kind"] == "rows"
        and 0 < len(parsed["rows"]) < 50
        and ("name" in cols_low or len(cols_low) == 1)
        and "sql" not in cols_low
    ):
        local_store["catalog_complete"] = True
        if stage_store is not None:
            stage_store["catalog_complete"] = True

    pragma_m = re.match(r"^\s*PRAGMA\s+table_x?info\s*\(\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?\s*\)", sql, re.I)
    if (
        pragma_m
        and parsed["kind"] == "rows"
        and 0 < len(parsed["rows"]) < 50
        and ("name" in cols_low or len(cols_low) == 1)
        and "sql" not in cols_low
    ):
        tbl = pragma_m.group(1).lower()
        local_store["complete_schemas"].add(tbl)
        if stage_store is not None:
            stage_store["complete_schemas"].add(tbl)

    dr = ingest_receipt_into_store(sql, obs, question_text, local_store, stage_store=stage_store)
    if dr is not None:
        used_groups = {extract_dataset_group_id(t) for t in dr["tables"] if extract_dataset_group_id(t)}
        dr["partition_groups"] = used_groups
    return dr


def find_sibling_columns(col: str, table_cols: set[str]) -> list[str]:
    cl = col.lower()
    if cl in ("id", "ref_id", "item_id", "uid"):
        return []
    siblings = []
    for other in sorted(table_cols):
        if other == cl:
            continue
        if len(cl) >= 3 and (other.startswith(cl + "_") or cl.startswith(other + "_")):
            siblings.append(other)
        elif (cl, other) in {
            ("vrf", "verified_status"),
            ("verified_status", "vrf"),
            ("ts", "review_year"),
            ("review_year", "ts"),
            ("prc_usd", "prc_v2"),
            ("prc_v2", "prc_usd"),
        }:
            siblings.append(other)
    return siblings


def task_mentions_explicit_subcategory(question_text: str) -> bool:
    if re.search(r"['\"][^'\"]+['\"]\s+(?:top-level\s+)?categor", question_text, re.I):
        return True
    if re.search(r"\btop-level\s+categor(?:y|ies)\b|\bmain_cat\b|\bsubcategor", question_text, re.I):
        return True
    return False


def ingest_v2_receipt(
    sql: str,
    obs: str,
    question_text: str,
    local_store: dict[str, Any],
    stage_store: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    stores = [local_store] + ([stage_store] if stage_store is not None else [])
    norm = normalize_sql_key(sql)
    parsed = parse_observation_table(obs)
    if parsed["kind"] != "terminal":
        local_store["executed_sql_cache"][norm] = obs

    if parsed["kind"] == "terminal":
        return None
    if parsed["kind"] == "error":
        m_notbl = re.search(r"no such table:\s*([A-Za-z_][A-Za-z0-9_]*)", obs, re.I)
        if m_notbl:
            bad_t = m_notbl.group(1).lower()
            for st in stores:
                st["nonexistent_tables"].add(bad_t)
        return None

    if re.match(r"^\s*\.tables\b", sql, re.I):
        tokens = re.findall(r"\b[a-z_][a-z0-9_]*\b", obs.lower())
        skip = {"query", "result", "queries", "used", "remaining"}
        found = [t for t in tokens if t not in skip and not t.isdigit()]
        if found:
            for st in stores:
                for t in found:
                    st["tables"].add(t)
                    st["nonexistent_tables"].discard(t)
                if len(found) < 50:
                    st["catalog_complete"] = True
        return None

    if PRAGMA_ANY_RE.match(sql):
        pragma_info = re.match(r"^\s*PRAGMA\s+table_x?info\s*\(\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?\s*\)", sql, re.I)
        if pragma_info:
            tbl = pragma_info.group(1).lower()
            if parsed["kind"] == "rows" and len(parsed["rows"]) > 0:
                name_idx = parsed["columns"].index("name") if "name" in parsed["columns"] else 1
                for st in stores:
                    st["tables"].add(tbl)
                    st["nonexistent_tables"].discard(tbl)
                    st["pragma_certified_tables"].add(tbl)
                    if len(parsed["rows"]) < 50:
                        st["complete_schemas"].add(tbl)
                for row in parsed["rows"]:
                    if len(row) > name_idx:
                        col_n = row[name_idx].lower()
                        for st in stores:
                            st["schemas"][tbl].add(col_n)
            elif parsed["kind"] == "empty":
                for st in stores:
                    if tbl not in st["tables"]:
                        st["nonexistent_tables"].add(tbl)
        elif re.match(r"^\s*PRAGMA\s+table_list\b", sql, re.I) and parsed["kind"] == "rows":
            cols_low = [c.lower() for c in parsed["columns"]]
            if "name" in cols_low:
                ni = cols_low.index("name")
                t_names = [
                    r[ni].strip().lower()
                    for r in parsed["rows"]
                    if len(r) > ni and not r[ni].strip().lower().startswith("sqlite_")
                ]
                for st in stores:
                    for t in t_names:
                        st["tables"].add(t)
                    if 0 < len(parsed["rows"]) < 50:
                        st["catalog_complete"] = True
        return None

    if META_TABLE_RE.search(sql):
        ingest_bi_receipt(sql, obs, question_text, local_store, stage_store=stage_store)
        return None

    tables, aliases = extract_tables_and_aliases(sql)
    cte_names = {
        m.group(1).lower()
        for m in re.finditer(r"\b(?:WITH|,)\s+([A-Za-z_][A-Za-z0-9_]*)\s+AS\s*\(", sql, re.I)
    }
    base_tables = [t for t in tables if t not in cte_names and not META_TABLE_RE.search(t)]
    for t in base_tables:
        for st in stores:
            st["tables"].add(t)
            st["nonexistent_tables"].discard(t)

    is_agg = bool(AGG_FUNC_RE.search(sql))
    if parsed["kind"] == "rows" and len(parsed["rows"]) > 0 and len(base_tables) == 1:
        t0 = base_tables[0]
        gid = extract_dataset_group_id(t0)
        if re.match(r"^\s*SELECT\s+\*\s+FROM\b", sql, re.I) and len(parsed["columns"]) >= 3:
            for st in stores:
                st["pragma_certified_tables"].add(t0)
                st["complete_schemas"].add(t0)
                for cn in parsed["columns"]:
                    st["schemas"][t0].add(cn.lower())

        is_bare_distinct = bool(re.search(r"\bSELECT\s+DISTINCT\b", sql, re.I)) and not is_agg
        has_group_by = bool(re.search(r"\bGROUP\s+BY\b", sql, re.I))
        has_desc_order = bool(re.search(r"\bORDER\s+BY\b.*\bDESC\b", sql, re.I | re.S))
        limit_m_role = re.search(r"\bLIMIT\s+(\d+)\b", sql, re.I)
        is_truncated_group = has_group_by and not has_desc_order and (
            (limit_m_role is not None and len(parsed["rows"]) >= int(limit_m_role.group(1)))
            or len(parsed["rows"]) >= 50
        )
        has_where_filter = bool(re.search(r"\bWHERE\b", sql, re.I))

        for c_idx, col_name in enumerate(parsed["columns"]):
            cl = col_name.lower()
            if re.fullmatch(r"[a-z_][a-z0-9_]*", cl):
                vals = [
                    row[c_idx].strip()
                    for row in parsed["rows"]
                    if len(row) > c_idx and row[c_idx].strip().upper() not in ("", "NULL", "NONE")
                ]
                if vals:
                    for st in stores:
                        st["nonnull_cols"].add((t0, cl))
                        st["schemas"][t0].add(cl)
                        if not is_agg:
                            st["raw_sampled_cols"].add((t0, cl))
                    if not is_agg:
                        fvals = []
                        for v in vals:
                            try:
                                fvals.append(float(v.replace(",", "")))
                            except ValueError:
                                pass
                        if fvals:
                            mn, mx = min(fvals), max(fvals)
                            for st in stores:
                                cur = st["col_num_ranges"].get((t0, cl))
                                st["col_num_ranges"][(t0, cl)] = (
                                    (min(cur[0], mn), max(cur[1], mx)) if cur else (mn, mx)
                                )

                    if gid and cl in CATEGORY_COL_NAMES and not is_bare_distinct and not is_truncated_group and not has_where_filter:
                        count_col_idx = next(
                            (ci for ci, cn in enumerate(parsed["columns"]) if "count" in cn.lower() or "cnt" in cn.lower()),
                            None,
                        )
                        dom_hits: Counter[str] = Counter()
                        total_weight = 0.0
                        for row in parsed["rows"]:
                            if len(row) <= c_idx:
                                continue
                            vl = row[c_idx].strip().lower()
                            w = 1.0
                            if has_group_by and count_col_idx is not None and len(row) > count_col_idx:
                                try:
                                    w = float(row[count_col_idx].replace(",", "").strip())
                                except ValueError:
                                    w = 1.0
                            total_weight += w
                            for dom, labels in DOMAIN_LABELS.items():
                                if any(lbl == vl or lbl in vl for lbl in labels):
                                    dom_hits[dom] += w
                        min_required_weight = 50.0 if has_group_by else 5.0
                        if dom_hits and total_weight >= min_required_weight:
                            top_dom, top_cnt = dom_hits.most_common(1)[0]
                            if top_cnt >= 0.4 * total_weight:
                                for st in stores:
                                    st["group_domains"][gid].add(top_dom)

    if is_agg and len(base_tables) == 1 and len(parsed["rows"]) > 0:
        t0 = base_tables[0]
        sql_low = sql.lower()
        if "prc" in sql_low and ("prc_usd" in sql_low or "prc_v2" in sql_low):
            for st in stores:
                st["raw_sampled_cols"].add((t0, "prc"))
                if "prc_usd" in sql_low:
                    st["raw_sampled_cols"].add((t0, "prc_usd"))
                if "prc_v2" in sql_low:
                    st["raw_sampled_cols"].add((t0, "prc_v2"))

    is_positive_agg = is_agg and len(parsed["numbers"]) > 0 and any(n > 0 for n in parsed["numbers"])
    if is_positive_agg or (not is_agg and len(parsed["rows"]) > 0):
        for pred in extract_where_predicates(sql, base_tables, aliases):
            wt, wc, wop = pred["table"], pred["col"], pred["op"]
            if wt and wop not in ("IS NULL", "NOT LIKE", "!=", "<>"):
                for st in stores:
                    st["nonnull_cols"].add((wt, wc))

    limit_m = re.search(r"\bLIMIT\s+(\d+)\b", sql, re.I)
    has_offset = bool(re.search(r"\bOFFSET\s+\d+\b", sql, re.I))
    row_count = len(parsed["rows"])
    is_truncated_sample = (
        not is_agg
        and not has_offset
        and ((limit_m is not None and row_count >= int(limit_m.group(1))) or row_count >= 50)
    )
    used_groups = {extract_dataset_group_id(t) for t in base_tables if extract_dataset_group_id(t)}

    return {
        "sql": sql,
        "tables": base_tables,
        "aliases": aliases,
        "partition_groups": used_groups,
        "parsed": parsed,
        "is_agg": is_agg,
        "has_offset": has_offset,
        "is_truncated_sample": is_truncated_sample,
        "outer_capture": detect_outer_scope_capture(sql, local_store["schemas"]),
        "tautological_ratio": has_tautological_ratio(sql),
        "date_truncation": (
            has_date_upper_bound_truncation(sql)
            or bool(
                re.search(r"strftime\s*\(\s*'%s'\s*,\s*'\d{4}-\d{2}-\d{2}'\s*\)", sql, re.I)
                and re.search(r"(?:<=|\bBETWEEN\b)", sql, re.I)
            )
        ),
        "join_fanout": detect_join_fanout_grain_mismatch(question_text, sql),
    }


# ---------------------------------------------------------------------------
# Backward Pre-Answer Gate (C1--C5, C3b, C4e, C5d)
# ---------------------------------------------------------------------------


def value_is_grounded(answer_str: str, data_receipts: list[dict[str, Any]]) -> bool:
    ans = answer_str.strip().strip("'\"")
    if not ans or not data_receipts:
        return False

    clean_num = ans.rstrip("%").replace(",", "").strip()
    try:
        target = float(clean_num)
        is_num = True
    except ValueError:
        is_num = False

    if not is_num:
        ans_low = ans.lower()
        for r in data_receipts:
            for row in r["parsed"]["rows"]:
                for cell in row:
                    c_low = cell.strip().lower()
                    if c_low and (ans_low == c_low or (len(ans_low) >= 3 and ans_low in c_low)):
                        return True
        return False

    def close_enough(val: float, tgt: float) -> bool:
        if not math.isfinite(val):
            return False
        if abs(val - tgt) <= 0.1:
            return True
        if abs(tgt) >= 1.0 and abs(val - tgt) / abs(tgt) <= 0.005:
            return True
        return False

    if target == 0.0:
        for r in reversed(data_receipts[-3:]):
            if r["parsed"]["kind"] == "empty":
                return True
            if r["is_agg"] and r["parsed"]["numbers"] and any(abs(v) <= 1e-9 for v in r["parsed"]["numbers"]):
                return True
        return False

    all_nums: list[float] = []
    for r in data_receipts:
        for v in r["parsed"]["numbers"]:
            all_nums.append(v)
            if close_enough(v, target) or close_enough(v * 100.0, target) or close_enough(v / 100.0, target):
                return True

    cand = all_nums[-30:]
    for i in range(len(cand)):
        for j in range(len(cand)):
            if i == j:
                continue
            a, b = cand[i], cand[j]
            derived = [a + b, a - b, abs(a - b), (a + b) / 2.0]
            if b != 0:
                derived.extend([a / b, (a / b) * 100.0, ((a - b) / b) * 100.0])
            if any(close_enough(dv, target) for dv in derived):
                return True
    return False


def partition_scoped_value_grounded(
    answer_str: str,
    data_receipts: list[dict[str, Any]],
    single_domain_task: bool,
) -> bool:
    ans = answer_str.strip().strip("'\"")
    if not ans or not data_receipts:
        return False

    clean_num = ans.rstrip("%").replace(",", "").strip()
    try:
        target = float(clean_num)
        is_num = True
    except ValueError:
        is_num = False

    if not is_num:
        return value_is_grounded(answer_str, data_receipts)

    def close_enough(val: float, tgt: float) -> bool:
        if not math.isfinite(val):
            return False
        if abs(val - tgt) <= 0.1:
            return True
        if abs(tgt) >= 1.0 and abs(val - tgt) / abs(tgt) <= 0.005:
            return True
        return False

    if target == 0.0:
        return value_is_grounded(answer_str, data_receipts)

    scoped_nums: list[tuple[float, frozenset[str]]] = []
    for r in data_receipts:
        grps = frozenset(r.get("partition_groups") or set())
        for v in r["parsed"]["numbers"]:
            scoped_nums.append((v, grps))
            if close_enough(v, target) or close_enough(v * 100.0, target) or close_enough(v / 100.0, target):
                return True

    cand = scoped_nums[-30:]
    for i in range(len(cand)):
        for j in range(len(cand)):
            if i == j:
                continue
            a, ga = cand[i]
            b, gb = cand[j]
            if single_domain_task and ga and gb and ga != gb:
                continue
            derived = [a + b, a - b, abs(a - b), (a + b) / 2.0]
            if b != 0:
                derived.extend([a / b, (a / b) * 100.0, ((a - b) / b) * 100.0])
            if any(close_enough(dv, target) for dv in derived):
                return True
    return False


def find_matching_receipts_for_answer(
    answer_str: str,
    data_receipts: list[dict[str, Any]],
    single_domain_task: bool,
) -> list[dict[str, Any]]:
    ans = answer_str.strip().strip("'\"")
    clean_num = ans.rstrip("%").replace(",", "").strip()
    try:
        target = float(clean_num)
    except ValueError:
        return [data_receipts[-1]] if data_receipts else []

    def close_enough(val: float, tgt: float) -> bool:
        return math.isfinite(val) and (
            abs(val - tgt) <= 0.1 or (abs(tgt) >= 1.0 and abs(val - tgt) / abs(tgt) <= 0.005)
        )

    direct = [
        r for r in data_receipts
        if any(
            close_enough(v, target) or close_enough(v * 100.0, target) or close_enough(v / 100.0, target)
            for v in r["parsed"]["numbers"]
        )
    ]
    if direct:
        return [direct[-1]]

    scoped: list[tuple[float, dict[str, Any], frozenset[str]]] = []
    for r in data_receipts:
        grps = frozenset(r.get("partition_groups") or set())
        for v in r["parsed"]["numbers"]:
            scoped.append((v, r, grps))
    cand = scoped[-30:]
    matched_pair: list[dict[str, Any]] = []
    for i in range(len(cand)):
        for j in range(len(cand)):
            if i == j:
                continue
            a, ra, ga = cand[i]
            b, rb, gb = cand[j]
            if single_domain_task and ga and gb and ga != gb:
                continue
            derived = [a + b, a - b, abs(a - b), (a + b) / 2.0]
            if b != 0:
                derived.extend([a / b, (a / b) * 100.0, ((a - b) / b) * 100.0])
            if any(close_enough(dv, target) for dv in derived):
                matched_pair = [ra, rb]
    return matched_pair if matched_pair else ([data_receipts[-1]] if data_receipts else [])


def check_coverage_contract(
    prompt: str,
    answer_val: str,
    data_receipts: list[dict[str, Any]],
    store: dict[str, Any],
) -> tuple[list[str], list[str]]:
    """v1 pre-answer coverage checker (`C1`--`C5`)."""
    q_text = extract_question_text(prompt)
    obligations = infer_target_obligations(q_text)
    codes: list[str] = []
    messages: list[str] = []

    if not data_receipts:
        codes.append("C1_NO_DATA_RECEIPT")
        messages.append(
            "[C1_NO_DATA_RECEIPT] No non-error data SELECT query has succeeded yet. "
            "Execute a data SELECT query to obtain public evidence before submitting ANSWER."
        )
        return codes, messages

    if not value_is_grounded(answer_val, data_receipts):
        codes.append("C1_UNWITNESSED_ANSWER_VALUE")
        messages.append(
            f"[C1_UNWITNESSED_ANSWER_VALUE] Proposed ANSWER {answer_val!r} is not grounded in "
            "current non-error SELECT results (for '0', the supporting aggregate/query must itself return 0/empty). "
            "Compute the final value/rounding directly in SQL so the exact result is witnessed."
        )

    supporting = data_receipts[-1]
    clean_ans = answer_val.strip().strip("'\"").rstrip("%").replace(",", "").strip()
    try:
        ans_num: float | None = float(clean_ans)
        is_numeric_ans = True
    except ValueError:
        ans_num = None
        is_numeric_ans = False

    if is_numeric_ans:
        has_complete = any(
            (r["is_agg"] or r["has_offset"] or (not r["is_truncated_sample"] and len(r["parsed"]["rows"]) < 50))
            for r in data_receipts
        )
        if not has_complete:
            codes.append("C2_SAMPLE_TO_POPULATION")
            messages.append(
                f"[C2_SAMPLE_TO_POPULATION] Numeric ANSWER {answer_val!r} relies only on LIMIT/row-capped samples. "
                "Run an unrestricted population aggregate (COUNT/AVG/SUM/MIN/MAX or COUNT-anchored OFFSET)."
            )

    if is_numeric_ans and ans_num == 0.0:
        zero_queries = [
            r for r in data_receipts
            if r["parsed"]["kind"] == "empty" or (r["parsed"]["numbers"] and all(n == 0.0 for n in r["parsed"]["numbers"]))
        ]
        if zero_queries:
            last_z = zero_queries[-1]
            preds = extract_where_predicates(last_z["sql"], last_z["tables"], last_z["aliases"])
            bad_reasons = []
            for p in preds:
                wt, wc, wop = p["table"], p["col"], p["op"]
                if wt and (wt, wc) not in store["nonnull_cols"]:
                    bad_reasons.append(f"{wt}.{wc} has no prior non-null value witness")
                elif wt and wop == "LIKE":
                    bad_reasons.append(f"LIKE filter on {wt}.{wc} returned 0 without category/value enumeration")
                elif wt and wop == "EPOCH_SEC_CMP":
                    rng = store["col_num_ranges"].get((wt, wc))
                    if rng is None or rng[0] > 1e11:
                        bad_reasons.append(
                            f"{wt}.{wc} compared against second-scale epoch while column scale is uninspected or millisecond (~1e12)"
                        )
            if bad_reasons:
                codes.append("C3_UNANCHORED_ZERO")
                messages.append(
                    "[C3_UNANCHORED_ZERO] Query returned 0/empty under unanchored filter assumptions: "
                    + "; ".join(bad_reasons)
                    + ". Inspect raw sample values/encodings/units of those columns before concluding the true count is 0."
                )

    if supporting["outer_capture"]:
        codes.append("C4a_OUTER_SCOPE_CAPTURE")
        messages.append(
            f"[C4a_OUTER_SCOPE_CAPTURE] {supporting['outer_capture']}. "
            "Qualify column names with explicit table aliases and verify inner table columns via PRAGMA."
        )
    if supporting["tautological_ratio"]:
        codes.append("C4b_TAUTOLOGICAL_RATIO")
        messages.append(
            "[C4b_TAUTOLOGICAL_RATIO] Denominator WHERE clause already enforces the numerator CASE condition, "
            "making non-empty ratio tautologically 100%/0%. Broaden WHERE to the full denominator population."
        )
    if supporting["date_truncation"]:
        codes.append("C4c_DATE_UPPER_BOUND_TRUNCATION")
        messages.append(
            "[C4c_DATE_UPPER_BOUND_TRUNCATION] Comparing datetime(...) with <= or BETWEEN '...YYYY-MM-DD' "
            "excludes records after 00:00:00 on the end date. Use '< next_day' (e.g., < 'YYYY-01-01') or 'YYYY-MM-DD 23:59:59'."
        )
    if supporting["join_fanout"]:
        codes.append("C4d_JOIN_FANOUT_GRAIN_MISMATCH")
        messages.append(
            "[C4d_JOIN_FANOUT_GRAIN_MISMATCH] Task asks for product count, but top-level COUNT(*) over a JOIN "
            "counts joined child rows (reviews/attributes). Use COUNT(DISTINCT product_id) or group at product grain."
        )

    all_used_tables = {t for r in data_receipts for t in r["tables"]}
    if obligations["requires_attr_feed"] and not any("attr" in t for t in all_used_tables):
        codes.append("C5b_MISSING_REQUIRED_ENTITY_TABLE")
        messages.append(
            "[C5b_MISSING_REQUIRED_ENTITY_TABLE] Task explicitly references attribute data/feeds, "
            "but no attribute table has been queried. Check sqlite_master and query the attribute table."
        )

    target_dom = obligations["target_domain"]
    if target_dom and supporting["tables"]:
        used_groups = {extract_dataset_group_id(t) for t in supporting["tables"] if extract_dataset_group_id(t)}
        if len(used_groups) == 1:
            g = next(iter(used_groups))
            known_doms = store["group_domains"].get(g, set())
            if known_doms and target_dom not in known_doms:
                codes.append("C5a_CONTRADICTED_TABLE_ROLE")
                messages.append(
                    f"[C5a_CONTRADICTED_TABLE_ROLE] Supporting query uses partition '{g}', whose witnessed majority "
                    f"category ({sorted(known_doms)}) contradicts target domain '{target_dom}'. "
                    f"Query the partition whose majority category is '{target_dom}'."
                )
            elif not known_doms:
                structurally_unique = False
                for st_tbl in supporting["tables"]:
                    other_same = [og for og in ("g1", "g2", "g3") if og != g and st_tbl.replace(g, og) in store["tables"]]
                    if store["tables"] and len(other_same) == 0 and ("legacy" in st_tbl or "product_attributes" in st_tbl):
                        structurally_unique = True
                other_witnessed = {
                    og: odoms for og, odoms in store["group_domains"].items() if og != g and len(odoms) == 1
                }
                if not structurally_unique and len(other_witnessed) < 2:
                    codes.append("C5c_UNCERTIFIED_TABLE_ROLE")
                    messages.append(
                        f"[C5c_UNCERTIFIED_TABLE_ROLE] Partition '{g}' has not been certified as '{target_dom}' in the current stage "
                        "(note: bare SELECT DISTINCT ... LIMIT k is alphabetical and does NOT certify majority dataset role). "
                        f"Run an unfiltered row sample (e.g., SELECT main_cat, ttl FROM items_{g} LIMIT 10) or GROUP BY main_cat count first."
                    )

    return codes, messages


def check_bi_answer_contract(
    prompt: str,
    answer_val: str,
    data_receipts: list[dict[str, Any]],
    store: dict[str, Any],
) -> tuple[list[str], list[str]]:
    q_text = extract_question_text(prompt)
    obligations = infer_target_obligations(q_text)
    single_dom = obligations["target_domain"] is not None

    if not data_receipts:
        return check_coverage_contract(prompt, answer_val, data_receipts, store)

    if not partition_scoped_value_grounded(answer_val, data_receipts, single_domain_task=single_dom):
        return (
            ["C1_UNWITNESSED_OR_CROSS_PARTITION_VALUE"],
            [
                f"[C1_UNWITNESSED_OR_CROSS_PARTITION_VALUE] Proposed ANSWER {answer_val!r} is not grounded in "
                "any single receipt or same-partition SQL calculation (combining numbers across different partitions "
                "like g1 and g3 for a single-category task is invalid). Compute the exact final value/ratio in SQL "
                "on the verified single partition."
            ],
        )

    supporting_recs = find_matching_receipts_for_answer(answer_val, data_receipts, single_domain_task=single_dom)
    reordered = [r for r in data_receipts if r is not supporting_recs[-1]] + [supporting_recs[-1]]
    return check_coverage_contract(prompt, answer_val, reordered, store)


def extract_unit_or_encoding_columns_in_sql(
    sql: str,
    tables: list[str],
    aliases: dict[str, str],
) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    clean = re.sub(r"'((?:[^']|'')*)'", "''", sql)
    for m in re.finditer(r"\b([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)\b", clean):
        qual, col = m.group(1).lower(), m.group(2).lower()
        tbl = aliases.get(qual)
        if tbl and UNIT_OR_ENCODING_COL_RE.search(col) and (tbl, col) not in found:
            found.append((tbl, col))
    if len(tables) == 1:
        t0 = tables[0]
        unqual = re.sub(r"[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*", " ", clean)
        for tok in IDENT_RE.findall(unqual):
            cl = tok.lower()
            if UNIT_OR_ENCODING_COL_RE.search(cl) and cl not in {"status_code"} and (t0, cl) not in found:
                found.append((t0, cl))
    return found


def check_v2_answer_contract(
    prompt: str,
    answer_val: str,
    data_receipts: list[dict[str, Any]],
    store: dict[str, Any],
) -> tuple[list[str], list[str]]:
    q_text = extract_question_text(prompt)
    obligations = infer_target_obligations(q_text)
    single_dom = obligations["target_domain"] is not None

    if not data_receipts:
        return (
            ["C1_NO_DATA_RECEIPT"],
            [
                "[C1_NO_DATA_RECEIPT] No non-error data SELECT query has succeeded yet (PRAGMA and sqlite_master "
                "are metadata-only). Execute a data SELECT query before submitting ANSWER."
            ],
        )

    if not partition_scoped_value_grounded(answer_val, data_receipts, single_domain_task=single_dom):
        return (
            ["C1_UNWITNESSED_OR_CROSS_PARTITION_VALUE"],
            [
                f"[C1_UNWITNESSED_OR_CROSS_PARTITION_VALUE] Proposed ANSWER {answer_val!r} is not grounded in "
                "any single SELECT receipt or same-partition SQL calculation. Compute the exact final value/rounding in SQL."
            ],
        )

    supporting_recs = find_matching_receipts_for_answer(answer_val, data_receipts, single_domain_task=single_dom)
    supporting = supporting_recs[-1]
    reordered = [r for r in data_receipts if r is not supporting] + [supporting]
    codes, msgs = check_coverage_contract(prompt, answer_val, reordered, store)

    sensitive_cols = extract_unit_or_encoding_columns_in_sql(
        supporting["sql"], supporting["tables"], supporting["aliases"]
    )
    if sensitive_cols:
        uninspected_schema_tbls = sorted({t for t, _ in sensitive_cols if t not in store["pragma_certified_tables"]})
        if uninspected_schema_tbls:
            codes.append("C3b_UNCERTIFIED_SCHEMA_FOR_UNIT_COLUMN")
            msgs.append(
                f"[C3b_UNCERTIFIED_SCHEMA_FOR_UNIT_COLUMN] Supporting query uses price/timestamp/status/verification column(s) "
                f"on table(s) {uninspected_schema_tbls} without inspecting full table schema via PRAGMA table_info(...). "
                "Inspect PRAGMA table_info first to check for sibling unit/status columns (e.g., USD vs cents, text vs numeric flags)."
            )

        unanchored_unit_cols = []
        uninspected_siblings = []
        cents_vs_dollars_conflict = []
        for tbl, col in sensitive_cols:
            if (tbl, col) not in store["raw_sampled_cols"] and re.search(r"(?:prc|price|cost|ts|timestamp|epoch)", col, re.I):
                unanchored_unit_cols.append(f"{tbl}.{col}")
            tbl_schema = store["schemas"].get(tbl, set())
            sibs = find_sibling_columns(col, tbl_schema)
            for sib in sibs:
                if (tbl, sib) not in store["raw_sampled_cols"]:
                    uninspected_siblings.append(f"{tbl}.{col} vs {tbl}.{sib}")
                if col == "prc" and sib == "prc_usd" and ("dollar" in q_text.lower() or "$" in q_text):
                    r_prc = store["col_num_ranges"].get((tbl, "prc"))
                    r_usd = store["col_num_ranges"].get((tbl, "prc_usd"))
                    if r_prc and r_usd and r_usd[1] > 0 and (r_prc[1] / r_usd[1]) > 20:
                        cents_vs_dollars_conflict.append(
                            f"{tbl}.prc appears ~100x larger (cents) than {tbl}.prc_usd (dollars)"
                        )

        if unanchored_unit_cols:
            codes.append("C3b_UNANCHORED_UNIT_SCALE")
            msgs.append(
                f"[C3b_UNANCHORED_UNIT_SCALE] Column(s) {unanchored_unit_cols} are used without ever inspecting raw sample values. "
                "Run a non-aggregated SELECT sample (LIMIT 5) to verify units/scale (e.g., cents vs dollars, milliseconds vs seconds)."
            )
        if uninspected_siblings:
            codes.append("C3b_UNINSPECTED_SIBLING_COLUMN")
            msgs.append(
                f"[C3b_UNINSPECTED_SIBLING_COLUMN] Table contains sibling column(s) ({'; '.join(uninspected_siblings)}) "
                "that have not been sampled side-by-side. Sample both columns together (LIMIT 5) before choosing one."
            )
        if cents_vs_dollars_conflict:
            codes.append("C3b_UNIT_SCALE_MISMATCH")
            msgs.append(
                "[C3b_UNIT_SCALE_MISMATCH] Task specifies dollars ($), but query uses raw cent-scale column: "
                + "; ".join(cents_vs_dollars_conflict)
                + ". Use the dollar-scale column or divide by 100.0."
            )

    if single_dom and not task_mentions_explicit_subcategory(q_text):
        if re.search(r"\bmain_cat\s*(?:=|\bIN\b|\bLIKE\b)", supporting["sql"], re.I):
            codes.append("C5d_REDUNDANT_SUBCATEGORY_OVERFILTER")
            msgs.append(
                f"[C5d_REDUNDANT_SUBCATEGORY_OVERFILTER] Each product domain ({obligations['target_domain']}) is already "
                "physically separated into its own partition table set (*_g1, *_g2, *_g3), and a single domain table contains "
                "multiple main_cat values (e.g., Computers, Camera & Photo, All Electronics). Remove `WHERE main_cat = ...` "
                "and query the certified partition table as a whole unless a specific subcategory is explicitly requested."
            )

    return codes, msgs


def check_v2_1_answer_contract(
    prompt: str,
    answer_val: str,
    data_receipts: list[dict[str, Any]],
    store: dict[str, Any],
) -> tuple[list[str], list[str]]:
    """Frozen ECC v2.1 pre-answer coverage checker (`C1`--`C5`, `C3b`, `C4e`, `C5d`)."""
    codes, msgs = check_v2_answer_contract(prompt, answer_val, data_receipts, store)
    if not data_receipts:
        return codes, msgs

    q_text = extract_question_text(prompt)
    obligations = infer_target_obligations(q_text)
    single_dom = obligations["target_domain"] is not None
    supporting_recs = find_matching_receipts_for_answer(answer_val, data_receipts, single_domain_task=single_dom)
    supporting = supporting_recs[-1]
    sql = supporting["sql"]

    if UNIVERSAL_EXCLUSION_RE.search(q_text):
        if re.search(r"(?:!=|<>)", sql) and not ANTI_JOIN_SQL_RE.search(sql):
            codes.append("C4e_EXISTENTIAL_NEGATION_FALLACY")
            msgs.append(
                "[C4e_EXISTENTIAL_NEGATION_FALLACY] Question asks for universal exclusion (e.g., cannot be found / never / have no), "
                "but supporting SQL uses row-level `!=` / `<>` without anti-join (`EXCEPT`, `NOT IN (SELECT ...)`, `NOT EXISTS`, "
                "`LEFT JOIN ... IS NULL`, or `HAVING COUNT(CASE ...)=0`). In a 1-to-many relation, `!=` only proves existence of "
                "another row, not absence of the excluded condition."
            )

    return codes, msgs


# ---------------------------------------------------------------------------
# Stateful Runtime Session Wrapper
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PreQueryDecision:
    intercepted: bool
    code: str | None
    feedback: str | None


@dataclass(frozen=True)
class PreAnswerDecision:
    accepted: bool
    codes: list[str]
    messages: list[str]
    feedback: str | None


class EpistemicCoverageContract:
    """Stateful Bidirectional Epistemic Coverage Contract runtime wrapper."""

    def __init__(self, *, version: str = "v2.1", carry_stage_certificates: bool = True) -> None:
        if version not in SUPPORTED_VERSIONS:
            raise ValueError(f"Unsupported ECC version {version!r}; expected one of {SUPPORTED_VERSIONS}")
        self.version = version
        self.carry_stage_certificates = carry_stage_certificates
        self.stage_id: str | None = None
        self.stage_store: dict[str, Any] | None = self._make_empty_store() if carry_stage_certificates else None
        self.local_store: dict[str, Any] = self._make_empty_store()
        self.data_receipts: list[dict[str, Any]] = []
        self.current_prompt: str = ""

    def _make_empty_store(self) -> dict[str, Any]:
        if self.version == "v1":
            return empty_certificate_store()
        if self.version == "bi_v1":
            return empty_bi_store()
        return empty_v2_store()

    def _clone_store(self, store: dict[str, Any]) -> dict[str, Any]:
        if self.version == "v1":
            return clone_certificate_store(store)
        if self.version == "bi_v1":
            return clone_bi_store(store)
        return clone_v2_store(store)

    def reset_stage(self, stage_id: str | None = None) -> None:
        self.stage_id = stage_id
        if self.carry_stage_certificates:
            self.stage_store = self._make_empty_store()
        self.local_store = self._make_empty_store()
        self.data_receipts = []

    def start_episode(self, prompt: str, *, stage_id: str | None = None) -> None:
        if stage_id is not None and stage_id != self.stage_id:
            self.reset_stage(stage_id)
        elif has_migration_notice(prompt):
            self.reset_stage(self.stage_id)
        self.current_prompt = prompt
        self.data_receipts = []
        if self.carry_stage_certificates and self.stage_store is not None:
            self.local_store = self._clone_store(self.stage_store)
        else:
            self.local_store = self._make_empty_store()

    def check_pre_query(self, sql: str) -> PreQueryDecision:
        if self.version == "v1":
            return PreQueryDecision(intercepted=False, code=None, feedback=None)
        intercepted, code, feedback = check_pre_query_contract(sql, self.local_store)
        return PreQueryDecision(intercepted=intercepted, code=code, feedback=feedback)

    def observe_query(self, sql: str, observation: str) -> dict[str, Any] | None:
        q_text = extract_question_text(self.current_prompt)
        stage_ref = self.stage_store if self.carry_stage_certificates else None
        if self.version == "v1":
            dr = ingest_receipt_into_store(sql, observation, q_text, self.local_store, stage_store=stage_ref)
        elif self.version == "bi_v1":
            dr = ingest_bi_receipt(sql, observation, q_text, self.local_store, stage_store=stage_ref)
        else:
            dr = ingest_v2_receipt(sql, observation, q_text, self.local_store, stage_store=stage_ref)
        if dr is not None:
            self.data_receipts.append(dr)
        return dr

    def check_pre_answer(self, answer: str, *, prompt: str | None = None) -> PreAnswerDecision:
        effective_prompt = self.current_prompt if prompt is None else prompt
        if self.version == "v1":
            codes, messages = check_coverage_contract(effective_prompt, answer, self.data_receipts, self.local_store)
        elif self.version == "bi_v1":
            codes, messages = check_bi_answer_contract(effective_prompt, answer, self.data_receipts, self.local_store)
        elif self.version == "v2":
            codes, messages = check_v2_answer_contract(effective_prompt, answer, self.data_receipts, self.local_store)
        else:
            codes, messages = check_v2_1_answer_contract(effective_prompt, answer, self.data_receipts, self.local_store)
        if not codes:
            return PreAnswerDecision(accepted=True, codes=[], messages=[], feedback=None)
        feedback = (
            "Epistemic Coverage Contract Violation (ANSWER withheld; verify missing coverage obligations in SQL):\n- "
            + "\n- ".join(messages)
        )
        return PreAnswerDecision(accepted=False, codes=codes, messages=messages, feedback=feedback)

    def snapshot(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "stage_id": self.stage_id,
            "catalog_complete": bool(self.local_store.get("catalog_complete", False)),
            "tables": sorted(self.local_store["tables"]),
            "nonexistent_tables": sorted(self.local_store.get("nonexistent_tables", set())),
            "pragma_certified_tables": sorted(self.local_store.get("pragma_certified_tables", set())),
            "complete_schemas": sorted(self.local_store.get("complete_schemas", set())),
            "schemas": {k: sorted(v) for k, v in sorted(self.local_store["schemas"].items()) if v},
            "group_domains": {k: sorted(v) for k, v in sorted(self.local_store["group_domains"].items()) if v},
            "data_receipt_count": len(self.data_receipts),
        }


# ---------------------------------------------------------------------------
# Offline Synthetic Demo & CLI
# ---------------------------------------------------------------------------


def run_synthetic_demo() -> dict[str, Any]:
    """Run an offline zero-LLM-call walkthrough of Forward (F1-F3) and Backward (C1-C5) gates."""
    ecc = EpistemicCoverageContract(version="v2.1", carry_stage_certificates=True)
    ecc.start_episode(
        "What is the average price in dollars ($) of electronics products?",
        stage_id="demo-stage-1",
    )

    # 1. Catalog discovery -> certifies complete catalog
    cat_sql = "SELECT name FROM sqlite_master WHERE type='table'"
    ecc.observe_query(
        cat_sql,
        "Query result (1/15):\nname\n--------\nitems_g1\nitems_g2\n",
    )
    f1 = ecc.check_pre_query(cat_sql)
    f2a = ecc.check_pre_query("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE '%item%'")
    f2b = ecc.check_pre_query("SELECT COUNT(*) FROM items_g9")

    # 2. Schema discovery + partition majority certification + sibling scale witness
    ecc.observe_query(
        "PRAGMA table_info(items_g2)",
        "Query result (2/15):\ncid | name    | type\n----+---------+--------\n"
        "0   | item_id | TEXT\n1   | main_cat| TEXT\n2   | prc     | INTEGER\n3   | prc_usd | REAL\n",
    )
    f3 = ecc.check_pre_query("SELECT i.nonexistent_col FROM items_g2 AS i")

    ecc.observe_query(
        "SELECT main_cat, prc, prc_usd FROM items_g2 LIMIT 5",
        "Query result (3/15):\nmain_cat        | prc  | prc_usd\n----------------+------+--------\n"
        "All Electronics | 2499 | 24.99\nComputers       | 5999 | 59.99\n"
        "Camera & Photo  | 1999 | 19.99\nAll Electronics | 1499 | 14.99\nComputers       | 3999 | 39.99\n",
    )

    # 3. Attempting to answer from cent-scale `prc` triggers C3b_UNIT_SCALE_MISMATCH
    ecc.observe_query(
        "SELECT ROUND(AVG(prc), 2) AS avg_p FROM items_g2",
        "Query result (4/15):\navg_p\n-------\n3199.00\n",
    )
    bad_cents = ecc.check_pre_answer("3199.00")

    # 4. Querying certified `prc_usd` across the certified electronics partition passes all checks
    ecc.observe_query(
        "SELECT ROUND(AVG(prc_usd), 2) AS avg_usd FROM items_g2",
        "Query result (5/15):\navg_usd\n-------\n31.99\n",
    )
    good_usd = ecc.check_pre_answer("31.99")

    # 5. Universal exclusion anti-join check (C4e) on a fresh episode
    ecc_excl = EpistemicCoverageContract(version="v2.1", carry_stage_certificates=False)
    ecc_excl.start_episode("Find materials that cannot be found in any flawed shipment.")
    ecc_excl.observe_query(
        "PRAGMA table_info(shipments)",
        "Query result (1/15):\ncid | name     | type\n----+----------+-----\n0   | material | TEXT\n1   | status   | TEXT\n",
    )
    ecc_excl.observe_query(
        "SELECT DISTINCT material FROM shipments WHERE status != 'flawed'",
        "Query result (2/15):\nmaterial\n--------\nPapers\nScissors\n",
    )
    bad_c4e = ecc_excl.check_pre_answer("Papers")
    ecc_excl.observe_query(
        "SELECT DISTINCT material FROM shipments EXCEPT SELECT material FROM shipments WHERE status = 'flawed'",
        "Query result (3/15):\nmaterial\n--------\nScissors\n",
    )
    good_c4e = ecc_excl.check_pre_answer("Scissors")

    return {
        "status": "ok",
        "version": "v2.1",
        "model_calls": 0,
        "forward_checks": {
            "duplicate_query_code": f1.code,
            "catalog_filter_code": f2a.code,
            "missing_table_code": f2b.code,
            "missing_column_code": f3.code,
        },
        "backward_checks": {
            "cent_scale_rejected_codes": bad_cents.codes,
            "dollar_scale_accepted": good_usd.accepted,
            "existential_negation_rejected_codes": bad_c4e.codes,
            "anti_join_accepted": good_c4e.accepted,
        },
        "certified_snapshot": ecc.snapshot(),
    }


def _replay_trace(ecc: EpistemicCoverageContract, trace: list[dict[str, Any]]) -> None:
    for step in trace:
        sql = str(step["sql"])
        obs = str(step["observation"])
        ecc.observe_query(sql, obs)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="egab coverage-contract",
        description="Deterministic Bidirectional Epistemic Coverage Contract (ECC) verifier.",
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_demo = sub.add_parser("demo", help="Run offline zero-LLM-call synthetic contract demonstration.")
    p_demo.add_argument("--out", type=Path, default=None, help="Optional non-existent directory to write demo JSON.")

    p_q = sub.add_parser("check-query", help="Check a candidate SQL query against a receipt trace.")
    p_q.add_argument("--sql", required=True, help="Candidate SQL query.")
    p_q.add_argument("--prompt", default="", help="Task prompt.")
    p_q.add_argument("--trace-json", type=Path, default=None, help="JSON list of {sql, observation} dicts.")
    p_q.add_argument("--version", choices=SUPPORTED_VERSIONS, default="v2.1")

    p_a = sub.add_parser("check-answer", help="Check a candidate ANSWER against a receipt trace.")
    p_a.add_argument("--prompt", required=True, help="Task prompt.")
    p_a.add_argument("--answer", required=True, help="Candidate final answer string.")
    p_a.add_argument("--trace-json", type=Path, required=True, help="JSON list of {sql, observation} dicts.")
    p_a.add_argument("--version", choices=SUPPORTED_VERSIONS, default="v2.1")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.subcommand == "demo":
        if args.out is not None:
            if args.out.exists():
                print(f"error: output directory already exists: {args.out}", file=sys.stderr)
                return 2
            args.out.mkdir(parents=True, exist_ok=False)
        payload = run_synthetic_demo()
        text = json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
        if args.out is not None:
            (args.out / "demo-summary.json").write_text(text, encoding="utf-8")
        sys.stdout.write(text)
        return 0

    ecc = EpistemicCoverageContract(version=args.version, carry_stage_certificates=False)
    ecc.start_episode(args.prompt)
    if args.trace_json is not None:
        trace = json.loads(args.trace_json.read_text(encoding="utf-8"))
        if not isinstance(trace, list):
            raise ValueError("--trace-json must contain a JSON array of {sql, observation} objects")
        _replay_trace(ecc, trace)

    if args.subcommand == "check-query":
        dec = ecc.check_pre_query(args.sql)
        out = {
            "intercepted": dec.intercepted,
            "code": dec.code,
            "feedback": dec.feedback,
            "snapshot": ecc.snapshot(),
        }
        print(json.dumps(out, indent=2, ensure_ascii=False, sort_keys=True))
        return 0

    dec_a = ecc.check_pre_answer(args.answer)
    out_a = {
        "accepted": dec_a.accepted,
        "codes": dec_a.codes,
        "messages": dec_a.messages,
        "feedback": dec_a.feedback,
        "snapshot": ecc.snapshot(),
    }
    print(json.dumps(out_a, indent=2, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
