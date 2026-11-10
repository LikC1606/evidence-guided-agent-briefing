"""Conservative parsing of public SQLite receipts; this module never executes SQL.

This is a small recognizer, not a SQL validator. Unsupported syntax is left
unknown. Bounded categorical discovery retains only lexical category labels;
explicit unfiltered samples and column diagnostics have a reusable public-probe
projection. Ordinary aggregate answers remain outside retained knowledge.
``blocked_sql`` accepts raw receipts or the typed projections kept in memory.
Callers without stage-tagged receipts must supply only the current stage.
"""

from __future__ import annotations

from datetime import date, datetime
import hashlib
import json
import re
from typing import Any


_WORD = re.compile(r"[\w$]+", re.UNICODE)
_ERROR = re.compile(r"\bERROR\s*:", re.I)
_TERMINAL = re.compile(
    r"(?im)^\s*(?:Question\s+\d+\s*:\s*)?(?:CORRECT[!.]?|INCORRECT[!.]?|"
    r"Your answer\s*:|Final answer\s*:|Exploratory queries used\s*:|Task completed\b)"
)
_CLAUSES = {"where", "group", "order", "having", "limit", "union", "except", "intersect", "returning"}
_KEYWORDS = _CLAUSES | {
    "select", "from", "join", "inner", "left", "right", "outer", "cross", "full", "on", "as",
    "and", "or", "not", "null", "is", "in", "exists", "like", "glob", "between", "distinct",
    "case", "when", "then", "else", "end", "asc", "desc", "offset", "with", "recursive",
    "by", "collate", "escape", "true", "false", "pragma", "table_info", "table_xinfo",
}


def _tokens(sql: str, *, quoted_kinds: bool = False) -> list[tuple[str, str]]:
    """Keep literals distinct from identifiers; ignore comments and whitespace."""
    result: list[tuple[str, str]] = []
    index = 0
    while index < len(sql):
        char = sql[index]
        if char.isspace():
            index += 1
            continue
        if sql.startswith("--", index):
            end = sql.find("\n", index + 2)
            index = len(sql) if end < 0 else end + 1
            continue
        if sql.startswith("/*", index):
            end = sql.find("*/", index + 2)
            if end < 0:
                return []
            index = end + 2
            continue
        if char in "'\"`[":
            closer = "]" if char == "[" else char
            end = index + 1
            value = ""
            while end < len(sql):
                if sql[end] == closer:
                    if end + 1 < len(sql) and sql[end + 1] == closer:
                        value += closer
                        end += 2
                        continue
                    break
                value += sql[end]
                end += 1
            if end >= len(sql):
                return []
            kind = "literal" if char == "'" else "quoted_id" if char == '"' and quoted_kinds else "id"
            result.append((kind, value if char == "'" else value.casefold()))
            index = end + 1
            continue
        match = _WORD.match(sql, index)
        if match:
            value = match.group()
            result.append(("number" if value.isdigit() else "id", value.casefold()))
            index = match.end()
            continue
        result.append(("symbol", char))
        index += 1
    return result


def _without_limit(tokens: list[tuple[str, str]]) -> list[tuple[str, str]]:
    tokens = list(tokens)
    while tokens and tokens[-1] == ("symbol", ";"):
        tokens.pop()
    depth = 0
    limit = None
    for index, token in enumerate(tokens):
        if token == ("symbol", "("):
            depth += 1
        elif token == ("symbol", ")"):
            depth -= 1
        elif depth == 0 and token == ("id", "limit"):
            limit = index
    if limit is not None:
        tail = tokens[limit + 1:]
        values = [value for _, value in tail]
        if (
            len(tail) == 1 and tail[0][0] == "number"
            or len(tail) == 3 and tail[0][0] == tail[2][0] == "number" and values[1] in {"offset", ","}
        ):
            tokens = tokens[:limit]
    return tokens


def normalize_sql(sql: str) -> str:
    """Normalize tokens, comments and a terminal numeric LIMIT, preserving literals."""
    if not isinstance(sql, str):
        raise ValueError("sql must be a string")
    tokens = _without_limit(_tokens(sql, quoted_kinds=True))
    # A malformed/unrecognized query must not collide with the empty query.
    if not tokens and sql.strip():
        return "unparsed:" + sql.strip()
    return json.dumps(tokens, ensure_ascii=True, separators=(",", ":"))


def _fingerprint(sql: str) -> str:
    return hashlib.sha256(normalize_sql(sql).encode("utf-8")).hexdigest()


def _identifier(tokens: list[tuple[str, str]], index: int) -> tuple[str | None, int]:
    if index >= len(tokens) or tokens[index][0] != "id":
        return None, index
    parts = [tokens[index][1]]
    index += 1
    while index + 1 < len(tokens) and tokens[index] == ("symbol", ".") and tokens[index + 1][0] == "id":
        parts.append(tokens[index + 1][1])
        index += 2
    return ".".join(parts), index


def _table_references(tokens: list[tuple[str, str]]) -> tuple[list[str], dict[str, str], set[int]]:
    tables: list[str] = []
    aliases: dict[str, str] = {}
    occupied: set[int] = set()
    depth = 0
    from_depth: int | None = None
    for index, token in enumerate(tokens):
        value = token[1]
        if token == ("symbol", "("):
            depth += 1
        elif token == ("symbol", ")"):
            depth -= 1
        elif token[0] == "id" and value in _CLAUSES and depth == from_depth:
            from_depth = None
        needs_table = token == ("id", "from") or token == ("id", "join") or token == ("symbol", ",") and depth == from_depth
        if not needs_table:
            continue
        if token == ("id", "from"):
            from_depth = depth
        table, end = _identifier(tokens, index + 1)
        if not table or table in _KEYWORDS:
            continue
        occupied.update(range(index + 1, end))
        if table not in tables:
            tables.append(table)
        aliases[table] = table
        aliases[table.rsplit(".", 1)[-1]] = table
        alias_index = end + (end < len(tokens) and tokens[end] == ("id", "as"))
        if alias_index < len(tokens) and tokens[alias_index][0] == "id" and tokens[alias_index][1] not in _KEYWORDS:
            aliases[tokens[alias_index][1]] = table
            occupied.add(alias_index)
    return tables, aliases, occupied


