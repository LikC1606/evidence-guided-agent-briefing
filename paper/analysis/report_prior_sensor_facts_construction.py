"""Report audited factorial outcomes without new requests or executions."""

from collections import Counter
import json
from pathlib import Path

import run_prior_sensor_facts_construction as campaign


def number(value, signed=False):
    if value is None:
        return "unavailable"
    return format(value, "+.6f" if signed else ".6f")


def table(lines, headings, rows):
    lines.extend(["", "| " + " | ".join(headings) + " |",
                  "| " + " | ".join("---" for _ in headings) + " |"])
    lines.extend("| " + " | ".join(str(x).replace("|", "\\|").replace("\n", " ") for x in row) + " |" for row in rows)


def failure(row):
    if row["execution_valid"]:
        return "executable"
    if row["transport_status"] != "response":
        return row["transport_status"]
    return "length" if row["finish_reason"] == "length" else "code failure"


def main():
    analysis = campaign.read(campaign.OUT / "analysis.json")
    audit = campaign.read(campaign.OUT / "independent_audit.json")
    manifest = campaign.read(campaign.OUT / "manifest.json")
    assert audit["passed"] and audit["analysis_sha256"] == campaign.sha(campaign.OUT / "analysis.json")
    assert len(analysis["outputs"]) == len(manifest["cells"]) == 80
    assert analysis["calls"] == audit["requests"]
    lookup = {r["cell_id"]: r for r in analysis["outputs"]}
    endpoint_rows, factorial_draws, comparison_rows, factorial_groups, pair_draws = [], [], [], [], []
    for group in analysis["summaries"]:
        dataset, model, regime = [group[k] for k in ("dataset", "model", "regime")]
        for draw in range(group["planned"]):
            prefix = f"{dataset}:{model}:{regime}:{draw}:"
            block = [lookup[prefix + arm] for arm in campaign.ARMS]
            endpoint_rows.append([dataset, model, regime, draw] + [
                number(r["query"]["macro_f1"]) if r["execution_valid"] else failure(r) for r in block])
            q = next(r for r in analysis["quadruples"] if
                     (r["dataset"], r["model"], r["regime"], r["draw"]) == (dataset, model, regime, draw))
            factorial_draws.append([dataset, model, regime, draw] + [
                number(q[k], True) for k in ("fact_main", "construction_main", "interaction")])
            pairs = [next(r for r in analysis["contrasts"] if
                         (r["dataset"], r["model"], r["regime"], r["draw"], r["contrast"]) ==
                         (dataset, model, regime, draw, contrast)) for contrast in campaign.CONTRASTS]
            pair_draws.append([dataset, model, regime, draw] + [number(r["macro_f1_delta"], True) for r in pairs])
        for contrast in campaign.CONTRASTS:
            pair = group["pairs"][contrast]
            comparison_rows.append([dataset, model, regime, contrast,
                                    f"{pair['complete']}/{group['planned']}", number(pair["mean_delta"], True)])
        factorial_groups.append([dataset, model, regime,
            f"{group['complete_quadruples']}/{group['planned']}"] + [
                number(group["factorial"][k], True) for k in ("fact_main", "construction_main", "interaction")])
    usage_rows, delivery = [], []
    for dataset in campaign.DATASETS:
        for model in campaign.MODELS:
            for arm in campaign.ARMS:
                rows = [r for r in analysis["outputs"] if
                        (r["dataset"], r["model"], r["arm"]) == (dataset, model, arm)]
                known = [r["usage"] for r in rows if
                         all(isinstance(r["usage"].get(k), int) for k in ("prompt_tokens", "completion_tokens"))]
                reasoning = [u["completion_tokens_details"]["reasoning_tokens"] for u in known if
                             isinstance(u.get("completion_tokens_details", {}).get("reasoning_tokens"), int)]
                record = dict(dataset=dataset, model=model, arm=arm, planned=len(rows),
                    valid=sum(r["execution_valid"] for r in rows),
                    statuses=dict(Counter(failure(r) for r in rows)), known_usage=len(known),
                    prompt_tokens=sum(u["prompt_tokens"] for u in known),
                    completion_tokens=sum(u["completion_tokens"] for u in known),
                    known_reasoning=len(reasoning), reasoning_tokens=sum(reasoning))
                delivery.append(record)
                usage_rows.append([dataset, model, arm, f"{record['valid']}/{len(rows)}",
                    f"{len(known)}/{len(rows)}", record["prompt_tokens"], record["completion_tokens"],
                    f"{len(reasoning)}/{len(rows)}", record["reasoning_tokens"]])
    lines = ["# Facts versus construction: complete matched-state factorial", "",
        "Exploratory exact-text modules on reused HAR/MotionSense queries and ten DeepSeek parent states.",
        "G: general physical context and summaries; F: rotation identities; O: concrete constructions; FO: both.",
        "Two modules in fixed order, each active/control word and character count within ten percent.",
        "Two revision models share every original program and public feedback. One attempt per slot.",
        "No missing endpoint is imputed. Pair means and four-arm effects use distinct complete subsets.", "",
        f"80 planned slots; {analysis['calls']} started requests; {analysis['valid_programs']} executable programs; {audit['prediction_sets']} audited prediction sets.",
        f"{audit['saved_terminal_records']} saved terminal records, {audit['interrupted_unknown']} interrupted unknown outcomes, {audit['unrun']} unrun slots.",
        "Local requests close before query scoring. Remote completion/usage of interrupted requests are unknown.",
        "Independent audit uses no requests, fits or candidate executions."]
    table(lines, ["Dataset", "Model", "Regime", "Draw", "G", "F", "O", "FO"], endpoint_rows)
    lines.extend(["", "## Prespecified complete-pair contrasts"])
    table(lines, ["Dataset", "Model", "Regime", "Contrast", "Complete/planned", "Mean F1 difference"], comparison_rows)
    lines.extend(["", "## Complete-quadruple factorial means"])
    table(lines, ["Dataset", "Model", "Regime", "Complete/planned", "Fact", "Construction", "Interaction"], factorial_groups)
    lines.extend(["", "## Every four-arm block"])
    table(lines, ["Dataset", "Model", "Regime", "Draw", "Fact", "Construction", "Interaction"], factorial_draws)
    lines.extend(["", "## Every prespecified pair"])
    table(lines, ["Dataset", "Model", "Regime", "Draw"] + list(campaign.CONTRASTS), pair_draws)
    lines.extend(["", "## Delivery and reported usage", "",
        "Token totals cover reported usage only. Unknown usage is absent, not zero cost.",
        "Reasoning coverage is reported separately. These are service fields, not equal inference compute."])
    table(lines, ["Dataset", "Model", "Arm", "Valid/planned", "Usage/planned", "Prompt", "Completion",
                  "Reasoning/planned", "Reasoning"], usage_rows)
    transport_errors = {}
    with (campaign.OUT / "runs.jsonl").open() as handle:
        for line in handle:
            record = json.loads(line)
            if record["reply"].get("error"):
                transport_errors[record["cell_id"]] = record["reply"]["error"]
    failures = [[r["cell_id"], failure(r), r["error"] or "unreported",
                 json.dumps(transport_errors[r["cell_id"]]) if r["cell_id"] in transport_errors else "none"]
                for r in analysis["outputs"] if not r["execution_valid"]]
    table(lines, ["Unavailable slot", "Status", "Execution/extraction error", "Transport/stream error"], failures)
    lines.extend(["", "## Every executable endpoint and diagnostic"])
    table(lines, ["Slot", "Validation F1", "Query F1", "Columns", "Public rotation difference"], [
        [r["cell_id"], number(r["validation"]["macro_f1"]), number(r["query"]["macro_f1"]),
         r["feature_count"], f"{r['public_rotation_relative_difference']:.6g}"]
        for r in analysis["outputs"] if r["execution_valid"]])
    lines.extend(["", "## Frozen text modules"])
    for name, text in manifest["modules"].items():
        length = manifest["module_lengths"][name]
        lines.extend(["", f"### {name} ({length['words']} words, {length['characters']} characters)", "", text])
    lines.extend(["", "F and O do not isolate internal knowledge: concrete constructions also convey physical knowledge.",
        "Descriptive exact-text effects do not establish mental mediation, fresh-task confirmation or a universal selector.",
        "GLM revisions start from DeepSeek programs. Shared training, sparse draws and reused query labels limit generalization.", ""])
    (campaign.OUT / "complete_result.md").write_text("\n".join(lines))
    summary = dict(analysis_sha256=campaign.sha(campaign.OUT / "analysis.json"),
        audit_sha256=campaign.sha(campaign.OUT / "independent_audit.json"),
        report_script_sha256=campaign.sha(Path(__file__)), endpoint_rows=endpoint_rows,
        comparison_rows=comparison_rows, factorial_rows=factorial_groups,
        factorial_draw_rows=factorial_draws, pair_draw_rows=pair_draws, usage_rows=usage_rows, delivery_usage=delivery,
        failures=failures, status_counts=dict(Counter(failure(r) for r in analysis["outputs"])))
    campaign.write(campaign.OUT / "summary.json", summary)
    print(json.dumps({"planned_slots": 80, "requests": analysis["calls"], "valid_programs": analysis["valid_programs"],
                      "complete_quadruples": sum(q["complete"] for q in analysis["quadruples"]),
                      "status_counts": summary["status_counts"]}))


if __name__ == "__main__":
    main()
