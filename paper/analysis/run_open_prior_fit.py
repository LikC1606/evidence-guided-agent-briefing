#!/usr/bin/env python3
"""Frozen open-task prior-fit and executed-feedback study."""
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
import urllib.error
import urllib.request

REPO = Path(__file__).resolve().parents[2]
TASKS = REPO / "paper/analysis/open_prior_tasks.json"
PROTOCOL = REPO / "docs/open-prior-fit-protocol.md"
EVALUATOR = REPO / "paper/analysis/open_prior_evaluator.py"
CLIENT = REPO / "scripts/egab_llm_client.py"
MODELS = ("deepseek", "glm-flash")
MATERIALS = ("none", "topical", "boundary")
VARIANTS = ("formula_absent", "formula_present")
FEEDBACK = ("public", "masked")
DEFAULT_OUT = REPO / "paper/analysis/results/open_prior_fit_raw"
SYSTEM = (
    "You are an expert scientific Python programmer. Implement the requested "
    "function exactly as specified, using only the Python standard library. "
    "The host will execute analyze(data) on visible and hidden inputs. Return "
    "only one complete Python code block containing analyze(data); do not add "
    "explanation or Markdown outside that block."
)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def json_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True).encode()


def utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def extract_code(text: str) -> str:
    value = (text or "").strip()
    if value.startswith("```") and value.endswith("```"):
        lines = value.splitlines()
        if len(lines) >= 3 and lines[0].strip().startswith("```") and lines[-1].strip() == "```":
            return "\n".join(lines[1:-1]).strip()
    return value


def source_hashes() -> dict[str, str]:
    return {str(p.relative_to(REPO)): digest(p) for p in (TASKS, PROTOCOL, EVALUATOR, Path(__file__).resolve(), CLIENT)}


def load_families() -> dict[str, dict]:
    return {f["id"]: f for f in json.loads(TASKS.read_text())["families"]}


def task_prompt(family: dict, regime: dict, variant: str, data: dict) -> str:
    formula = ""
    if variant == "formula_present":
        formula = "\n\nThe task-specific formula is explicitly available:\n" + regime["formula"]
    return (
        f"Scientific task family: {family['id']}.\n\n"
        f"Data schema: {family['schema']}\n"
        f"Example input data (the host will also use other inputs): {json.dumps(data, sort_keys=True)}\n\n"
        f"Task: {regime['task']}\n"
        "Write analyze(data) and return one finite scalar number. Do not print. "
        "The input is a dictionary matching the schema. Preserve the requested "
        "estimand and return only the scalar result."
        f"{formula}"
    )


def materials(family: dict) -> dict[str, str]:
    return {"none": "No external material is supplied.", **family["material"]}


def build_manifest(out: Path) -> dict:
    from open_prior_evaluator import build_checks, evaluate, reference_code, self_check
    self_check()
    families = load_families()
    tasks = {}
    calibration, main = [], []
    for family_id in sorted(families):
        family = families[family_id]
        for regime in family["regimes"]:
            regime_id = regime["id"]
            for variant in VARIANTS:
                task_id = f"{family_id}:{regime_id}:{variant}"
                checks = build_checks(family_id, regime_id)
                assert evaluate(reference_code(family_id, regime_id), checks)["hidden_pass"]
                example = checks["public"][0]["data"]
                prompts = {}
                for material in MATERIALS:
                    body = task_prompt(family, regime, variant, example) + "\n\nExternal material:\n" + materials(family)[material]
                    prompts[material] = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": body}]
                tasks[task_id] = dict(family=family_id, regime=regime_id, variant=variant,
                                      prompts=prompts, checks=checks, reference_formula=regime["formula"])
                for model in MODELS:
                    for repeat in range(2):
                        calibration.append(dict(cell_id=f"calibration:{task_id}:{model}:{repeat}", kind="calibration",
                                                task_id=task_id, model=model, material="none", repeat=repeat))
                    for material in MATERIALS:
                        main.append(dict(cell_id=f"main:{task_id}:{model}:{material}", kind="main",
                                         task_id=task_id, model=model, material=material, repeat=0))
    rng = random.Random(20261006)
    rng.shuffle(calibration)
    rng.shuffle(main)
    cells = calibration + main
    assert len(calibration) == 64 and len(main) == 96 and len(cells) == 160
    for cell in cells:
        cell["messages"] = tasks[cell["task_id"]]["prompts"][cell["material"]]
        cell["message_sha256"] = hashlib.sha256(json_bytes(cell["messages"])).hexdigest()
    return dict(protocol="open-prior-fit-v1", frozen_at=utc(), source_hashes=source_hashes(),
                models=list(MODELS), materials=list(MATERIALS), variants=list(VARIANTS), feedback=list(FEEDBACK),
                calibration_cells=calibration, main_cells=main, tasks=tasks, schedule_seed=20261006,
                max_tokens=8192, temperature=0.6, timeout_s=180, request_attempts=2, workers=2,
                api_model_seed=None, planned_initial=160, planned_revision=192,
                planned_total=352, outdir=str(out))


