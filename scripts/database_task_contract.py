"""Public-task checklists and conservative SQL/answer diagnostics.

This module never executes SQL, calls a model, or loads benchmark files. It is
an evidence-gap recognizer rather than a SQL semantic validator. In particular,
unrecognized syntax and unresolved column meanings produce warnings, not vetoes.
Only the current task's nonterminal QUERY receipts belong in ``receipts``.
"""

from __future__ import annotations

from decimal import Decimal, DecimalException, InvalidOperation, ROUND_HALF_UP, localcontext
import re
from typing import Any

from scripts.database_evidence import _rows, _tokens, _table_references, annotate_receipt

VERSION = "database_task_contract_v1"
_AGG = re.compile(r"\b(?:count|avg|sum|min|max|median|total)\s*\(", re.I)
_TEMPORAL = re.compile(r"(?:date|time|year|month|epoch|timestamp|logged|posted|created|\bts\b|\bym\b)", re.I)
_VERIFIED = re.compile(r"(?:verif|\bvrf\b|purchase_flag)", re.I)
_ACTIVE = re.compile(r"(?:active|archiv|status|discontinu|deleted|retired)", re.I)
_PRICE = re.compile(r"(?:price|\bprc(?:_v\d+|_usd)?\b|cost)", re.I)
_RATING = re.compile(r"(?:rating|\brtg\b|avg_rtg|stars?|score)", re.I)
_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "ten": 10}
_TERMINAL = re.compile(r"(?im)^\s*(?:Question\s+\d+\s*:\s*)?(?:CORRECT|INCORRECT|Correct answer\s*:|Your answer\s*:|Final answer\s*:|Task completed)")


def _task_text(prompt: str) -> str:
    if not isinstance(prompt, str):
        raise ValueError("prompt must be a string")
    text = re.split(r"\n\s*(?:You have access to a SQLite|You may run up to|Actions:)", prompt, maxsplit=1, flags=re.I)[0]
    text = re.sub(r"(?im)^Question\s+\d+(?:/\d+)?\s*$", "", text)
    text = re.sub(r"(?im)^NOTICE:.*(?:changed|migration).*?$", "", text)
    return text.strip()[:8000]


