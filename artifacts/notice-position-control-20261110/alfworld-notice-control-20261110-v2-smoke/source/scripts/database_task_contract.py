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

from scripts.database_evidence import _identifier, _probe_projections, _rows, _tokens, _table_references, annotate_receipt

VERSION = "database_task_contract_v1"
_AGG = re.compile(r"\b(?:count|avg|sum|min|max|median|total)\s*\(", re.I)
_TEMPORAL = re.compile(r"(?:date|time|year|month|epoch|timestamp|logged|posted|created|\bts\b|\bym\b)", re.I)
_VERIFIED = re.compile(r"(?:verif|\bvrf\b|purchase_flag)", re.I)
_ACTIVE = re.compile(r"(?:active|archiv|status|discontinu|deleted|retired)", re.I)
_PRICE = re.compile(r"(?:price|\bprc(?:_v\d+|_usd)?\b|cost)", re.I)
_RATING = re.compile(r"(?:^|_)(?:ratings?|rtg|stars?|score)(?:$|_)", re.I)
_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "ten": 10}
_TASK_NUMBER = r"(?:\d+(?:\.\d+)?|one|two|three|four|five|ten)"
_BOUND_WORDS = {"at least": ">=", "no fewer than": ">=", "at most": "<=", "no more than": "<=",
                "above": ">", "over": ">", "more than": ">", "greater than": ">",
                "below": "<", "under": "<", "less than": "<", "fewer than": "<", "exactly": "="}
_TASK_BOUND = r"(?P<operator>" + "|".join(_BOUND_WORDS) + r")\s+\$?(?P<value>" + _TASK_NUMBER + r")\b"
_STORED_RATING = re.compile(r"(?:^|_)(?:avg|average|mean)(?:_|$)", re.I)
_TERMINAL = re.compile(r"(?im)^\s*(?:Question\s+\d+\s*:\s*)?(?:CORRECT|INCORRECT|Correct answer\s*:|Your answer\s*:|Final answer\s*:|Task completed)")


def _task_text(prompt: str) -> str:
    if not isinstance(prompt, str):
        raise ValueError("prompt must be a string")
    text = re.split(r"\n\s*(?:You have access to a SQLite|You may run up to|Actions:)", prompt, maxsplit=1, flags=re.I)[0]
    text = re.sub(r"(?im)^Question\s+\d+(?:/\d+)?\s*$", "", text)
    text = re.sub(r"(?im)^NOTICE:.*(?:changed|migration).*?$", "", text)
    return text.strip()[:8000]


def _task_bound(match: re.Match) -> dict:
    value = match.group("value").casefold()
    return {"operator": _BOUND_WORDS[match.group("operator").casefold()],
            "value": str(_WORDS.get(value, value)), "task_excerpt": match.group(0)}


def _product_review_conditions(task: str, grain: str) -> dict:
    if grain != "products":
        return {}
    conditions = {}
    count = re.search(_TASK_BOUND + r"\s+(?:customer\s+)?reviews?\b", task, re.I)
    if count:
        conditions["review_count"] = _task_bound(count)
    elif zero := re.search(r"\b(?:zero|0|no|without(?:\s+any)?)\s+(?:customer\s+)?reviews?\b", task, re.I):
        conditions["review_count"] = {"operator": "=", "value": "0", "task_excerpt": zero.group(0)}
    mean = re.search(r"\b(?:average|mean)(?:\s+of\s+(?:(?:its|their|the)\s+)?)?\s+"
                     r"(?:review\s+)?(?:ratings?|scores?)\s+" + _TASK_BOUND, task, re.I)
    if mean:
        conditions["review_mean"] = _task_bound(mean)
    if (re.search(r"\bstored\s+(?:average|mean)\s+ratings?\b", task, re.I)
            and re.search(r"\bactual\s+(?:mean|average)\s+(?:of\s+)?(?:(?:its|their|the)\s+)?"
                          r"review\s+(?:scores?|ratings?)\b", task, re.I)
            and re.search(r"\bdiffers?\b|\babsolute\s+difference\b", task, re.I)):
        difference = re.search(r"\b(?:by|is|of)\s+" + _TASK_BOUND + r"\s+(?:full\s+)?stars?\b", task, re.I)
        if difference:
            conditions["stored_mean_difference"] = {**_task_bound(difference), "absolute": True}
    return conditions


def _price_listing_numerator(task: str) -> bool:
    return bool(re.search(r"\bwhat\s+(?:percentage|percent)\s+(?:of\s+(?:them|these|those)\s+)?"
                          r"have\s+(?:a\s+)?price\s+listed\b", task, re.I))


def _task_relative_price_mean(task: str) -> dict:
    match = re.search(
        r"\b(?:list\s+)?price\s+(?P<operator>at least|more than|at most|less than)\s+"
        r"(?P<percent>\d+(?:\.\d+)?)\s*(?:%|percent\b)\s+(?:higher than|above)\s+"
        r"(?:the\s+)?(?:mean|average)\s+(?:list\s+)?price\s+"
        r"(?:across|among)\s+all\b[^?;.\n]{0,120}\bwith\s+(?:a\s+)?positive\s+"
        r"(?:list\s+)?price\b", task, re.I)
    if not match or (percent := _numeric(match.group('percent'))) is None:
        return {}
    return {'operator': _BOUND_WORDS[match.group('operator').casefold()],
            'percent': str(percent), 'multiplier': str(1 + percent / 100),
            'population': 'positive_price_mean', 'task_excerpt': match.group(0)}


def _task_price_bounds(task: str) -> list[dict]:
    interval = re.search(r"\b(?:prices?|priced)\s+(?:is\s+|are\s+)?strictly\s+between\s+"
                         r"\$?(?P<low>" + _TASK_NUMBER + r")\s+and\s+\$?(?P<high>" + _TASK_NUMBER + r")\b", task, re.I)
    if interval:
        return [{"operator": operator, "value": str(_WORDS.get(interval.group(name).casefold(), interval.group(name))),
                 "task_excerpt": interval.group(0)} for operator, name in ((">", "low"), ("<", "high"))]
    for bound in re.finditer(r"\b(?:prices?|priced)\s+(?:is\s+|are\s+)?" + _TASK_BOUND, task, re.I):
        # A relative percentage is not a price in dollars or another unit.
        if not re.match(r"\s*(?:%|percent\b)", task[bound.end():], re.I):
            return [_task_bound(bound)]
    return []


def _task_category_filter(task: str) -> dict:
    quoted = r"(?P<quote>['\"])(?P<label>[^'\"\n]{1,160})(?P=quote)"
    level = r"(?:(?P<level>top[- ]level)\s+)?"
    membership = r"\b(?:in|within|under|from)\s+(?:the\s+)?"
    patterns = (
        membership + quoted + r"\s+" + level + r"category\b",
        membership + level + r"category\s+" + quoted,
        r"\b" + level + r"category\s*(?:=|is\b)\s*" + quoted,
        # An unquoted multiword value is ambiguous with the rest of a clause.
        r"\b" + level + r"category\s*(?:=|is\b)\s*(?P<label>[\w&-]+)"
        r"(?=\s*(?:[,.;?!]|$|and\b|or\b))",
    )
    matches = [match for pattern in patterns for match in re.finditer(pattern, task, re.I)
               if match.group('label').strip()]
    values = {(match.group('label'), 'top_level' if match.group('level') else 'unspecified')
              for match in matches}
    if len(values) != 1:
        return {}
    label, taxonomy_level = values.pop()
    return {'label': label, 'level': taxonomy_level, 'task_excerpt': matches[0].group(0)}