def _pragma_table(tokens: list[tuple[str, str]], commands: tuple[str, ...] = ("table_info", "table_xinfo")) -> str | None:
    values = [value for _, value in _without_limit(tokens)]
    if len(values) >= 2 and values[0] == "pragma":
        start = 1
        if len(values) > 3 and values[2] == ".":
            start = 3
        if values[start] in commands and values[start + 1:start + 2] == ["("]:
            if values[-1] == ")" and start + 4 == len(values):
                return values[start + 2]
    return None


def _body(observation: str) -> str:
    return re.sub(r"^\s*Query result[^\n]*:\s*\n", "", observation, count=1, flags=re.I).strip()


def _rows(observation: str) -> tuple[list[str], list[list[str]]]:
    """Read runtime column widths before treating literal pipes as delimiters.

    The SQLite producer pads cells to the widths encoded by its ``-+-``
    separator. Legacy unpadded tables remain readable when splitting their
    pipes yields exactly the observed column count. Ambiguous shapes stay
    unknown; extra pieces are never assigned to a guessed column.
    """
    lines = [line for line in _body(observation).splitlines() if line.strip()]
    if len(lines) < 2 or not re.fullmatch(r"[-+|\s]+", lines[1]):
        return [], []
    data_lines = lines[2:]
    # The current runtime adds this separate trailer after its 50-row cap.
    # Requiring all 50 records keeps a footer-like one-column value as data.
    if len(data_lines) == 51 and data_lines[-1].strip() == "... (showing first 50 rows)":
        data_lines = data_lines[:-1]
    widths = lines[1].strip().split("-+-")
    if all(re.fullmatch(r"-+", width) for width in widths):
        spans, start = [], 0
        for width in widths:
            spans.append((start, start + len(width)))
            start += len(width) + 3

        def fixed_row(line):
            if (len(line) > spans[-1][1]
                    or any(line[end:end + 3] != " | " for _, end in spans[:-1])):
                return None
            return [line[start:end].strip() for start, end in spans]

        header = fixed_row(lines[0])
        rows = [fixed_row(line) for line in data_lines]
        if header is not None and all(row is not None for row in rows):
            return header, rows
        if header is not None and len(lines[0].split("|")) != len(header):
            return [], []
    header = [value.strip() for value in lines[0].split("|")]
    rows = [[value.strip() for value in line.split("|")] for line in data_lines]
    if any(len(row) != len(header) for row in rows):
        return [], []
    return header, rows


def _safe_identifier(value: str) -> bool:
    return bool(value) and len(value) <= 128 and not any(ord(char) < 32 for char in value)