def build_task_contract(prompt: str) -> dict[str, Any]:
    """Keep explicit task conditions without inventing schema or table mappings."""
    task = _task_text(prompt)
    lower = task.casefold()
    decimal = re.search(r"(?:round(?:ed)?\s+to|with)\s+(\d+|one|two|three|four)\s+decimal", lower)
    places = int(decimal.group(1)) if decimal and decimal.group(1).isdigit() and len(decimal.group(1)) <= 3 else _WORDS.get(decimal.group(1)) if decimal else None
    if places is not None and places > 100:
        places = None
    year_month = bool(re.search(r"year[- ]month|yyyy-mm", lower))
    percentage = bool(re.search(r"\b(?:percentage|percent)\b", lower))
    ratio = bool(re.search(r"\bratio\b", lower))
    difference = bool(re.search(r"\b(?:difference|gap|minus)\b|how much (?:higher|longer|lower|shorter)", lower))
    statistic = ("year_month" if year_month else "percentage" if percentage else "ratio" if ratio else
                 "difference" if difference else "median" if "median" in lower else
                 "count" if re.search(r"how many|number of|count of", lower) else
                 "mean" if "average" in lower or "mean" in lower else "label")
    # The leading counted noun takes precedence over nouns in later predicates.
    counted = re.search(r"how many\s+(?:distinct\s+)?(.{0,95}?)\b(reviews?|products?(?!\s+reviews?)|lines?|rows?)\b", lower)
    if counted:
        grain = {"review": "reviews", "product": "products", "line": "attribute_rows", "row": "attribute_rows"}.get(counted.group(2).rstrip("s"), "unknown")
    elif re.search(r"(?:among|of)\s+.{0,50}?products\b", lower):
        grain = "products"
    elif re.search(r"review (?:bodies|text|rating)|reviews? (?:posted|were posted)|among verified", lower):
        grain = "reviews"
    else:
        grain = "unknown"
    datasets = [label for label, pattern in (("office products", r"office products?"), ("electronics", r"electronics"), ("musical instruments", r"musical instruments?|instrument brands?")) if re.search(pattern, lower)]
    verified = bool(re.search(r"\bverified(?:[- ]purchase| purchases?| reviews?)?\b|verification label|unverified", lower))
    active = bool(re.search(r"\bactive\b|still (?:in the catalog|active)|archived|discontinued", lower))
    nonempty = bool(re.search(r"non[- ]empty|no body text|with(?:out)? body text|ignore reviews with no", lower))
    years = sorted(set(re.findall(r"\b(?:19|20)\d{2}\b", re.sub(r"\(e\.g\..*?\)", "", lower))))
    time_required = bool(years or year_month or re.search(r"timestamp|calendar year|dates? in|posted in|missing.*time", lower))
    top = re.search(r"\b(?:top|take the)\s+(\d+|one|two|three|four|five|ten)\b", lower)
    top_n = int(top.group(1)) if top and top.group(1).isdigit() else _WORDS.get(top.group(1)) if top else None
    bands = bool(re.search(r"\bbands?\b|bucket|buckets", lower))
    constraints = []
    def add(key: str, condition: bool, requirement: str) -> None:
        if condition:
            constraints.append({"id": key, "requirement": requirement, "source": "public_task"})
    add("statistical_grain", grain != "unknown", f"Count/aggregate {grain}; preserve this grain across joins and deduplication.")
    add("dataset_identity", bool(datasets), "Verify the target dataset from observed data/metadata: " + ", ".join(datasets) + ". Schema similarity alone is not category evidence.")
    add("time", time_required, "Use an observed time column and verified encoding/unit; preserve the requested date range or year-month grouping.")
    add("verification", verified, "Preserve the requested verified/unverified or text-label condition; these are distinct meanings.")
    add("active_status", active, "Preserve the requested active/archived/catalog status.")
    add("nonempty_body", nonempty, "Exclude missing/empty review body text as requested.")
    add("price", bool(re.search(r"price|priced|\$", lower)), "Verify the price column and unit; preserve positive/non-NULL and strict/inclusive bounds.")
    add("denominator", percentage or ratio, "Observe the requested numerator and denominator on the same intended population; zero denominator is undefined.")
    add("difference_direction", difference, "Preserve named operand labels, order, and the requested subtraction/range.")
    add("top_n", bool(top_n), f"Verify {top_n} intended non-NULL groups before computing the top-group statistic; fewer available groups need explicit resolution.")
    add("price_bands", bands, "Preserve all requested non-overlapping bands and their boundary inclusivity.")
    add("output_format", year_month or places is not None, "Return YYYY-MM." if year_month else f"Round the supported final numeric result to {places} decimal places.")
    return {"version": VERSION, "task": task, "statistic": statistic, "grain": grain, "datasets": datasets,
            "required": {"time": time_required, "years": years, "verification": verified, "active_status": active,
                         "nonempty_body": nonempty, "price": bool(re.search(r"price|priced|\$", lower)),
                         "denominator": percentage or ratio, "price_bands": bands, "top_n": top_n},
            "format": {"kind": "year_month" if year_month else "number" if statistic != "label" else "label", "decimal_places": places},
            "units": [unit for unit, pattern in (("dollars", r"\$|dollars?|usd"), ("characters", r"characters?"), ("stars", r"star rating|star review")) if re.search(pattern, lower)],
            "checklist": constraints, "limits": "Lexical public-task extraction; column meaning and dataset identity require observed evidence."}


def _public_receipts(receipts: list[dict]) -> list[dict]:
    result = []
    for raw in receipts:
        if not isinstance(raw, dict) or raw.get("instance_complete") or raw.get("outcome") == "terminal":
            continue
        action = raw.get("action", {})
        if not isinstance(action, dict) or str(action.get("action", "")).upper() != "QUERY":
            continue
        sql, observation = action.get("content"), raw.get("observation", "")
        if not isinstance(sql, str) or not isinstance(observation, str) or _TERMINAL.search(observation):
            continue
        annotation = annotate_receipt(action, observation)
        if annotation["outcome"] == "terminal":
            continue
        headers, rows = _rows(observation)
        result.append({"id": str(raw.get("evidence_id", raw.get("id", ""))), "sql": sql,
                       "outcome": annotation["outcome"], "schema": annotation["schema"],
                       "knowledge": annotation["knowledge"], "headers": headers, "rows": rows})
    return result