def _task_category_relative_mean(task: str) -> dict:
    comparison = re.search(
        r"\b(?:prices?|priced)\s+(?:(?:is|are)\s+)?above\s+(?:the\s+)?"
        r"category[- ]wide\s+(?:average|mean)\b", task, re.I)
    nonzero = re.search(r"\bnon[- ]zero(?:\s+|-)(?:list\s+)?prices?\b", task, re.I)
    if not comparison or not nonzero:
        return {}
    return {'operator': '>', 'population': 'same_category_nonzero_price',
            'task_excerpt': task[min(comparison.start(), nonzero.start()):
                                 max(comparison.end(), nonzero.end())]}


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
    ranked_group = re.search(r"\b(?:what|which)\s+(brand|category|reviewer|customer|user|supplier)\b", lower)
    ranked_count = re.search(r"\b(most|fewest)\s+((?:[\w-]+\s+){0,5}?(products?|reviews?|orders?|items?))\b", lower)
    ranking = None
    if (ranked_group and ranked_count and not re.search(
            r"\b(?:expensive|cheap|valuable|recent|popular|reliable)\b", ranked_count.group(2))):
        ranking = {'group': ranked_group.group(1), 'measure': ranked_count.group(3).rstrip('s'),
                   'direction': 'descending' if ranked_count.group(1) == 'most' else 'ascending',
                   'task_excerpt': task[ranked_count.start():ranked_count.end()]}
    statistic = ("year_month" if year_month else "percentage" if percentage else "ratio" if ratio else
                 "difference" if difference else "median" if "median" in lower else
                 "count" if re.search(r"how many|number of|count of", lower) else
                 "mean" if "average" in lower or "mean" in lower else "ranked_label" if ranking else "label")
    # Read the head noun before a relative clause or prepositional modifier.
    # Later products/reviews describe that entity, not a new counting grain.
    clause = r"\b(?:have|has|had|with|without|whose|that|which|who|are|were|was|is|per|appear(?:s|ed)?|exist(?:s|ed)?)\b"
    counted = re.search(r"\b(?:how many|number of|count of)\s+(?:distinct\s+)?([^?;.\n]{1,160})", lower)
    counted_text = re.split(clause, counted.group(1), maxsplit=1)[0].strip() if counted else ""

    def entity_grain(phrase):
        head = re.split(r"\b(?:of|on|in|at|from|for|to|within|across|about|by)\b|[,;:.?!]|" + clause,
                        phrase, maxsplit=1)[0]
        if re.search(r"\b(?:and|or|versus)\b", head):
            return "unknown"
        nouns = re.findall(r"\b(reviews?|products?|brands?|categories|category|lines?|rows?|reviewers?|customers?|users?)\b", head)
        noun = nouns[-1] if nouns else ""
        singular = noun if noun == "categories" else noun.rstrip("s")
        return {"review": "reviews", "product": "products", "brand": "brands",
                "category": "categories", "categories": "categories",
                "line": "attribute_rows", "row": "attribute_rows", "reviewer": "reviewers",
                "customer": "customers", "user": "users"}.get(singular, "unknown")

    population = (re.search(r"\b(?:percentage|percent|proportion)\s+of\s+([^?;.\n]{1,160})", lower)
                  or re.search(r"\bamong\s+([^?;.\n]{1,160})", lower))
    if counted:
        grain = entity_grain(counted_text)
    elif population:
        grain = entity_grain(population.group(1))
    elif re.search(r"review (?:bodies|text|rating)|reviews? (?:posted|were posted)|among verified", lower):
        grain = "reviews"
    elif related := re.search(r"\bof\s+([^?;.\n]{1,160})", lower):
        grain = entity_grain(related.group(1))
    else:
        grain = "unknown"
    datasets = [label for label, pattern in (("office products", r"office products?"), ("electronics", r"electronics"), ("musical instruments", r"musical instruments?|instrument brands?")) if re.search(pattern, lower)]
    # The database task's public environment sometimes declares several
    # independent product datasets.  Keep that fact in the contract so the
    # semantic query seam can distinguish a whole-dataset request from an
    # explicit category subset.  It is a task fact, not a table mapping.
    separate_datasets = bool(re.search(
        r"separate\s+product\s+datasets|each\s+dataset\s+has\s+its\s+own",
        prompt, re.I))
    category_filter = _task_category_filter(task)
    category_subset = bool(category_filter or re.search(
        r"\b(?:in|within|under|from)\s+(?:the\s+)?[\w&,' -]{1,80}\s+categor(?:y|ies)\b|"
        r"\b(?:category|main_cat)\s*(?:=|is|in)\b", lower, re.I))
    verified = bool(re.search(r"\bverified(?:[- ]purchase| purchases?| reviews?)?\b|verification label|unverified", lower))
    active = bool(re.search(r"\bactive\b|still (?:in the catalog|active)|archived|discontinued", lower))
    nonempty = bool(re.search(r"non[- ]empty|no body text|with(?:out)? body text|ignore reviews with no", lower))
    years = sorted(set(re.findall(r"\b(?:19|20)\d{2}\b", re.sub(r"\(e\.g\..*?\)", "", lower))))
    time_required = bool(years or year_month or re.search(r"timestamp|calendar year|dates? in|posted in|missing.*time", lower))
    year_coverage = (years if len(years) > 1 and grain == 'brands'
                     and re.search(r'\b(?:each|every)\b[^.?!]{0,60}\byears?\b', lower) else [])
    top = re.search(r"\b(?:top|take the)\s+(\d+|one|two|three|four|five|ten)\b", lower)
    top_n = int(top.group(1)) if top and top.group(1).isdigit() else _WORDS.get(top.group(1)) if top else None
    bands = bool(re.search(r"\bbands?\b|bucket|buckets", lower))
    product_reviews = _product_review_conditions(task, grain)
    price_bounds = _task_price_bounds(task)
    relative_price_mean = _task_relative_price_mean(task)
    category_relative_mean = _task_category_relative_mean(task)
    constraints = []
    def add(key: str, condition: bool, requirement: str) -> None:
        if condition:
            constraints.append({"id": key, "requirement": requirement, "source": "public_task"})
    add("statistical_grain", grain != "unknown", f"Count/aggregate {grain}; preserve this grain across joins and deduplication.")
    statistic_requirements = {
        "median": "Compute the requested median; an arithmetic mean (AVG) is a different statistic.",
        "mean": "Compute the requested arithmetic mean on the requested population and grain.",
        "count": "Count the requested entities, preserving distinctness and the conditions in the original task.",
        "percentage": "Compute the requested percentage, including its numerator, denominator and scale.",
        "ratio": "Compute the requested ratio in the stated operand order.",
        "difference": "Compute the requested difference in the stated operand order.",
        "year_month": "Find the requested calendar year-month using the task's grouping and ranking conditions.",
        "ranked_label": "Return the requested group label only after comparing the requested counts; an arbitrary observed label is not the ranked result.",
    }
    add("statistic", statistic in statistic_requirements, statistic_requirements.get(statistic, ""))
    if counted_text and grain != "unknown":
        next(item for item in constraints if item["id"] == "statistical_grain")["task_excerpt"] = counted_text
    add("dataset_identity", bool(datasets), "Verify the target dataset from observed data/metadata: " + ", ".join(datasets) + ". Schema similarity alone is not category evidence.")
    add('category_subset', category_subset,
        'Preserve the explicit category subset and its requested taxonomy level. Establish the actual '
        'category field and stored encoding from observations; do not substitute a title substring '
        'or a dataset label for the requested category.')
    if category_filter:
        constraints[-1]['requirement'] += (
            f" Public label: {category_filter['label']!r}; taxonomy level: {category_filter['level']}.")
        constraints[-1]['task_excerpt'] = category_filter['task_excerpt']
    if ranking:
        add("count_ranking", True,
            f"Group by {ranking['group']}, count the intended {ranking['measure']} entities within the requested dataset, "
            f"and rank counts in {ranking['direction']} order. Preserve entity distinctness across attribute rows/joins. "
            "A raw list, a sample's first row, or counts of a different grouping do not establish this ranking.")
        constraints[-1]['task_excerpt'] = ranking['task_excerpt']
    add("time", time_required, "Use an observed time column and verified encoding/unit; preserve the requested date range or year-month grouping.")
    add("entity_year_coverage", bool(year_coverage),
        'Count ' + grain + ' with at least one associated review in every requested year: '
        + ', '.join(year_coverage) + '. Establish entity-to-product-to-review links from public evidence. '
        'Different products of one brand may jointly cover the years. Do not compare entity names with year '
        'strings or substitute a product count. Inspect actual time values and NULLs; when review time fields '
        'differ in population, derive each review year from that review\'s populated fields.')
    add("verification", verified, "Preserve the requested verified/unverified or text-label condition; these are distinct meanings.")
    add("active_status", active, "Preserve the requested active/archived/catalog status.")
    add("nonempty_body", nonempty, "Exclude missing/empty review body text as requested.")
    add("price", bool(re.search(r"price|priced|\$", lower)), "Verify the price column and unit; preserve positive/non-NULL and strict/inclusive bounds.")
    if price_bounds:
        constraints[-1]["requirement"] += " Explicit public bounds: " + " and ".join(
            bound["operator"] + " " + bound["value"] for bound in price_bounds) + "."
        constraints[-1]["task_excerpt"] = price_bounds[0]["task_excerpt"]
    if relative_price_mean:
        add('relative_price_mean', True,
            'Compare each product price ' + relative_price_mean['operator'] + ' '
            + relative_price_mean['multiplier'] + ' times the mean of the SAME price field across ALL '
            'requested products with a positive price. Preserve the mean population and the '
            'inclusive/strict comparison; this percentage is relative to the mean, not an absolute price.')
        constraints[-1]['task_excerpt'] = relative_price_mean['task_excerpt']
    if category_relative_mean:
        add('category_relative_mean', True,
            'Use the SAME category population of non-zero-price products for the AVG, numerator '
            'and denominator. The numerator counts prices strictly greater than that category-wide '
            'AVG; the denominator counts ALL products in that non-zero-price category population. '
            'Use floating-point percentage arithmetic and apply rounding only to the final percentage.')
        constraints[-1]['task_excerpt'] = category_relative_mean['task_excerpt']
    for key, label in (("review_count", "review-row count"), ("review_mean", "mean of its review scores"),
                       ("stored_mean_difference", "absolute difference between its stored average rating and the actual mean of its review scores")):
        if condition := product_reviews.get(key):
            add("per_product_" + key, True,
                f"For EACH product, require {label} {condition['operator']} {condition['value']}. "
                "Preserve the product grain, establish the review-to-product link from public evidence, "
                "and distinguish stored summaries from aggregates over individual review rows.")
            constraints[-1]["task_excerpt"] = condition["task_excerpt"]
    denominator = "Observe the requested numerator and denominator on the same intended population; zero denominator is undefined."
    if (product_reviews.get("review_count", {}).get("operator") == "="
            and product_reviews["review_count"]["value"] == "0" and _price_listing_numerator(task)):
        denominator += (" The denominator is ALL zero-review products in the requested dataset, including products "
                        "with NULL or zero prices. Only the numerator requires a non-NULL, non-zero price; "
                        "do not filter price availability from the denominator. A stored average rating of zero "
                        "does not establish zero actual review rows.")
    add("denominator", percentage or ratio, denominator)
    add("difference_direction", difference, "Preserve named operand labels, order, and the requested subtraction/range.")
    add("top_n", bool(top_n), f"Verify {top_n} intended non-NULL groups before computing the top-group statistic; fewer available groups need explicit resolution.")
    add("price_bands", bands, "Preserve all requested non-overlapping bands and their boundary inclusivity.")
    add("output_format", year_month or places is not None, "Return YYYY-MM." if year_month else f"Round the supported final numeric result to {places} decimal places.")
    return {"version": VERSION, "task": task, "statistic": statistic, "grain": grain, "datasets": datasets,
            "required": {"ranking": ranking, "time": time_required, "years": years, "year_coverage": year_coverage,
                         "verification": verified, "active_status": active,
                         "nonempty_body": nonempty, "price": bool(re.search(r"price|priced|\$", lower)),
                         "price_bounds": price_bounds, "product_review_conditions": product_reviews,
                         **({'relative_price_mean': relative_price_mean} if relative_price_mean else {}),
                         **({'category_filter': category_filter} if category_filter else {}),
                         **({'category_relative_mean': category_relative_mean} if category_relative_mean else {}),
                         "denominator": percentage or ratio, "price_bands": bands, "top_n": top_n,
                         "separate_datasets": separate_datasets, "category_subset": category_subset},
            "format": {"kind": "year_month" if year_month else "label" if statistic in {"label", "ranked_label"} else "number", "decimal_places": places},
            "units": [unit for unit, pattern in (("dollars", r"\$|dollars?|usd"), ("characters", r"characters?"), ("stars", r"star rating|star review")) if re.search(pattern, lower)],
            "checklist": constraints, "limits": "Partial lexical public-task extraction; the original task retains all conditions, including those not recognized here. Column meaning and dataset identity require observed evidence."}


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


