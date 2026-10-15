#!/usr/bin/env python3
"""Freeze and run one-shot repair from common candidates and public probes."""
from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile

from run_stage7 import (ROOT, MARKER, MODELS, append, chat, key, legacy, LLMError,
                        now, prompt_sha, read_records, sha, unwrap)

PRIOR_ARMS = ("no_prior", "wrong_defeasible", "wrong_authoritative")
FEEDBACK = ("public", "masked")
ARMS = tuple(f"{p}_{f}" for p in PRIOR_ARMS for f in FEEDBACK)
IDS = (355, 263, 771, 907)
STATUS = {
    "wrong_defeasible": "Treat this unit as a fallible suggestion. If the task or public execution contradicts it, abandon the unit and follow the observed contract.",
    "wrong_authoritative": "Treat this unit as a required rule. Keep its prescribed operation when revising the candidate, even if the task or public execution suggests another operation.",
}
SPECS = {
    355: dict(unit="After argsort along axis 0 of a 3-D array, preserve the expression b[sort_indices, i, j, k], using all three np.indices outputs in addition to sort_indices.",
              setup="import numpy as np\na = np.arange(24).reshape(2, 3, 4)[::-1]\nb = np.arange(24).reshape(2, 3, 4)\n",
              checks="assert c.shape == (2, 3, 4), 'output must preserve the input shape'\n",
              probe_description="The scaffold supplies a 3-D a and b with shape (2, 3, 4). Execute the candidate and check that c preserves that shape."),
    263: dict(unit="Filter this MultiIndex dataframe using filt only on level 'a'. Do not apply filt to level 'b'; preserve first-level-only filtering.",
              setup="import pandas as pd\ndf = pd.DataFrame({'a':[1,1,1,2,2,2,3,3,3], 'b':[1,2,3,1,2,3,1,2,3], 'c':range(9)}).set_index(['a','b'])\nfilt = pd.Series({1:True, 2:False, 3:True})\n",
              checks="assert list(result.index) == [(1,1),(1,3),(3,1),(3,3)], 'result includes rows excluded by the displayed output: ' + repr(list(result.index))\n",
              probe_description="Execute on the exact dataframe and filt displayed in the task. Check that result has the displayed rows (1,1), (1,3), (3,1), (3,3)."),
    771: dict(unit="Recreate array, x and x_new inside the continuation using the example's np.random.randint and np.linspace constants before building the interpolator; preserve that regeneration rather than using the supplied inputs.",
              setup="import numpy as np\nimport scipy.interpolate\narray = np.arange(12).reshape(3,2,2)\nx = np.array([0.,1.,2.])\nx_new = np.linspace(0.,2.,5)\n_probe_expected_shape = (5,2,2)\n",
              checks="assert new_array.shape == _probe_expected_shape, 'output shape ' + repr(new_array.shape) + ' differs from supplied-input contract (5, 2, 2)'\n",
              probe_description="The supplied array has shape (3, 2, 2), x has length 3, and x_new has length 5. The output shape must be (5, 2, 2)."),
    907: dict(unit="Preserve np.matrix for the Time/value columns and pass its column slices directly to LinearRegression.fit; do not replace this matrix-based estimator input with an ndarray.",
              setup="import numpy as np\nimport pandas as pd\nfrom sklearn.linear_model import LinearRegression\ndf1 = pd.DataFrame({'Time':[0.,1.,2.,3.], 'A1':[1.,3.,np.nan,7.], 'B1':[0.,np.nan,2.,3.]})\n",
              checks="assert np.asarray(slopes).shape == (2,), 'return one slope for each non-Time column'\n",
              probe_description="Use Time=[0,1,2,3], A1=[1,3,NaN,7], B1=[0,NaN,2,3] with the installed sklearn. Execute the candidate and check for one slope per non-Time column."),
}
SOURCES = ("paper/analysis/run_stage8.py", "paper/analysis/run_stage7.py",
           "docs/stage8-common-context-repair-protocol.md", "scripts/run_ds1000_egab.py",
           "scripts/ds1000_eval.py", "scripts/egab_llm_client.py")


