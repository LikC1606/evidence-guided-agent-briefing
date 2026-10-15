#!/usr/bin/env python3
"""Supplement native scoring with two narrowly scoped input correspondence checks."""
import argparse
import collections
import json
import math
from pathlib import Path


def identity(value):
    if isinstance(value, bool) or value is None:
        raise ValueError("An identity must be an integer or nonempty string")
    if isinstance(value, (int, float)):
        if not math.isfinite(value) or int(value) != value:
            raise ValueError("Numeric identities must be finite integers")
        return str(int(value))
    if isinstance(value, str) and value.strip():
        text = value.strip()
        return str(int(text)) if text.isdecimal() else text
    raise ValueError("Unsupported identity value")


def finite_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def income_records(path, sheet=None):
    import openpyxl

    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        table = workbook[sheet] if sheet else workbook.active
        rows = table.iter_rows(values_only=True)
        headers = [str(x).strip().casefold().replace("_", "").replace(" ", "") for x in next(rows)]
        fields = {}
        for name in ["sa2code", "earners"]:
            if headers.count(name) != 1:
                raise ValueError(f"Expected one {name} column")
            fields[name] = headers.index(name)
        return [{"SA2_CODE": row[fields["sa2code"]], "EARNERS": row[fields["earners"]]}
                for row in rows if any(x is not None for x in row)]
    finally:
        workbook.close()


def check_earner_records(source, submitted):
    expected = {}
    excluded = 0
    for row in source:
        if not finite_number(row["EARNERS"]):
            excluded += 1
            continue
        key = identity(row["SA2_CODE"])
        if key in expected:
            raise ValueError("Duplicate known-numeric input identity")
        expected[key] = row["EARNERS"]
    if not expected:
        raise ValueError("No known numeric input values to check")
    observed = collections.defaultdict(list)
    for row in submitted:
        key = identity(row["SA2_CODE"])
        if key in expected:
            observed[key].append(row["EARNERS"])
    missing = [key for key in expected if key not in observed]
    duplicate = [key for key, values in observed.items() if len(values) != 1]
    mismatches = []
    for key, target in expected.items():
        values = observed.get(key, [])
        if len(values) == 1 and (not finite_number(values[0]) or values[0] != target):
            mismatches.append({"SA2_CODE": key, "expected_EARNERS": target, "submitted_EARNERS": values[0]})
    return {"passed": not (missing or duplicate or mismatches), "known_numeric_input_records": len(expected),
            "excluded_nonnumeric_input_records": excluded, "missing_known_records": len(missing),
            "duplicate_known_records": len(duplicate), "mismatched_known_values": len(mismatches),
            "examples": mismatches[:3], "missing_examples": missing[:3], "duplicate_examples": duplicate[:3],
            "scope": "Known numeric EARNERS keyed by SA2_CODE only; stored values, not formula recalculation or pivot correctness"}


def check_event_identities(events, report):
    if not isinstance(events, list) or not events:
        raise ValueError("Expected a nonempty list of recorded events")
    if any(e["source_type"] != "provider" or e["destination_type"] != "peer" for e in events):
        raise ValueError("This check is limited to already identified provider-to-peer events")
    expected = collections.Counter(tuple(identity(e[k]) for k in ["advertiser_asn", "source_asn", "destination_asn"]) for e in events)
    leaks = report["route_leaks"]
    if not isinstance(leaks, list):
        raise ValueError("route_leaks must be a list")
    actual = collections.Counter(tuple(identity(e[k]) for k in ["leaker_as", "source_as", "destination_as"]) for e in leaks)
    missing, unexpected = expected - actual, actual - expected
    describe = lambda values: [{"identities": list(key), "count": count} for key, count in values.items()]
    return {"passed": expected == actual, "input_events": len(events), "reported_events": len(leaks),
            "missing_events": describe(missing), "unexpected_events": describe(unexpected),
            "scope": "Event identity multiset for recorded provider-to-peer leaks; not independent leak detection or solution evaluation"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=["income", "bgp"])
    parser.add_argument("source", type=Path)
    parser.add_argument("submitted", type=Path)
    args = parser.parse_args()
    try:
        if args.kind == "income":
            result = check_earner_records(income_records(args.source), income_records(args.submitted, "SourceData"))
        else:
            result = check_event_identities(json.loads(args.source.read_text()), json.loads(args.submitted.read_text()))
    except (KeyError, ValueError, TypeError, OSError) as exc:
        print(json.dumps({"status": "uncheckable", "error": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