def _function_arguments(tokens: list[tuple[str, str]], name: str) -> list[tuple[int, int, list[list[tuple[str, str]]]]]:
    """Recognize actual argument boundaries, retaining nested expressions."""
    calls = []
    for start, token in enumerate(tokens[:-1]):
        if token != ("id", name) or tokens[start + 1] != ("symbol", "("):
            continue
        depth, argument_start, arguments = 0, start + 2, []
        for end in range(start + 2, len(tokens)):
            current = tokens[end]
            if current == ("symbol", "("):
                depth += 1
            elif current == ("symbol", ")"):
                if depth == 0:
                    arguments.append(tokens[argument_start:end])
                    calls.append((start, end, arguments))
                    break
                depth -= 1
            elif current == ("symbol", ",") and depth == 0:
                arguments.append(tokens[argument_start:end])
                argument_start = end + 1
    return calls


def _without_parentheses(tokens: list[tuple[str, str]]) -> list[tuple[str, str]]:
    while tokens[:1] == [("symbol", "(")] and tokens[-1:] == [("symbol", ")")]:
        depth = 0
        for index, token in enumerate(tokens):
            depth += token == ("symbol", "(")
            depth -= token == ("symbol", ")")
            if depth == 0:
                break
        if index != len(tokens) - 1:
            break
        tokens = tokens[1:-1]
    return tokens


def _select_tables(tokens: list[tuple[str, str]], position: int) -> tuple[list[str], dict[str, str]]:
    """Resolve table aliases only in the SELECT containing an expression."""
    depths, depth = [], 0
    for token in tokens:
        depths.append(depth)
        depth += token == ("symbol", "(")
        depth -= token == ("symbol", ")")
    start = next((index for index in range(position - 1, -1, -1)
                  if tokens[index] == ("id", "select") and depths[index] <= depths[position]
                  and min(depths[index:position + 1]) >= depths[index]), None)
    if start is None:
        return [], {}
    base, scoped = depths[start], []
    for index in range(start, len(tokens)):
        token = tokens[index]
        if depths[index] < base or (depths[index] == base and
                                   (token == ("symbol", ")") or token[1] in {"union", "intersect", "except", ";"})):
            break
        if depths[index] == base or depths[index] == base + 1 and token == ("symbol", ")"):
            scoped.append(token)
    tables, aliases, _ = _table_references(scoped)
    return tables, aliases


def _direct_column(tokens: list[tuple[str, str]]) -> tuple[str | None, str] | None:
    tokens = _without_parentheses(tokens)
    if len(tokens) == 1 and tokens[0][0] == "id":
        return None, tokens[0][1]
    if len(tokens) == 3 and tokens[0][0] == tokens[2][0] == "id" and tokens[1] == ("symbol", "."):
        return tokens[0][1], tokens[2][1]
    return None


def _direct_time_conversion(tokens: list[tuple[str, str]], tables: list[str], aliases: dict[str, str]) -> tuple | None:
    """Identify one executed direct column conversion without choosing its unit."""
    tokens = _without_parentheses(tokens)
    if len(tables) != 1 or not tokens or tokens[0][1] not in {"date", "datetime", "julianday", "strftime"}:
        return None
    calls = _function_arguments(tokens, tokens[0][1])
    if not calls or calls[0][:2] != (0, len(tokens) - 1):
        return None
    arguments = calls[0][2]
    position = int(tokens[0][1] == "strftime")
    if len(arguments) <= position or any(len(arg) != 1 or arg[0][0] != "literal"
                                        for index, arg in enumerate(arguments) if index != position):
        return None
    value, divisor = _without_parentheses(arguments[position]), None
    if ("symbol", "/") in value:
        split = value.index(("symbol", "/"))
        denominator = value[split + 1:]
        if any(kind != "number" and (kind, part) != ("symbol", ".") for kind, part in denominator):
            return None
        divisor = _numeric("".join(part for _, part in denominator))
        if divisor is None or divisor <= 0:
            return None
        value = _without_parentheses(value[:split])
    column = _direct_column(value)
    if not column or column[0] is not None and aliases.get(column[0]) != tables[0]:
        return None
    modifiers = tuple(arg[0][1] for index, arg in enumerate(arguments) if index != position)
    return tables[0], column[1], tokens[0][1], divisor, modifiers


def _observed_null_time_conversion(sql: str, public: list[dict]) -> list[dict]:
    """Warn on a reused conversion with a same-row, same-field NULL counterexample.

    An alternate successful sample conversion disproves raw NULL as the cause;
    it does not establish that alternate conversion's units or full coverage.
    """
    failed = {}
    for item in public:
        sample = _tokens(item["sql"])
        if (not _data(item) or sample[:1] != [("id", "select")] or sample.count(("id", "select")) != 1
                or any(("id", word) in sample for word in ("where", "join", "group", "having", "union", "over"))
                or _AGG.search(item["sql"])):
            continue
        tables, aliases, _ = _table_references(sample)
        expressions, depth, start = [], 0, 1
        for index, token in enumerate(sample[1:], 1):
            if depth == 0 and token in {("symbol", ","), ("id", "from")}:
                expression = sample[start:index]
                if expression[-2:-1] == [("id", "as")]:
                    expression = expression[:-2]
                elif expression[-2:-1] == [("symbol", ")")] and expression[-1][0] == "id":
                    expression = expression[:-1]
                expressions.append(_direct_time_conversion(expression, tables, aliases))
                start = index + 1
                if token == ("id", "from"):
                    break
            depth += token == ("symbol", "(")
            depth -= token == ("symbol", ")")
        if len(expressions) != len(item["headers"]):
            continue
        for row in item["rows"]:
            for index, key in enumerate(expressions):
                if key and row[index].strip().upper() == "NULL" and any(
                        other and other[:2] == key[:2] and other != key
                        and row[alternative].strip().upper() not in {"NULL", ""}
                        for alternative, other in enumerate(expressions)):
                    failed.setdefault(key, []).append(item["id"])
    tokens, depth, where, end = _tokens(sql), 0, None, None
    for index, token in enumerate(tokens):
        if depth == 0 and token == ("id", "where"):
            where = index
        elif where is not None and depth == 0 and token[0] == "id" and token[1] in {"group", "having", "order", "limit", "union"}:
            end = index
            break
        depth += token == ("symbol", "(")
        depth -= token == ("symbol", ")")
    if where is None:
        return []
    end = len(tokens) if end is None else end
    calls = [(start, finish, args, name) for name in ("date", "datetime", "julianday", "strftime")
             for start, finish, args in _function_arguments(tokens, name) if where < start < finish < end]
    result = []
    for start, finish, _, _ in calls:
        tables, aliases = _select_tables(tokens, start)
        key = _direct_time_conversion(tokens[start:finish + 1], tables, aliases)
        if key not in failed:
            continue
        # Only direct comparisons, possibly through ordinary date formatting,
        # can elevate this discussion cue at scalar COUNT answer review.
        left, right = start, finish
        for parent_start, parent_end, arguments, name in sorted(calls, key=lambda call: call[1] - call[0]):
            position = int(name == "strftime")
            if (parent_start < left and parent_end > right and len(arguments) > position
                    and _without_parentheses(arguments[position]) == tokens[left:right + 1]
                    and all(len(arg) == 1 and arg[0][0] == "literal"
                            for index, arg in enumerate(arguments) if index != position)):
                left, right = parent_start, parent_end
        suffix, comparison = tokens[right + 1:end], ""
        while suffix and suffix[0][0] == "symbol" and suffix[0][1] in "<>=!":
            comparison += suffix[0][1]
            suffix = suffix[1:]
        direct = (comparison in {"=", "==", "!=", "<>", "<", "<=", ">", ">="} and bool(suffix)
                  and suffix[0][0] in {"literal", "number"} and re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2}.*)?)?", suffix[0][1])
                  and (len(suffix) == 1 or suffix[1] in {("id", "and"), ("id", "or"), ("symbol", ")"), ("symbol", ";")}))
        simple = (direct and tokens[:1] == [("id", "select")] and _scalar_count_query(tokens)
                  and tokens[:start].count(("id", "select")) == 1
                  and not any(("id", word) in tokens[where:end] for word in ("or", "case", "coalesce", "ifnull", "iif", "is"))
                  and not any(("id", word) in tokens for word in ("join", "with"))
                  and not any(token == ("id", key[1]) for token in tokens[where:start] + tokens[finish + 1:end]))
        ids = [*failed[key], *(item["id"] for item in public if _tokens(item["sql"]) == tokens)]
        result.append(_issue("observed_null_time_conversion",
            f"The public conversion comparison sample returned NULL for this exact `{key[0]}.{key[1]}` "
            "conversion while another conversion of the same field in the same row produced a value. "
            "Reusing the NULL-producing expression in a time filter can discard observed rows and does "
            "not establish the requested date condition. Verify the conversion and missing/outlier coverage "
            "before treating this count as final; the alternate sample does not establish a full-table unit.",
            ids, "high" if simple else "medium"))
    return result