def read_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def endpoint_check(base_url: str) -> dict:
    from egab_llm_client import _api_key
    request = urllib.request.Request(f"{base_url}/models", headers={"Authorization": f"Bearer {_api_key()}"})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            body = json.loads(response.read().decode())
            names = {x.get("id") for x in body.get("data", [])}
            if not all(model in names for model in MODELS):
                raise RuntimeError(f"required models missing: {sorted(names)}")
            return dict(base_url=base_url, models_http_status=response.status, models_available={m: m in names for m in MODELS})
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"endpoint check failed with HTTP {exc.code}; aborting before model calls") from exc


def manifest_cells(manifest: dict) -> list[dict]:
    return manifest["calibration_cells"] + manifest["main_cells"]


def append_jsonl(path: Path, row: dict) -> None:
    with path.open("a", buffering=1) as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def run_initial(manifest: dict, out: Path) -> None:
    sys.path.insert(0, str(REPO / "scripts"))
    from egab_llm_client import chat, LLMError, DEFAULT_BASE_URL
    tasks = manifest["tasks"]
    rows = read_rows(out / "runs.jsonl")
    completed = {r["cell_id"] for r in rows}
    expected = {c["cell_id"] for c in manifest_cells(manifest)}
    started = {r["cell_id"] for r in read_rows(out / "started.jsonl")}
    if started - completed:
        raise RuntimeError("started cells without records require manual reconciliation")
    remaining = [c for c in manifest_cells(manifest) if c["cell_id"] not in completed]

    def execute(cell: dict) -> dict:
        started_at = utc()
        task = tasks[cell["task_id"]]
        row = dict(cell_id=cell["cell_id"], kind=cell["kind"], task_id=cell["task_id"], model=cell["model"],
                   material=cell["material"], repeat=cell["repeat"], message_sha256=cell["message_sha256"],
                   started_at=started_at)
        try:
            reply = chat(cell["messages"], model=cell["model"], max_tokens=manifest["max_tokens"],
                         temperature=manifest["temperature"], timeout=manifest["timeout_s"],
                         retries=manifest["request_attempts"], expand_on_length=False)
            code = extract_code(reply.get("text", ""))
            from open_prior_evaluator import evaluate
            outcome = evaluate(code, task["checks"])
            row.update(status="response", reply=reply, code=code, outcome=outcome)
        except LLMError as exc:
            row.update(status="transport_unknown", reply={"text": "", "calls": exc.calls}, error=str(exc))
        row["finished_at"] = utc()
        return row

    with ThreadPoolExecutor(max_workers=manifest["workers"]) as pool:
        pending = {}
        index = 0
        with (out / "started.jsonl").open("a", buffering=1) as starts, (out / "runs.jsonl").open("a", buffering=1) as records:
            while index < len(remaining) or pending:
                while index < len(remaining) and len(pending) < manifest["workers"]:
                    cell = remaining[index]
                    starts.write(json.dumps({"cell_id": cell["cell_id"], "stage": "initial", "started_at": utc()}) + "\n")
                    pending[pool.submit(execute, cell)] = cell
                    index += 1
                future = next(as_completed(pending))
                row = future.result()
                pending.pop(future)
                records.write(json.dumps(row, ensure_ascii=False) + "\n")
                completed.add(row["cell_id"])
                outcome = row.get("outcome", {})
                print(f"[{len(completed)}/{len(expected)}] {row['kind']} {row['model']} {row['material']} {row['task_id']} hidden={int(outcome.get('hidden_pass', False))} transport={int(row['status'] != 'response')}", flush=True)


def revision_messages(manifest: dict, initial: dict, feedback: str) -> list[dict]:
    task = manifest["tasks"][initial["task_id"]]
    base = task["prompts"][initial["material"]]
    candidate = initial.get("code", "")
    return base + [
        {"role": "assistant", "content": "```python\n" + candidate + "\n```"},
        {"role": "user", "content": feedback + "\n\nRevise the supplied function if needed. Reply with one complete Python code block containing analyze(data)."},
    ]


