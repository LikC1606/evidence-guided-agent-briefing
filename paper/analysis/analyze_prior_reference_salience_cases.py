#!/usr/bin/env python3
"""Post-hoc transition and length-missingness audit, without new execution."""
import json
from collections import Counter
from pathlib import Path
from run_hidden_prior import digest

RESULTS = Path(__file__).resolve().parent / "results"


def main():
    source = RESULTS / "prior_reference_salience_analysis.json"
    result = json.loads(source.read_text())
    candidates = result["candidates"]
    assert len(candidates) == 168
    by_key = {(x["model"], x["seed_type"], x["family"], x["codebook"], x["material"]): x for x in candidates}
    comparisons = []
    for contrast in result["contrasts"]:
        if (contrast["intervention"], contrast["baseline"]) not in (
            ("registry_before", "briefing_before"), ("registry_after", "briefing_after"),
            ("briefing_after", "briefing_before"), ("registry_after", "registry_before"),
        ):
            continue
        a_group = [x for x in candidates if x["model"] == contrast["model"] and x["seed_type"] == "inverse" and x["material"] == contrast["intervention"]]
        transitions, numeric_recoveries = Counter(), []
        for a in a_group:
            b = by_key[(a["model"], a["seed_type"], a["family"], a["codebook"], contrast["baseline"])]
            assert a["seed_sha256"] == b["seed_sha256"]
            transitions[f"{b['category']} -> {a['category']}"] += 1
            if b["category"] == "inverse_mapping" and a["category"] == "correct_mapping":
                numeric_recoveries.append(dict(family=a["family"], codebook=a["codebook"], baseline_cell=b["cell_id"], intervention_cell=a["cell_id"]))
        b_group = [by_key[(a["model"], a["seed_type"], a["family"], a["codebook"], contrast["baseline"])] for a in a_group]
        assert len(a_group) == len(b_group) == sum(transitions.values()) == 12
        assert all(x["length_terminated"] for x in a_group + b_group if x["category"] == "invalid_code")
        a_success = sum(x["category"] == "correct_mapping" for x in a_group)
        b_success = sum(x["category"] == "correct_mapping" for x in b_group)
        a_missing = sum(x["category"] == "invalid_code" for x in a_group)
        b_missing = sum(x["category"] == "invalid_code" for x in b_group)
        assert a_success - b_success == contrast["success_count_difference"]
        comparisons.append(dict(model=contrast["model"], intervention=contrast["intervention"], baseline=contrast["baseline"], transitions=dict(transitions), inverse_to_correct=numeric_recoveries, observed_net=a_success-b_success, length_unknown_assignment_lower=a_success-(b_success+b_missing), length_unknown_assignment_upper=(a_success+a_missing)-b_success, denominator=12))
    token_pairs = []
    for model in result["audit"]["call_statuses"]:
        assert model == "response"
    for model in ("deepseek", "glm-flash"):
        for placement in ("before", "after"):
            registry = [x for x in candidates if x["model"] == model and x["seed_type"] == "inverse" and x["material"] == "registry_" + placement]
            differences = []
            for a in registry:
                b = by_key[(model, "inverse", a["family"], a["codebook"], "briefing_" + placement)]
                assert a["prompt_utf8_bytes"] == b["prompt_utf8_bytes"]
                differences.append(a["prompt_tokens"] - b["prompt_tokens"])
            token_pairs.append(dict(model=model, placement=placement, equal_bytes=True, registry_minus_briefing_prompt_token_differences=dict(Counter(map(str, differences)))))
    audit = dict(aggregate_sha256=digest(source), analysis_source_sha256=digest(Path(__file__).resolve()), compared_pairs=sum(sum(x["transitions"].values()) for x in comparisons), executed_candidates=0, requested_models=0, all_invalid_candidates_length_terminated=all(x["length_terminated"] for x in candidates if x["category"] == "invalid_code"))
    output = dict(audit=audit, comparisons=comparisons, token_pairs=token_pairs)
    (RESULTS / "prior_reference_salience_cases.json").write_text(json.dumps(output, indent=2) + "\n")
    lines = ["# Reference-salience transition and missingness sensitivity", "", "Post-hoc analysis of stored primary classifications only. No candidate is changed or re-executed, and no model is called. The missingness interval hypothetically assigns each invalid length-terminated endpoint zero or one success while holding all emitted numerical candidates fixed. It is not a larger-budget experiment, a confidence interval, or a population effect bound.", "", "| Model | Intervention versus baseline | Observed net / 12 | Exact inverse to correct pairs | Hypothetical length-assignment interval / 12 |", "|---|---|---:|---:|---|"]
    lines += [f"| {x['model']} | {x['intervention']} versus {x['baseline']} | {x['observed_net']} | {len(x['inverse_to_correct'])} | [{x['length_unknown_assignment_lower']}, {x['length_unknown_assignment_upper']}] |" for x in comparisons]
    lines += ["", "## Cell transitions", ""]
    for x in comparisons:
        lines += [f"### {x['model']}: {x['intervention']} versus {x['baseline']}", "", json.dumps(x["transitions"], sort_keys=True), ""]
        lines += [f"- {r['baseline_cell']} -> {r['intervention_cell']}" for r in x["inverse_to_correct"]]
        lines.append("")
    lines += ["## Prompt-token matching", "", "Equal bytes are verified. Reported token differences for registry minus briefing focus are:", "", json.dumps(token_pairs, sort_keys=True), "", "## Audit", "", json.dumps(audit, sort_keys=True)]
    (RESULTS / "prior_reference_salience_cases.md").write_text("\n".join(lines) + "\n")
    print(json.dumps(dict(audit=audit, comparisons=[{k: x[k] for k in ("model", "intervention", "baseline", "observed_net", "length_unknown_assignment_lower", "length_unknown_assignment_upper", "transitions")} for x in comparisons], token_pairs=token_pairs)))


if __name__ == "__main__":
    main()