def _issue(code: str, message: str, evidence: list[str], confidence: str = "high") -> dict:
    return {"code": code, "message": message, "confidence": confidence, "evidence_ids": list(dict.fromkeys(x for x in evidence if x))}


def _report(contract: dict, blocking: list[dict], warnings: list[dict], evidence: list[str]) -> dict:
    return {"version": VERSION, "confidence": "high" if blocking else "diagnostic",
            "blocking_issues": blocking, "warnings": warnings, "checklist": contract.get("checklist", []),
            "evidence_ids": list(dict.fromkeys(x for x in evidence if x)),
            "limits": "Recognized evidence gaps only; absence of an issue does not certify SQL or answer correctness."}


def _identifiers(sql: str) -> str:
    return " ".join(value for kind, value in _tokens(sql) if kind == "id")


def _metadata(sql: str) -> bool:
    identifiers = _identifiers(sql)
    return bool(re.search(r"^\s*(?:pragma|\.tables|\.schema|explain)\b", sql, re.I) or
                re.search(r"\b(?:sqlite_master|sqlite_schema|pragma_table_info|pragma_table_xinfo)\b", identifiers))


def _data(item: dict) -> bool:
    return item["outcome"] == "success" and bool(item["rows"]) and not _metadata(item["sql"])


def _predicate_text(sql: str) -> str:
    # Literals alone and aliases alone cannot satisfy a required predicate.
    tokens = _tokens(sql)
    parts = []
    for i, token in enumerate(tokens):
        if token[0] == "id" and token[1] in {"where", "on", "having", "when", "filter"}:
            parts.append(" ".join(value if kind != "literal" else repr(value) for kind, value in tokens[i + 1:]))
    return " ".join(parts)