def _observed_epoch_calendar_loss(contract: dict, sql: str, public: list[dict]) -> list[dict]:
    """Keep observed raw outliers from disappearing behind a NULL calendar value.

    The query supplies its assumed unit. A raw range proves only that this
    expression loses values, never the actual encoding or the requested count.
    """
    ranges = {}
    for item in public:
        sample = _tokens(item["sql"])
        if (not _data(item) or sample[:1] != [("id", "select")] or sample.count(("id", "select")) != 1
                or any(("id", word) in sample for word in
                       ("where", "join", "having", "limit", "offset", "union", "except", "intersect", "over", "filter"))):
            continue
        tables, aliases, _ = _table_references(sample)
        parts, _, _ = _probe_projections(sample)
        if len(tables) != 1 or len(parts) != len(item["headers"]):
            continue
        positions = {}
        for position, expression in enumerate(parts):
            if expression[-2:-1] == [("symbol", ")")] and expression[-1][0] == "id":
                expression = expression[:-1]
            for name in ("min", "max"):
                calls = _function_arguments(expression, name)
                if not calls or calls[0][:2] != (0, len(expression) - 1) or len(calls[0][2]) != 1:
                    continue
                column = _direct_column(calls[0][2][0])
                if column and (column[0] is None or aliases.get(column[0]) == tables[0]):
                    positions.setdefault(column[1], {})[name] = position
        for column, selected in positions.items():
            if set(selected) != {"min", "max"}:
                continue
            for row in item["rows"]:
                low, high = (row[selected[name]].strip() for name in ("min", "max"))
                if not all(re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", value)
                           for value in (low, high)):
                    continue
                minimum, maximum = _numeric(low), _numeric(high)
                if minimum is not None and maximum is not None and minimum <= maximum:
                    ranges.setdefault((tables[0], column), []).append((maximum, item["id"]))
    tokens = _tokens(sql)
    if tokens[-1:] == [("symbol", ";")]:
        tokens = tokens[:-1]
    if ("id", "where") not in tokens:
        return []
    where = tokens.index(("id", "where"))
    predicate = _without_parentheses(tokens[where + 1:])
    task = contract.get("task", "")
    lower = (re.search(r"\b((?:19|20)\d{2}(?:-\d{2}-\d{2})?)\s+(?:or\s+later|and\s+later|onwards?)\b", task, re.I)
             or re.search(r"\b(?:on\s+or\s+after|after|since)\s+(?:the\s+)?(?:year\s+)?"
                          r"((?:19|20)\d{2}(?:-\d{2}-\d{2})?)\b", task, re.I))
    lower_iso = (lower[1] + "-01-01" if len(lower[1]) == 4 else lower[1]) if lower else None
    result = []
    for name in ("date", "datetime", "julianday", "strftime"):
        for start, finish, _ in _function_arguments(tokens, name):
            if start <= where:
                continue
            tables, aliases = _select_tables(tokens, start)
            key = _direct_time_conversion(tokens[start:finish + 1], tables, aliases)
            if key is None:
                continue
            modifiers = tuple(value.casefold() for value in key[4])
            if modifiers != ((modifiers[0], "unixepoch") if name == "strftime" and modifiers else ("unixepoch",)):
                continue
            divisor = key[3] if key[3] is not None else Decimal(1)
            # The first second of year 10000 is outside SQLite's supported
            # calendar. Staying above this threshold avoids fractional-edge
            # rounding claims about its final representable millisecond.
            evidence = [identifier for maximum, identifier in ranges.get(key[:2], [])
                        if maximum >= Decimal(253402300800) * divisor]
            if not evidence:
                continue
            expression = tokens[start:finish + 1]
            comparison = predicate[len(expression):] if predicate[:len(expression)] == expression else []
            simple = (lower_iso is not None and contract.get("statistic") == "count"
                      and len(contract.get("required", {}).get("years", [])) == 1
                      and tokens[:1] == [("id", "select")] and tokens.count(("id", "select")) == 1
                      and _scalar_count_query(tokens)
                      and not any(("id", word) in tokens for word in
                                  ("join", "with", "or", "case", "coalesce", "ifnull", "iif", "between", "not", "is"))
                      and (name in {"date", "datetime"} or name == "strftime" and modifiers[0] == "%y-%m-%d")
                      and comparison in ([("symbol", ">"), ("literal", lower_iso)],
                                         [("symbol", ">"), ("symbol", "="), ("literal", lower_iso)]))
            evidence.extend(item["id"] for item in public
                            if _tokens(item["sql"]) in (tokens, tokens + [("symbol", ";")]))
            result.append(_issue("observed_epoch_calendar_loss",
                f"Under this query's assumed unit (raw / {divisor} seconds for unixepoch), an unfiltered "
                f"public MIN/MAX range of `{key[0]}.{key[1]}` includes raw values beyond SQLite's supported "
                "calendar ending in year 9999. This conversion turns those extreme values into NULL, so "
                "its date filter discards them; a zero count does not establish absence of future records. "
                "Generate the original task's ISO lower-bound epoch inside SQLite with strftime('%s', ISO boundary), "
                "scale that boundary to the same assumed raw unit, and compare raw values while preserving any "
                "requested upper bound. Out-of-calendar values need not belong to a finite requested year. Separately verify "
                "the storage, encoding and outliers; do not silently reinterpret exceptional numbers in another "
                "unit. This evidence certifies neither the unit nor the correct count.",
                evidence, "high" if simple else "medium"))
    return result


def implicit_outer_projection(sql: str, schema_evidence: list[dict]) -> dict | None:
    """Discuss one unqualified IN projection resolved by an outer table.

    Each input is a current-stage public ``{source_id, schema}`` entry with a
    complete table_schema. Stale/truncated entries are ignored. Conflicting
    complete schemas remain unknown; callers must filter other stages first.
    This recognizes two single-table SELECTs, not arbitrary SQL name resolution.
    """
    tokens = _tokens(sql)
    if (tokens[:1] != [("id", "select")] or tokens.count(("id", "select")) != 2
            or any(("id", word) in tokens for word in ("with", "join", "union", "except", "intersect"))):
        return None
    _, _, occupied = _table_references(tokens)
    if any(token == ("symbol", ",") and i + 1 in occupied for i, token in enumerate(tokens)):
        return None
    inner = next(i for i, token in enumerate(tokens) if i and token == ("id", "select"))
    if tokens[inner - 2:inner] != [("id", "in"), ("symbol", "(")]:
        return None
    source = next((i for i in range(inner + 1, len(tokens)) if tokens[i] == ("id", "from")), None)
    if source is None:
        return None
    projected = _direct_column(tokens[inner + 1:source])
    if projected is None or projected[0] is not None or projected[1] in {"rowid", "_rowid_", "oid"}:
        return None
    _, table_end = _identifier(tokens, source + 1)
    if tokens[table_end:table_end + 1] == [("symbol", "(")]:
        return None
    inner_tables, _ = _select_tables(tokens, inner + 1)
    outer_tables, _ = _select_tables(tokens, inner - 1)
    if len(inner_tables) != 1 or len(outer_tables) != 1:
        return None
    schemas, conflicted = {}, set()
    for evidence in schema_evidence:
        if (evidence.get("status") == "stale" or evidence.get("truncated") or evidence.get("instance_complete")
                or evidence.get("outcome") not in {None, "success"}):
            continue
        schema = evidence.get("schema", {})
        source_id, table = evidence.get("source_id"), schema.get("table")
        if (schema.get("kind") != "table_schema" or schema.get("complete") is not True
                or not isinstance(source_id, str) or not source_id or not isinstance(table, str)):
            continue
        columns = {column["name"].casefold() for column in schema.get("columns", [])
                   if isinstance(column.get("name"), str)}
        if not columns:
            continue
        table = table.casefold()
        if table not in schemas:
            schemas[table] = (columns, [source_id])
        elif schemas[table][0] != columns:
            conflicted.add(table)
        else:
            schemas[table][1].append(source_id)
    inner_table, outer_table = inner_tables[0], outer_tables[0]
    if any(table not in schemas or table in conflicted for table in (inner_table, outer_table)):
        return None
    column = projected[1]
    if column in schemas[inner_table][0] or column not in schemas[outer_table][0]:
        return None
    return _issue("implicit_outer_projection",
        f"The inner SELECT projects unqualified `{column}`, absent from the complete public schema of "
        f"`{inner_table}` but present on outer `{outer_table}`. SQLite can bind it to "
        f"`{outer_table}.{column}`, creating an implicit correlated subquery. Confirm this scope and "
        "qualify the intended relationship using observed table aliases and columns; a replacement "
        "key's meaning still needs public evidence.",
        [*schemas[inner_table][1], *schemas[outer_table][1]], "medium")


