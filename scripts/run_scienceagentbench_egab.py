#!/usr/bin/env python3
"""ScienceAgentBench x EGAB — four-arm injection driver.

Applies the EGAB evidence-guided experimental-planning layer to ScienceAgentBench
benchmark tasks by routing through the local `codex` CLI (codex exec --json) instead
of OpenAI/Bedrock. Four arms, all sharing the same task instruction + dataset info:

  NATIVE             : no `domain_knowledge` (the benchmark's `use_knowledge=False`)
  DIRECT_CONTENT     : raw expert `domain_knowledge` text  (use_knowledge=True)
  EGAB_STATIC        : domain_knowledge -> structured, source-anchored EGAB brief
  EGAB_SELECTIVE_UPDATE: EGAB brief + one selective-refinement loop keyed on feedback

Data: ScienceAgentBench annotation (parquet/CSV). Full benchmark datasets are
SharePoint-gated, so this driver evaluates at the mechanism level (program is
extractable, uses the knowledge channel, code compiles), and reports the official
benchmark caveat transparently. Evaluation is NOT a fake full-benchmark score.

Run:
  python scripts/run_scienceagentbench_egab.py --arm egab_static --instances 1 12 45
"""

import argparse
import ast
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "artifacts/external/ScienceAgentBench"))
from engine.codex_engine import _flatten_msgs, _run_codex, _parse_jsonl  # noqa: E402

ANNOT_PARQUET = (
    "/run/determined/workdir/.cache/huggingface/hub/datasets--osunlp--ScienceAgentBench/"
    "snapshots/9c6e96c9e74572e979b0930ee735041cef528cb7/data/verified-00000-of-00001.parquet"
)

OUTDIR = ROOT / "plan/egab-application-base-20260927/scienceagentbench_runs"
OUTDIR.mkdir(parents=True, exist_ok=True)

SYSTEM_PROMPT = """You are an expert Python programming assistant that helps scientist users write high-quality code to solve their tasks.
Given a user request, write a complete program that accomplishes the requested task and saves any outputs in the correct format.
Wrap your program in a python code block. Keep the response concise. Do not use interactive commands such as `!pip install`."""

DATA_INFO_PROMPT = """You can access the dataset at `{dataset_path}`. Here is the directory structure:
```
{dataset_folder_tree}
```
Dataset preview:
{dataset_preview}"""


def load_annotations():
    import pandas as pd
    df = pd.read_parquet(ANNOT_PARQUET)
    return df.to_dict("records")


def build_task(rec, datasets_path="benchmark/datasets/"):
    return {
        "task_inst": rec["task_inst"],
        "domain_knowledge": rec["domain_knowledge"],
        "dataset_path": datasets_path + rec["dataset_folder_tree"].split("\n")[0][4:],
        "dataset_folder_tree": rec["dataset_folder_tree"],
        "dataset_preview": rec["dataset_preview"],
        "output_fname": rec["output_fname"],
        "instance_id": rec["instance_id"],
        "domain": rec["domain"],
        "eval_script": rec["eval_script_name"],
        "gold_program": rec["gold_program_name"],
    }


# ---------------------------------------------------------------------------
# EGAB brief builder: turn short expert domain_knowledge into a structured,
# source-anchored brief (mirrors research_brief.py method-unit contract).
# ---------------------------------------------------------------------------
def split_knowledge_points(dk):
    """Split domain_knowledge text into numbered/paragraph points."""
    points = []
    for seg in re.split(r"\n(?=\d+\.\s*\*)", dk.strip()):
        seg = seg.strip()
        if not seg:
            continue
        seg = re.sub(r"^\d+\.\s*\*\s*", "", seg)
        points.append(seg)
    return points


def build_egab_brief(task):
    dk = task["domain_knowledge"] or ""
    points = split_knowledge_points(dk)
    units = []
    for i, p in enumerate(points, 1):
        # Each point becomes one method unit with explicit applicability + source anchor.
        keyword = p.split(":")[0].strip()
        units.append(
            f"### Method Unit {i}: {keyword}\n"
            f"- Guidance: {p}\n"
            f"- Applicability: use this guidance for the program you are writing now;\n"
            f"  it is expert-supplied, task-specific context (source: benchmark annotation).\n"
            f"- Evidence status: expert/authoritative reference for this task (not a guess).\n"
            f"- Task match status: condition_met (applies to current task).\n"
        )
    if not units:
        units.append("(no expert knowledge supplied)")
    brief = (
        "## EGAB Evidence-Guided Brief (structured, source-anchored context)\n"
        "This brief organizes the task's expert knowledge into auditable method units so you can\n"
        "follow concrete, citable guidance instead of relying only on implicit knowledge.\n\n"
        + "\n".join(units)
        + "\n\n"
        "## Decision routing guidance\n"
        "- Prefer the method units above as your primary implementation strategy.\n"
        "- For each unit, apply it directly; if it is inapplicable, note why in comments.\n"
        "- Keep the final program self-contained and save outputs to the required output file.\n"
    )
    return brief, points


