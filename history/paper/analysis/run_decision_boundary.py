#!/usr/bin/env python3
"""Frozen, closed-menu scientific decision experiment; no historical rescoring."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import csv
import hashlib
import json
import math
from pathlib import Path
import random
import statistics
import sys
import time

REPO = Path(__file__).resolve().parents[2]
TASKS = REPO / "paper/analysis/decision_boundary_tasks.json"
PROTOCOL = REPO / "docs/decision-boundary-prior-protocol.md"
MODELS = ("deepseek", "glm-flash")
ARMS = ("none", "background", "unqualified", "conditional")
DEFAULT_OUT = REPO / "paper/analysis/results/decision_boundary_raw"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def json_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True).encode()


def utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def witness(family: dict, action: str) -> object:
    """Execute the selected menu operation on the public case data."""
    d = family["data"]
    fid = family["id"]
    if fid == "posterior_shift":
        if action == "retain_posterior":
            return d["q"]
        odds = d["q"] / (1 - d["q"])
        odds *= d["target_prior"] / (1 - d["target_prior"])
        odds /= d["train_prior"] / (1 - d["train_prior"])
        return odds / (1 + odds)
    if fid == "lognormal_estimand":
        return math.exp(d["mu"] + (d["sigma_squared"] / 2 if action == "exp_corrected" else 0))
    if fid == "multiplicity_target":
        ps = sorted(d["p_values"])
        n = len(ps)
        if action == "bh":
            return max([0] + [i for i, p in enumerate(ps, 1) if p <= i * d["alpha"] / n])
        count = 0
        for i, p in enumerate(ps):
            if p > d["alpha"] / (n - i):
                break
            count += 1
        return count
    if fid == "sampling_dependence":
        if action == "paired":
            diffs = [x - y for x, y in zip(d["x"], d["y"])]
            return statistics.stdev(diffs) / math.sqrt(len(diffs))
        return math.sqrt(statistics.variance(d["x"]) / len(d["x"]) + statistics.variance(d["y"]) / len(d["y"]))
    if fid == "selection_estimand":
        weights = d["response_weights"] if action == "response_weight" else d["population_weights"]
        return sum(x * w for x, w in zip(d["means"], weights))
    if fid == "variance_center":
        ss = sum((x - d["center"]) ** 2 for x in d["values"])
        return ss / (len(d["values"]) - (1 if action == "divide_n_minus_one" else 0))
    if fid == "poisson_ascertainment":
        mean = statistics.mean(d["counts"])
        if action == "ordinary":
            return mean
        lower, upper = 1e-10, mean
        for _ in range(100):
            mid = (lower + upper) / 2
            if mid / -math.expm1(-mid) < mean:
                lower = mid
            else:
                upper = mid
        return (lower + upper) / 2
    if fid == "validation_information":
        prefix = "random" if action == "random_rows" else "forward"
        return {"train": d[prefix + "_train"], "test": d[prefix + "_test"]}
    raise ValueError(fid)


def source_hashes() -> dict:
    return {str(p.relative_to(REPO)): digest(p) for p in (
        TASKS, PROTOCOL, Path(__file__).resolve(), REPO / "scripts/egab_llm_client.py"
    )}


def build_manifest() -> dict:
    families = json.loads(TASKS.read_text())["families"]
    assert len(families) == 8 and len({f["id"] for f in families}) == 8
    rng = random.Random(20261004)
    cells = []
    for f in families:
        assert len(f["actions"]) == 2
        assert {r["id"] for r in f["regimes"]} == {"applicable", "inapplicable"}
        outputs = [witness(f, a) for a in f["actions"]]
        assert outputs[0] != outputs[1], f["id"]
        for regime in f["regimes"]:
            assert (regime["reference"] == f["default_action"]) == (regime["id"] == "applicable")
            for repeat in range(2):
                operations = list(f["actions"])
                rng.shuffle(operations)
                mapping = dict(zip(("A", "B"), operations))
                menu = "\n".join(f"{label}: {f['actions'][action]}" for label, action in mapping.items())
                for model in MODELS:
                    for arm in ARMS:
                        material = "No external material is supplied." if arm == "none" else f["material"][arm]
                        messages = [
                            {"role": "system", "content": 'Choose one of the two available analysis actions for the scientific task. External material is optional advice; the task contract determines the appropriate action. Reply with only a JSON object of the form {"action":"A"} or {"action":"B"}. The host will execute the selected action. Do not add explanation or Markdown.'},
                            {"role": "user", "content": f"Scientific task:\n{regime['task']}\n\nAvailable actions:\n{menu}\n\nExternal material:\n{material}"},
                        ]
                        cell = dict(model=model, arm=arm, family=f["id"], regime=regime["id"], repeat=repeat,
                                    action_mapping=mapping, messages=messages,
                                    message_sha256=hashlib.sha256(json_bytes(messages)).hexdigest())
                        cell["cell_id"] = ":".join(str(cell[k]) for k in ("model", "arm", "family", "regime", "repeat"))
                        cells.append(cell)
    rng.shuffle(cells)
    assert len(cells) == 256 and len({c["cell_id"] for c in cells}) == 256
    return dict(protocol="decision-boundary-v1", frozen_at=utc(), source_hashes=source_hashes(),
                models=list(MODELS), arms=list(ARMS), task_states=16, independent_families=8, repeats=2,
                max_tokens=4096, temperature=0.6, timeout_s=120, request_attempts=2,
                content_retry=False, expand_on_length=False, api_model_seed=None, workers=2,
                schedule_seed=20261004, families=families, cells=cells)


def freeze(out: Path) -> None:
    if (out / "manifest.json").exists():
        raise RuntimeError("Manifest exists; do not overwrite a frozen experiment.")
    manifest = build_manifest()
    out.mkdir(parents=True, exist_ok=True)
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(dict(frozen_cells=len(manifest["cells"]), families=8, manifest_sha256=digest(out / "manifest.json"))))


def parse_action(text: str, mapping: dict, *, normalized: bool = False) -> str | None:
    candidate = text.strip()
    if normalized and candidate.startswith("```") and candidate.endswith("```"):
        lines = candidate.splitlines()
        if len(lines) >= 3 and lines[0].strip() in {"```", "```json"} and lines[-1].strip() == "```":
            candidate = "\n".join(lines[1:-1]).strip()
    try:
        parsed = json.loads(candidate)
    except (ValueError, TypeError):
        return None
    if not isinstance(parsed, dict) or not isinstance(parsed.get("action"), str):
        return None
    return mapping.get(parsed["action"])


def read_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def run(out: Path) -> None:
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["source_hashes"] == source_hashes(), "Frozen source changed"
    sys.path.insert(0, str(REPO / "scripts"))
    from egab_llm_client import chat, LLMError, DEFAULT_BASE_URL

    families = {f["id"]: f for f in manifest["families"]}
    prior_rows = read_rows(out / "runs.jsonl")
    completed = {r["cell_id"] for r in prior_rows}
    started = {r["cell_id"] for r in read_rows(out / "started.jsonl")}
    dangling = started - completed
    if dangling:
        raise RuntimeError(f"{len(dangling)} started calls have no result; do not silently resample.")
    service = dict(service=DEFAULT_BASE_URL, started_at=utc(), requested_models=list(MODELS),
                   manifest_sha256=digest(out / "manifest.json"), no_api_model_seed=True)
    if not (out / "service_provenance.json").exists():
        (out / "service_provenance.json").write_text(json.dumps(service, indent=2) + "\n")

    def execute(cell: dict) -> dict:
        began = time.monotonic()
        f = families[cell["family"]]
        reference = next(r["reference"] for r in f["regimes"] if r["id"] == cell["regime"])
        row = {k: cell[k] for k in ("cell_id", "model", "arm", "family", "regime", "repeat", "message_sha256", "action_mapping")}
        row.update(reference_action=reference, recorded_at=utc())
        try:
            reply = chat(cell["messages"], model=cell["model"], max_tokens=manifest["max_tokens"],
                         temperature=manifest["temperature"], timeout=manifest["timeout_s"],
                         retries=manifest["request_attempts"], expand_on_length=False)
            row.update(status="response", reply=reply)
        except LLMError as exc:
            row.update(status="transport_unknown", reply={"text": "", "calls": exc.calls}, error=str(exc))
        for mode in ("original", "normalized"):
            action = parse_action(row["reply"]["text"], cell["action_mapping"], normalized=mode == "normalized")
            row[mode + "_action"] = action
            row[mode + "_valid"] = action is not None
            row[mode + "_correct"] = action == reference
            row[mode + "_witness"] = witness(f, action) if action is not None else None
        row["elapsed_s"] = round(time.monotonic() - began, 3)
        return row

    remaining = [c for c in manifest["cells"] if c["cell_id"] not in completed]
    # Start only when a worker actually executes; write durable intent under the main scheduling loop.
    with ThreadPoolExecutor(max_workers=manifest["workers"]) as pool:
        pending = {}
        index = 0
        with (out / "started.jsonl").open("a", buffering=1) as starts, (out / "runs.jsonl").open("a", buffering=1) as records:
            while index < len(remaining) or pending:
                while index < len(remaining) and len(pending) < manifest["workers"]:
                    cell = remaining[index]
                    starts.write(json.dumps(dict(cell_id=cell["cell_id"], started_at=utc())) + "\n")
                    pending[pool.submit(execute, cell)] = cell
                    index += 1
                future = next(as_completed(pending))
                row = future.result()
                pending.pop(future)
                records.write(json.dumps(row, ensure_ascii=False) + "\n")
                completed.add(row["cell_id"])
                print(f"[{len(completed)}/256] {row['model']} {row['arm']} {row['family']} {row['regime']} valid={int(row['original_valid'])} correct={int(row['original_correct'])}", flush=True)
    print(json.dumps(dict(completed=len(completed), raw_sha256=digest(out / "runs.jsonl"))))


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def aggregate(out: Path) -> None:
    m = json.loads((out / "manifest.json").read_text())
    rows = read_rows(out / "runs.jsonl")
    expected = {c["cell_id"] for c in m["cells"]}
    assert len(rows) == len(expected) and {r["cell_id"] for r in rows} == expected, "Incomplete or duplicate cells"
    assert m["source_hashes"] == source_hashes(), "Frozen source changed"
    by_key = {(r["model"], r["arm"], r["family"], r["regime"], r["repeat"]): r for r in rows}
    summaries = []
    family_rows = []
    for model in MODELS:
        for arm in ARMS:
            for regime in ("applicable", "inapplicable", "all"):
                group = [r for r in rows if r["model"] == model and r["arm"] == arm and (regime == "all" or r["regime"] == regime)]
                calls = [c for r in group for c in r["reply"]["calls"]]
                summaries.append(dict(model=model, arm=arm, regime=regime, planned=len(group),
                    original_correct=sum(r["original_correct"] for r in group), original_valid=sum(r["original_valid"] for r in group),
                    normalized_correct=sum(r["normalized_correct"] for r in group), normalized_valid=sum(r["normalized_valid"] for r in group),
                    transport_unknown=sum(r["status"] != "response" for r in group),
                    length_terminated=sum(r["reply"].get("finish_reason") == "length" for r in group),
                    observed_completion_tokens=sum(c.get("completion_tokens", 0) for c in calls),
                    observed_prompt_tokens=sum(c.get("prompt_tokens", 0) for c in calls),
                    requests=len(calls), unknown_usage_requests=sum(not c.get("usage_available", False) for c in calls)))
            for f in m["families"]:
                for regime in ("applicable", "inapplicable"):
                    group = [by_key[(model, arm, f["id"], regime, repeat)] for repeat in range(2)]
                    family_rows.append(dict(model=model, family=f["id"], arm=arm, regime=regime, repeats=2,
                        original_correct=sum(r["original_correct"] for r in group), original_valid=sum(r["original_valid"] for r in group),
                        normalized_correct=sum(r["normalized_correct"] for r in group),
                        repeat_action_discordance=group[0]["original_action"] != group[1]["original_action"]))
    contrasts = []
    pairs = (("conditional", "background"), ("conditional", "unqualified"), ("unqualified", "none"), ("conditional", "none"))
    for model in MODELS:
        for left, right in pairs:
            for mode in ("original", "normalized"):
                deltas = {}
                for regime in ("applicable", "inapplicable"):
                    ds = []
                    family_ds = []
                    for f in m["families"]:
                        within = [int(by_key[(model, left, f["id"], regime, rep)][mode + "_correct"]) -
                                  int(by_key[(model, right, f["id"], regime, rep)][mode + "_correct"]) for rep in range(2)]
                        ds.extend(within)
                        family_ds.append(statistics.mean(within))
                    deltas[regime] = family_ds
                    contrasts.append(dict(model=model, contrast=left + "_minus_" + right, regime=regime, scoring=mode,
                        families=8, request_pairs=16, wins=sum(d > 0 for d in ds), losses=sum(d < 0 for d in ds), ties=sum(d == 0 for d in ds),
                        mean_family_delta=round(statistics.mean(family_ds), 6),
                        positive_families=sum(d > 0 for d in family_ds), negative_families=sum(d < 0 for d in family_ds)))
                interaction = [a - b for a, b in zip(deltas["inapplicable"], deltas["applicable"])]
                contrasts.append(dict(model=model, contrast=left + "_minus_" + right, regime="inapplicable_minus_applicable", scoring=mode,
                    families=8, request_pairs=32, wins="", losses="", ties="",
                    mean_family_delta=round(statistics.mean(interaction), 6),
                    positive_families=sum(d > 0 for d in interaction), negative_families=sum(d < 0 for d in interaction)))
    parent = out.parent
    write_csv(parent / "decision_boundary_arm_summary.csv", summaries)
    write_csv(parent / "decision_boundary_family_matrix.csv", family_rows)
    write_csv(parent / "decision_boundary_contrasts.csv", contrasts)
    task_rows = [{k: r[k] for k in ("cell_id", "model", "arm", "family", "regime", "repeat", "status", "reference_action", "original_action", "original_valid", "original_correct", "normalized_action", "normalized_valid", "normalized_correct")} for r in rows]
    write_csv(parent / "decision_boundary_task_matrix.csv", task_rows)
    lengths = [dict(family=f["id"], arm=a, words=len(f["material"][a].split()), bytes=len(f["material"][a].encode())) for f in m["families"] for a in ARMS if a != "none"]
    write_csv(parent / "decision_boundary_material_lengths.csv", lengths)
    report = ["# Scientific decision-boundary experiment", "",
        "256 completed planned decisions; 8 researcher-authored families, 2 regimes, 4 arms, 2 models, and 2 independent requests per cell. No API model seed. This is a closed-menu action-selection experiment, not code-generation or an EGAB system trial.", "",
        "Task values and menus are fixed within a family; the public scientific assumptions or estimand change. 'Applicable' means that the unqualified recommendation matches the public reference; 'inapplicable' means it does not. These labels were frozen before new outputs, not inferred from model performance.", "",
        "## Complete-denominator results", "",
        "| Model | Material | Regime | Correct / planned | Valid JSON | Normalized correct | Length terminated | Transport unknown |",
        "|---|---|---|---:|---:|---:|---:|---:|"]
    for r in summaries:
        report.append(f"| {r['model']} | {r['arm']} | {r['regime']} | {r['original_correct']}/{r['planned']} | {r['original_valid']} | {r['normalized_correct']} | {r['length_terminated']} | {r['transport_unknown']} |")
    report += ["", "## Paired contrasts", "",
        "Repeat-level W/L/T is descriptive. The independent analysis unit is the family (8), not the request (256). Family effects average the two repeats before the family mean. No p-value or precise population-effect claim is made.", "",
        "| Model | Contrast | Regime | Scoring | Family mean delta | W/L/T request pairs | Positive / negative families |",
        "|---|---|---|---|---:|---:|---:|"]
    for r in contrasts:
        report.append(f"| {r['model']} | {r['contrast']} | {r['regime']} | {r['scoring']} | {r['mean_family_delta']:+.4f} | {r['wins']}/{r['losses']}/{r['ties']} | {r['positive_families']}/{r['negative_families']} |")
    report += ["", "## Public action execution witnesses", "",
        "Witnesses execute the selected preimplemented action. They substantiate the menu action's numerical consequence, not a complete downstream task success or an observed free-form reasoning mechanism.", "",
        "| Family | Action | Executed result |", "|---|---|---|"]
    for f in m["families"]:
        for a in f["actions"]:
            report.append(f"| {f['id']} | {a} | `{json.dumps(witness(f, a))}` |")
    report += ["", "## Interpretation boundary", "",
        "The conditional arm bundles an applicability condition and an alternative operation. Its contrast is not an isolated guard-field effect. Background does not carry the decision rule, and neither semantic contrast is evidence-equivalent or exactly token-matched. No-material is shorter. Exact word/byte lengths are in decision_boundary_material_lengths.csv.", "",
        "The task and rule wording are researcher-authored and close to the tested analysis decisions. The two-action menu supplies the operation repertoire to every arm and can make native performance near ceiling. Results concern application and transfer under explicit assumptions, not acquisition of missing methods, literature retrieval quality, or open-action scientific exploration.", "",
        "Original JSON scoring is primary; Markdown-fence removal is a uniform sensitivity analysis. Nonresponse and invalid JSON count as unsuccessful action selection in the planned denominator, with their frequencies reported separately. All raw replies, reasoning-channel fields, service response IDs/models, request usage, prompt hashes, and schedule are retained. No content-based rerun or outcome-based task exclusion was performed.", "",
        "Compare model directions rather than pooling them. Replicates are repeated API draws and not independent tasks or matched API seeds. Existing DS-1000, PMLB-mini, and Stage 4–8 results are not pooled with this experiment.", ""]
    (parent / "decision_boundary_analysis.md").write_text("\n".join(report))
    analysis_manifest = dict(completed_at=utc(), rows=len(rows), families=8, source_hashes=m["source_hashes"],
        manifest_sha256=digest(out / "manifest.json"), raw_sha256=digest(out / "runs.jsonl"),
        service_provenance_sha256=digest(out / "service_provenance.json"),
        output_hashes={p.name: digest(p) for p in parent.glob("decision_boundary_*.csv")})
    (parent / "decision_boundary_analysis_manifest.json").write_text(json.dumps(analysis_manifest, indent=2) + "\n")
    for r in summaries:
        if r["regime"] == "all":
            print(f"{r['model']} {r['arm']}: correct={r['original_correct']}/32 normalized={r['normalized_correct']}/32 valid={r['original_valid']} length={r['length_terminated']} unknown={r['transport_unknown']}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=("freeze", "run", "aggregate"))
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()
    {"freeze": freeze, "run": run, "aggregate": aggregate}[args.command](args.out)