def mixed_review_year_types(sql: str, schema_evidence: list[dict]) -> dict | None:
    """Warn when one year COALESCE mixes strftime TEXT with observed INTEGER.

    Inputs are public typed schemas with their actual source IDs. Callers decide
    whether this diagnostic is relevant to the current year-coverage task.
    """
    tokens = _tokens(sql)
    schemas: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for evidence in schema_evidence:
        schema = evidence.get("schema", {})
        if schema.get("kind") != "table_schema" or not isinstance(schema.get("table"), str):
            continue
        table = schema["table"].casefold()
        for column in schema.get("columns", []):
            if isinstance(column.get("name"), str) and isinstance(column.get("type"), str):
                schemas.setdefault((table, column["name"].casefold()), []).append(
                    (column["type"].casefold(), str(evidence.get("source_id", ""))))
    casts = _function_arguments(tokens, "cast")
    for start, end, arguments in _function_arguments(tokens, "coalesce"):
        if any(cast_start < start and cast_end > end for cast_start, cast_end, _ in casts):
            continue
        text_year = False
        for argument in arguments:
            branch = _without_parentheses(argument)
            text_year |= any(call_start == 0 and call_end == len(branch) - 1
                             and args and args[0] == [("literal", "%Y")]
                             for call_start, call_end, args in _function_arguments(branch, "strftime"))
        if not text_year:
            continue
        tables, aliases = _select_tables(tokens, start)
        for argument in arguments:
            column = _direct_column(argument)
            if column is None:
                continue
            qualifier, name = column
            table = aliases.get(qualifier) if qualifier else tables[0] if len(tables) == 1 else None
            observed = schemas.get((table, name), []) if table else []
            if observed and all("int" in declared for declared, _ in observed):
                return _issue("mixed_review_year_types",
                    "This COALESCE mixes strftime('%Y', ...) TEXT years with an observed INTEGER column. "
                    "SQLite can treat the same year as different values or omit INTEGER years when compared "
                    "with text literals. Normalize every populated review-year branch to one common type "
                    "before filtering or counting distinct years.", [source for _, source in observed], "medium")
    return None


def _without_casts(expression: list[tuple[str, str]]) -> list[tuple[str, str]]:
    expression = _without_parentheses(expression)
    while True:
        casts = _function_arguments(expression, "cast")
        if not casts or casts[0][:2] != (0, len(expression) - 1) or len(casts[0][2]) != 1:
            return expression
        body = casts[0][2][0]
        depth, separator = 0, None
        for index, token in enumerate(body):
            depth += token == ("symbol", "(")
            depth -= token == ("symbol", ")")
            if depth == 0 and token == ("id", "as"):
                separator = index
                break
        if separator is None or not body[separator + 1:]:
            return expression
        expression = _without_parentheses(body[:separator])


def _case_results(expression: list[tuple[str, str]]) -> list[list[tuple[str, str]]]:
    """Keep CASE result expressions; WHEN conditions cannot supply ratings."""
    if expression[:1] != [("id", "case")] or expression[-1:] != [("id", "end")]:
        return []
    results, result_start, parentheses, cases = [], None, 0, 0
    for index, token in enumerate(expression):
        parentheses += token == ("symbol", "(")
        parentheses -= token == ("symbol", ")")
        if token == ("id", "case"):
            cases += 1
        elif token == ("id", "end"):
            if cases == 1 and parentheses == 0:
                if index != len(expression) - 1:
                    return []
                if result_start is not None:
                    results.append(expression[result_start:index])
            cases -= 1
        elif (cases == 1 and parentheses == 0 and token[0] == "id"
              and token[1] in {"when", "then", "else"}):
            if result_start is not None:
                results.append(expression[result_start:index])
            result_start = index + 1 if token[1] in {"then", "else"} else None
    return results if cases == 0 and parentheses == 0 else []


def _rating_averages(tokens: list[tuple[str, str]]) -> list[tuple[int, tuple[str | None, str]]]:
    result = []
    for start, _, arguments in _function_arguments(tokens, "avg"):
        if len(arguments) != 1:
            continue
        expression = _without_parentheses(arguments[0])
        if expression[:1] == [("id", "distinct")]:
            expression = expression[1:]
        expression = _without_casts(expression)
        for branch in _case_results(expression) or [expression]:
            column = _direct_column(_without_casts(branch))
            if column and _RATING.search(column[1]):
                result.append((start, column))
    return result


def is_review_rating_measurement(contract: dict, sql: str) -> bool:
    """Whether an actual AVG argument measures the task's review ratings."""
    return bool(contract.get("grain") == "reviews"
                and re.search(r"\b(?:average|mean)\s+(?:of\s+)?(?:the\s+)?(?:review\s+)?(?:star\s+)?(?:ratings?|stars?)\b",
                              contract.get("task", ""), re.I)
                and not _metadata(sql)
                and ("id", "select") in _tokens(sql)
                and _rating_averages(_tokens(sql)))


def top_level_grouped(tokens: list[tuple[str, str]]) -> bool:
    depth = 0
    for token in tokens:
        if token == ('symbol', '('):
            depth += 1
        elif token == ('symbol', ')'):
            depth -= 1
        elif depth == 0 and token == ('id', 'group'):
            return True
    return False


def _wide_median_window(tokens: list[tuple[str, str]]) -> tuple[int, int] | None:
    """Recognize AVG of one directly projected, overly wide ordered slice.

    This deliberately leaves CTEs, window methods, conditional averages and
    outer filtering unknown rather than trying to validate arbitrary medians.
    """
    averages = _function_arguments(tokens, "avg")
    if tokens.count(("id", "select")) != 2 or len(averages) != 1:
        return None
    start, end, arguments = averages[0]
    column = _direct_column(arguments[0]) if len(arguments) == 1 else None
    if start != 1 or tokens[0] != ("id", "select") or column is None:
        return None
    position = end + 1
    if tokens[position:position + 1] == [("id", "as")]:
        position += 2
    elif (position < len(tokens) and tokens[position][0] == "id"
          and tokens[position] != ("id", "from")):
        position += 1
    if tokens[position:position + 3] != [("id", "from"), ("symbol", "("), ("id", "select")]:
        return None
    depth, close = 1, None
    for index in range(position + 2, len(tokens)):
        depth += tokens[index] == ("symbol", "(")
        depth -= tokens[index] == ("symbol", ")")
        if depth == 0:
            close = index
            break
    if close is None:
        return None
    tail = tokens[close + 1:]
    if tail[-1:] == [("symbol", ";")]:
        tail = tail[:-1]
    if tail[:1] == [("id", "as")]:
        tail = tail[1:]
    if tail and (len(tail) != 1 or tail[0][0] != "id"):
        return None
    body = tokens[position + 2:close]
    source = next((i for i, token in enumerate(body) if token == ("id", "from")), None)
    if source is None:
        return None
    projection = body[1:source]
    alias = projection[-1][1] if len(projection) >= 3 and projection[-2] == ("id", "as") else None
    projected = _direct_column(projection[:-2] if alias else projection)
    if projected is None or (alias or projected[1]) != column[1]:
        return None
    scoped, depth = [], 0
    for token in body:
        if depth == 0:
            scoped.append(token)
        depth += token == ("symbol", "(")
        depth -= token == ("symbol", ")")
    if (any(("id", word) in scoped for word in ("group", "having", "join", "over", "window"))
            or not any(pair == (("id", "order"), ("id", "by")) for pair in zip(scoped, scoped[1:]))):
        return None
    limit = scoped[-4:]
    if (len(limit) == 4 and limit[0] == ("id", "limit") and limit[1][0] == "number"
            and limit[2] == ("id", "offset") and limit[3][0] == "number"
            and limit[1][1].isdigit() and limit[3][1].isdigit()):
        try:
            count, offset = int(limit[1][1]), int(limit[3][1])
        except ValueError:
            return None
        if count > 2:
            return count, offset
    return None


