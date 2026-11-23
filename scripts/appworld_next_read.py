"""Choose one documented read by the effects it can distinguish."""

from hashlib import sha256
from itertools import combinations
import json
import math
import re


EFFECT_FIELDS = {"operation", "targets", "values", "answer"}


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def request_messages(instruction, stage, code, history, receipts, docs, allowed, continued):
    catalog = []
    for (app, api), doc in sorted(docs.items()):
        if (app, api) not in allowed:
            continue
        fields = ", ".join(
            f"{p['name']}{'*' if p['required'] else ''}"
            + (f" ({', '.join(p['constraints'])})" if p.get("constraints") else "")
            for p in doc["parameters"] if p["name"] != "access_token"
        )
        catalog.append(f"{app}.{api}({fields}): {doc['description']}")
    transcript = "\n\n".join(message["content"] for message in history)[-24000:]
    continuations = {str(i): row for i, row in enumerate(continued, 2)}
    return [{"role": "user", "content": (
        "Choose one additional read before a pending action in AppWorld. Use the task, "
        "actor's observations, and public API catalog. An API result may change which "
        "records the actor should act on, what values it should use, or its final answer. "
        "Do not treat a guess about the world as an observation.\n\n"
        "List 2 to 5 plausible remaining hypotheses if there is a consequential unknown. "
        "For each hypothesis give a short world description and its concrete intended "
        "effect. Use keys operation, targets, values, and answer as applicable. Targets "
        "is a list of the affected record IDs or names. Values is a map from argument name "
        "to value. Answer is the answer that should be submitted, or a short expression "
        "when it would depend on unseen rows. Use the same representation of the same "
        "operation, IDs, values or answer across hypotheses. An unrestricted action and "
        "the same action for fewer targets are different effects. Omit unknown fields. "
        "Propose up to two distinct single "
        "read-only GET calls. Give outcomes as a dictionary keyed by hypothesis ID. Use "
        "the same short label for outcomes that this one call cannot distinguish. "
        "Omit an ID or use null when you cannot predict its observation. "
        "For a single page, distinguish a witnessed match from failure to find it "
        "on that page. A page generally cannot prove absence. Parameter names with * "
        "are required. Use literal arguments supported by the observations, or use "
        '{"var":"exact_name"} to refer to a value in the actor\'s Python session. '
        "Omit access_token. The runtime binds the current episode's existing app session.\n\n"
        "The transcript can also have bound continuation reads computed from actual API calls. "
        "For each useful bound read, include its outcome dictionary under its ID in continued_outcomes. "
        "Choose your preferred read by index 0 or 1 for a proposed read, or by the bound read's ID. "
        "If no read would help, leave both reads and continued_outcomes empty. "
        "Respond with JSON only, using this shape:\n"
        '{"hypotheses":{"A":{"world":"ID 17 is eligible", '
        '"effect":{"operation":"add","targets":[17]}}, '
        '"B":{"world":"ID 17 is ineligible", "effect":{"operation":"add","targets":[]}}, '
        '"C":{"world":"ID 17 is absent", "effect":{"operation":"add","targets":[]}}}, '
        '"reads":[{"app":"example", "api":"get_entry", "arguments":{"entry_id":17}, '
        '"outcomes":{"A":"eligible","B":"ineligible","C":"missing"}}], '
        '"continued_outcomes":{}, "preferred":0}\n\n'
        f"Task\n{instruction}\n\nActor observations and code\n{transcript}\n\n"
        f"Pending {stage} cell\n{code}\n\n"
        f"Recent API receipts\n{json.dumps(receipts[-24:], ensure_ascii=False)}\n\n"
        f"Bound continuation reads\n{json.dumps(continuations, ensure_ascii=False)}\n\n"
        + "Documented read APIs\n" + "\n".join(catalog)
    )}]


def valid_argument(value):
    if isinstance(value, dict):
        return (
            set(value) == {"var"} and isinstance(value["var"], str)
            and value["var"].isidentifier() and not value["var"].startswith("_")
        )
    return (value is None or type(value) in (str, bool, int)
            or type(value) is float and math.isfinite(value))


def documented_bounds(value, parameter):
    if type(value) not in (int, float):
        return True
    limits = {
        symbol: float(bound)
        for constraint in parameter.get("constraints", [])
        for symbol, bound in re.findall(r"(>=|<=)\s*(-?\d+(?:\.\d+)?)", constraint)
    }
    return limits.get(">=", -math.inf) <= value <= limits.get("<=", math.inf)