def _format(values: list[str]) -> str | None:
    if len(values) < 2:
        return None
    try:
        if all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) and date.fromisoformat(value) for value in values):
            return "ISO 8601 calendar date (YYYY-MM-DD)"
        if all(re.fullmatch(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?", value)
               and datetime.fromisoformat(value.replace("Z", "+00:00")) for value in values):
            return "ISO 8601 date-time"
    except ValueError:
        pass
    return None


def _ddl_schema(tokens: list[tuple[str, str]]) -> dict | None:
    """Recognize CREATE TABLE column declarations, dropping defaults/constraints."""
    if tokens[:2] != [("id", "create"), ("id", "table")]:
        return None
    index = 2
    if tokens[index:index + 3] == [("id", "if"), ("id", "not"), ("id", "exists")]:
        index += 3
    table, index = _identifier(tokens, index)
    if not table or index >= len(tokens) or tokens[index] != ("symbol", "("):
        return None
    parts: list[list[tuple[str, str]]] = [[]]
    depth = 1
    for token in tokens[index + 1:]:
        if token == ("symbol", "("):
            depth += 1
        elif token == ("symbol", ")"):
            depth -= 1
            if depth == 0:
                break
        if token == ("symbol", ",") and depth == 1:
            parts.append([])
        else:
            parts[-1].append(token)
    if depth != 0:
        return None
    columns = []
    constraints = {"primary", "not", "null", "unique", "check", "default", "collate", "references", "generated", "as", "constraint", "foreign"}
    for part in parts:
        if not part or part[0][0] != "id" or part[0][1] in constraints:
            continue
        name = part[0][1]
        type_tokens = []
        for token in part[1:]:
            if token[1] in constraints or token[0] == "literal":
                break
            type_tokens.append(token[1])
        sql_type = " ".join(type_tokens).upper().replace("( ", "(").replace(" )", ")").replace(" , ", ",")
        if not _safe_identifier(name) or len(sql_type) > 80:
            return None
        columns.append({"name": name, "type": sql_type})
    if not columns or len({column["name"] for column in columns}) != len(columns):
        return None
    return {"kind": "table_schema", "table": table, "columns": columns[:32], "complete": len(columns) <= 32}


def _ddl_schemas(text: str) -> list[dict]:
    statements: list[list[tuple[str, str]]] = [[]]
    for token in _tokens(text):
        if token == ("symbol", ";"):
            statements.append([])
        else:
            statements[-1].append(token)
    return [schema for statement in statements if (schema := _ddl_schema(statement)) is not None]


_CATEGORICAL_COLUMNS = {
    "category", "categories", "main_cat", "main_category", "department",
    "brand", "brand_name", "status", "verified_status", "condition", "attr_key", "attribute_key",
    "type", "event_type", "dataset", "dataset_name", "domain",
}
_FLAG_COLUMNS = re.compile(r'verif|\bvrf\b|purchase_flag|status|active|archiv|discontinu', re.I)


def _categorical_profile(tokens: list[tuple[str, str]], tables: list[str], header: list[str], rows: list[list[str]]) -> dict | None:
    """Recognize direct categorical discovery, never an aggregate answer.

    Ordinary categories require at least two distinct observed states,
    including a possible NULL. Flag/status candidates can retain one observed
    state and numeric spellings; this does not select a business meaning.
    NULLs are not labels; wide discoveries retain a bounded subset in observed order.
    A same-column LIKE filter can retain positive label observations with its
    exact scope, including a single label. Other filters, arbitrary text,
    ordinary-category numbers, identifiers, top-ranked values and counts are
    excluded. Each discovery emits one profile. Output never establishes completeness.
    """
    simple = _without_limit(tokens)
    if len(tables) != 1 or not simple or simple[0] != ("id", "select"):
        return None
    if any(token[0] == "id" and token[1] in {"having", "join", "union", "except", "intersect", "with"} for token in simple):
        return None
    distinct = simple[1:2] == [("id", "distinct")]
    column, end = _identifier(simple, 2 if distinct else 1)
    if not column:
        return None
    name = column.rsplit(".", 1)[-1]
    flag = bool(_FLAG_COLUMNS.search(name))
    if name not in _CATEGORICAL_COLUMNS and not flag:
        return None
    if header[:1] != [name]:
        return None
    counted = False
    if not distinct and simple[end:end + 5] == [("symbol", ","), ("id", "count"), ("symbol", "("), ("symbol", "*"), ("symbol", ")")]:
        end += 5
        counted = True
    if len(header) != (2 if counted else 1):
        return None
    if simple[end:end + 1] != [("id", "from")]:
        return None
    table, end = _identifier(simple, end + 1)
    if table != tables[0]:
        return None
    label_filter = None
    if distinct and simple[end:end + 1] == [("id", "where")]:
        filtered_column, filter_end = _identifier(simple, end + 1)
        if (filtered_column != column or simple[filter_end:filter_end + 1] != [("id", "like")]
                or filter_end + 1 >= len(simple) or simple[filter_end + 1][0] != "literal"):
            return None
        pattern = simple[filter_end + 1][1]
        if not 1 <= len(pattern) <= 64 or any(ord(char) < 32 for char in pattern):
            return None
        label_filter = {"column": name, "operator": "LIKE", "pattern": pattern}
        end = filter_end + 2
    if not distinct:
        if simple[end:end + 2] != [("id", "group"), ("id", "by")]:
            return None
        grouped, end = _identifier(simple, end + 2)
        if grouped != column:
            return None
    tail = simple[end:]
    if tail:
        if tail[:2] != [("id", "order"), ("id", "by")]:
            return None
        ordered, order_end = _identifier(tail, 2)
        if ordered != column or tail[order_end:] not in ([], [("id", "asc")], [("id", "desc")]):
            return None
    observed = list(dict.fromkeys(row[0] for row in rows))
    null_observed = any(value.casefold() == "null" for value in observed)
    values = [value for value in observed if value.casefold() != "null"]
    if len(values) + null_observed < (1 if flag or label_filter else 2):
        return None
    if any(not 1 <= len(value) <= 64
           or not re.fullmatch(r"[\w /&(),.'+-]+", value, re.UNICODE)
           or not flag and (not any(char.isalpha() for char in value)
                            or value.casefold() in {"null", "none", "n/a"}) for value in values):
        return None
    selected, characters = [], 0
    for value in values:
        if len(selected) == 8:
            break
        if characters + len(value) <= 256:
            selected.append(value)
            characters += len(value)
    return {"kind": "categorical_profile", "table": table, "column": name,
            "values": sorted(selected), "complete": False,
            "null_observed": null_observed, "observed_label_count": len(values),
            "retained_label_count": len(selected), "omitted_label_count": len(values) - len(selected),
            "observed_scope": ("filtered_distinct" if label_filter else
                               "unfiltered_distinct" if distinct else "unfiltered_group_by"),
            **({"filter": label_filter} if label_filter else {})}


def _declared_foreign_keys(table: str, header: list[str], rows: list[list[str]]) -> list[dict]:
    required = {"id", "seq", "table", "from", "to"}
    if not required <= set(header):
        return []
    positions = {name: header.index(name) for name in required}
    groups: dict[str, list[tuple[int, str, str, str]]] = {}
    for row in rows:
        identifier, sequence = row[positions["id"]], row[positions["seq"]]
        target, source, destination = (row[positions[name]].casefold() for name in ("table", "from", "to"))
        if not identifier.isdigit() or not sequence.isdigit() or any(not _safe_identifier(value) or value == "null" for value in (target, source, destination)):
            return []
        groups.setdefault(identifier, []).append((int(sequence), target, source, destination))
    relations = []
    for parts in groups.values():
        parts.sort()
        if len(parts) > 8 or [part[0] for part in parts] != list(range(len(parts))) or len({part[1] for part in parts}) != 1:
            continue
        relations.append({"kind": "declared_relation", "relation_type": "foreign_key", "table": table,
                          "columns": [part[2] for part in parts], "referenced_table": parts[0][1],
                          "referenced_columns": [part[3] for part in parts]})
    return relations


def _ddl_relations(text: str) -> list[dict]:
    """Keep declared keys only; matching names are never a join declaration."""
    statements: list[list[tuple[str, str]]] = [[]]
    for token in _tokens(text):
        if token == ("symbol", ";"):
            statements.append([])
        else:
            statements[-1].append(token)
    relations = []
    for statement in statements:
        schema = _ddl_schema(statement)
        if schema is None:
            continue
        start = statement.index(("symbol", "("))
        parts: list[list[tuple[str, str]]] = [[]]
        depth = 1
        for token in statement[start + 1:]:
            depth += token == ("symbol", "(")
            depth -= token == ("symbol", ")")
            if not depth:
                break
            if token == ("symbol", ",") and depth == 1:
                parts.append([])
            else:
                parts[-1].append(token)
        known = {column["name"] for column in schema["columns"]}
        for part in parts:
            if part[:1] == [("id", "constraint")] and len(part) > 2:
                part = part[2:]
            primary = part[:2] == [("id", "primary"), ("id", "key")]
            foreign = part[:2] == [("id", "foreign"), ("id", "key")]
            if primary or foreign:
                if part[2:3] != [("symbol", "(")]:
                    continue
                end = next((i for i in range(3, len(part)) if part[i] == ("symbol", ")")), None)
                if end is None:
                    continue
                source_tokens = part[3:end]
                if not source_tokens or any(token[0] != "id" if i % 2 == 0 else token != ("symbol", ",") for i, token in enumerate(source_tokens)) or len(source_tokens) % 2 == 0:
                    continue
                columns = [token[1] for token in source_tokens[::2]]
                tail = part[end + 1:]
            elif part and part[0][0] == "id" and part[0][1] in known:
                columns = [part[0][1]]
                primary = any(part[i:i + 2] == [("id", "primary"), ("id", "key")] for i in range(1, len(part) - 1))
                ref = next((i for i, token in enumerate(part) if token == ("id", "references")), None)
                tail = [] if ref is None else part[ref:]
                foreign = ref is not None
            else:
                continue
            if len(columns) > 8 or not set(columns) <= known:
                continue
            if primary:
                relations.append({"kind": "declared_relation", "relation_type": "primary_key",
                                  "table": schema["table"], "columns": columns})
            if not foreign or tail[:1] != [("id", "references")]:
                continue
            target, end = _identifier(tail, 1)
            if not target or tail[end:end + 1] != [("symbol", "(")]:
                continue
            finish = next((i for i in range(end + 1, len(tail)) if tail[i] == ("symbol", ")")), None)
            if finish is None:
                continue
            destination_tokens = tail[end + 1:finish]
            if not destination_tokens or len(destination_tokens) % 2 == 0 or any(token[0] != "id" if i % 2 == 0 else token != ("symbol", ",") for i, token in enumerate(destination_tokens)):
                continue
            destination = [token[1] for token in destination_tokens[::2]]
            if len(columns) == len(destination):
                relations.append({"kind": "declared_relation", "relation_type": "foreign_key",
                                  "table": schema["table"], "columns": columns,
                                  "referenced_table": target, "referenced_columns": destination})
    return relations


def _catalog_with_sql(observation: str) -> list[tuple[str, str]]:
    lines = _body(observation).splitlines()
    if len(lines) < 2 or [part.strip() for part in lines[0].split("|")] != ["name", "sql"] or not re.fullmatch(r"[-+|\s]+", lines[1]):
        return []
    records: list[tuple[str, str]] = []
    name, ddl = None, []
    for line in lines[2:]:
        parts = line.split("|", 1)
        if len(parts) == 2 and _safe_identifier(parts[0].strip()) and re.match(r"\s*CREATE\b", parts[1], re.I):
            if name is not None:
                records.append((name, "\n".join(ddl)))
            name, ddl = parts[0].strip().casefold(), [parts[1]]
        elif name is not None:
            ddl.append(line)
    if name is not None:
        records.append((name, "\n".join(ddl)))
    return records


def _catalog_tables_only(tokens: list[tuple[str, str]]) -> bool:
    """A name-only catalog result cannot distinguish tables from indexes/views."""
    if any(token in {( "id", "or"), ("id", "union"), ("id", "except"), ("id", "intersect")} for token in tokens):
        return False
    try:
        index = tokens.index(("id", "where")) + 1
    except ValueError:
        return False
    if tokens[index:index + 3] != [("id", "type"), ("symbol", "="), ("literal", "table")]:
        return False
    tail = _without_limit(tokens)[index + 3:]
    return not tail or tail[0] in {("id", "and"), ("id", "order"), ("id", "group"), ("id", "limit")}


def _complete_catalog(tokens: list[tuple[str, str]]) -> bool:
    """Only an unfiltered table catalog may supersede a complete table list."""
    tokens = list(tokens)
    while tokens and tokens[-1] == ("symbol", ";"):
        tokens.pop()
    try:
        index = tokens.index(("id", "where")) + 1
    except ValueError:
        return False
    if tokens[index:index + 3] != [("id", "type"), ("symbol", "="), ("literal", "table")]:
        return False
    tail = tokens[index + 3:]
    if not tail:
        return True
    # Ordering changes presentation, not membership. Any additional predicate,
    # LIMIT, grouping or other unsupported suffix makes the discovery partial.
    return tail[:2] == [("id", "order"), ("id", "by")] and bool(tail[2:]) and all(
        token in {("id", "name"), ("id", "sql"), ("id", "asc"), ("id", "desc"), ("symbol", ",")}
        for token in tail[2:]
    )


def _probe_projections(tokens):
    """Split one SELECT list, without admitting another SQL scope."""
    parts, aliases, start, depth = [], {}, 1, 0
    for index, token in enumerate(tokens[1:], 1):
        if depth == 0 and token in {('symbol', ','), ('id', 'from')}:
            part = tokens[start:index]
            if part[-2:-1] == [('id', 'as')] and part[-1][0] == 'id':
                aliases[part[-1][1]] = part[:-2]
                part = part[:-2]
            parts.append(part)
            if token == ('id', 'from'):
                return parts, index, aliases
            start = index + 1
        elif token == ('symbol', '('):
            depth += 1
        elif token == ('symbol', ')'):
            depth -= 1
    return [], 0, {}


def _probe_column(tokens, table):
    name, end = _identifier(tokens, 0)
    if not name or end != len(tokens) or not _safe_identifier(name):
        return None
    if '.' in name and name.rsplit('.', 1)[0] != table:
        return None
    return name.rsplit('.', 1)[-1]


def _raw_format_column(parts, aliases, tail, table, rows):
    """Recognize type/length groups and raw ranges of exactly one column."""
    if len(parts) != 5 or tail[:2] != [('id', 'group'), ('id', 'by')] or len(rows) > 16:
        return None

    def expression(part):
        if part == [('id', 'count'), ('symbol', '('), ('symbol', '*'), ('symbol', ')')]:
            return 'count', None
        if (len(part) < 4 or part[0] not in {('id', name) for name in ('typeof', 'length', 'min', 'max')}
                or part[1] != ('symbol', '(') or part[-1] != ('symbol', ')')):
            return None
        function, raw = part[0][1], part[2:-1]
        if function == 'length' and raw[:2] == [('id', 'cast'), ('symbol', '(')]:
            if raw[-3:] != [('id', 'as'), ('id', 'text'), ('symbol', ')')]:
                return None
            raw = raw[2:-3]
        column = _probe_column(raw, table)
        return (function, column) if column else None

    selected = [expression(part) for part in parts]
    if (any(item is None for item in selected)
            or {item[0] for item in selected} != {'typeof', 'length', 'count', 'min', 'max'}):
        return None
    columns = {column for _, column in selected if column is not None}
    if len(columns) != 1:
        return None
    column = next(iter(columns))
    groups, part, depth = [], [], 0
    for token in tail[2:]:
        if token == ('symbol', ',') and depth == 0:
            groups.append(part)
            part = []
            continue
        part.append(token)
        if token == ('symbol', '('):
            depth += 1
        elif token == ('symbol', ')'):
            depth -= 1
    groups.append(part)
    expanded = [aliases.get(group[0][1], group) if len(group) == 1 and group[0][0] == 'id'
                and group[0][1] != column else group for group in groups]
    indexes = {item[0]: index for index, item in enumerate(selected)}
    if (len(groups) != 2 or {tuple(group) for group in expanded}
            != {tuple(parts[indexes['typeof']]), tuple(parts[indexes['length']])}):
        return None
    observed = set()
    for row in rows:
        storage, length, count = (row[indexes[name]] for name in ('typeof', 'length', 'count'))
        if (storage not in {'null', 'integer', 'real', 'text', 'blob'}
                or not count.isdigit() or int(count) <= 0
                or (length.upper() != 'NULL' if storage == 'null' else not length.isdigit())
                or (storage, length) in observed or any(len(value) > 128 for value in row)):
            return None
        observed.add((storage, length))
    return column


def _candidate_link_probe(tokens, tables, header, rows):
    """Recognize the bounded two-link disagreement observation, not a relation.

    This is the assistance module's small comparison shape. The returned
    property locates observed SQL/rows only; it never chooses a candidate.
    """
    if (len(tables) != 2 or not rows or tokens.count(('id', 'select')) != 1
            or tokens[-2:-1] != [('id', 'limit')] or tokens[-1][0] != 'number'
            or not re.fullmatch(r'[1-5]', tokens[-1][1])):
        return None
    limit = int(tokens[-1][1])
    if not 1 <= limit <= 5 or len(rows) > limit or any(len(value) > 300 for row in rows for value in row):
        return None
    parts, source, fields = _probe_projections(tokens)
    required = {'review_row_id', 'link_1', 'link_2',
                'product_key_1', 'product_title_1', 'product_key_2', 'product_title_2'}
    optional = {'review_title', 'review_excerpt', 'product_price_1', 'product_price_2'}
    if (not required.issubset(fields) or set(fields) - required - optional
            or len(parts) != len(fields) or list(fields) != [name.casefold() for name in header]
            or ('product_price_1' in fields) != ('product_price_2' in fields)):
        return None

    def qualified(part):
        return (part[0][1], part[2][1]) if (len(part) == 3 and part[0][0] == part[2][0] == 'id'
                and part[1] == ('symbol', '.')) else None

    references = {name: qualified(part) for name, part in fields.items() if name != 'review_excerpt'}
    if not all(references.values()):
        return None
    review_alias, row_key = references['review_row_id']
    links = [references['link_' + str(index)] for index in (1, 2)]
    if (any(alias != review_alias for alias, _ in links) or links[0] == links[1]
            or any(not re.fullmatch(r'(?:product|item|ref)_?(?:id|key)', name) for _, name in links)):
        return None
    product_aliases = [references['product_key_' + str(index)][0] for index in (1, 2)]
    if len({review_alias, *product_aliases}) != 3:
        return None
    for label in ('key', 'title', 'price'):
        selected = [references.get('product_' + label + '_' + str(index)) for index in (1, 2)]
        if selected[0] is None:
            continue
        if ([item[0] for item in selected] != product_aliases or selected[0][1] != selected[1][1]
                or label == 'title' and selected[0][1] not in {'ttl', 'title', 'product_name'}
                or label == 'price' and not re.search(r'(?:^|_)(?:prc|price|cost)(?:_|$)', selected[0][1])):
            return None
    if ('review_title' in references and (references['review_title'][0] != review_alias
                                         or references['review_title'][1] not in {'ttl', 'title'})):
        return None
    excerpt_column, excerpt_chars = None, None
    if 'review_excerpt' in fields:
        part = fields['review_excerpt']
        if (part[:2] != [('id', 'substr'), ('symbol', '(')]
                or part[5:8] != [('symbol', ','), ('number', '1'), ('symbol', ',')]
                or len(part) != 10 or part[-1] != ('symbol', ')') or part[-2][0] != 'number'
                or not re.fullmatch(r'[1-9][0-9]{0,2}', part[-2][1])):
            return None
        reference = qualified(part[2:5])
        excerpt_chars = int(part[-2][1])
        if (reference is None or reference[0] != review_alias
                or reference[1] not in {'body', 'review_body', 'review_text'} or not 1 <= excerpt_chars <= 240):
            return None
        excerpt_column = reference[1]

    # Parse only the fixed FROM/two LEFT JOIN tail; arbitrary joins, filters,
    # ordering, subqueries and aggregates cannot gain probe status this way.
    cursor = source
    for index, (table, alias) in enumerate([(tables[0], review_alias),
                                          *[(tables[1], alias) for alias in product_aliases]]):
        prefix = [('id', 'from')] if index == 0 else [('id', 'left'), ('id', 'join')]
        if tokens[cursor:cursor + len(prefix)] != prefix:
            return None
        actual, cursor = _identifier(tokens, cursor + len(prefix))
        if actual != table:
            return None
        cursor += tokens[cursor:cursor + 1] == [('id', 'as')]
        if tokens[cursor:cursor + 1] != [('id', alias)]:
            return None
        cursor += 1
        if index:
            left, right = fields['link_' + str(index)], fields['product_key_' + str(index)]
            if (tokens[cursor:cursor + 1] != [('id', 'on')]
                    or tokens[cursor + 1:cursor + 8] not in (left + [('symbol', '=')] + right,
                                                           right + [('symbol', '=')] + left)):
                return None
            cursor += 8
    tail = ([('id', 'where')] + fields['link_1'] + [('id', 'is'), ('id', 'not')] + fields['link_2']
            + [('id', 'order'), ('id', 'by')] + fields['review_row_id'])
    remaining = tokens[cursor:-2]
    if remaining not in (tail, tail + [('id', 'asc')]):
        return None
    columns = list(dict.fromkeys([*(column for _, column in references.values()),
                                  *([excerpt_column] if excerpt_column else [])]))
    return {'kind': 'public_probe', 'purpose': 'candidate_link_comparison', 'table': tables[0],
            'related_tables': [tables[1]], 'columns': columns,
            'sample_limit': limit, 'observed_row_count': len(rows),
            'observed_scope': 'candidate_disagreement_rows',
            **({'excerpt_chars': excerpt_chars} if excerpt_column else {}),
            'values_sha256': hashlib.sha256(json.dumps(rows, ensure_ascii=True).encode()).hexdigest()}


def _public_probe(tokens, tables, header, rows):
    """Recognize bounded exploration, never a task-filtered or final statistic.

    A probe's original public body is retained by the memory bank. The typed
    property grants only this narrow observation shape, not units or identity.
    """
    tokens = list(tokens)
    if tokens[-1:] == [('symbol', ';')]:
        tokens.pop()
    if tokens[:1] == [('id', 'select')] and (comparison := _candidate_link_probe(tokens, tables, header, rows)):
        return comparison
    if (tokens[:1] != [('id', 'select')] or len(tables) != 1 or not rows
            or tokens.count(('id', 'select')) != 1 or ('symbol', ';') in tokens):
        return None
    parts, source, aliases = _probe_projections(tokens)
    if not 2 <= len(parts) <= 16 or len(parts) != len(header):
        return None
    table, end = _identifier(tokens, source + 1)
    if table != tables[0]:
        return None
    tail = tokens[end:]
    columns = []
    purpose, limit = None, None
    if (len(tail) == 2 and tail[0] == ('id', 'limit') and tail[1][0] == 'number'
            and 1 <= int(tail[1][1]) <= 10 and len(parts) <= 8):
        limit = int(tail[1][1])
        # No aliases, expressions, ordering, predicates, joins or subqueries.
        for part, heading in zip(parts, header):
            column = _probe_column(part, table)
            if not column or heading.casefold() != column:
                return None
            columns.append(column)
        if len(rows) > limit or any(len(value) > 300 for row in rows for value in row):
            return None
        purpose = 'row_sample'
    elif column := _raw_format_column(parts, aliases, tail, table, rows):
        columns, purpose = [column], 'raw_format_profile'
    elif not tail and len(rows) == 1:
        counted, total = [], 0
        for part in parts:
            if part[:2] != [('id', 'count'), ('symbol', '(')] or part[-1:] != [('symbol', ')')]:
                break
            if part[2:-1] == [('symbol', '*')]:
                total += 1
            elif column := _probe_column(part[2:-1], table):
                counted.append(column)
            else:
                break
        else:
            if (total == 1 and len(counted) >= 2 and len(set(counted)) == len(counted)
                    and all(re.fullmatch(r'\d+', value) for value in rows[0])):
                columns, purpose = counted, 'column_coverage'
        if purpose is None:
            # Admit only paired missingness SUMs and MIN/MAX of that pair's
            # scale, with both directions present. A raw MIN/MAX, AVG, SUM of
            # values or a lone ratio is not this diagnostic.
            missing, eligible_missing, scales, observed_columns = set(), set(), set(), []
            for part in parts:
                if part[1:2] != [('symbol', '(')] or part[-1:] != [('symbol', ')')]:
                    return None
                function = part[0]
                body = part[2:-1]
                if function == ('id', 'sum'):
                    try:
                        conjunction = body.index(('id', 'and'))
                    except ValueError:
                        return None
                    left, right = body[:conjunction], body[conjunction + 1:]
                    if right[-2:] != [('id', 'is'), ('id', 'null')]:
                        return None
                    if left[-3:] == [('id', 'is'), ('id', 'not'), ('id', 'null')]:
                        destination = missing
                    elif left[-3:] in ([('symbol', '!'), ('symbol', '='), ('number', '0')],
                                       [('symbol', '<'), ('symbol', '>'), ('number', '0')]):
                        destination = eligible_missing
                    else:
                        return None
                    a = _probe_column(left[:-3], table)
                    b = _probe_column(right[:-2], table)
                    if not a or not b or a == b:
                        return None
                    destination.add((a, b))
                elif function in {('id', 'min'), ('id', 'max')}:
                    try:
                        division = body.index(('symbol', '/'))
                    except ValueError:
                        return None
                    numerator, denominator = body[:division], body[division + 1:]
                    if numerator[:2] == [('id', 'cast'), ('symbol', '(')]:
                        if numerator[-3:] != [('id', 'as'), ('id', 'real'), ('symbol', ')')]:
                            return None
                        numerator = numerator[2:-3]
                    if (denominator[:2] != [('id', 'nullif'), ('symbol', '(')]
                            or denominator[-3:] != [('symbol', ','), ('number', '0'), ('symbol', ')')]):
                        return None
                    a = _probe_column(numerator, table)
                    b = _probe_column(denominator[2:-3], table)
                    if not a or not b or a == b:
                        return None
                    scales.add((function[1], a, b))
                else:
                    return None
                observed_columns.extend((a, b))
            pairs = {(a, b) for _, a, b in scales}
            if (not pairs or any({('min', a, b), ('max', a, b)} - scales for a, b in pairs)
                    or any({(a, b), (b, a)} - missing for a, b in pairs)
                    or missing != {(a, b) for x, y in pairs for a, b in ((x, y), (y, x))}
                    or not eligible_missing.issubset(missing)
                    or not all(value.upper() == 'NULL' or re.fullmatch(
                        r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?', value)
                               for value in rows[0])):
                return None
            columns = list(dict.fromkeys(observed_columns))
            purpose = 'numeric_relationship'
    if purpose is None or len(set(columns)) < (1 if purpose == 'raw_format_profile' else 2):
        return None
    result = {'kind': 'public_probe', 'purpose': purpose, 'table': table,
              'columns': list(dict.fromkeys(columns)),
              'values_sha256': hashlib.sha256(json.dumps(rows, ensure_ascii=True).encode()).hexdigest()}
    if limit is not None:
        result['sample_limit'] = limit
        result['observed_row_count'] = len(rows)
    return result


def annotate_receipt(action: dict, observation: str) -> dict:
    """Classify public receipts and project bounded observed properties.

    ``normalized_sql`` is for an in-flight repeat guard. Ordinary metadata
    retains only its fingerprint and typed projection; recognized public
    probes may retain their bounded original action and observation as well.
    Empty PRAGMA output does not establish that a table is absent. Numeric
    magnitudes never establish units, timestamp epochs or category mappings.
    """
    result: dict[str, Any] = {
        "outcome": "unknown", "error_kind": None, "tables": [], "missing_identifier": None,
        "schema": {}, "knowledge": [], "normalized_sql": "", "sql_fingerprint": "",
    }
    if not isinstance(action, dict) or not isinstance(observation, str):
        return result
    if str(action.get("action", "")).upper() == "ANSWER" or _TERMINAL.search(observation):
        result["outcome"] = "terminal"
        return result
    if str(action.get("action", "")).upper() != "QUERY" or not isinstance(action.get("content"), str):
        return result
    sql = action["content"]
    tokens = _tokens(sql)
    tables, _, _ = _table_references(tokens)
    pragma = _pragma_table(tokens)
    foreign_keys = _pragma_table(tokens, ("foreign_key_list",))
    if pragma or foreign_keys:
        tables = [pragma or foreign_keys]
    result.update(tables=tables, normalized_sql=normalize_sql(sql), sql_fingerprint=_fingerprint(sql))
    body = _body(observation)
    error = _ERROR.search(observation)
    if error or "You can only execute one statement at a time" in observation:
        result["outcome"] = "error"
        result["error_kind"] = "other"
        for kind, pattern in (
            ("missing_table", r"no such table:\s*([^\r\n]+)"),
            ("missing_column", r"no such column:\s*([^\r\n]+)"),
        ):
            match = re.search(pattern, observation, re.I)
            if match:
                missing = match.group(1).strip().strip("`\"[]").casefold()
                result.update(error_kind=kind, missing_identifier=missing)
                if _safe_identifier(missing) and tables:
                    result["knowledge"] = [{"kind": kind, "tables": tables, "identifier": missing,
                                             "scope": "table" if len(tables) == 1 else "query"}]
                return result
        if "You can only execute one statement at a time" in observation:
            result["error_kind"] = "multiple_statements"
            result["knowledge"] = [{"kind": "multiple_statements"}]
        elif "syntax error" in observation.casefold():
            result["error_kind"] = "syntax"
        return result
    if not body or "(no results)" in body.casefold():
        result["outcome"] = "empty"
        return result
    # Require a recognized result envelope, table, or .tables output. Arbitrary
    # prose such as "the operation succeeded" is not database evidence.
    header, rows = _rows(observation)
    is_tables_command = _without_limit(tokens) == [("symbol", "."), ("id", "tables")]
    is_schema_command = _without_limit(tokens) == [("symbol", "."), ("id", "schema")]
    if not header and not is_tables_command and not is_schema_command and not observation.lstrip().lower().startswith("query result"):
        return result
    result["outcome"] = "success"
    if is_schema_command:
        schemas = _ddl_schemas(body)
        if schemas:
            result.update(schema={"kind": "catalog_schema", "tables": [item["table"] for item in schemas], "complete": False}, knowledge=[*schemas, *_ddl_relations(body)])
        return result
    if foreign_keys:
        result["knowledge"] = _declared_foreign_keys(foreign_keys, header, rows)
        return result
    if pragma and {"cid", "name", "type"} <= set(header):
        names = {name: header.index(name) for name in ("cid", "name", "type")}
        columns = []
        for row in rows:
            name, sql_type = row[names["name"]], row[names["type"]]
            if not row[names["cid"]].isdigit() or not _safe_identifier(name) or len(sql_type) > 80:
                return result
            columns.append({"name": name.casefold(), "type": sql_type.upper()})
        if columns and len({column["name"] for column in columns}) == len(columns):
            schema = {"kind": "table_schema", "table": pragma, "columns": columns[:32], "complete": len(columns) < 50 and len(columns) <= 32}
            keys = []
            if "pk" in header:
                index = header.index("pk")
                if all(row[index].isdigit() for row in rows):
                    keys = sorted((int(row[index]), row[names["name"]].casefold()) for row in rows if int(row[index]) > 0)
            relations = []
            if keys and [position for position, _ in keys] == list(range(1, len(keys) + 1)) and len(keys) <= 8:
                relations = [{"kind": "declared_relation", "relation_type": "primary_key",
                              "table": pragma, "columns": [name for _, name in keys]}]
            result.update(schema=schema, knowledge=[schema, *relations])
        return result
    values = [value for _, value in _without_limit(tokens)]
    # A single-column catalog DDL read is the same public structure as .schema
    # or SELECT name, sql. Keep the parser at this receipt seam so downstream
    # assistance does not depend on the actor choosing a particular spelling.
    if (len(values) >= 4 and values[:3] == ['select', 'sql', 'from']
            and tables == [values[3]] and values[3] in {
                'sqlite_master', 'sqlite_schema', 'main.sqlite_master', 'main.sqlite_schema'}
            and header == ['sql'] and tokens.count(('id', 'select')) == 1):
        schemas, relations = [], []
        for row in rows:
            schemas.extend(_ddl_schemas(row[0]))
            relations.extend(_ddl_relations(row[0]))
        if schemas:
            result.update(schema={'kind': 'catalog_schema', 'tables': [item['table'] for item in schemas],
                                  'complete': False}, knowledge=[*schemas, *relations])
        return result
    catalog_query = (
        len(values) >= 4 and values[:3] == ["select", "name", "from"]
        and values[3] in {"sqlite_master", "sqlite_schema", "main.sqlite_master", "main.sqlite_schema"}
        and tables == [values[3]] and header == ["name"] and _catalog_tables_only(tokens)
    )
    catalog_sql_query = (
        values[:5] == ["select", "name", ",", "sql", "from"]
        and len(values) >= 6 and values[5] in {"sqlite_master", "sqlite_schema"} and tables == [values[5]] and _catalog_tables_only(tokens)
    )
    if catalog_sql_query:
        records = _catalog_with_sql(observation)
        schemas = []
        names = []
        for name, ddl in records:
            names.append(name)
            extracted = _ddl_schemas(ddl)
            schemas.extend(item for item in extracted if item["table"].rsplit(".", 1)[-1] == name)
            schemas.extend(item for item in _ddl_relations(ddl) if item["table"].rsplit(".", 1)[-1] == name)
        if names:
            complete = len(records) < 50 and _complete_catalog(tokens)
            lists = [{"kind": "table_list", "tables": names[index:index + 16], "complete": complete and len(names) <= 16} for index in range(0, len(names), 16)]
            result.update(schema={"kind": "catalog_schema", "tables": names, "complete": complete}, knowledge=[*lists, *schemas])
        return result
    if is_tables_command or catalog_query:
        names = [line.strip() for line in body.splitlines() if line.strip()] if is_tables_command else [row[0] for row in rows]
        if names and len(names) <= 128 and all(_safe_identifier(name) for name in names):
            complete = is_tables_command or len(names) < 50 and _complete_catalog(tokens)
            # A filtered catalog query confirms presence only, never absence.
            names = list(dict.fromkeys(name.casefold() for name in names))
            schemas = [{"kind": "table_list", "tables": names[index:index + 16], "complete": complete and len(names) <= 16} for index in range(0, len(names), 16)]
            result.update(schema={"kind": "table_list", "tables": names, "complete": complete}, knowledge=schemas)
        return result
    profile = _categorical_profile(tokens, tables, header, rows)
    if profile:
        result["knowledge"] = [profile]
        return result
    if len(sql) + len(observation) <= 6000 and (probe := _public_probe(tokens, tables, header, rows)):
        result['knowledge'] = [probe]
        return result
    # A plain sampled column can establish its format, not its values or units.
    simple = _without_limit(tokens)
    if len(tables) == 1 and len(header) == 1 and len(simple) >= 4 and simple[0] == ("id", "select"):
        column, end = _identifier(simple, 1)
        if column and end < len(simple) and simple[end] == ("id", "from") and column.rsplit(".", 1)[-1] == header[0].casefold():
            value_format = _format([row[0] for row in rows])
            if value_format:
                result["knowledge"] = [{"kind": "value_format", "table": tables[0], "column": column.rsplit(".", 1)[-1], "format": value_format}]
    return result


def _annotation(receipt: dict) -> dict:
    if receipt.get("instance_complete") is True:
        return {"outcome": "terminal"}
    if isinstance(receipt.get("action"), dict) and isinstance(receipt.get("observation"), str):
        return annotate_receipt(receipt["action"], receipt["observation"])
    # Accept the deliberately SQL-free evidence projection from snapshots.
    if receipt.get("outcome") in {"success", "error", "empty", "terminal", "unknown"}:
        return receipt
    return {}


def _column_references(tokens: list[tuple[str, str]]) -> list[tuple[str | None, str]]:
    tables, aliases, occupied = _table_references(tokens)
    references = []
    index = 0
    while index < len(tokens):
        if tokens[index] == ("id", "nulls") and tokens[index + 1:index + 2] in ([("id", "first")], [("id", "last")]):
            # These are ORDER BY modifiers, not references to similarly named
            # columns. Keep FIRST/LAST usable as real columns elsewhere.
            index += 2
            continue
        if index in occupied or tokens[index][0] != "id" or tokens[index][1] in _KEYWORDS:
            index += 1
            continue
        identifier, end = _identifier(tokens, index)
        if end < len(tokens) and tokens[end] == ("symbol", "(") or index > 0 and tokens[index - 1] == ("id", "as"):
            index = end
            continue
        if identifier:
            parts = identifier.rsplit(".", 1)
            references.append((aliases.get(parts[0]) if len(parts) == 2 else None, parts[-1]))
        index = max(end, index + 1)
    return references


def _simple_scope(tokens: list[tuple[str, str]]) -> bool:
    """Do not generalize errors through CTEs, subqueries or output aliases."""
    words = [value for kind, value in tokens if kind == "id"]
    if any(word in {"with", "join", "union", "except", "intersect", "as", "indexed", "collate", "window", "over", "filter"} for word in words) or words.count("select") != 1:
        return False
    try:
        start = tokens.index(("id", "select")) + 1
        end = tokens.index(("id", "from"), start)
    except ValueError:
        return False
    _, table_end = _identifier(tokens, end + 1)
    if table_end < len(tokens) and tokens[table_end] == ("symbol", "("):
        return False
    if any(token in {("symbol", ":"), ("symbol", "@")} or token[0] == "id" and token[1].startswith("$") for token in tokens):
        return False
    # An implicit output alias can shadow an otherwise missing column in ORDER
    # BY, GROUP BY or HAVING. Ambiguous expressions are deliberately left alone.
    projection = tokens[start:end]
    if projection[:1] == [("id", "distinct")]:
        projection = projection[1:]
    segments: list[list[tuple[str, str]]] = [[]]
    depth = 0
    for token in projection:
        depth += token == ("symbol", "(")
        depth -= token == ("symbol", ")")
        if token == ("symbol", ",") and depth == 0:
            segments.append([])
        else:
            segments[-1].append(token)
    for segment in segments:
        if len(segment) > 1 and segment[-1][0] == "id" and segment[-2] != ("symbol", "."):
            return False
    return True


def blocked_sql(sql: str, receipts: list[dict]) -> str | None:
    """Explain a known same-stage failure without running the proposed SQL.

    Error observations cannot establish successful schema or units. Fresh
    successful schema observations can discharge an older missing-object guard.
    Ambiguous multi-table errors block repeats, not every use of that column.
    """
    if not isinstance(sql, str) or not isinstance(receipts, list):
        raise ValueError("sql must be a string and receipts must be a list")
    stage = next((receipt["stage"] for receipt in reversed(receipts) if isinstance(receipt, dict) and "stage" in receipt), None)
    annotations = [_annotation(receipt) for receipt in receipts if isinstance(receipt, dict) and (stage is None or receipt.get("stage") == stage)]
    failures: list[dict] = []
    for annotation in annotations:
        if annotation.get("outcome") == "error":
            failures.append(annotation)
        elif annotation.get("outcome") == "success":
            schema = annotation.get("schema", {})
            present = set(schema.get("tables", [])) if schema.get("kind") in {"table_list", "catalog_schema"} else set()
            schemas = [schema] if schema.get("kind") == "table_schema" else [item for item in annotation.get("knowledge", []) if item.get("kind") == "table_schema"]
            column_map = {item["table"]: {column.get("name") for column in item.get("columns", []) if isinstance(column, dict)} for item in schemas}
            failures = [failure for failure in failures if not (
                annotation.get("sql_fingerprint") and annotation.get("sql_fingerprint") == failure.get("sql_fingerprint")
                or failure.get("error_kind") == "missing_table" and failure.get("missing_identifier") in present | set(column_map)
                or failure.get("error_kind") == "missing_column" and len(failure.get("tables", [])) == 1
                and str(failure.get("missing_identifier", "")).rsplit(".", 1)[-1] in column_map.get(failure["tables"][0], set())
            )]
    tokens = _tokens(sql)
    tables, _, _ = _table_references(tokens)
    pragma = _pragma_table(tokens)
    if pragma:
        tables = [pragma]
    references = _column_references(tokens)
    fingerprint = _fingerprint(sql)
    # SQLite may treat a double-quoted unresolved identifier as a string
    # literal, depending on connection settings. Do not predict that choice.
    simple_scope = _simple_scope(tokens) and '"' not in sql
    for failure in reversed(failures):
        kind, missing = failure.get("error_kind"), failure.get("missing_identifier")
        if failure.get("sql_fingerprint") == fingerprint:
            return f"This SQL operation already failed in the current stage ({kind or 'error'}); inspect fresh schema before retrying."
        if kind == "multiple_statements" and any(token == ("symbol", ";") for token in _without_limit(tokens)):
            return "This interface already rejected multiple SQL statements; submit one statement at a time."
        if simple_scope and kind == "missing_table" and missing in tables:
            return f"Table `{missing}` was reported missing in the current stage; verify it with schema discovery before querying it."
        if simple_scope and kind == "missing_column" and isinstance(missing, str):
            failed_tables = failure.get("tables", [])
            column = missing.rsplit(".", 1)[-1]
            # With joins, an unqualified column could resolve in another table.
            if len(failed_tables) == 1 and any(
                name == column and (table == failed_tables[0] or table is None and tables == failed_tables)
                for table, name in references
            ):
                return f"Column `{missing}` was unresolved for `{failed_tables[0]}` in this stage; inspect current columns before reuse."
    return None