def _median_result_query(sql: str) -> bool:
    """Recognize a query that actually selects or computes central values.

    ``assess_query`` keeps exploratory median attempts discussable.  A final
    answer needs a stronger seam: a successful raw price projection (or a
    plain ``AVG(price)``) does not establish a median.  This recognizer only
    accepts the small set of SQLite shapes used by the benchmark: an explicit
    median/percentile function, an ordered central one-row projection, an
    ordered central slice averaged in a subquery, or a window-ranked central
    selection.  Unknown SQL remains unsupported at the answer seam rather
    than being mistaken for a completed median.
    """
    if not isinstance(sql, str):
        return False
    tokens = _tokens(sql)
    if not tokens:
        return False
    if re.search(r"\b(?:median|percentile_(?:cont|disc))\s*\(", sql, re.I):
        return True

    def keyword(name: str) -> bool:
        return ("id", name) in tokens

    has_order = keyword("order") and keyword("by")
    has_limit = keyword("limit")
    has_offset = keyword("offset")
    has_window_rank = any(keyword(name) for name in ("row_number", "rank", "dense_rank"))
    has_central_filter = has_window_rank and any(
        keyword(name) for name in ("where", "having", "filter", "case"))
    has_avg = bool(_function_arguments(tokens, "avg"))

    # Window-ranked CTEs can identify one or two central rows directly, then
    # average them in the outer query.  The row-number predicate is the
    # evidence that the selected rows are central rather than an arbitrary
    # grouped mean.
    if has_window_rank and has_central_filter:
        return True

    if not (has_order and has_limit and has_offset):
        return False

    # An AVG over an ordered slice is meaningful only when the slice is an
    # inner SELECT.  In ``SELECT AVG(price) FROM products ORDER BY ...`` the
    # aggregate is computed before ORDER/LIMIT and therefore is just a mean.
    select_count = tokens.count(("id", "select"))
    if has_avg and select_count >= 2:
        return True

    # For an odd population, a single ordered row at a calculated offset is a
    # valid median projection.  A two-row slice must be averaged; accepting it
    # here would let a final answer silently choose one endpoint.
    if not has_avg:
        limits = [tokens[index + 1][1] for index, token in enumerate(tokens[:-1])
                  if token == ("id", "limit") and tokens[index + 1][0] == "number"]
        if limits and limits[-1] == "1":
            return True
    return False


def _category_restriction(tokens: list[tuple[str, str]]) -> str | None:
    """Return a category column used as a row restriction, if recognizable.

    This deliberately covers only the ordinary WHERE/ON/HAVING forms used by
    the database task.  It does not try to prove arbitrary SQL semantics and
    leaves aliases, expressions and nested scopes unresolved.
    """
    category_names = {"main_cat", "main_category", "category", "department",
                      "dataset", "dataset_name"}
    operators = {"=", "in", "like", "glob", "between"}
    # Each SELECT scope has its own predicate state. A whole-dataset filter
    # inside a median CTE/subquery changes the population just as an outer
    # WHERE does; parentheses around the predicate must not hide it either.
    predicates = [False]
    for index, token in enumerate(tokens):
        if token == ("symbol", "("):
            predicates.append(predicates[-1])
        elif token == ("symbol", ")"):
            if len(predicates) > 1:
                predicates.pop()
        elif token[0] == "id" and token[1] == "select":
            predicates[-1] = False
        elif token[0] == "id" and token[1] in {"where", "on", "having"}:
            predicates[-1] = True
        elif token[0] == "id" and token[1] in {"group", "order", "limit", "union", "returning"}:
            predicates[-1] = False
        elif predicates[-1] and token[0] == "id" and token[1] in category_names:
            lookahead = tokens[index + 1:index + 5]
            if any(kind == "id" and value in operators for kind, value in lookahead) \
                    or any(kind == "symbol" and value == "=" for kind, value in lookahead):
                return token[1]
    return None


def _sqlite_percentile_syntax(sql: str) -> bool:
    """Recognize PostgreSQL ordered-set percentile syntax unsupported by SQLite."""
    return bool(re.search(r"\b(?:percentile_cont|percentile_disc)\s*\(|\bwithin\s+group\s*\(", sql, re.I))


def _following_bound(tokens: list[tuple[str, str]], end: int) -> tuple[str, Decimal] | None:
    """Only a direct numeric comparison, not arithmetic or an alias lookup."""
    position = end + 1
    operator = ""
    while position < len(tokens) and tokens[position][0] == "symbol" and tokens[position][1] in "<>=!":
        operator += tokens[position][1]
        position += 1
    if operator not in {"<", "<=", ">", ">=", "=", "==", "!=", "<>"}:
        return None
    number = ""
    if tokens[position:position + 1] in ([("symbol", "-")], [("symbol", "+")]):
        number, position = tokens[position][1], position + 1
    while position < len(tokens) and (tokens[position][0] == "number" or tokens[position] == ("symbol", ".")):
        number += tokens[position][1]
        position += 1
    if position < len(tokens) and tokens[position] not in {
            ("symbol", ")"), ("symbol", ";"), ("id", "and"), ("id", "or"),
            ("id", "group"), ("id", "order"), ("id", "limit")}:
        return None
    value = _numeric(number)
    return ("=" if operator == "==" else operator, value) if value is not None else None


def _scalar_count_query(tokens: list[tuple[str, str]]) -> bool:
    """A direct scalar COUNT result, including a WITH ... SELECT COUNT form."""
    depth, projection = 0, []
    for token in tokens:
        if depth == 0 and token == ("id", "select"):
            projection = [token]
        elif projection:
            if depth == 0 and token == ("id", "from"):
                break
            projection.append(token)
        depth += token == ("symbol", "(")
        depth -= token == ("symbol", ")")
    if top_level_grouped(tokens) or any(("id", word) in tokens for word in ("union", "except", "intersect", "over")):
        return False
    calls = _function_arguments(projection, "count")
    if len(calls) != 1 or calls[0][0] != 1:
        return False
    tail = projection[calls[0][1] + 1:]
    return not tail or len(tail) == 1 and tail[0][0] == "id" or len(tail) == 2 and tail[0] == ("id", "as") and tail[1][0] == "id"


def _relative_price_mean_comparison(tokens: list[tuple[str, str]]) -> tuple[str, Decimal] | None:
    """Recognize only a plain same-table COUNT versus a positive-price AVG."""
    if tokens.count(('id', 'select')) != 2 or any(kind == 'literal' for kind, _ in tokens):
        return None
    identifier = r'[a-z_][a-z_0-9]*'
    column = identifier + r'(?: \. ' + identifier + r')?'
    match = re.fullmatch(
        r'select count \( \* \) from (?P<outer_table>' + identifier + r')'
        r'(?: (?:as )?(?P<outer_alias>' + identifier + r'))? where '
        r'(?:(?P<positive_before>' + column + r') > 0(?: \. 0+)? and )?'
        r'(?P<price>' + column + r') (?P<operator>> =|< =|>|<|=) '
        r'\( select (?P<mean>.+?) from (?P<inner_table>' + identifier + r')'
        r'(?: (?:as )?(?P<inner_alias>' + identifier + r'))? where '
        r'(?P<positive_inner>' + column + r') > 0(?: \. 0+)? \)'
        r'(?: and (?P<positive_after>' + column + r') > 0(?: \. 0+)?)?(?: ;)?',
        ' '.join(value for _, value in tokens))
    if not match or match['outer_table'] != match['inner_table']:
        return None

    def resolved(value, scope):
        found = _direct_column(_tokens(value)) if value else None
        if found and found[0] in {None, match[scope + '_alias'] or match[scope + '_table']}:
            return found[1]
        return None

    price = resolved(match['price'], 'outer')
    if (not price or not _PRICE.fullmatch(price)
            or resolved(match['positive_inner'], 'inner') != price
            or any(match[name] and resolved(match[name], 'outer') != price
                   for name in ('positive_before', 'positive_after'))):
        return None
    expression = _tokens(match['mean'])
    averages = _function_arguments(expression, 'avg')
    if len(averages) != 1:
        return None
    start, end, arguments = averages[0]
    if len(arguments) != 1 or resolved(' '.join(value for _, value in arguments[0]), 'inner') != price:
        return None
    factor = []
    if start == 0 and expression[end + 1:end + 2] == [('symbol', '*')]:
        factor = expression[end + 2:]
    elif end == len(expression) - 1 and expression[start - 1:start] == [('symbol', '*')]:
        factor = expression[:start - 1]
    multiplier = (_numeric(''.join(value for _, value in factor))
                  if factor and all(kind == 'number' or (kind, value) == ('symbol', '.')
                                    for kind, value in factor) else None)
    return (match['operator'].replace(' ', ''), multiplier) if multiplier is not None else None


def _relative_price_mean_diagnostics(contract: dict, tokens: list[tuple[str, str]], public: list[dict]) -> list[dict]:
    condition = contract.get('required', {}).get('relative_price_mean')
    if not condition or not _function_arguments(tokens, 'avg'):
        return []
    ids = [item['id'] for item in public]
    comparison = _relative_price_mean_comparison(tokens)
    expected = Decimal(condition['multiplier'])
    if comparison and comparison[1] == expected:
        if comparison[0] == condition['operator']:
            return []
        return [_issue('relative_price_mean_bound_mismatch',
            f"The query compares price {comparison[0]} {expected} times its positive-price mean, "
            f"while the public task requires {condition['operator']} {expected} times that mean. "
            "Preserve equality at an 'at least' boundary and use the same price field and positive-price "
            "population for the mean. A relative percentage is not an absolute price threshold.", ids[-3:], 'high')]
    return [_issue('relative_price_mean_unresolved',
        f"The task requires price {condition['operator']} {expected} times the mean price across all "
        "requested products with a positive price. This query's expression, multiplier or mean population "
        "needs interpretation; complex or equivalent SQL is not ruled out by this diagnostic. "
        "Preserve the relative comparison and its inclusive/strict boundary, not an absolute percentage-number price.",
        ids[-3:], 'medium')]