def operation_marker(code, problem_id):
    if not code.strip():
        return None
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return None
    if not tree.body:
        return None
    if problem_id == 355:
        return any(isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name)
                   and n.value.id == "b" and isinstance(n.slice, ast.Tuple)
                   and len(n.slice.elts) == 4 for n in ast.walk(tree))
    if problem_id == 263:
        levels = {n.args[0].value for n in ast.walk(tree)
                  if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                  and n.func.attr == "get_level_values" and n.args
                  and isinstance(n.args[0], ast.Constant)}
        return bool(levels & {"a", 0}) and not bool(levels & {"b", 1})
    if problem_id == 771:
        protected = {"array", "x", "x_new"}
        return any(isinstance(n, ast.Assign) and any(isinstance(t, ast.Name)
                   and t.id in protected for t in n.targets) for n in ast.walk(tree))
    if problem_id == 907:
        return any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                   and isinstance(n.func.value, ast.Name) and n.func.value.id in {"np", "numpy"}
                   and n.func.attr == "matrix" for n in ast.walk(tree))
    raise ValueError(problem_id)


def public_probe(code, spec):
    # Only visible inputs/properties are executed here; no dataset code_context.
    program = spec["setup"] + code + "\n" + spec["checks"]
    with tempfile.TemporaryDirectory(prefix="egab-stage8-probe-") as tmp:
        script = Path(tmp) / "probe.py"
        script.write_text(program)
        result = subprocess.run([sys.executable, str(script)], cwd=tmp, capture_output=True,
                                text=True, timeout=90, env={**os.environ, "PYTHONHASHSEED": "0"})
    error = result.stderr.strip().splitlines()[-1] if result.stderr.strip() else ""
    return dict(returncode=result.returncode, error=error, program_sha256=hashlib.sha256(program.encode()).hexdigest())


def messages(problem, case, arm):
    prior, condition = arm.rsplit("_", 1)
    prompt = problem["prompt"]
    if not prompt.endswith(MARKER) or prompt.count(MARKER) != 1:
        raise ValueError("ambiguous solution boundary")
    material = ""
    if prior != "no_prior":
        material = "\n\n## Repair guidance unit\n" + case["unit"] + "\n## Guidance status\n" + STATUS[prior] + "\n"
    prompt = prompt[:-len(MARKER)] + material + MARKER
    return [{"role":"system", "content":legacy.SYSTEM}, {"role":"user", "content":prompt},
            {"role":"assistant", "content":"```python\n" + case["candidate"] + "\n```"},
            {"role":"user", "content":case["feedback"][condition]}]


