"""Summarize every frozen sensor-agent draw without dropping failures."""

from collections import Counter
import csv
import json
from pathlib import Path
from statistics import mean

import numpy as np
from sklearn.metrics import f1_score


REPO = Path(__file__).resolve().parents[2]
BASE = REPO / "paper/analysis/results/prior_sensor_invariance_raw"
OUT = BASE / "agent"


def main():
    analysis = json.loads((OUT / "analysis.json").read_text())
    audit = json.loads((BASE / "independent_agent_audit.json").read_text())
    assert audit["passed"] and audit["agent"]["requests"] == 40
    outputs = analysis["outputs"]
    assert len(outputs) == 40
    raw = [json.loads(line) for line in (OUT / "runs.jsonl").read_text().splitlines()]
    evaluations = {r["cell_id"]: r["evaluation"] for r in raw}
    (OUT / "programs").mkdir(exist_ok=True)
    for record in raw:
        if record["code"]:
            (OUT / "programs" / (record["cell_id"].replace(":", "_") + ".py")).write_text(record["code"])
    lines = [
        "# Sensor-coordinate prior development results", "",
        "A new activity-recognition task family with native and authored rotated",
        "coordinate regimes. All 40 fixed requests are retained. Results are",
        "development evidence after reference-based admission, not an independent",
        "confirmatory sample of scientific tasks.", "",
        "The final score is participant-held-out macro F1; larger is better.",
        "Training/classifier parameters and public feedback permissions are common.",
        "The same initial program/feedback is branched into four material arms.",
        "N has no material, B generic signal background, M invariant method",
        "information, and C the exact M block plus applicability/check guidance.",
        "Content and length differ. Two draws share observations and are not",
        "independent task families.", "",
        "| Model | Regime | Draw | Initial | N | B | M | C |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    flat = []
    for model in ("deepseek-flash", "glm-flash"):
        for regime in ("native", "rotated"):
            for draw in range(2):
                cell = [model, regime, str(draw)]
                for stage, arm in [("initial", "N")] + [("revision", a) for a in ("N", "B", "M", "C")]:
                    row = next(r for r in outputs if (r["model"], r["regime"], r["draw"], r["stage"], r["arm"]) ==
                               (model, regime, draw, stage, arm))
                    score = row.get("query", {}).get("macro_f1")
                    cell.append(f"{score:.6f}" if score is not None else "unavailable")
                    flat.append({"model": model, "regime": regime, "draw": draw,
                                 "stage": stage, "arm": arm, "valid": row["execution_valid"],
                                 "final_macro_f1": score, "feature_count": row.get("feature_count"),
                                 "validation_macro_f1": row.get("validation", {}).get("macro_f1"),
                                 "public_rotation_relative_difference": evaluations[row["cell_id"]].get("public_rotation_relative_difference"),
                                 "transport_status": row["transport_status"],
                                 "finish_reason": row["finish_reason"]})
                lines.append("| " + " | ".join(cell) + " |")
    lines += ["", "## Complete-pair contrasts", "",
              "Positive differences favor the left arm. Missing outcomes receive",
              "no numerical score; a complete-case mean does not represent two",
              "planned draws when only one pair is available.", "",
              "| Model | Regime | Contrast | Complete / planned draws | Mean F1 difference |",
              "| --- | --- | --- | ---: | ---: |"]
    summaries = []
    for model in ("deepseek-flash", "glm-flash"):
        for regime in ("native", "rotated"):
            for contrast in ("M-N", "M-B", "C-M", "C-N"):
                selected = [r for r in analysis["contrasts"] if (r["model"], r["regime"], r["contrast"]) ==
                            (model, regime, contrast)]
                assert len(selected) == 2
                deltas = [r["macro_f1_delta"] for r in selected if r["complete"]]
                summary = {"model": model, "regime": regime, "contrast": contrast,
                           "planned": 2, "complete": len(deltas),
                           "mean_delta": mean(deltas) if deltas else None}
                summaries.append(summary)
                value = f"{summary['mean_delta']:+.6f}" if deltas else "unavailable"
                lines.append(f"| {model} | {regime} | {contrast} | {len(deltas)}/2 | {value} |")
    lines += ["", "## Delivery and usage", "",
              "| Model | Planned | Executable | Stop | Length | Known usage replies |",
              "| --- | ---: | ---: | ---: | ---: | ---: |"]
    usage, delivery = {}, []
    for model in ("deepseek-flash", "glm-flash"):
        group = [r for r in outputs if r["model"] == model]
        finish = Counter(r["finish_reason"] for r in group)
        known = [r["usage"] for r in group if r["usage"]]
        usage[model] = {
            "usage_bearing_replies": len(known),
            "prompt_tokens": sum(u.get("prompt_tokens", 0) for u in known),
            "completion_tokens": sum(u.get("completion_tokens", 0) for u in known),
            "reasoning_tokens": sum((u.get("completion_tokens_details") or {}).get("reasoning_tokens", 0) for u in known),
        }
        delivery.append({"model": model, "planned": len(group), "valid": sum(r["execution_valid"] for r in group),
                         "finish_counts": dict(finish), "transport_counts": dict(Counter(r["transport_status"] for r in group))})
        lines.append(f"| {model} | 20 | {delivery[-1]['valid']} | {finish['stop']} | {finish['length']} | {len(known)} |")
    arrays = np.load(BASE / "assets.npz", allow_pickle=False)
    by_cell = {r["cell_id"]: r for r in raw}
    participant_rows = []
    for contrast in analysis["contrasts"]:
        if not contrast["complete"]:
            continue
        model, regime, draw = [contrast[k] for k in ("model", "regime", "draw")]
        left, right = contrast["contrast"].split("-")
        predictions = []
        for arm in (left, right):
            ev = by_cell[f"revision:{model}:{regime}:{draw}:{arm}"]["evaluation"]
            predictions.append(np.load(OUT / ev["query_prediction_path"], allow_pickle=False))
        deltas = []
        for participant in sorted(set(arrays["query_subject"])):
            selected = arrays["query_subject"] == participant
            a, b = [f1_score(arrays["query_y"][selected], p[selected],
                             labels=list(range(1, 7)), average="macro") for p in predictions]
            deltas.append(float(a - b))
            participant_rows.append({"model": model, "regime": regime, "draw": draw,
                                     "contrast": contrast["contrast"], "participant": int(participant),
                                     "left_macro_f1": float(a), "right_macro_f1": float(b),
                                     "delta": float(a - b)})
        contrast["participant_wins"] = sum(d > 1e-12 for d in deltas)
        contrast["participant_ties"] = sum(abs(d) <= 1e-12 for d in deltas)
        contrast["participant_losses"] = sum(d < -1e-12 for d in deltas)
    lines += ["", "Observed usage (unknown usage is not zero):", "",
              "~~~json", json.dumps(usage, indent=2), "~~~", "",
              "## Interpretation boundary", "",
              "These are generated-representation comparisons under the same fixed",
              "downstream classifier. Method adoption, feature rotation sensitivity,",
              "and final quality are distinct measurements. A method already found",
              "by N is not missing knowledge. Changed programs can alter many",
              "features; neither internal anchoring nor causal mediation is identified.",
              "The C-M contrast bundles applicability, diagnostic wording, fallback",
              "and length. The classifier validation feedback is available in all",
              "arms; requesting a check does not establish generation-time tool use.",
              "Reference-policy gains are not agent-prior effects.", "",
              "Native and rotated tasks share participants, source windows and",
              "labels; rotations are artificial. No immutable model API seed/version",
              "or broad task-level efficacy is established. All failures and both",
              "draws remain, without retry, score-based candidate choice or expansion.", "",
              "Independent audit reconstructs 40 streams and all saved prediction",
              "endpoints, shared-state prompts, worker permissions, and score timing.",
              "The audit performs zero model calls, candidate executions or fits.", "",
              "Protocol: docs/prior-sensor-invariance-protocol.md",
              "Raw evidence: paper/analysis/results/prior_sensor_invariance_raw/agent/", ""]
    (OUT / "result.md").write_text("\n".join(lines))
    (OUT / "summary.json").write_text(json.dumps({"delivery": delivery, "usage": usage,
                                                 "contrasts": summaries,
                                                 "participant_diagnostics": analysis["contrasts"]}, indent=2) + "\n")
    with (OUT / "participant_diagnostics.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(participant_rows[0]))
        writer.writeheader()
        writer.writerows(participant_rows)
    with (OUT / "endpoints.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(flat[0]))
        writer.writeheader()
        writer.writerows(flat)
    print(json.dumps({"delivery": delivery, "contrasts": summaries}))


if __name__ == "__main__":
    main()