def run_revisions(manifest: dict, out: Path) -> None:
    sys.path.insert(0, str(REPO / "scripts"))
    from egab_llm_client import chat, LLMError
    from open_prior_evaluator import evaluate, public_feedback
    initial_rows = {r["cell_id"]: r for r in read_rows(out / "runs.jsonl") if r.get("kind") == "main"}
    if len(initial_rows) != len(manifest["main_cells"]):
        raise RuntimeError("all main initial cells must complete before revision stage")
    existing = {r["cell_id"] for r in read_rows(out / "revisions.jsonl")}
    revision_cells = []
    for initial_id, initial in sorted(initial_rows.items()):
        for feedback_kind in FEEDBACK:
            revision_cells.append(dict(cell_id=f"revision:{initial_id}:{feedback_kind}", initial_id=initial_id,
                                       task_id=initial["task_id"], model=initial["model"], material=initial["material"],
                                       feedback=feedback_kind))
    remaining = [c for c in revision_cells if c["cell_id"] not in existing]
    expected = {c["cell_id"] for c in revision_cells}
    started = {r["cell_id"] for r in read_rows(out / "revision_started.jsonl")}
    if started - existing:
        raise RuntimeError("revision cells started without records require manual reconciliation")

    def execute(cell: dict) -> dict:
        initial = initial_rows[cell["initial_id"]]
        task = manifest["tasks"][cell["task_id"]]
        outcome = initial.get("outcome", {})
        if cell["feedback"] == "public":
            feedback = (public_feedback(outcome, task["checks"])
                        if initial.get("status") == "response"
                        else "The host execution was unavailable for the supplied candidate; revise from the task and candidate only.")
        else:
            feedback = "The host executed the visible examples, but the observations are withheld in this condition."
        messages = revision_messages(manifest, initial, feedback)
        row = dict(cell, initial_code_sha256=hashlib.sha256(initial.get("code", "").encode()).hexdigest(),
                   feedback_sha256=hashlib.sha256(feedback.encode()).hexdigest(),
                   message_sha256=hashlib.sha256(json_bytes(messages)).hexdigest(), started_at=utc())
        try:
            reply = chat(messages, model=cell["model"], max_tokens=manifest["max_tokens"],
                         temperature=manifest["temperature"], timeout=manifest["timeout_s"],
                         retries=manifest["request_attempts"], expand_on_length=False)
            code = extract_code(reply.get("text", ""))
            revised = evaluate(code, task["checks"])
            row.update(status="response", reply=reply, code=code, outcome=revised)
        except LLMError as exc:
            row.update(status="transport_unknown", reply={"text": "", "calls": exc.calls}, error=str(exc))
        row["finished_at"] = utc()
        return row

    with ThreadPoolExecutor(max_workers=manifest["workers"]) as pool:
        pending, index = {}, 0
        with (out / "revision_started.jsonl").open("a", buffering=1) as starts, (out / "revisions.jsonl").open("a", buffering=1) as records:
            while index < len(remaining) or pending:
                while index < len(remaining) and len(pending) < manifest["workers"]:
                    cell = remaining[index]
                    starts.write(json.dumps({"cell_id": cell["cell_id"], "stage": "revision", "started_at": utc()}) + "\n")
                    pending[pool.submit(execute, cell)] = cell
                    index += 1
                future = next(as_completed(pending))
                row = future.result()
                pending.pop(future)
                records.write(json.dumps(row, ensure_ascii=False) + "\n")
                existing.add(row["cell_id"])
                print(f"[{len(existing)}/{len(expected)}] revision {row['model']} {row['material']} {row['task_id']} {row['feedback']} hidden={int(row.get('outcome', {}).get('hidden_pass', False))} transport={int(row['status'] != 'response')}", flush=True)


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def aggregate(out: Path) -> None:
    manifest = json.loads((out / "manifest.json").read_text())
    initial = read_rows(out / "runs.jsonl")
    revisions = read_rows(out / "revisions.jsonl")
    assert len(initial) == manifest["planned_initial"] and len(revisions) == manifest["planned_revision"]
    tasks = manifest["tasks"]
    def fields(row):
        task = tasks[row["task_id"]]
        return dict(model=row["model"], material=row["material"], family=task["family"], regime=task["regime"], variant=task["variant"])
    arms = []
    for key in sorted({tuple(fields(r).values()) for r in initial}):
        group = [r for r in initial if tuple(fields(r).values()) == key]
        ok = [r for r in group if r.get("status") == "response"]
        arms.append(dict(zip(("model", "material", "family", "regime", "variant"), key), planned=len(group),
                         responses=len(ok), public_pass=sum(r.get("outcome", {}).get("public_pass", False) for r in ok),
                         hidden_pass=sum(r.get("outcome", {}).get("hidden_pass", False) for r in ok),
                         target_fingerprint=sum(r.get("outcome", {}).get("behavior_fingerprint") == "target" for r in ok),
                         transport_unknown=sum(r.get("status") != "response" for r in group),
                         prompt_tokens=sum(c.get("prompt_tokens", 0) for r in group for c in r.get("reply", {}).get("calls", [])),
                         completion_tokens=sum(c.get("completion_tokens", 0) for r in group for c in r.get("reply", {}).get("calls", []))))
    rev_rows = []
    by_initial = {r["cell_id"]: r for r in initial}
    for r in revisions:
        parent = by_initial[r["initial_id"]]
        info = fields(parent)
        outcome = r.get("outcome", {})
        rev_rows.append(dict(**info, feedback=r["feedback"], initial_hidden=parent.get("outcome", {}).get("hidden_pass", False),
                             revised_hidden=outcome.get("hidden_pass", False), initial_public=parent.get("outcome", {}).get("public_pass", False),
                             revised_public=outcome.get("public_pass", False), changed=r.get("code", "") != parent.get("code", ""),
                             behavior_fingerprint=outcome.get("behavior_fingerprint", ""), status=r.get("status"),
                             prompt_tokens=sum(c.get("prompt_tokens", 0) for c in r.get("reply", {}).get("calls", [])),
                             completion_tokens=sum(c.get("completion_tokens", 0) for c in r.get("reply", {}).get("calls", []))))
    write_csv(out.parent / "open_prior_fit_initial_summary.csv", arms)
    write_csv(out.parent / "open_prior_fit_revision_matrix.csv", rev_rows)
    report = ["# Open prior-fit experiment", "", "Exploratory open-code study with 352 planned calls: 64 independent calibration, 96 initial material comparisons, and 192 paired revision requests.", "", "## Initial summary", "", "| Model | Material | Family | Regime | Formula | Planned | Responses | Public pass | Hidden pass | Target fingerprint | Transport unknown |", "|---|---|---|---|---|---:|---:|---:|---:|---:|---:|"]
    for row in arms:
        report.append(f"| {row['model']} | {row['material']} | {row['family']} | {row['regime']} | {row['variant']} | {row['planned']} | {row['responses']} | {row['public_pass']} | {row['hidden_pass']} | {row['target_fingerprint']} | {row['transport_unknown']} |")
    report += ["", "## Revision summary", "", "| Model | Material | Family | Regime | Formula | Feedback | N | Initial hidden | Revised hidden | Initial public | Revised public | Changed |", "|---|---|---|---|---|---|---:|---:|---:|---:|---:|---:|"]
    keys = sorted({tuple(row[k] for k in ("model", "material", "family", "regime", "variant", "feedback")) for row in rev_rows})
    for key in keys:
        group = [row for row in rev_rows if tuple(row[k] for k in ("model", "material", "family", "regime", "variant", "feedback")) == key]
        report.append("| " + " | ".join(map(str, key)) + f" | {len(group)} | {sum(r['initial_hidden'] for r in group)} | {sum(r['revised_hidden'] for r in group)} | {sum(r['initial_public'] for r in group)} | {sum(r['revised_public'] for r in group)} | {sum(r['changed'] for r in group)} |")
    report += ["", "## Limits", "", "The four families, single main requests, and two unseeded model services make this descriptive. Public feedback is executed but uses visible probes authored before calls; hidden generalization is the primary revision endpoint. No significance or general Agent efficacy claim is made."]
    (out.parent / "open_prior_fit_analysis.md").write_text("\n".join(report) + "\n")
    print(json.dumps({"initial": len(initial), "revisions": len(revisions), "summary": str(out.parent / "open_prior_fit_analysis.md")}))