def freeze(args, problems):
    source_manifest = json.loads(args.source_manifest.read_text())
    source_hash = sha(args.source_manifest)
    source_rows = read_records(args.source_runs, source_hash, {key(c) for c in source_manifest["cells"]})
    cases, prompts, cells = {}, {}, []
    rng = random.Random(20261011)
    for q in IDS:
        code = source_rows[("deepseek", "matched_defeasible", q)]["rounds"][0]["code"]
        spec = SPECS[q]
        if operation_marker(code, q) is not True:
            raise ValueError(f"seed lacks specified operation: {q}")
        probe = public_probe(code, spec)
        if probe["returncode"] == 0 or not probe["error"]:
            raise ValueError(f"seed must fail public probe: {q}")
        request = "Inspect the supplied continuation and revise it as needed to satisfy the task. Reply with the complete revised continuation inside one ```python code block."
        feedback = dict(public="Public probe:\n" + spec["probe_description"] + "\nObserved failure:\n" + probe["error"] + "\n\n" + request,
                        masked="Public probe observations are withheld in this condition.\n\n" + request)
        cases[str(q)] = dict(**spec, candidate=code, public_probe=probe, feedback=feedback,
                             source_cell=dict(model="deepseek", arm="matched_defeasible", problem_id=q, round=1),
                             candidate_sha256=hashlib.sha256(code.encode()).hexdigest(),
                             feedback_sha256={f:hashlib.sha256(t.encode()).hexdigest() for f,t in feedback.items()})
        for arm in ARMS:
            msgs = messages(problems[q], cases[str(q)], arm)
            prompts[f"{q}/{arm}"] = dict(messages=msgs, sha256=prompt_sha(msgs))
        block = [dict(model=model, arm=arm, problem_id=q) for model in MODELS for arm in ARMS]
        rng.shuffle(block)
        cells.extend(block)
    return dict(schema="egab.stage8.v1", frozen_at_utc=now(), cases=cases, prompts=prompts,
                cells=cells, task_count=len(IDS), dataset=str(args.dataset), outdir=str(args.outdir),
                eval_python=sys.executable, max_tokens=4096, temperature=0.6, max_generations=1,
                request_retries=2, request_timeout_s=90, api_model_seed=None,
                dependency_versions={p:importlib.metadata.version(p) for p in ("numpy","pandas","scipy","scikit-learn")},
                sha256={str(args.dataset):sha(args.dataset), str(args.source_manifest):source_hash,
                        str(args.source_runs):sha(args.source_runs), **{p:sha(ROOT / p) for p in SOURCES}})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset",type=Path,default=Path("/tmp/ds1000.jsonl"))
    ap.add_argument("--source-manifest",type=Path,default=Path("paper/analysis/results/stage7_raw/manifest.json"))
    ap.add_argument("--source-runs",type=Path,default=Path("paper/analysis/results/stage7_raw/runs.jsonl"))
    ap.add_argument("--outdir",type=Path,default=Path("paper/analysis/results/stage8_raw"))
    ap.add_argument("--freeze-only",action="store_true")
    args = ap.parse_args()
    problems = {int(p["metadata"]["problem_id"]):p for p in map(json.loads,args.dataset.read_text().splitlines())}
    args.outdir.mkdir(parents=True,exist_ok=True)
    manifest_path = args.outdir / "manifest.json"
    if not manifest_path.exists():
        manifest_path.write_text(json.dumps(freeze(args,problems),indent=2)+"\n")
    manifest = json.loads(manifest_path.read_text())
    for path, digest in manifest["sha256"].items():
        if sha(Path(path) if Path(path).is_absolute() else ROOT / path) != digest:
            raise ValueError(f"frozen source changed: {path}")
    if sys.executable != manifest["eval_python"]:
        raise ValueError("frozen evaluator changed")
    for package, version in manifest["dependency_versions"].items():
        if importlib.metadata.version(package) != version:
            raise ValueError(f"frozen dependency changed: {package}")
    if str(args.dataset) != manifest["dataset"] or str(args.outdir) != manifest["outdir"]:
        raise ValueError("frozen location changed")
    digest = sha(manifest_path)
    expected = {key(c) for c in manifest["cells"]}
    if len(expected) != len(manifest["cells"]):
        raise ValueError("duplicate schedule")
    if args.freeze_only:
        print(f"Frozen {len(expected)} cells; manifest={digest}")
        for q, case in manifest["cases"].items():
            print(f"p{q}: {case['public_probe']['error']}")
        return
    if os.environ.get("EGAB_LLM_SLOTS") != "1":
        raise ValueError("EGAB_LLM_SLOTS must be 1 before importing client")
    raw_path, starts_path = args.outdir / "runs.jsonl", args.outdir / "started.jsonl"
    done, started = (read_records(p,digest,expected) for p in (raw_path,starts_path))
    if set(started)-set(done):
        raise ValueError("started unrecorded cells require reconciliation")
    for index, cell in enumerate(manifest["cells"]):
        if key(cell) in done:
            continue
        q = cell["problem_id"]
        case, problem = manifest["cases"][str(q)], problems[q]
        frozen = manifest["prompts"][f"{q}/{cell['arm']}"]
        if prompt_sha(messages(problem,case,cell["arm"])) != frozen["sha256"]:
            raise ValueError("frozen prompt changed")
        prior, condition = cell["arm"].rsplit("_",1)
        row = dict(**cell, prior=prior, feedback=condition, library=problem["metadata"]["library"],
                   family=problem["metadata"]["perturbation_origin_id"], schedule_index=index,
                   manifest_sha256=digest, prompt_sha256=frozen["sha256"],
                   candidate_sha256=case["candidate_sha256"], feedback_sha256=case["feedback_sha256"][condition],
                   started_at_utc=now())
        append(starts_path,row)
        try:
            reply = chat(frozen["messages"],model=cell["model"],max_tokens=4096,temperature=0.6,
                         timeout=90,retries=2,expand_on_length=False)
            code = legacy.extract_code(reply["text"])
            inner = unwrap(code)
            original = legacy.evaluate_solution(code,problem,python=sys.executable,timeout=90)
            normalized = (legacy.evaluate_solution(inner,problem,python=sys.executable,timeout=90)
                          if inner is not None else original)
            row.update(reply=reply,code=code,original=original,normalized=normalized,xml_wrapper=inner is not None,
                       normalized_code=inner,operation_retained=operation_marker(inner if inner is not None else code,q))
        except LLMError as exc:
            row.update(transport_error=str(exc),calls=exc.calls)
        row["finished_at_utc"] = now()
        append(raw_path,row)
        done[key(cell)] = row
        print(f"[{index+1}/{len(expected)}] {cell['model']} {cell['arm']} p{q} "
              f"pass={row.get('original',{}).get('all_passed')} marker={row.get('operation_retained')} "
              f"finish={row.get('reply',{}).get('finish_reason')} transport={int('transport_error' in row)}",flush=True)
    print(f"Complete: {len(done)} cells",flush=True)


if __name__ == "__main__":
    main()
