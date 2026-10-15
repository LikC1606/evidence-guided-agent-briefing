"""Report the complete component campaign and costs from saved evidence only."""

from collections import Counter
import csv
import json
from pathlib import Path
from statistics import mean, median

import prior_sensor_component_transfer as data
import run_prior_sensor_agent as original
import run_prior_sensor_components as campaign


OUT = campaign.OUT


def main():
    analysis = data.read(OUT / "analysis.json")
    audit = data.read(data.OUT / "independent_audit.json")
    assert audit["passed"] and audit["analysis_sha256"] == data.sha(OUT / "analysis.json")
    assert audit["requests"] == analysis["calls"] == 48
    raw = original.rows(OUT / "runs.jsonl")
    records = {r["cell_id"]: r for r in raw}
    assert len(records) == 48
    lines = [(OUT / "result.md").read_text(), "## Delivery, execution and usage", "",
             "Initial calls and revisions are separate; all requests remain in denominators.", "",
             "| Stage / arm | Planned | Executable | Response | Length | Prompt tokens | Completion tokens | Reasoning tokens |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    groups = [("initial", "N")] + [("revision", a) for a in campaign.ARMS]
    totals, rows, parent_states, endpoints = [], [], [], []
    for stage, arm in groups:
        selected = [r for r in raw if (r["stage"], r["arm"]) == (stage, arm)]
        usage = [r["reply"]["usage"] for r in selected if r["reply"]["usage"]]
        row = dict(stage=stage, arm=arm, planned=len(selected), valid=sum(r["evaluation"]["execution_valid"] for r in selected),
                   response=sum(r["reply"]["status"] == "response" for r in selected),
                   length=sum(r["reply"]["finish_reason"] == "length" for r in selected),
                   known_usage=len(usage), prompt_tokens=sum(u.get("prompt_tokens", 0) for u in usage),
                   completion_tokens=sum(u.get("completion_tokens", 0) for u in usage),
                   reasoning_tokens=sum((u.get("completion_tokens_details") or {}).get("reasoning_tokens", 0) for u in usage),
                   median_request_seconds=median(r["reply"]["elapsed_seconds"] for r in selected))
        totals.append(row)
        lines.append(f"| {stage}/{arm} | {row['planned']} | {row['valid']} | {row['response']} | {row['length']} | "
                     f"{row['prompt_tokens']} | {row['completion_tokens']} | {row['reasoning_tokens']} |")
    lines += ["", "Unreported usage is not zero. Concurrent request seconds are not wall time or compute efficiency.",
              "Cost comparisons do not establish net savings or an equal-inference-compute treatment.", "",
              "## Draw-by-draw prespecified comparisons", "",
              "| Regime | Draw | Contrast | Complete | F1 delta | Participant wins/ties/losses |",
              "| --- | ---: | --- | --- | ---: | --- |"]
    for c in analysis["contrasts"]:
        value = f"{c['macro_f1_delta']:+.6f}" if c["complete"] else "unavailable"
        subject = "/".join(str(c[k]) for k in ("participant_wins", "participant_ties", "participant_losses")) if c["complete"] else "unavailable"
        lines.append(f"| {c['regime']} | {c['draw']} | {c['contrast']} | {c['complete']} | {value} | {subject} |")
        rows.append(c)
    for row in analysis["outputs"]:
        ev = records[row["cell_id"]]["evaluation"]
        endpoint = {k: row[k] for k in ("cell_id", "stage", "model", "regime", "draw", "arm", "execution_valid", "transport_status", "finish_reason", "error")}
        endpoint.update(final_macro_f1=row.get("query", {}).get("macro_f1"),
                        public_macro_f1=row.get("validation", {}).get("macro_f1"),
                        feature_count=row.get("feature_count"),
                        public_rotation_relative_difference=ev.get("public_rotation_relative_difference"))
        endpoints.append(endpoint)
        if row["stage"] == "initial":
            parent_states.append({k: endpoint[k] for k in ("cell_id", "regime", "draw", "execution_valid", "error")})
    quality = []
    for regime in campaign.REGIMES:
        for arm in campaign.ARMS:
            group = [r for r in analysis["outputs"] if (r["stage"], r["regime"], r["arm"]) == ("revision", regime, arm)]
            values = [r["query"]["macro_f1"] for r in group if r["execution_valid"]]
            quality.append(dict(regime=regime, arm=arm, planned=3, complete=len(values), mean_f1=mean(values) if values else None))
    result = {"analysis_sha256": data.sha(OUT / "analysis.json"), "audit_sha256": data.sha(data.OUT / "independent_audit.json"),
              "delivery_usage": totals, "arm_quality_complete_cases": quality, "initial_states": parent_states,
              "status_counts": dict(Counter(r["reply"]["status"] for r in raw)),
              "finish_counts": dict(Counter(r["reply"]["finish_reason"] for r in raw)),
              "all_prespecified_contrasts": rows}
    data.write(OUT / "summary.json", result)
    with (OUT / "endpoints.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(endpoints[0]))
        writer.writeheader()
        writer.writerows(endpoints)
    (OUT / "complete_result.md").write_text("\n".join(lines) + "\n")
    print(json.dumps({"status_counts": result["status_counts"], "finish_counts": result["finish_counts"],
                      "valid_programs": analysis["valid_programs"], "quality": quality}))


if __name__ == "__main__":
    main()