def freeze(out: Path) -> None:
    if (out / "manifest.json").exists():
        raise RuntimeError("manifest exists; refuse to overwrite frozen study")
    out.mkdir(parents=True, exist_ok=True)
    manifest = build_manifest(out)
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"planned": manifest["planned_total"], "manifest_sha256": digest(out / "manifest.json")}))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--freeze", action="store_true")
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--aggregate", action="store_true")
    args = parser.parse_args()
    if not (args.freeze or args.run or args.aggregate):
        args.freeze = args.run = args.aggregate = True
    sys.path.insert(0, str(REPO / "paper/analysis"))
    if args.freeze:
        freeze(args.out)
    if args.run:
        manifest = json.loads((args.out / "manifest.json").read_text())
        assert manifest["source_hashes"] == source_hashes()
        sys.path.insert(0, str(REPO / "scripts"))
        from egab_llm_client import DEFAULT_BASE_URL
        provenance = endpoint_check(DEFAULT_BASE_URL)
        provenance.update(started_at=utc(), manifest_sha256=digest(args.out / "manifest.json"), source_hashes=source_hashes())
        (args.out / "service_provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
        run_initial(manifest, args.out)
        run_revisions(manifest, args.out)
    if args.aggregate:
        aggregate(args.out)


if __name__ == "__main__":
    main()