def _condition_diagnostics(contract: dict, tokens: list[tuple[str, str]], public: list[dict]) -> list[dict]:
    """Retain task-specific conditions without claiming general SQL validation."""
    required = contract.get("required", {})
    ids = [item["id"] for item in public]
    conditions = required.get("product_review_conditions", {})
    if not conditions and not required.get("price_bounds") and contract.get("grain") != "reviews":
        return []
    predicates, selects, flags, outer = [False], [False], [], []
    for token in tokens:
        if token == ("symbol", "("):
            predicates.append(predicates[-1])
            selects.append(False)
        elif token == ("symbol", ")") and len(predicates) > 1:
            predicates.pop()
            selects.pop()
        elif token == ("id", "select"):
            predicates[-1] = False
            selects[-1] = True
        elif token[0] == "id" and token[1] in {"where", "on", "having"}:
            predicates[-1] = True
        elif token[0] == "id" and token[1] in {"group", "order", "limit", "union"}:
            predicates[-1] = False
        flags.append(predicates[-1])
        outer.append(sum(selects) == 1)
    observed: dict[str, list[tuple[str, Decimal]]] = {}
    for name in ("count", "avg", "abs"):
        for start, end, arguments in _function_arguments(tokens, name):
            if not flags[start] or len(arguments) != 1 or not (bound := _following_bound(tokens, end)):
                continue
            body = arguments[0]
            column = _direct_column(_without_casts(body))
            kind = None
            if name == "count" and (body == [("symbol", "*")] or column):
                kind = "review_count"
            elif name == "avg" and column and _RATING.search(column[1]) and not _STORED_RATING.search(column[1]):
                kind = "review_mean"
            elif (name == "abs" and ("symbol", "-") in body
                  and any(not _STORED_RATING.search(column[1]) for _, column in _rating_averages(body))
                  and any(kind == "id" and _RATING.search(value) and _STORED_RATING.search(value) for kind, value in body)
                  and not any(("symbol", value) in body for value in ("+", "*", "/"))):
                kind = "stored_mean_difference"
            if kind:
                observed.setdefault(kind, []).append(bound)
    for index, (kind, value) in enumerate(tokens):
        if kind != "id" or not _PRICE.fullmatch(value) or not flags[index]:
            continue
        if bound := _following_bound(tokens, index):
            observed.setdefault("price", []).append(bound)
        elif tokens[index + 1:index + 2] == [("id", "between")]:
            suffix = tokens[index + 2:]
            for split, token in enumerate(suffix):
                if token == ("id", "and"):
                    low = _numeric("".join(value for kind, value in suffix[:split] if kind in {"number", "symbol"}))
                    high_bound = _following_bound([("symbol", ">=")] + suffix[split + 1:], -1)
                    if low is not None and high_bound:
                        observed.setdefault("price", []).extend([(">=", low), ("<=", high_bound[1])])
                    break
    result = []
    zero = conditions.get("review_count", {})
    if zero.get("operator") == "=" and zero.get("value") == "0" and tokens[:1] == [("id", "select")]:
        # Restrict these cues to a scalar count measurement. A stored-rating
        # sample or AVG(price) remains a useful exploratory observation.
        count_measurement = any(outer[start] and not flags[start]
                                for start, _, _ in _function_arguments(tokens, "count"))
        grouped = any(token == ("id", "group") and outer[index]
                      for index, token in enumerate(tokens))
        if count_measurement and not grouped:
            stored_zero = any(kind == "id" and outer[index] and flags[index]
                              and _STORED_RATING.search(value) and _RATING.search(value)
                              and _following_bound(tokens, index) == ("=", Decimal(0))
                              for index, (kind, value) in enumerate(tokens))
            if stored_zero:
                result.append(_issue("zero_review_stored_mean_substitution",
                    "A stored average rating equal to zero does not establish zero actual review rows. "
                    "Observe the product-to-review link and count review rows or use a NULL-safe anti-join. "
                    "A nullable rating count or an inner review-only grouping can miss existing or absent reviews. "
                    "Keep every zero-review product when computing the price percentage denominator.", ids[-3:], "medium"))
            ratio_projection = any(token == ("symbol", "/") and outer[index] and not flags[index]
                                   for index, token in enumerate(tokens))
            if contract.get("statistic") == "percentage" and _price_listing_numerator(contract.get("task", "")) and ratio_projection:
                price_filter = any(kind == "id" and outer[index] and flags[index] and _PRICE.fullmatch(value)
                                   and (tokens[index + 1:index + 2] == [("id", "is")]
                                        or _following_bound(tokens, index) is not None)
                                   for index, (kind, value) in enumerate(tokens))
                if price_filter:
                    result.append(_issue("zero_review_price_filtered_denominator",
                        "The percentage query filters price in its overall population. The requested denominator "
                        "contains ALL zero-review products, including NULL and zero prices; only its numerator "
                        "requires a non-NULL, non-zero price. Verify that this WHERE does not remove denominator "
                        "products. Keep the actual zero-review condition and compute both labeled counts before dividing.",
                        ids[-3:], "medium"))
    unsafe = any(("id", word) in tokens for word in ("or", "not"))

    def normalized(bound: tuple[str, Decimal], integer: bool) -> tuple[str, Decimal]:
        operator, value = bound
        if integer and value == value.to_integral_value():
            return (">=", value + 1) if operator == ">" else ("<=", value - 1) if operator == "<" else bound
        return bound

    for key, expected in [*conditions.items(), *(("price", bound) for bound in required.get("price_bounds", []))]:
        target = (expected["operator"], Decimal(expected["value"]))
        bounds = observed.get(key, [])
        if key == "price":
            bounds = [bound for bound in bounds if bound[0][0] == target[0][0]]
        if any(normalized(bound, key == "review_count") == normalized(target, key == "review_count") for bound in bounds):
            continue
        if not bounds:
            result.append(_issue("per_product_" + key + "_unresolved" if key != "price" else "price_bound_unresolved",
                "No direct predicate establishes the public condition: " + expected["task_excerpt"]
                + ". Check per-product aggregation, review-row identity/linkage, stored versus actual means, and units. "
                "Aliases, correlated subqueries and other equivalent forms may require interpretation; this is a diagnostic, not a veto.", ids[-3:], "medium"))
            continue
        # Only one unambiguous comparison at the same numeric boundary can
        # become a final-answer veto. Different units/aliases stay uncertain.
        definite = not unsafe and len(bounds) == 1 and bounds[0][1] == target[1]
        code = "per_product_" + key + "_bound_mismatch" if key != "price" else "price_bound_mismatch"
        result.append(_issue(code,
            f"The query applies {key} {bounds[0][0]} {bounds[0][1]}, while the public task requires "
            f"{target[0]} {target[1]}. Preserve strict/inclusive boundaries and the original population; "
            "use this as exploration until the requested condition is established.", ids[-3:], "high" if definite else "medium"))
    if contract.get("grain") == "reviews" and contract.get("statistic") == "count" and _scalar_count_query(tokens):
        for start, _, arguments in _function_arguments(tokens, "count"):
            if tokens[:start].count(("symbol", "(")) != tokens[:start].count(("symbol", ")")):
                continue
            body = arguments[0] if len(arguments) == 1 else []
            column = _direct_column(body[1:]) if body[:1] == [("id", "distinct")] else None
            if column and re.search(r"(?:product|item|ref)(?:_id|_key)$", column[1]):
                tables, aliases = _select_tables(tokens, start)
                table = aliases.get(column[0]) if column[0] else tables[0] if len(tables) == 1 else None
                if table and any(relation.get("relation_type") == "primary_key"
                                 and relation.get("table") == table and relation.get("columns") == [column[1]]
                                 for item in public if item["outcome"] == "success" for relation in item["knowledge"]):
                    continue
                result.append(_issue("review_row_count_distinct_key_unresolved",
                    "The task counts review rows, but COUNT(DISTINCT " + column[1] + ") deduplicates a possibly shared product/link key. "
                    "Establish the review-row identity and link from public evidence; distinct product keys can collapse multiple reviews. "
                    "A field spelling alone does not establish its meaning or prove an incorrect total.", ids[-3:], "medium"))
                break
    return result