def normalized_effect(value):
    if isinstance(value, str):
        return " ".join(value.casefold().split())
    if isinstance(value, list):
        return [normalized_effect(item) for item in value]
    if isinstance(value, dict):
        return {normalized_effect(key): normalized_effect(item) for key, item in value.items()}
    return value


def effect_signature(effect):
    fields = {key: normalized_effect(value) for key, value in effect.items()
              if key in EFFECT_FIELDS and value is not None}
    if isinstance(fields.get("targets"), list):
        fields["targets"] = sorted({json.dumps(item, sort_keys=True) for item in fields["targets"]})
    if isinstance(fields.get("values"), dict):
        for key, value in fields.pop("values").items():
            if value is not None:
                fields[f"argument:{key}"] = value
    return fields


def distinct_effects(first, second):
    return any(first[key] != second[key] for key in first.keys() & second.keys())


def parse_reads(response, docs, allowed, continued):
    match = re.fullmatch(r"\s*```(?:json)?\s*(.*?)\s*```\s*", response, re.S)
    try:
        proposal = json.loads(match.group(1) if match else response)
    except (ValueError, TypeError):
        return [], None, []
    if not isinstance(proposal, dict):
        return [], None, []
    hypotheses = proposal.get("hypotheses")
    if not isinstance(hypotheses, dict) or not 2 <= len(hypotheses) <= 5:
        return [], None, []
    if any(not isinstance(h, dict) or not isinstance(h.get("effect"), dict)
           or not isinstance(h.get("world"), str)
           or not h["world"].strip() for h in hypotheses.values()):
        return [], None, []
    effects = [effect_signature(h["effect"]) for h in hypotheses.values()]
    reads = proposal.get("reads")
    if not isinstance(reads, list) or len(reads) > 2:
        return [], None, []
    continuations = proposal.get("continued_outcomes")
    indexed = list(enumerate(reads))
    if isinstance(continuations, dict):
        indexed.extend((i, row | {"outcomes": continuations[str(i)]})
                       for i, row in enumerate(continued, 2) if str(i) in continuations)
    valid = []
    signatures = set()
    for i, read in indexed:
        if not isinstance(read, dict):
            continue
        app, api = read.get("app"), read.get("api")
        if not all(isinstance(s, str) and s.isidentifier() for s in (app, api)):
            continue
        if (app, api) not in allowed:
            continue
        arguments = read.get("arguments")
        if not isinstance(arguments, dict):
            continue
        parameters = {p["name"]: p for p in docs[app, api]["parameters"] if p["name"] != "access_token"}
        required = {name for name, p in parameters.items() if p["required"]}
        if (not required <= arguments.keys() <= parameters.keys()
                or not all(valid_argument(value) and documented_bounds(value, parameters[name])
                           for name, value in arguments.items())):
            continue
        outcomes = read.get("outcomes")
        if (not isinstance(outcomes, dict) or not outcomes.keys() <= hypotheses.keys()
                or any(v is not None and (not isinstance(v, str) or not v.strip()) for v in outcomes.values())):
            continue
        signature = digest((app, api, arguments))
        if signature in signatures:
            continue
        signatures.add(signature)
        valid.append({
            "index": i, "app": app, "api": api, "arguments": arguments,
            "outcomes": [outcomes[key].strip().casefold() if outcomes.get(key) is not None else None
                         for key in hypotheses],
        })
    preferred = proposal.get("preferred")
    if type(preferred) is not int or not any(r["index"] == preferred for r in valid):
        preferred = valid[0]["index"] if valid else None
    return valid, preferred, effects


def rank_reads(reads, preferred, effects, policy):
    pairs = list(combinations(range(len(effects)), 2))
    different_effects = {(i, j) for i, j in pairs if distinct_effects(effects[i], effects[j])}
    ranked = []
    for read in reads:
        outcomes = read["outcomes"]
        separated = [(i, j) for i, j in pairs
                     if outcomes[i] is not None and outcomes[j] is not None and outcomes[i] != outcomes[j]]
        ranked.append({
            **read,
            "separated_pairs": len(separated),
            "separated_effect_pairs": sum(pair in different_effects for pair in separated),
        })
    field = {"effect": "separated_effect_pairs", "information": "separated_pairs"}.get(policy)
    if field is None:
        return sorted(ranked, key=lambda r: (r["index"] != preferred, r["index"]))
    return sorted(ranked, key=lambda r: (-r[field], r["index"] != preferred, r["index"]))


def read_request(read):
    return {key: read[key] for key in ("app", "api", "arguments")}
