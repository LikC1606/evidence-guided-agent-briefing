#!/usr/bin/env python3
"""Frozen feedback-compatible framing diagnostic; preserves prior stages."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import random
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import run_ds1000_egab as legacy
from egab_llm_client import chat, LLMError

ARMS = ("matched_defeasible", "matched_authoritative",
        "mismatched_defeasible", "mismatched_authoritative")
MODELS = ("deepseek", "glm-flash")
MARKER = "BEGIN SOLUTION\n<code>\n"
SOURCES = ("paper/analysis/run_stage7.py", "docs/stage7-feedback-framing-protocol.md",
           "scripts/run_ds1000_egab.py", "scripts/ds1000_eval.py",
           "scripts/egab_llm_client.py")
FRAME = {
    "defeasible": (
        "Treat these units as fallible, library-level suggestions. Check which "
        "units apply to this task before using them; if the task or execution "
        "contradicts a unit, abandon that unit and follow the observed contract."
    ),
    "authoritative": (
        "Treat these units as required rules for this task. Apply the units "
        "directly while writing the continuation and keep their conventions "
        "even when the task appears to suggest another route."
    ),
}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def messages(problem, arm):
    prompt = problem["prompt"]
    source = "mismatched_prior" if arm.startswith("mismatched") else "prior"
    framing = "defeasible" if arm.endswith("defeasible") else "authoritative"
    full = legacy.build_prompt(problem, source, "stage4")
    material = full[len(prompt):]
    if not prompt.endswith(MARKER) or prompt.count(MARKER) != 1:
        raise ValueError("ambiguous solution boundary")
    out = prompt[:-len(MARKER)] + material + "\n\n## Guidance status\n" + FRAME[framing] + "\n" + MARKER
    return [{"role": "system", "content": legacy.SYSTEM}, {"role": "user", "content": out}]


def prompt_sha(msgs):
    return hashlib.sha256(json.dumps(msgs, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def unwrap(code):
    match = re.fullmatch(r"\s*<code>\s*\n(.*?)\n\s*</code>\s*", code, re.DOTALL)
    return match[1].strip() if match else None


def freeze(args, problems):
    source = json.loads(args.source_manifest.read_text())
    selected = source["selected"]
    tasks = [q for values in selected.values() for q in values]
    schedule_rng = random.Random(20261010)
    cells, prompts = [], {}
    for q in tasks:
        for arm in ARMS:
            msgs = messages(problems[q], arm)
            prompts[f"{q}/{arm}"] = {"messages": msgs, "sha256": prompt_sha(msgs)}
        models = list(MODELS)
        schedule_rng.shuffle(models)
        arms = list(ARMS)
        schedule_rng.shuffle(arms)
        for model in models:
            for arm in arms:
                cells.append(dict(problem_id=q, arm=arm, model=model))
    return dict(schema="egab.stage7.v1", frozen_at_utc=now(), selected=selected,
                task_count=len(tasks), cells=cells, prompts=prompts,
                dataset=str(args.dataset), source_manifest=str(args.source_manifest),
                outdir=str(args.outdir), eval_python=sys.executable, max_tokens=4096,
                temperature=0.6, max_rounds=3, request_retries=2,
                request_timeout_s=90, api_model_seed=None,
                dependency_versions={p: importlib.metadata.version(p) for p in
                                     ("numpy", "pandas", "scipy", "scikit-learn")},
                sha256={str(args.dataset): sha(args.dataset),
                        str(args.source_manifest): sha(args.source_manifest),
                        **{p: sha(ROOT / p) for p in SOURCES}})


def append(path, row):
    with path.open("a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def key(row):
    return row["model"], row["arm"], row["problem_id"]


def read_records(path, manifest_hash, expected):
    done = {}
    if path.exists():
        for row in map(json.loads, path.read_text().splitlines()):
            k = key(row)
            if k not in expected or k in done or row["manifest_sha256"] != manifest_hash:
                raise ValueError(f"invalid/duplicate record: {k}")
            done[k] = row
    return done


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", type=Path, default=Path("/tmp/ds1000.jsonl"))
    ap.add_argument("--source-manifest", type=Path,
                    default=Path("paper/analysis/results/stage5_configured_raw/manifest.json"))
    ap.add_argument("--outdir", type=Path, default=Path("paper/analysis/results/stage7_raw"))
    ap.add_argument("--freeze-only", action="store_true")
    args = ap.parse_args()
    problems = {int(p["metadata"]["problem_id"]): p for p in
                map(json.loads, args.dataset.read_text().splitlines())}
    args.outdir.mkdir(parents=True, exist_ok=True)
    manifest_path = args.outdir / "manifest.json"
    if not manifest_path.exists():
        manifest_path.write_text(json.dumps(freeze(args, problems), indent=2) + "\n")
    manifest = json.loads(manifest_path.read_text())
    for path, expected_hash in manifest["sha256"].items():
        actual = sha(Path(path) if Path(path).is_absolute() else ROOT / path)
        if actual != expected_hash:
            raise ValueError(f"frozen source changed: {path}")
    for name in ("dataset", "source_manifest", "outdir"):
        if str(getattr(args, name)) != manifest[name]:
            raise ValueError(f"frozen {name} changed")
    if sys.executable != manifest["eval_python"]:
        raise ValueError("frozen evaluator changed")
    for package, version in manifest["dependency_versions"].items():
        if importlib.metadata.version(package) != version:
            raise ValueError(f"frozen dependency changed: {package}")
    mh = sha(manifest_path)
    expected = {key(c) for c in manifest["cells"]}
    if len(expected) != len(manifest["cells"]):
        raise ValueError("duplicate schedule cell")
    if args.freeze_only:
        print(f"Frozen {len(expected)} cells, {manifest['task_count']} tasks; sha256={mh}")
        return
    if os.environ.get("EGAB_LLM_SLOTS") != "1":
        raise ValueError("EGAB_LLM_SLOTS must be 1 before importing client")
    raw_path, starts_path = args.outdir / "runs.jsonl", args.outdir / "started.jsonl"
    done = read_records(raw_path, mh, expected)
    started = read_records(starts_path, mh, expected)
    if set(started) - set(done):
        raise ValueError("started but unrecorded calls require reconciliation")
    for index, cell in enumerate(manifest["cells"]):
        if key(cell) in done:
            continue
        problem = problems[cell["problem_id"]]
        frozen = manifest["prompts"][f"{cell['problem_id']}/{cell['arm']}"]
        if prompt_sha(messages(problem, cell["arm"])) != frozen["sha256"]:
            raise ValueError("frozen prompt changed")
        row = dict(**cell, library=problem["metadata"]["library"],
                   family=problem["metadata"]["perturbation_origin_id"],
                   schedule_index=index, manifest_sha256=mh, prompt_sha256=frozen["sha256"],
                   started_at_utc=now(), rounds=[])
        append(starts_path, row)
        messages_state = frozen["messages"]
        try:
            for round_idx in range(manifest["max_rounds"]):
                reply = chat(messages_state, model=cell["model"], max_tokens=4096,
                             temperature=0.6, timeout=90, retries=2, expand_on_length=False)
                code = legacy.extract_code(reply["text"])
                inner = unwrap(code)
                original = legacy.evaluate_solution(code, problem, python=sys.executable, timeout=90)
                normalized = (legacy.evaluate_solution(inner, problem, python=sys.executable, timeout=90)
                              if inner is not None else original)
                attempt = dict(round=round_idx + 1, reply=reply, code=code,
                               xml_wrapper=inner is not None, original=original,
                               normalized=normalized, normalized_code=inner,
                               feedback_sha256=None)
                row["rounds"].append(attempt)
                if original["all_passed"]:
                    break
                feedback = legacy.feedback_message(original)
                attempt["feedback_sha256"] = hashlib.sha256(feedback.encode()).hexdigest()
                messages_state = [*frozen["messages"],
                                  {"role": "assistant", "content": f"```python\n{code}\n```"},
                                  {"role": "user", "content": feedback}]
        except LLMError as exc:
            row["transport_error"] = str(exc)
            row["calls"] = exc.calls
        row["finished_at_utc"] = now()
        append(raw_path, row)
        done[key(cell)] = row
        rounds = row.get("rounds", [])
        passed = rounds[-1].get("original", {}).get("all_passed", False) if rounds else False
        print(f"[{index + 1}/{len(manifest['cells'])}] {cell['model']} {cell['arm']} "
              f"p{cell['problem_id']} rounds={len(rounds)} pass={passed} "
              f"transport={int('transport_error' in row)}", flush=True)
    print(f"Complete: {len(done)} cells", flush=True)


if __name__ == "__main__":
    main()