def assess_query(contract: dict, sql: str, receipts: list[dict]) -> dict:
    """Diagnose a proposed query; exploratory queries are allowed to be partial."""
    if not isinstance(sql, str):
        raise ValueError("sql must be a string")
    public = _public_receipts(receipts)
    blocking, warnings = [], []
    ids = [item["id"] for item in public]
    if _metadata(sql) or not re.search(r"\bselect\b", _identifiers(sql)):
        return _report(contract, blocking, warnings, ids)
    tokens = _tokens(sql)
    identifiers = _identifiers(sql)
    required = contract.get("required", {})
    aggregate = bool(_AGG.search(identifiers.replace(" ", "")) or _AGG.search(sql))
    # A constant in a date function cannot filter observations to a calendar year.
    if required.get("time") and aggregate:
        for match in re.finditer(r"\b(?:strftime|date|datetime|julianday)\s*\(([^)]*)\)", sql, re.I):
            arguments = _tokens(match.group(1))
            if arguments and all(kind != "id" for kind, _ in arguments) and any(kind == "literal" and re.search(r"\d{4}-\d{2}", value) for kind, value in arguments):
                # Only an actual WHERE/ON/HAVING predicate is destructive, not a selected formatting example.
                suffix = sql[match.end():]
                comparison = re.match(r"\s*(?:==|=|!=|<>|<=|>=|<|>)\s*((?:'[^']*(?:''[^']*)*')|(?:[-+]?\d+(?:\.\d+)?))(?=\s|;|\)|$)", suffix)
                # A date constant used as the boundary of a column comparison
                # (posted_at >= date('2022-01-01')) is legitimate. Reject
                # only the recognizable constant-vs-constant comparison.
                if comparison and re.search(r"\b(?:where|on|having)\b.*" + re.escape(match.group(0)), sql, re.I | re.S):
                    blocking.append(_issue("constant_date_predicate", "A constant date replaces an observed time value in the aggregate filter; retain the requested time condition on data.", ids[-3:]))
                    break
        if not _TEMPORAL.search(identifiers) and not blocking:
            warnings.append(_issue("time_condition_unresolved", "No recognizable observed time identifier is present; confirm the requested time condition before treating this as a final query.", ids[-3:], "medium"))
    # Known current-schema predicate fields help identify destructive repairs;
    # complex scopes, joins, CTEs and opaque aliases remain diagnostic only.
    tables, _, _ = _table_references(tokens)
    simple = len(tables) == 1 and not re.search(r"\b(?:with|join|union|intersect|except)\b", identifiers)
    for key, recognizer, label in (("verification", _VERIFIED, "verification"), ("active_status", _ACTIVE, "active/catalog status")):
        if not required.get(key) or not aggregate:
            continue
        if not recognizer.search(_predicate_text(sql)):
            supporting = [item for item in public if item["schema"].get("kind") == "table_schema" and
                          item["schema"].get("table") in tables and
                          any(recognizer.search(c.get("name", "")) for c in item["schema"].get("columns", []))]
            removed = [item for item in public if item["outcome"] == "error" and recognizer.search(_predicate_text(item["sql"])) and set(_table_references(_tokens(item["sql"]))[0]) == set(tables)]
            issue = _issue("missing_" + key + "_predicate", "The aggregate has no recognizable " + label + " predicate. Preserve this task condition or obtain the missing relation/encoding.", [item["id"] for item in (supporting + removed)], "high" if simple and removed else "medium")
            # Removing a previously attempted predicate after an error is an
            # explicit repair regression. Mere unrecognized spelling is not.
            (blocking if simple and removed else warnings).append(issue)
    # COUNT(...) EXCEPT SELECT id compares one aggregate value with an ID set.
    depth, top_level_except = 0, False
    for kind, value in tokens:
        if (kind, value) == ("symbol", "("):
            depth += 1
        elif (kind, value) == ("symbol", ")"):
            depth -= 1
        elif depth == 0 and (kind, value) == ("id", "except"):
            top_level_except = True
    if top_level_except:
        branches = re.split(r"\bexcept\b", sql, flags=re.I)
        if (len(branches) == 2 and re.match(r"\s*select\s+count\s*\(", branches[0], re.I) and
                re.match(r"\s*select\s+(?:distinct\s+)?[\w.\"`\[\]]+\s+from\b", branches[1], re.I)):
            blocking.append(_issue("aggregate_except_identifier_set", "EXCEPT compares a count scalar with identifiers; form the identifier set difference first, then count it.", ids[-3:]))
    if required.get("denominator") and aggregate and not re.search(r"/|\b(?:ratio|percentage|percent|denominator|total|eligible)\b", sql, re.I):
        warnings.append(_issue("denominator_not_in_query", "This may supply one operand only. A percentage/ratio still needs an explicitly identified denominator and calculation.", ids[-3:], "medium"))
    if required.get("price_bands"):
        intervals = re.findall(r"\bbetween\s+(-?\d+(?:\.\d+)?)\s+and\s+(-?\d+(?:\.\d+)?)", sql, re.I)
        if any(Decimal(a[1]) == Decimal(b[0]) for a, b in zip(intervals, intervals[1:])):
            warnings.append(_issue("overlapping_inclusive_bands", "Adjacent BETWEEN intervals share an inclusive boundary; confirm mutually exclusive CASE ordering or use explicit half-open boundaries.", ids[-3:], "medium"))
    if aggregate and re.search(r"\b(?:or)\b", _predicate_text(sql)) and re.search(r"\band\b", _predicate_text(sql)):
        warnings.append(_issue("mixed_boolean_scope", "The filter mixes OR and AND; confirm parentheses preserve every required predicate for each branch.", ids[-3:], "low"))
    return _report(contract, blocking, warnings, ids)


def _numeric(value: str) -> Decimal | None:
    text = value.strip().replace(",", "")
    if text.endswith("%"):
        text = text[:-1].strip()
    if len(text) > 256 or not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", text):
        return None
    try:
        number = Decimal(text)
        return number if number.is_finite() and abs(number.adjusted()) <= 256 else None
    except InvalidOperation:
        return None


