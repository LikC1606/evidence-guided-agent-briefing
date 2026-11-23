"""Two conservative dictionary checks for the EGAB official statistics pilot."""

from dataclasses import dataclass
import math
import re

import sqlglot
from sqlglot import exp


@dataclass(frozen=True)
class Check:
    code: str
    feedback: str
    evidence: dict


def numeric_match(value: str, answer: str) -> bool:
    try:
        parsed = float(value.replace(",", ""))
        candidate = float(answer.strip("'\"").replace(",", ""))
        return math.isfinite(parsed) and math.isclose(parsed, candidate, abs_tol=0.005, rel_tol=1e-9)
    except ValueError:
        return False


def name(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


def make_overlaps(records, groups):
    """Use a listed definition or an unambiguous CBS category group label."""
    bucket = {g["ID"]: g for g in groups}
    edges = []
    for total in records:
        label = total["Title"]
        if "total" not in name(label).split():
            continue
        description = total.get("Description") or ""
        pieces = {name(part) for part in re.split(r",|\band\b|;", description, flags=re.I)}
        group_id = total.get("CategoryGroupID")
        group = bucket.get(group_id)
        base = name(re.sub(r"\btotal\b", "", label, flags=re.I))
        group_is_total_family = group is not None and base == name(group["Title"])
        members = []
        for item in records:
            if item is total:
                continue
            family_member = group_is_total_family and item.get("CategoryGroupID") == group_id
            if name(item["Title"]) in pieces or family_member:
                members.append({"code": item["Key"].strip(), "label": item["Title"]})
        if members:
            edges.append({"total": total["Key"].strip(), "label": label, "members": members})
    return edges


def terms(node):
    if isinstance(node, exp.Paren):
        yield from terms(node.this)
    elif isinstance(node, exp.And):
        yield from terms(node.this)
        yield from terms(node.expression)
    else:
        yield node


def domain_column(node):
    if isinstance(node, exp.Trim) and node.expression is None:
        node = node.this
    return node if isinstance(node, exp.Column) else None


def code_set(term):
    """Parse a positive restriction to literal codes on a single column."""
    if isinstance(term, exp.Paren):
        return code_set(term.this)
    if isinstance(term, exp.Or):
        left, right = code_set(term.this), code_set(term.expression)
        if left and right and left[0] == right[0]:
            return left[0], left[1] | right[1]
    if isinstance(term, exp.EQ):
        for column, value in ((term.this, term.expression), (term.expression, term.this)):
            if (field := domain_column(column)) is not None and isinstance(value, exp.Literal):
                return field, {value.this.strip()}
    if isinstance(term, exp.In) and term.expressions:
        field = domain_column(term.this)
        if field is not None and all(isinstance(val, exp.Literal) for val in term.expressions):
            return field, {val.this.strip() for val in term.expressions}
    return None


def relation_scope(select, metadata):
    source = select.args.get("from_")
    joins = select.args.get("joins", [])
    if source is None or any(j.args.get("side") or j.args.get("method") for j in joins):
        return {}
    tables = [source.this, *(join.this for join in joins)]
    if not all(isinstance(t, exp.Table) for t in tables):
        return {}
    return {t.alias_or_name.casefold(): metadata.get(t.name.casefold(), {}) for t in tables}


def invalid_filters(select, metadata):
    scope = relation_scope(select, metadata)
    where = select.args.get("where")
    if not scope or where is None or select.args.get("with_"):
        return
    for term in terms(where.this):
        restriction = code_set(term)
        if restriction:
            column, codes = restriction
            sources = [scope.get(column.table.casefold(), {})] if column.table else scope.values()
            fields = [fields[column.name.casefold()] for fields in sources if column.name.casefold() in fields]
            if len(fields) == 1 and codes.isdisjoint(fields[0]["codes"]):
                yield column.name, codes, fields[0]
        if isinstance(term, exp.In) and isinstance(term.args.get("query"), exp.Subquery):
            subquery = term.args["query"].this
            if isinstance(subquery, exp.Select) and not any(subquery.find_all(exp.AggFunc)):
                yield from invalid_filters(subquery, metadata)


def overlap(select, metadata):
    scope = relation_scope(select, metadata)
    if len(scope) != 1 or any(select.args.get(key) for key in ("joins", "with_", "group", "having")):
        return None
    fields = next(iter(scope.values()))
    where = select.args.get("where")
    filters = list(terms(where.this)) if where else []
    for dimension, field in fields.items():
        codes = set(field["codes"])
        for term in filters:
            if not any(c.name.casefold() == dimension for c in term.find_all(exp.Column)):
                continue
            restriction = code_set(term)
            if not restriction or restriction[0].name.casefold() != dimension:
                codes.clear()
                break
            codes.intersection_update(restriction[1])
        for relation in field.get("overlaps", []):
            selected = [child for child in relation["members"] if child["code"] in codes]
            if relation["total"] in codes and selected:
                evidence = {"dimension": dimension, "total": relation["total"], "members": selected}
                part = ", ".join(f'{r["label"]} ({r["code"]})' for r in selected)
                return Check("OVERLAPPING_TOTAL", (
                    f'The SUM can include both {relation["label"]} ({relation["total"]}) and its '
                    f'component categories ({part}) on {dimension}. Check the requested scope in '
                    f'{field["dictionary"]}. Run a new query that uses the total or the relevant nonoverlapping '
                    "components. If the evidence cannot settle the answer, submit ABSTAIN."
                ), evidence)
    return None


def review(trace, answer, metadata, parse_receipt):
    """Check the latest single-row fact receipt that contains the proposed value."""
    for event in reversed(trace):
        if event["decision"] not in ("environment_sql", "cache_hit"):
            continue
        receipt = parse_receipt(event["observation"])
        if receipt["kind"] != "rows" or len(receipt["rows"]) != 1:
            continue
        matches = [i for i, value in enumerate(receipt["rows"][0]) if numeric_match(value, answer)]
        if not matches:
            continue
        try:
            query = sqlglot.parse_one(event["content"], read="sqlite")
        except sqlglot.errors.ParseError:
            continue
        actual_tables = {t.name.casefold() for t in query.find_all(exp.Table)}
        if not actual_tables.intersection(metadata["facts"]):
            continue
        # Once a receipt supports the answer, older matching values are irrelevant.
        if not isinstance(query, exp.Select) or len(query.expressions) != len(receipt["rows"][0]):
            return None, event["call"]
        for i in matches:
            expression = query.expressions[i].unalias()
            if isinstance(expression, exp.Sum) and isinstance(expression.this, exp.Column):
                if check := overlap(query, metadata["fields"]):
                    return check, event["call"]
            if isinstance(expression, exp.Count) and numeric_match(answer, "0"):
                for column, codes, field in invalid_filters(query, metadata["fields"]):
                    check = Check("COUNT_WITH_ABSENT_CODE", (
                        f'A COUNT of zero used {column} code(s) {", ".join(sorted(codes))}, '
                        f'which do not occur in the current {field["dictionary"]}. Look up the question\'s '
                        "categories in that dictionary, then count using the current code(s). "
                        "If the evidence cannot settle the answer, submit ABSTAIN."
                    ), {"column": column, "codes": sorted(codes), "dictionary": field["dictionary"]})
                    return check, event["call"]
        return None, event["call"]
    return None, None
