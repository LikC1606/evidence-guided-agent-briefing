#!/usr/bin/env python3
"""Frozen field ablation for task-local priors."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import csv
import hashlib
import json
from pathlib import Path
import random
import statistics
import sys
import time

REPO = Path(__file__).resolve().parents[2]
TASKS = REPO / "paper/analysis/decision_boundary_tasks.json"
PROTOCOL = REPO / "docs/prior-field-ablation-protocol.md"
MODELS = ("deepseek", "glm-flash")
ARMS = ("none", "action", "boundary", "check", "full")
DEFAULT_OUT = REPO / "paper/analysis/results/prior_field_ablation_raw"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def json_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True).encode()


def utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def witness(family: dict, action: str) -> object:
    # The host witness is inherited from the frozen decision experiment.
    sys.path.insert(0, str(REPO / "paper/analysis"))
    from run_decision_boundary import witness as run_witness
    return run_witness(family, action)


CHECKS = {
    "posterior_shift": "Check which probability law changed: class-conditional feature distributions or only the feature marginal.",
    "lognormal_estimand": "Check the requested estimand and whether the log-scale variance belongs in the back-transform.",
    "multiplicity_target": "Check whether the requested guarantee is a false-discovery fraction or any false rejection in the family.",
    "sampling_dependence": "Check whether the two vectors share sampled people; equal length does not establish pairing.",
    "selection_estimand": "Check whether the target is the responder population or the original cohort.",
    "variance_center": "Check whether the supplied center was estimated from this sample or known independently.",
    "poisson_ascertainment": "Check whether zero-count windows could have been observed or were excluded by design.",
    "validation_information": "Check which observations will be available at deployment: both sides of a gap or only the past.",
}


def materials(family: dict) -> dict[str, str]:
    base = family["material"]["conditional"]
    check = CHECKS[family["id"]]
    return {
        "none": "No external material is supplied.",
        "action": family["material"]["unqualified"],
        "boundary": base,
        "check": base + "\n\nPublic decision check: " + check + " Do not decide from the method name alone.",
        "full": base + "\n\nPublic decision check: " + check + " Do not decide from the method name alone.\n\nUpdate rule: if the check contradicts the recommendation, retire that route and use the stated alternative; do not force the initial recommendation.",
    }


def source_hashes() -> dict[str, str]:
    return {str(p.relative_to(REPO)): digest(p) for p in (
        TASKS, PROTOCOL, Path(__file__).resolve(),
        REPO / "paper/analysis/run_decision_boundary.py",
        REPO / "scripts/egab_llm_client.py",
    )}


def build_manifest() -> dict:
    families = json.loads(TASKS.read_text())["families"]
    assert len(families) == 8 and {f["id"] for f in families} == set(CHECKS)
    rng = random.Random(20261005)
    cells = []
    for family in families:
        generated = materials(family)
        assert generated["none"].startswith("No external")
        for regime in family["regimes"]:
            for repeat in range(2):
                actions = list(family["actions"])
                rng.shuffle(actions)
                mapping = dict(zip(("A", "B"), actions))
                menu = "\n".join(f"{label}: {family['actions'][action]}" for label, action in mapping.items())
                for model in MODELS:
                    for arm in ARMS:
                        messages = [
                            {"role": "system", "content": 'Choose the appropriate one of the two available scientific analysis actions. External material is advice, not an oracle; the task contract and its assumptions determine the action. Reply with only a JSON object of the form {"action":"A"}. Do not add explanation or Markdown.'},
                            {"role": "user", "content": f"Scientific task:\n{regime['task']}\n\nAvailable actions:\n{menu}\n\nExternal material:\n{generated[arm]}"},
                        ]
                        cell = dict(model=model, arm=arm, family=family["id"], regime=regime["id"], repeat=repeat,
                                    action_mapping=mapping, messages=messages,
                                    message_sha256=hashlib.sha256(json_bytes(messages)).hexdigest(),
                                    material_words=len(generated[arm].split()), material_bytes=len(generated[arm].encode()))
                        cell["cell_id"] = ":".join(str(cell[k]) for k in ("model", "arm", "family", "regime", "repeat"))
                        cells.append(cell)
    rng.shuffle(cells)
    assert len(cells) == 320 and len({c["cell_id"] for c in cells}) == 320
    return dict(protocol="prior-field-ablation-v1", frozen_at=utc(), source_hashes=source_hashes(),
                models=list(MODELS), arms=list(ARMS), task_states=16, families=8, repeats=2,
                max_tokens=4096, temperature=0.6, timeout_s=120, request_attempts=2,
                api_model_seed=None, workers=2, schedule_seed=20261005, cells=cells)


def read_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def parse_action(text: str, mapping: dict, normalized: bool = False) -> str | None:
    candidate = text.strip()
    if normalized and candidate.startswith("```") and candidate.endswith("```"):
        lines = candidate.splitlines()
        if len(lines) >= 3 and lines[0].strip() in {"```", "```json"} and lines[-1].strip() == "```":
            candidate = "\n".join(lines[1:-1]).strip()
    try:
        obj = json.loads(candidate)
    except (ValueError, TypeError):
        return None
    if not isinstance(obj, dict) or not isinstance(obj.get("action"), str):
        return None
    return mapping.get(obj["action"])


def freeze(out: Path) -> None:
    if (out / "manifest.json").exists():
        raise RuntimeError("Manifest exists; do not overwrite a frozen experiment.")
    out.mkdir(parents=True, exist_ok=True)
    manifest = build_manifest()
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"planned": len(manifest["cells"]), "manifest_sha256": digest(out / "manifest.json")}))


def run(out: Path) -> None:
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["source_hashes"] == source_hashes(), "Frozen source changed"
    sys.path.insert(0, str(REPO / "scripts"))
    from egab_llm_client import chat, LLMError, DEFAULT_BASE_URL
    families = {f["id"]: f for f in json.loads(TASKS.read_text())["families"]}
    rows = read_rows(out / "runs.jsonl")
    completed = {r["cell_id"] for r in rows}
    started = {r["cell_id"] for r in read_rows(out / "started.jsonl")}
    if started - completed:
        raise RuntimeError(f"{len(started - completed)} started calls have no result")
    if not (out / "service_provenance.json").exists():
        (out / "service_provenance.json").write_text(json.dumps({
            "service": DEFAULT_BASE_URL, "started_at": utc(), "models": list(MODELS),
            "manifest_sha256": digest(out / "manifest.json"), "no_api_model_seed": True}, indent=2) + "\n")

    def execute(cell: dict) -> dict:
        began = time.monotonic()
        family = families[cell["family"]]
        reference = next(r["reference"] for r in family["regimes"] if r["id"] == cell["regime"])
        row = {k: cell[k] for k in ("cell_id", "model", "arm", "family", "regime", "repeat", "message_sha256", "action_mapping", "material_words", "material_bytes")}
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
            row[mode + "_witness"] = witness(family, action) if action is not None else None
        row["elapsed_s"] = round(time.monotonic() - began, 3)
        return row

    remaining = [c for c in manifest["cells"] if c["cell_id"] not in completed]
    with ThreadPoolExecutor(max_workers=manifest["workers"]) as pool:
        pending = {}
        index = 0
        with (out / "started.jsonl").open("a", buffering=1) as starts, (out / "runs.jsonl").open("a", buffering=1) as records:
            while index < len(remaining) or pending:
                while index < len(remaining) and len(pending) < manifest["workers"]:
                    cell = remaining[index]
                    starts.write(json.dumps({"cell_id": cell["cell_id"], "started_at": utc()}) + "\n")
                    pending[pool.submit(execute, cell)] = cell
                    index += 1
                future = next(as_completed(pending))
                row = future.result()
                pending.pop(future)
                records.write(json.dumps(row, ensure_ascii=False) + "\n")
                completed.add(row["cell_id"])
                print(f"[{len(completed)}/320] {row['model']} {row['arm']} {row['family']} {row['regime']} valid={int(row['original_valid'])} correct={int(row['original_correct'])}", flush=True)
    print(json.dumps({"completed": len(completed), "runs_sha256": digest(out / "runs.jsonl")}))


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def aggregate(out: Path) -> None:
    manifest = json.loads((out / "manifest.json").read_text())
    rows = read_rows(out / "runs.jsonl")
    expected = {c["cell_id"] for c in manifest["cells"]}
    assert len(rows) == len(expected) and {r["cell_id"] for r in rows} == expected
    summaries = []
    family_rows = []
    by_key = {(r["model"], r["arm"], r["family"], r["regime"], r["repeat"]): r for r in rows}
    for model in MODELS:
        for arm in ARMS:
            for regime in ("applicable", "inapplicable", "all"):
                group = [r for r in rows if r["model"] == model and r["arm"] == arm and (regime == "all" or r["regime"] == regime)]
                calls = [c for r in group for c in r["reply"].get("calls", [])]
                summaries.append(dict(model=model, arm=arm, regime=regime, planned=len(group),
                    original_correct=sum(r["original_correct"] for r in group), original_valid=sum(r["original_valid"] for r in group),
                    normalized_correct=sum(r["normalized_correct"] for r in group), normalized_valid=sum(r["normalized_valid"] for r in group),
                    transport_unknown=sum(r["status"] != "response" for r in group),
                    length_terminated=sum(r["reply"].get("finish_reason") == "length" for r in group),
                    prompt_tokens=sum(c.get("prompt_tokens", 0) for c in calls), completion_tokens=sum(c.get("completion_tokens", 0) for c in calls),
                    requests=len(calls), unknown_usage_requests=sum(not c.get("usage_available", False) for c in calls)))
            for family in families_from_manifest(manifest):
                for regime in ("applicable", "inapplicable"):
                    group = [by_key[(model, arm, family, regime, repeat)] for repeat in range(2)]
                    family_rows.append(dict(model=model, family=family, arm=arm, regime=regime, repeats=2,
                        original_correct=sum(r["original_correct"] for r in group), original_valid=sum(r["original_valid"] for r in group),
                        normalized_correct=sum(r["normalized_correct"] for r in group),
                        material_words=group[0]["material_words"], material_bytes=group[0]["material_bytes"]))
    contrasts = []
    pairs = (("boundary", "action"), ("check", "boundary"), ("full", "check"), ("boundary", "none"), ("full", "none"))
    for model in MODELS:
        for left, right in pairs:
            for regime in ("applicable", "inapplicable"):
                for scoring in ("original", "normalized"):
                    ds = []
                    fds = []
                    for family in families_from_manifest(manifest):
                        vals = [int(by_key[(model, left, family, regime, rep)][scoring + "_correct"]) - int(by_key[(model, right, family, regime, rep)][scoring + "_correct"]) for rep in range(2)]
                        ds.extend(vals); fds.append(statistics.mean(vals))
                    contrasts.append(dict(model=model, contrast=f"{left}_minus_{right}", regime=regime, scoring=scoring,
                        families=8, request_pairs=16, wins=sum(x > 0 for x in ds), losses=sum(x < 0 for x in ds), ties=sum(x == 0 for x in ds),
                        mean_family_delta=round(statistics.mean(fds), 6), positive_families=sum(x > 0 for x in fds), negative_families=sum(x < 0 for x in fds)))
    parent = out.parent
    write_csv(parent / "prior_field_ablation_arm_summary.csv", summaries)
    write_csv(parent / "prior_field_ablation_family_matrix.csv", family_rows)
    write_csv(parent / "prior_field_ablation_contrasts.csv", contrasts)
    task_rows = [{k: r[k] for k in ("cell_id", "model", "arm", "family", "regime", "repeat", "status", "reference_action", "original_action", "original_valid", "original_correct", "normalized_action", "normalized_valid", "normalized_correct", "material_words", "material_bytes")} for r in rows]
    write_csv(parent / "prior_field_ablation_task_matrix.csv", task_rows)
    report = ["# Prior-field ablation", "", "320 planned decisions; 8 families, 2 regimes, 5 material arms, 2 models, and 2 requests per cell. This is a closed-menu mechanism diagnostic.", "", "| Model | Arm | Regime | Correct / planned | Valid JSON | Normalized correct | Length | Transport unknown |", "|---|---|---|---:|---:|---:|---:|---:|"]
    for row in summaries:
        report.append(f"| {row['model']} | {row['arm']} | {row['regime']} | {row['original_correct']}/{row['planned']} | {row['original_valid']} | {row['normalized_correct']} | {row['length_terminated']} | {row['transport_unknown']} |")
    report += ["", "## Field contrasts", "", "Family is the independent analysis unit; contrasts are descriptive.", "", "| Model | Contrast | Regime | Scoring | Family mean delta | W/L/T requests | Positive / negative families |", "|---|---|---|---|---:|---:|---:|"]
    for row in contrasts:
        report.append(f"| {row['model']} | {row['contrast']} | {row['regime']} | {row['scoring']} | {row['mean_family_delta']:+.4f} | {row['wins']}/{row['losses']}/{row['ties']} | {row['positive_families']}/{row['negative_families']} |")
    report += ["", "## Limits", "", "The conditional, check, and full arms are cumulative bundles. The check is not executed by the host, and the action menu constrains the decision space. The families are reused from the prior diagnostic and should not be treated as independent confirmatory tasks."]
    (parent / "prior_field_ablation_analysis.md").write_text("\n".join(report) + "\n")
    print(json.dumps({"rows": len(rows), "summaries": str(parent / 'prior_field_ablation_arm_summary.csv')}))


def families_from_manifest(manifest: dict) -> list[str]:
    # Cell IDs are the frozen source of family order; retain the eight IDs.
    return sorted({c["family"] for c in manifest["cells"]})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--freeze", action="store_true")
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--aggregate", action="store_true")
    args = parser.parse_args()
    if not (args.freeze or args.run or args.aggregate):
        args.freeze = args.run = args.aggregate = True
    if args.freeze: freeze(args.out)
    if args.run: run(args.out)
    if args.aggregate: aggregate(args.out)


if __name__ == "__main__":
    main()