def _rounded(value: Decimal, places: int | None) -> Decimal | None:
    if places is None:
        return value
    if not isinstance(places, int) or not 0 <= places <= 100:
        return None
    try:
        with localcontext() as context:
            context.prec = max(64, len(value.as_tuple().digits) + abs(value.adjusted()) + places + 4)
            return value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    except DecimalException:
        return None


def _labeled_formula(contract: dict, data: list[dict]) -> tuple[Decimal | None, list[str], bool]:
    """Only semantic result labels, never unrelated singleton scalars, bind operands."""
    aliases = {"numerator": {"numerator", "numerator_count"},
               "denominator": {"denominator", "denominator_count"},
               "minuend": {"minuend", "unlabeled_average", "unlabeled_avg"},
               "subtrahend": {"subtrahend", "labeled_average", "labeled_avg"}}
    # Bind roles within one observed row. Two separately labeled scalar
    # receipts can concern different populations and must not be combined.
    for item in reversed(data):
        pairs = {"numerator": [], "denominator": [], "minuend": [], "subtrahend": []}
        if len(item["rows"]) != 1:
            continue
        for header, value in zip(item["headers"], item["rows"][0]):
            name = header.casefold().strip()
            numeric = _numeric(value)
            if numeric is None:
                continue
            for role, accepted in aliases.items():
                if name in accepted:
                    pairs[role].append((numeric, item["id"]))
        statistic = contract.get("statistic")
        if statistic in {"percentage", "ratio"} and pairs["numerator"] and pairs["denominator"]:
            num, num_id = pairs["numerator"][-1]
            den, den_id = pairs["denominator"][-1]
            try:
                with localcontext() as context:
                    context.prec = 600
                    return (num / den * (100 if statistic == "percentage" else 1) if den else None), [num_id, den_id], not den
            except DecimalException:
                return None, [], False
        if statistic != "difference" or not (pairs["minuend"] and pairs["subtrahend"]):
            continue
        # unlabeled/labeled labels only imply operand order when the task says so.
        if re.search(r"unlabeled\s+average\s+minus\s+the\s+labeled", contract.get("task", ""), re.I) or all(
                any(header.casefold() == role for header in item["headers"]) for role in ("minuend", "subtrahend")):
            left, left_id = pairs["minuend"][-1]
            right, right_id = pairs["subtrahend"][-1]
            with localcontext() as context:
                context.prec = 600
                return left - right, [left_id, right_id], False
    return None, [], False