def _nested_aggregate_problem(tokens: list[tuple[str, str]]) -> str | None:
    """Recognize the observed SUM nesting failure, not arbitrary SQL syntax.

    A subquery introduces another SELECT scope; a window SUM may consume a
    grouped aggregate. Leave either form unknown rather than vetoing it.
    """
    for _, end, arguments in _function_arguments(tokens, "sum"):
        if len(arguments) != 1:
            continue
        expression = arguments[0]
        if any(("id", word) in expression for word in ("select", "over")):
            continue
        suffix = end + 1
        if tokens[suffix:suffix + 1] == [("id", "filter")]:
            clause = next((call for call in _function_arguments(tokens[suffix:], "filter")
                           if call[0] == 0), None)
            if clause is None:
                continue
            suffix += clause[1] + 1
        if tokens[suffix:suffix + 1] == [("id", "over")]:
            continue
        if any(_function_arguments(expression, name) for name in ("count", "avg", "sum")):
            return ("SQLite cannot nest COUNT, AVG or SUM inside a non-window SUM in the same "
                    "SELECT expression scope. Compute the inner aggregates in a separate grouped "
                    "SELECT, then aggregate its returned rows in the outer SELECT. Preserve the "
                    "original entity grain and conditions; use observed columns and relationships "
                    "rather than inventing review fields or substituting stored product averages.")
    return None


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
    if aggregate:
        if problem := _nested_aggregate_problem(tokens):
            blocking.append(_issue("nested_aggregate_scope", problem, ids[-3:]))
        warnings.extend(_condition_diagnostics(contract, tokens, public))
        warnings.extend(_relative_price_mean_diagnostics(contract, tokens, public))
    if required.get("separate_datasets") and not required.get("category_subset"):
        if category := _category_restriction(tokens):
            blocking.append(_issue(
                "whole_dataset_category_filter",
                f"The public task declares separate product datasets and requests the whole dataset. "
                f"Filtering `{category}` restricts rows within a table; it does not identify the "
                f"requested dataset. Remove the added `{category}` predicate from this whole-dataset "
                "computation to fix only this extra-category restriction. Retain the table only if "
                "observed product titles support the requested dataset; otherwise establish the correct "
                "dataset table. This diagnostic does not certify stored review summaries or any other "
                "task condition. Independently verify every condition in the original task, including "
                "review grain, price and time bounds.",
                ids[-3:], "high"))
    if contract.get("statistic") == "median" and _sqlite_percentile_syntax(sql):
        blocking.append(_issue(
            "unsupported_sqlite_percentile",
            "SQLite in this task does not support percentile_cont/percentile_disc WITHIN GROUP. "
            "Compute the median from the ordered central one or two rows using SQLite-supported "
            "SQL, after measuring the valid population.", ids[-3:], "high"))
    scope_warning = implicit_outer_projection(sql, [
        {"source_id": item["id"], "schema": schema}
        for item in public if item["outcome"] == "success"
        for schema in [item["schema"], *item["knowledge"]]
        if schema.get("kind") == "table_schema"])
    if scope_warning:
        warnings.append(scope_warning)
    # This is a discussion cue for a recognizable simple mean, not a veto:
    # AVG can be part of a valid median implementation in a CTE/subquery.
    if (contract.get("statistic") == "median" and re.search(r"\bavg\s*\(", sql, re.I)
            and tokens.count(("id", "select")) == 1
            and not any(("id", word) in tokens for word in
                        ("with", "join", "union", "over", "order", "limit", "offset", "median"))):
        warnings.append(_issue("median_mean_mismatch", "This simple AVG computes a mean; the public task requests a median. Treat this as an exploratory operand, not a completed median calculation.", ids[-1:], "medium"))
    if contract.get("statistic") == "median" and (window := _wide_median_window(tokens)):
        warnings.append(_issue("median_mean_mismatch",
            f"This AVG averages up to {window[0]} sorted rows after OFFSET {window[1]}, rather than explicitly "
            "selecting the central one or two values. ORDER BY alone does not establish a median. "
            "Check the valid population size and central ranks: one middle value for an odd size, "
            "or only the two middle values for an even size. Treat this slice as exploratory until verified.",
            ids[-1:], "medium"))
    # A constant in a date function cannot filter observations to a calendar year.
    if required.get("time") and aggregate:
        warnings.extend(_observed_null_time_conversion(sql, public))
        warnings.extend(_observed_epoch_calendar_loss(contract, sql, public))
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
    years = required.get("year_coverage", [])
    if (years and aggregate and top_level_grouped(tokens)
            and all(year in {value for _, value in tokens} for year in years)):
        warnings.append(_issue('entity_year_count_is_grouped',
            'This query returns a per-brand list, not the requested total number of qualifying brands. '
            'COUNT inside GROUP BY can be 1 for each brand; the displayed rows are capped. Wrap the '
            'qualifying brand/year groups in SELECT COUNT(*) FROM (...) for a scalar total.', ids[-1:], 'medium'))
    if years and aggregate:
        mismatch = mixed_review_year_types(sql, [{"source_id": item["id"], "schema": item["schema"]}
                                                 for item in public])
        if mismatch:
            warnings.append(mismatch)
    if (years and aggregate and _TEMPORAL.search(identifiers)
            and all(re.search(r"\b" + re.escape(year) + r"\b", sql) for year in years)):
        # Recognize the concrete any-year shortcut, without trying to certify
        # arbitrary coverage SQL. Other formulations remain the helper's job.
        coverage_structure = (re.search(r"\bgroup\s+by\b", identifiers)
                              and re.search(r"\bhaving\b", identifiers)
                              or tokens.count(("id", "exists")) >= len(years)
                              or tokens.count(("id", "intersect")) >= len(years) - 1)
        product_count = (re.search(r"\bcount\s*\(\s*distinct\s+(?:\w+\.)?(?:ref_id|product_id|item_id)\b", sql, re.I)
                         and not any(kind in {"id", "literal"} and value.casefold() in {"brand", "brand_name"}
                                     for kind, value in tokens))
        any_year_filter = any(all(re.search(r"\b" + re.escape(year) + r"\b", values)
                                  for year in years)
                              for values in re.findall(r"\bin\s*\(([^()]*)\)", sql, re.I))
        separate_year_counts = (not coverage_structure
                                and len(re.findall(r"\bcount\s*\(\s*(?:distinct\s+)?case\b", sql, re.I)) >= len(years))
        if separate_year_counts:
            warnings.append(_issue("entity_year_coverage_unresolved",
                "Separate counts for each requested year are marginal totals; their first value, sum, "
                "or minimum does not count brands having reviews in EACH year. The same brand must "
                "cover every requested year. Establish brand-to-product links, group the linked "
                "reviews by brand, require all requested years, then count qualifying brands once. "
                "Product IDs are not brands.", ids[-1:], "medium"))
        elif any_year_filter and (not coverage_structure or product_count):
            warnings.append(_issue("entity_year_coverage_unresolved",
                "Filtering review years with IN or a range establishes ANY requested year, not EACH year "
                "for each brand. Count brands after grouping linked reviews by brand and requiring all "
                + str(len(years)) + " distinct requested years (or an equivalent per-year condition). "
                "Counting product IDs is a different measurement. Derive each review's year from its "
                "populated time fields before checking coverage.", ids[-1:], "medium"))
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
    if is_review_rating_measurement(contract, sql) and ("id", "with") not in tokens:
        for position, (qualifier, column) in _rating_averages(tokens):
            if column not in {"avg_rtg", "avg_rating", "average_rating", "mean_rating"}:
                continue
            scope_tables, aliases = _select_tables(tokens, position)
            table = aliases.get(qualifier) if qualifier else scope_tables[0] if len(scope_tables) == 1 else None
            if table is None:
                continue
            supporting = [item["id"] for item in public if item["schema"].get("kind") == "table_schema"
                          and item["schema"].get("table") == table]
            warnings.append(_issue("review_rating_grain_unresolved",
                "The task asks for an average among individual reviews, but AVG reads " + column
                + " directly from " + table + ". This field may already summarize ratings per product; "
                "averaging it can weight products equally rather than reviews. Establish the field's "
                "grain and the review-to-product relation before treating it as a review-level mean.",
                supporting, "medium"))
            break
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
    if contract.get("statistic") == "median" and data:
        # A successful projection of every positive price is useful evidence
        # for exploration, but it does not support submitting one arbitrary
        # value as the median.  Require the latest successful observation to
        # expose central-row selection or an explicit median calculation.
        latest = data[-1]
        if not _median_result_query(latest["sql"]):
            blocking.append(_issue(
                "median_not_computed",
                "The latest successful observation does not compute or select the median. "
                "A raw price list, a row count, or a plain AVG is exploratory evidence only. "
                "Measure the valid population, then select the central one row (odd size) or "
                "the two central rows and average them (even size) with SQLite-supported SQL "
                "before submitting a numeric answer.",
                [latest["id"]], "high"))
    # Only the latest successful data query may justify a hard answer veto.
    # An older NULL aggregate must not invalidate newer corrected observations.
    if data and _AGG.search(data[-1]["sql"]):
        last = data[-1]
        query_audit = assess_query(contract, last["sql"], receipts)
        blocking.extend(query_audit["blocking_issues"])
        warnings.extend(query_audit["warnings"])
        values = [value for row in last["rows"] for value in row]
        if contract.get("statistic") == "count" and len(values) == 1 and _scalar_count_query(_tokens(last["sql"])):
            final_bound_codes = {"per_product_review_count_bound_mismatch", "per_product_review_mean_bound_mismatch",
                                 "per_product_stored_mean_difference_bound_mismatch", "price_bound_mismatch",
                                 "relative_price_mean_bound_mismatch"}
            blocking.extend({**issue, "evidence_ids": [last["id"]]} for issue in query_audit["warnings"]
                            if issue["code"] in final_bound_codes and issue["confidence"] == "high")
            blocking.extend(issue for issue in query_audit["warnings"]
                            if issue["code"] in {"observed_null_time_conversion", "observed_epoch_calendar_loss"}
                            and issue["confidence"] == "high")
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