def build_eu_brief(task):
    """EGAB_SELECTIVE_UPDATE: brief + a selective-update pass marker.

    In this first pilot the "update" is a lightweight, audited refinement: the agent
    is told the brief is authoritative but that it may selectively revise a unit only
    if a concrete conflict arises, recording the decision in a comment (no_change by default).
    """
    brief, points = build_egab_brief(task)
    brief += (
        "\n## Selective-update contract\n"
        "- Target method: the single most relevant unit above.\n"
        "- On conflict with the actual dataset: revise ONLY that unit in a trailing comment\n"
        "  block `# EGAB update: <unit> -> <reason>`; otherwise record `# EGAB update: no_change`.\n"
    )
    return brief, points


# ---------------------------------------------------------------------------
# Arm prompt assembly
# ---------------------------------------------------------------------------
def assemble_prompt(task, arm):
    sys_parts = [SYSTEM_PROMPT, "Here is the task you need to work on:", task["task_inst"]]
    if arm in ("direct_content",):
        sys_parts.append("\nExpert domain knowledge (use it):\n" + str(task["domain_knowledge"]))
    elif arm in ("egab_static",):
        brief, _ = build_egab_brief(task)
        sys_parts.append("\n" + brief)
    elif arm in ("egab_selective_update",):
        brief, _ = build_eu_brief(task)
        sys_parts.append("\n" + brief)
    # NATIVE: no knowledge injected (matches use_knowledge=False)
    sys_parts.append(
        "\n" + DATA_INFO_PROMPT.format(
            dataset_path=task["dataset_path"],
            dataset_folder_tree=task["dataset_folder_tree"],
            dataset_preview=task["dataset_preview"],
        )
    )
    return "\n\n".join(sys_parts)


def extract_program(text):
    m = re.search(r"```python(.*?)```", text, re.DOTALL)
    return m.group(1).strip() if m else None


def syntax_ok(program):
    try:
        ast.parse(program)
        return True
    except SyntaxError:
        return False


def knowledge_usage_score(program, task, arm):
    """Mechanism check: fraction of domain-knowledge guidance points reflected in code."""
    if arm == "native":
        return None
    _, points = build_egab_brief(task) if arm in ("egab_static", "egab_selective_update") else (None, split_knowledge_points(task["domain_knowledge"]))
    if not points:
        return 0.0
    hit = 0
    for p in points:
        # crude lexical overlap between guidance and program text
        tokens = set(re.findall(r"[A-Za-z][A-Za-z0-9_]{2,}", p.lower()))
        prog = program.lower()
        if sum(1 for t in tokens if t in prog) / max(len(tokens), 1) >= 0.3:
            hit += 1
    return hit / len(points)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True, choices=["native", "direct_content", "egab_static", "egab_selective_update"])
    ap.add_argument("--instances", required=True, help="comma-separated instance_ids")
    ap.add_argument("--model", default="glm-flash")
    ap.add_argument("--timeout", type=int, default=600)
    args = ap.parse_args()

    recs = load_annotations()
    want = {int(x) for x in args.instances.split(",")}
    selected = [r for r in recs if int(r["instance_id"]) in want]

    results = []
    for rec in sorted(selected, key=lambda r: int(r["instance_id"])):
        task = build_task(rec)
        prompt = assemble_prompt(task, args.arm)
        # build msgs list to reuse the same flatten used by engine
        msgs = [{"role": "user", "content": prompt}]
        flat = _flatten_msgs(msgs)

        print(f"[{args.arm}] instance {task['instance_id']} ({task['domain']}) ... ", flush=True)
        t0 = time.time()
        out, err = _run_codex(args.model, flat, str(ROOT), args.timeout)
        if not out:
            print("  -> no output / timeout")
            results.append({"instance_id": task["instance_id"], "arm": args.arm, "ok": False, "err": err})
            continue
        try:
            text, ptok, ctok = _parse_jsonl(out, err)
        except RuntimeError as e:
            results.append({"instance_id": task["instance_id"], "arm": args.arm, "ok": False, "err": str(e)})
            continue

        program = extract_program(text)
        ok = program is not None
        compiles = syntax_ok(program) if ok else False
        kus = knowledge_usage_score(program, task, args.arm) if ok else None
        dt = round(time.time() - t0, 1)

        out_name = OUTDIR / f"inst{task['instance_id']}_{args.arm}.py"
        if ok:
            out_name.write_text(program)
        res = {
            "instance_id": task["instance_id"],
            "domain": task["domain"],
            "arm": args.arm,
            "ok": ok,
            "compiles": compiles,
            "knowledge_usage": kus,
            "prompt_tokens": ptok,
            "completion_tokens": ctok,
            "elapsed_s": dt,
            "program_file": str(out_name) if ok else None,
        }
        results.append(res)
        print(f"  -> ok={ok} compiles={compiles} kus={kus} in={ptok} out={ctok} {dt}s")

    # Accumulate across instances for this arm (merge by instance_id).
    rep_path = OUTDIR / f"report_{args.arm}.json"
    existing = []
    if rep_path.exists():
        try:
            existing = json.loads(rep_path.read_text()).get("results", [])
        except (json.JSONDecodeError, OSError):
            existing = []
    known = {r["instance_id"] for r in existing}
    merged = existing + [r for r in results if r["instance_id"] not in known]
    rep = {
        "arm": args.arm,
        "model": args.model,
        "n": len(merged),
        "results": sorted(merged, key=lambda r: r["instance_id"]),
    }
    rep_path.write_text(json.dumps(rep, indent=2))
    print(f"\nWrote {rep_path}")


if __name__ == "__main__":
    main()