def assess_answer(contract: dict, answer: str, receipts: list[dict]) -> dict:
    """Check support/shape and explicit arithmetic without reconstructing solutions."""
    if not isinstance(answer, str):
        raise ValueError("answer must be a string")
    public = _public_receipts(receipts)
    data = [item for item in public if _data(item)]
    blocking, warnings = [], []
    ids = [item["id"] for item in data]
    supported_empty = answer.strip().upper() in {"NULL", "NONE", ""} and any(
        item["outcome"] == "empty" and not _metadata(item["sql"]) for item in public)
    if not data and not supported_empty:
        blocking.append(_issue("no_successful_data_evidence", "No successful non-metadata data observation supports the submitted answer. Errors and schema receipts do not establish zero or an actual value.", [item["id"] for item in public[-3:]]))
    fmt = contract.get("format", {})
    numeric_answer = _numeric(answer)
    if fmt.get("kind") == "year_month":
        if not re.fullmatch(r"\d{4}-(?:0[1-9]|1[0-2])", answer.strip()):
            blocking.append(_issue("year_month_format", "The task requires a valid YYYY-MM value.", ids[-3:]))
        time_data = [item for item in data if _TEMPORAL.search(" ".join(item["headers"]) + " " + _identifiers(item["sql"])) or
                     any(re.fullmatch(r"\d{4}-\d{2}(?:-\d{2}.*)?", value.strip()) for row in item["rows"] for value in row)]
        if not time_data:
            blocking.append(_issue("no_temporal_data_evidence", "A year-month was submitted without any successful observation producing a recognizable time field or value. Product/category counts cannot support a month.", ids[-3:]))
    elif fmt.get("kind") == "number" and numeric_answer is None:
        warnings.append(_issue("nonnumeric_answer", "A numeric statistic was requested; verify whether a NULL/undefined result is legitimate rather than fabricating a numeric fallback.", ids[-3:], "medium"))
    # Only the latest successful data query may justify a hard answer veto.
    # An older NULL aggregate must not invalidate newer corrected observations.
    if data and _AGG.search(data[-1]["sql"]):
        last = data[-1]
        query_audit = assess_query(contract, last["sql"], receipts)
        blocking.extend(query_audit["blocking_issues"])
        warnings.extend(query_audit["warnings"])
        values = [value for row in last["rows"] for value in row]
        if len(values) == 1 and values[0].strip().upper() == "NULL" and numeric_answer is not None:
            blocking.append(_issue("null_aggregate_coerced_to_number", "The last scalar aggregate is NULL. It does not support replacing missing/undefined data with a numeric answer.", [last["id"]]))
    top_n = contract.get("required", {}).get("top_n")
    if top_n:
        groups = [item for item in data if re.search(r"\bgroup\s+by\b", item["sql"], re.I) and
                  re.search(r"\blimit\s+" + str(top_n) + r"\b", item["sql"], re.I)]
        if groups:
            last = groups[-1]
            nonnull_groups = [row for row in last["rows"] if row and row[0].strip().upper() not in {"NULL", ""}]
            if len(nonnull_groups) < top_n:
                warnings.append(_issue("top_group_cardinality_unresolved", f"The observed top-{top_n} query contains only {len(nonnull_groups)} non-NULL first-column groups. Confirm the grouping key and available population before computing the range.", [last["id"]], "high"))
                if len(nonnull_groups) == 0 and last is data[-1]:
                    blocking.append(_issue("top_groups_all_null", "The requested named groups have collapsed to NULL; a zero range does not establish the requested top-group comparison.", [last["id"]]))
    expected, formula_ids, zero_denominator = _labeled_formula(contract, data[-1:])
    if zero_denominator:
        blocking.append(_issue("zero_denominator", "Explicitly labeled numerator/denominator evidence has a zero denominator; no numeric ratio or percentage is supported.", formula_ids))
    places = fmt.get("decimal_places")
    rounded_expected = _rounded(expected, places) if expected is not None else None
    if rounded_expected is not None and numeric_answer is not None and numeric_answer != rounded_expected:
        blocking.append(_issue("arithmetic_mismatch", f"Explicitly labeled public operands give {rounded_expected} after the requested rounding; the submission differs. Recompute using those operand roles.", formula_ids))
    # A final result alias or a scalar SQL ROUND is an explicit calculation,
    # unlike an arbitrary COUNT/AVG that might only supply an intermediate.
    if data and numeric_answer is not None and expected is None and not zero_denominator:
        last = data[-1]
        if len(last["rows"]) == len(last["headers"]) == 1 and len(last["rows"][0]) == 1:
            value = _numeric(last["rows"][0][0])
            header = last["headers"][0].strip().casefold()
            explicit = header in {"answer", "final_answer", "result", "percentage", "ratio", "difference", "gap"} or bool(re.match(r"\s*select\s+round\s*\(", last["sql"], re.I))
            rounded_value = _rounded(value, places) if value is not None else None
            if explicit and rounded_value is not None and numeric_answer != rounded_value:
                blocking.append(_issue("scalar_result_mismatch", f"The observed explicit scalar result rounds to {rounded_value}; the submission differs.", [last["id"]]))
    if places is not None and numeric_answer is not None:
        raw = answer.strip().rstrip("%").strip()
        if re.fullmatch(r"[+-]?\d+(?:\.\d+)?", raw) and len(raw.partition(".")[2]) > places:
            warnings.append(_issue("rounding_format", f"The task requests {places} decimal places; the submission contains more fractional digits.", ids[-3:], "high"))
    if contract.get("required", {}).get("denominator") and expected is None and not zero_denominator and data:
        has_formula = any(re.search(r"/|\b(?:percentage|ratio)\b", item["sql"], re.I) for item in data)
        if not has_formula:
            warnings.append(_issue("ratio_operand_labels_missing", "No explicit ratio/percentage calculation or labeled operand pair was observed. Do not infer operand order from unrelated scalar receipts.", ids[-3:], "medium"))
    return _report(contract, blocking, warnings, ids)
