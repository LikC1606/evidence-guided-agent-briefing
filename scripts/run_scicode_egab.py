#!/usr/bin/env python3
"""SciCode x EGAB — multi-step scientific code generation with glm-flash.

SciCode (Tian et al., 2024) is a ScienceAgentBench-like research framework: the
model implements a research problem one sub-step at a time, earlier sub-steps
stay in scope, and scoring is an objective executable endpoint (the hidden
`test_data.h5` targets). Unlike DS-1000 the base model is expected to have a lot
of headroom, so it is a good stress test for the EGAB prior/feedback channel.

Arms (compute-matched: every arm gets R model calls per sub-step):

  base      : R independent samples, keep the incumbent (no prior, no feedback)
  prior     : R samples with the EGAB-structured brief (no feedback)
  free_text : R samples with the same brief rendered as prose (no feedback)
  feedback  : R rounds; later rounds see the previous round's failure trace
  egab      : EGAB-structured brief + failure feedback
  free_text_feedback : prose brief + failure feedback

Endpoints: step pass@budget (all hidden tests for the sub-step pass), per-test
step pass rate, and whole-problem solve (every sub-step passes). The model is
called through a plain completions endpoint with no tools, so it cannot read the
dataset or the hidden tests.
"""

from __future__ import annotations

import argparse
import ast
import json
import random
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from egab_llm_client import chat  # noqa: E402
from scicode_eval import evaluate_step  # noqa: E402
from scicode_protocol import (PROTOCOL_UNITS, render_protocol, render_prose,  # noqa: E402
                              render_v3_prose, render_v3_structured)

ASSETS = Path("/run/determined/workdir/data/egabnn/scicode_assets")
DATASETS = {"dev": ASSETS / "problems_dev.jsonl", "test": ASSETS / "problems_test.jsonl"}
H5PY_FILE = str(ASSETS / "test_data.h5")
VENV_PY = "/run/determined/workdir/data/EGABnew/artifacts/pmlbmini-venv/bin/python"
OUTDIR = ROOT / "plan/egab-scicode-r1-20261005/scicode"

ARMS = ("base", "prior", "free_text", "feedback", "egab", "free_text_feedback",
        "feedback_diag", "egab_v3", "free_text_v3", "feedback_quant", "egab_v4",
        "feedback_back", "egab_back", "feedback_casc", "egab_casc",
        "feedback_pos", "egab_pos",
        "mem_prior", "egab_mem",
        "feedback_loc", "egab_loc",
        "feedback_mh", "egab_mh",
        "feedback_restart", "egab_restart")
# v3 = diagnostic feedback channel (failing check inputs + the model's own outputs,
# never the hidden target) + a structured repair protocol; egab_v3/free_text_v3
# additionally carry the domain-routed content brief in structured / prose form.
DIAG_ARMS = {"feedback_diag", "egab_v3", "free_text_v3", "feedback_quant", "egab_v4",
            "feedback_pos", "egab_pos", "egab_mem", "feedback_loc", "egab_loc",
            "feedback_mh", "egab_mh", "feedback_restart", "egab_restart"}
QUANT_ARMS = {"feedback_quant", "egab_v4"}      # coarse numeric mismatch + contract-first
BACK_ARMS = {"feedback_back", "egab_back", "feedback_casc", "egab_casc"}  # backtracking repair
BACK_STRUCTURED_ARMS = {"egab_back", "egab_casc"}   # backtracking + structured brief
POS_ARMS = {"feedback_pos", "egab_pos"}         # diagnostics + the passing checks' evidence
LOC_ARMS = {"feedback_loc", "egab_loc"}         # diagnostics + where the mismatch is
MH_ARMS = {"feedback_mh", "egab_mh"}            # multi-hypothesis repair (verifier picks)
RESTART_ARMS = {"feedback_restart", "egab_restart"}   # coherent suffix restart
MEM_ARMS = {"mem_prior", "egab_mem"}            # cross-task verified-evidence memory
MEM_FEEDBACK_ARMS = {"egab_mem"}                # memory + diagnostic feedback
CASC_ARMS = {"feedback_casc", "egab_casc"}      # backtracking + downstream-impact evidence
V4_STRUCTURED_ARMS = {"egab_v4"}                # quant diagnostics + structured brief
V3_STRUCTURED_ARMS = {"egab_v3"}
V3_PROSE_ARMS = {"free_text_v3"}
FEEDBACK_ARMS = {"feedback", "egab", "free_text_feedback"} | DIAG_ARMS | BACK_ARMS
PRIOR_ARMS = {"prior", "egab"}
PROSE_ARMS = {"free_text", "free_text_feedback"}

SYSTEM = (
    "You are an expert scientific programmer solving a research problem one step "
    "at a time. Earlier steps' functions are already defined in scope; implement "
    "exactly the next step described by the user, reusing those functions when the "
    "step asks for it. Reply with ONLY this step's function definition in a single "
    "```python code block, including the provided function header. Never repeat any "
    "previous step's code, never add imports, test code, example usage, or prose. "
    "Keep the implementation short: at most ~40 lines."
)

STEP_TEMPLATE = """PROBLEM DESCRIPTION:
You will be provided with problem steps along with background knowledge necessary for solving the problem. Your task will be to develop a Python solution focused on the next step of the problem-solving process.

{problem_main}

PROBLEM I/O:
{problem_io}

PROBLEM STEPS AND FUNCTION CODE:
Here, you'll find the Python code for the initial steps of the problem-solving process. This code is integral to building the solution.

{problem_steps_str}

NEXT STEP - PROBLEM STEP AND FUNCTION HEADER:
This part will describe the next step in the problem-solving process. A function header will be provided, and your task is to develop the Python code for this next step based on the provided description and function header.

{next_step_str}

DEPENDENCIES:
Use only the following dependencies in your solution. Do not include these dependencies at the beginning of your code.

{dependencies}

RESPONSE GUIDELINES:
Write the complete and executable Python code for the next step in a single ```python block.
Focus exclusively on this step, adhere closely to the specified function header, and use
the functions from previous steps by their exact names/signatures. Do NOT include example
usage or test code, and DO NOT repeat previous steps' code."""


def load_problems(split: str = "dev") -> list[dict]:
    return [json.loads(line) for line in open(DATASETS[split])]


def select_problems(problems: list[dict], limit: int | None, seed: int,
                    ids: list[str] | None = None) -> list[dict]:
    problems = sorted(problems, key=lambda p: int(p["problem_id"]))
    if ids:
        wanted = {str(i) for i in ids}
        return [p for p in problems if str(p["problem_id"]) in wanted]
    if limit and limit < len(problems):
        rng = random.Random(seed)
        return sorted(rng.sample(problems, limit), key=lambda p: int(p["problem_id"]))
    return problems


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python)?\s*\n(.*?)```", text, re.DOTALL)
    if blocks:
        return max(blocks, key=len).strip()
    return text.strip()


def extract_codes(text: str, limit: int = 3) -> list[str]:
    """All distinct fenced python blocks, longest-first (multi-hypothesis replies)."""
    blocks = [b.strip() for b in re.findall(r"```(?:python)?\s*\n(.*?)```", text, re.DOTALL)]
    seen: list[str] = []
    for b in sorted(blocks, key=len, reverse=True):
        if b and not any(b in s or s in b for s in seen):
            seen.append(b)
    return seen[:limit]


def strip_prior_functions(code: str, prior_names: set[str]) -> str:
    """Drop definitions the model copied from earlier steps.

    Weak models often echo all previous steps' code despite instructions; those
    copies bloat the response and get truncated before the current step's
    function is written. We keep the current function plus any genuinely new
    helpers and discard redefinitions of earlier steps' functions.
    """
    if not prior_names:
        return code
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return code
    kept = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name in prior_names:
            continue
        kept.append(node)
    if not kept:
        return code
    try:
        ast.fix_missing_locations(ast.Module(body=kept, type_ignores=[]))
        return ast.unparse(ast.Module(body=kept, type_ignores=[]))
    except Exception:
        return code


def _function_name(header: str | None) -> str | None:
    if not header:
        return None
    m = re.search(r"\b(?:def|class)\s+(\w+)\s*[(:]", header)
    return m.group(1) if m else None


MEMORY_PATH = ROOT / "plan/egab-mem/scicode_memory.jsonl"
_MEMORY: list[dict] = []
_MEMORY_LOCK = threading.Lock()

_STOP = {"the", "a", "an", "of", "to", "and", "or", "for", "in", "on", "with", "that",
         "this", "it", "is", "be", "as", "by", "from", "using", "use", "your", "you",
         "we", "which", "will", "should", "must", "into", "at", "given", "then", "if"}


def load_memory() -> list[dict]:
    with _MEMORY_LOCK:
        if _MEMORY:
            return _MEMORY
        if MEMORY_PATH.exists():
            for line in MEMORY_PATH.open():
                try:
                    _MEMORY.append(json.loads(line))
                except Exception:
                    pass
        return _MEMORY


def _tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", text.lower())
            if w not in _STOP}


def _idf(mem: list[dict]) -> dict[str, float]:
    import math
    df: dict[str, int] = {}
    for row in mem:
        for tok in _tokens(row["description"]):
            df[tok] = df.get(tok, 0) + 1
    n = max(1, len(mem))
    return {tok: math.log((n + 1) / (c + 1)) + 1.0 for tok, c in df.items()}


_IDF_CACHE: dict | None = None


def retrieve_precedents(problem: dict, step_index: int, k: int = 2) -> str:
    """Top-k verified sub-step implementations from *other* problems.

    Ranking uses IDF-weighted overlap so that a match on a rare, specific term
    (a function name, a physical quantity) counts far more than a match on
    generic phrasing; candidates must share at least one rare term.
    """
    global _IDF_CACHE
    mem = load_memory()
    if not mem:
        return ""
    if _IDF_CACHE is None:
        _IDF_CACHE = _idf(mem)
    idf = _IDF_CACHE
    query = ((problem["sub_steps"][step_index].get("step_description_prompt") or "")
             + " " + (problem["sub_steps"][step_index].get("step_background") or ""))
    qtok = _tokens(query)
    if not qtok:
        return ""
    rare_cut = sorted(idf.values())[int(len(idf) * 0.5)] if idf else 0.0
    pid = str(problem["problem_id"])
    scored = []
    for row in mem:
        if row["problem_id"] == pid:
            continue
        rtok = _tokens(row["description"])
        if not rtok:
            continue
        shared = qtok & rtok
        if not shared:
            continue
        score = sum(idf.get(t, 0.0) for t in shared)
        n_rare = sum(1 for t in shared if idf.get(t, 0.0) >= rare_cut)
        if n_rare < 2:
            continue
        jac = len(shared) / len(qtok | rtok)
        scored.append((score / (len(qtok) ** 0.5), jac, row))
    scored.sort(key=lambda x: (-x[0], -x[1]))
    picked = [row for score, jac, row in scored[:k] if jac >= 0.05]
    if not picked:
        return ""
    lines = [
        "VERIFIED PRECEDENT (cross-task evidence). The excerpts below are function "
        "bodies that an independent hidden-test evaluator verified for OTHER problems "
        "with a similar sub-step description. They are a pattern to adapt, NOT code to "
        "insert: their helper and function names are not in your namespace and must not "
        "be called. Reuse only the method (contract, shapes, units, numerical recipe) "
        "and write this step's own function with its own header.",
    ]
    for row in picked:
        lines.append(f"--- precedent from problem {row['problem_id']} "
                     f"({row['problem_name']}), step {row['step_number']} ---")
        lines.append(f"sub-step description: {row['description'].strip()[:400]}")
        lines.append("```python\n" + row["code"].strip()[:1400] + "\n```")
    return "\n".join(lines) + "\n"


def build_step_prompt(problem: dict, previous_code: list[str], step_index: int, arm: str) -> str:
    steps = problem["sub_steps"]
    prev_lines: list[str] = []
    for i in range(step_index):
        prev_lines.append((steps[i]["step_description_prompt"] or "") + "\n"
                          + (steps[i]["step_background"] or ""))
        prev_lines.append(previous_code[i] or "# (no solution produced for this step)")
        prev_lines.append("------")
    problem_steps_str = "\n".join(prev_lines)

    step = steps[step_index]
    next_step_str = (
        (step["step_description_prompt"] or "") + "\n" + (step["step_background"] or "")
        + "\n\n" + (step["function_header"] or "") + "\n\n" + (step["return_line"] or "")
    )
    prompt = STEP_TEMPLATE.format(
        problem_main=problem["problem_description_main"] or "",
        problem_io=problem["problem_io"] or "",
        problem_steps_str=problem_steps_str or "(this is the first step; no previous steps yet)",
        next_step_str=next_step_str,
        dependencies=problem["required_dependencies"] or "",
    )
    if arm in MEM_ARMS:
        block = retrieve_precedents(problem, step_index)
        if block:
            prompt += "\n\n" + block
    if arm in QUANT_ARMS:
        prompt += (
            "\n\nBefore the code block, output exactly one comment line of the form\n"
            "`# CONTRACT: <inputs> -> <output(s)>; shape=<...>; dtype=<...>; units=<...>`\n"
            "stating the input->output mapping, the required shape and dtype, and the units."
        )
    if arm in V3_STRUCTURED_ARMS or arm in V4_STRUCTURED_ARMS or arm in BACK_STRUCTURED_ARMS:
        prompt += ("\n\n" + render_v3_structured(problem)
                   + "\nApply the protocol and the routed domain units above while writing this step.\n")
    elif arm in V3_PROSE_ARMS:
        prompt += ("\n\n## Advisory notes on scientific computing practice\n"
                   + render_v3_prose(problem)
                   + "\nApply the notes above while writing this step.\n")
    elif arm in PRIOR_ARMS:
        prompt += ("\n\n" + render_protocol(PROTOCOL_UNITS)
                   + "\nApply the protocol units above while writing this step.\n")
    elif arm in PROSE_ARMS:
        prompt += ("\n\n## Advisory notes on scientific computing practice\n"
                   + render_prose(PROTOCOL_UNITS)
                   + "\nApply the notes above while writing this step.\n")
    return prompt


DIAG_HEADER = (
    "EGAB diagnostic feedback. The hidden checks for this step call your function with "
    "the inputs shown below and compare the result to a hidden expected value. The "
    "expected value is NEVER shown; only your own return values are reported."
)

REPAIR_PROTOCOL = (
    "Repair protocol:\n"
    "1. Restate the input->output contract this step requires (symbols, units, shapes, dtypes).\n"
    "2. Using the failing inputs and your own outputs above, name the single invariant that is "
    "violated: units/scale, sign/convention, shape/dtype, index/axis, reuse of an earlier "
    "step's function, or the formula itself.\n"
    "3. Change only that; keep the behaviour the passing checks already exercise.\n"
    "Reply with the complete corrected function in a single ```python block."
)


REPAIR_PROTOCOL_V4 = (
    "Repair protocol:\n"
    "1. State the `# CONTRACT:` line for this step (inputs -> outputs, shape, dtype, units).\n"
    "2. The diagnostic above gives the shape/dtype match and the *order of magnitude* of the "
    "relative error. Use it to classify the failure: wrong shape/axis, wrong dtype (e.g. dropped "
    "an imaginary part), unit/scale error (relative error near a power of 10), sign/convention "
    "error, wrong formula, or failure to reuse an earlier step's function.\n"
    "3. Fix only the classified cause; keep the parts the passing checks exercise.\n"
    "Reply with the `# CONTRACT:` line, then the complete corrected function, in a single "
    "```python block."
)


def quant_feedback(step: dict, result: dict) -> str:
    return diagnostic_feedback(step, result).replace(REPAIR_PROTOCOL, REPAIR_PROTOCOL_V4)


def diagnostic_feedback(step: dict, result: dict) -> str:
    lines = [f"Your previous implementation of `{step['step_number']}` passed "
             f"{result['passed']}/{result['total']} hidden checks for this step."]
    failed = result.get("failed") or []
    if failed:
        lines.append(DIAG_HEADER)
        tests = step.get("test_cases") or []
        for item in failed[:3]:
            idx = item.get("index", 0)
            source = tests[idx - 1] if 0 <= idx - 1 < len(tests) else ""
            shown = re.sub(r"\btarget\b", "<hidden expected>", source)
            lines.append(f"Failing check {idx} (its inputs):\n```python\n{shown[:900]}\n```")
            if item.get("outputs"):
                lines.append("Your function returned, for that check's call:")
                lines.extend(f"  - {o}" for o in item["outputs"][:3])
    elif result.get("errors"):
        lines.append("Failures:")
        lines.extend(f"- {e}" for e in result["errors"][:3])
    if result.get("first_failure"):
        tb = "\n".join(str(result["first_failure"]).splitlines()[-6:])
        lines.append("Representative traceback:\n```\n" + tb[:900] + "\n```")
    lines.append(REPAIR_PROTOCOL)
    return "\n".join(lines)


DOWNSTREAM_HEADER = (
    "CASCADE EVIDENCE. The failing step below is an *earlier* step. The later steps "
    "listed here are downstream users of it: they were written on the assumption that "
    "this step is correct, and their own hidden checks currently fail as well. Their "
    "tracebacks are the interface evidence that shows HOW this step is wrong. Use them "
    "to locate the fault in the step you are repairing; the hidden expected values are "
    "never shown."
)


def downstream_impact(state: list[dict], steps: list[dict], j: int) -> str:
    """Evidence from later steps that depend on the step being repaired."""
    jname = _function_name(steps[j].get("function_header"))
    rows: list[str] = []
    for m in range(j + 1, len(state)):
        st = state[m]
        if st["all_passed"] or st.get("last_result") is None:
            continue
        res = st["last_result"]
        mname = _function_name(steps[m].get("function_header"))
        detail = ""
        errs = res.get("errors") or []
        if errs:
            detail = str(errs[0]).splitlines()[-1][:300]
        elif res.get("first_failure"):
            detail = str(res["first_failure"]).splitlines()[-1][:300]
        elif res.get("failed"):
            detail = (f"{res['passed']}/{res['total']} hidden checks pass for this "
                      f"downstream step")
        rows.append(f"- Step {steps[m]['step_number']} (`{mname}`) "
                    f"calls `{jname}`; it currently fails: {detail}")
        if len(rows) >= 3:
            break
    if not rows:
        return ""
    return DOWNSTREAM_HEADER + "\n" + "\n".join(rows) + "\n"


PASSING_HEADER = (
    "ALREADY-PASSING EVIDENCE. These hidden checks for this step already pass with your "
    "current code. The check inputs and YOUR OWN return values are shown so that you can "
    "keep this behaviour intact; the hidden expected value is never shown."
)


def pos_feedback(step: dict, result: dict) -> str:
    base = diagnostic_feedback(step, result)
    ev = result.get("passed_evidence") or []
    if not ev:
        return base
    tests = step.get("test_cases") or []
    lines = [base, "", PASSING_HEADER]
    for item in ev[:3]:
        idx = item.get("index", 0)
        source = tests[idx - 1] if 0 <= idx - 1 < len(tests) else ""
        shown = re.sub(r"\btarget\b", "<hidden expected>", source)
        lines.append(f"Passing check {idx} (its inputs):\n```python\n{shown[:600]}\n```")
        if item.get("outputs"):
            lines.append("Your function returned, for that check's call:")
            lines.extend(f"  - {o}" for o in item["outputs"][:3])
    return "\n".join(lines)


LOC_HEADER = (
    "LOCALIZATION EVIDENCE. The hidden expected value is never shown, but the position "
    "of the disagreement is: the index where the relative discrepancy is largest, and how "
    "many elements of your output disagree by more than 1%. An error confined to a few "
    "elements usually means an indexing/axis/slice bug; an error spread over all elements "
    "usually means the formula, a factor, or a unit convention."
)


def loc_feedback(step: dict, result: dict) -> str:
    base = diagnostic_feedback(step, result)
    failed = result.get("failed") or []
    lines = [item.get("localization") for item in failed[:3] if item.get("localization")]
    if not lines:
        return base
    return base + "\n\n" + LOC_HEADER + "\n" + "\n".join(f"- check {i.get('index')}: {l}"
                                                       for i, l in zip(failed[:3], lines))


MH_PROTOCOL = (
    "MULTI-HYPOTHESIS REPAIR. The hidden checks are available to the evaluator, so you "
    "should not bet on one guess: produce THREE candidate repairs that differ in the single "
    "most plausible cause of the failure. Use these causes, one per candidate: (a) "
    "units/scale/normalisation, (b) sign/convention (e.g. -x, conjugate, reciprocal, deg vs "
    "rad), (c) shape/axis/index order, and additionally (d) the formula/term itself or (e) "
    "failure to reuse an earlier step's function if you judge those more likely. All three "
    "candidates are executed against the hidden checks and only the best one is kept, so "
    "diversity is what matters - do not submit three near-identical variants.\n"
    "Reply with exactly three fenced ```python blocks. Precede each with one line of the "
    "form `HYPOTHESIS: <cause> - <one sentence>`. Each block must be a complete corrected "
    "function."
)


def mh_feedback(step: dict, result: dict) -> str:
    return diagnostic_feedback(step, result).replace(REPAIR_PROTOCOL, MH_PROTOCOL)


def arm_feedback(arm: str, step: dict, result: dict) -> str:
    if arm in MH_ARMS:
        return mh_feedback(step, result)
    if arm in QUANT_ARMS:
        return quant_feedback(step, result)
    if arm in POS_ARMS:
        return pos_feedback(step, result)
    if arm in LOC_ARMS:
        return loc_feedback(step, result)
    if arm in DIAG_ARMS:
        return diagnostic_feedback(step, result)
    return feedback_message(step, result)


def feedback_message(step: dict, result: dict) -> str:
    lines = [f"Your previous implementation of `{step['step_number']}` passed "
             f"{result['passed']}/{result['total']} hidden tests for this step."]
    if result["errors"]:
        lines.append("Failures:")
        lines.extend(f"- {e}" for e in result["errors"][:3])
    if result.get("first_failure"):
        tb = "\n".join(str(result["first_failure"]).splitlines()[-6:])
        lines.append("Representative traceback:\n```\n" + tb[:900] + "\n```")
    lines.append("Revise this step's function so that every hidden test for this step passes. "
                 "Reply with the complete corrected function in a single ```python block.")
    return "\n".join(lines)


def evaluate_accumulated(deps: str, previous_code: list[str], code: str, step: dict) -> dict:
    full = deps + "\n" + "\n\n".join(c for c in previous_code if c) + "\n\n" + code
    return evaluate_step(full, step, H5PY_FILE, python=VENV_PY, timeout=180)


def run_problem(problem: dict, arm: str, rounds: int, model: str, max_tokens: int,
                temperature: float) -> dict:
    deps = problem["required_dependencies"] or ""
    previous_code: list[str] = []
    step_records: list[dict] = []
    prior_names = {_function_name(s["function_header"]) for s in problem["sub_steps"] if _function_name(s["function_header"])}
    for step_index, step in enumerate(problem["sub_steps"]):
        prior_names = {_function_name(s["function_header"]) for s in problem["sub_steps"][:step_index] if _function_name(s["function_header"])}
        base_prompt = build_step_prompt(problem, previous_code, step_index, arm)
        messages = [{"role": "system", "content": SYSTEM},
                    {"role": "user", "content": base_prompt}]
        attempts: list[dict] = []
        incumbent: dict | None = None
        for round_idx in range(rounds):
            try:
                reply = chat(messages, model=model, max_tokens=max_tokens, temperature=temperature,
                             allow_expand=True, max_tokens_cap=16384, timeout=480,
                             extra_body={"chat_template_kwargs": {"enable_thinking": False}})
            except Exception as exc:
                attempts.append({"round": round_idx + 1, "error": f"{type(exc).__name__}: {exc}"})
                break
            if arm in MH_ARMS and round_idx > 0:
                cands = [strip_prior_functions(c, prior_names)
                         for c in extract_codes(reply["text"], limit=3)]
                if not cands:
                    cands = [""]
            else:
                cands = [strip_prior_functions(extract_code(reply["text"]), prior_names)]
            best_attempt = None
            for cand_rank, code in enumerate(cands):
                result = evaluate_accumulated(deps, previous_code, code, step)
                attempt = {
                    "round": round_idx + 1,
                    "candidate": cand_rank + 1,
                    "code": code,
                    "passed": result["passed"],
                    "total": result["total"],
                    "all_passed": result["all_passed"],
                    "errors": result["errors"][:3],
                    "failed": result.get("failed", [])[:3],
                    "first_failure": str(result.get("first_failure", ""))[:600],
                    "prompt_tokens": reply["prompt_tokens"] if cand_rank == 0 else 0,
                    "completion_tokens": reply["completion_tokens"] if cand_rank == 0 else 0,
                    "elapsed_s": reply["elapsed_s"] if cand_rank == 0 else 0.0,
                }
                attempts.append(attempt)
                if best_attempt is None or attempt["passed"] > best_attempt["passed"]:
                    best_attempt = attempt
            attempt = best_attempt
            code, result = attempt["code"], {"passed": attempt["passed"],
                                             "total": attempt["total"],
                                             "all_passed": attempt["all_passed"],
                                             "errors": attempt["errors"],
                                             "failed": attempt["failed"],
                                             "first_failure": attempt["first_failure"]}
            if incumbent is None or attempt["passed"] > incumbent["passed"]:
                incumbent = attempt
            if result["all_passed"]:
                break
            if arm in FEEDBACK_ARMS:
                messages = [
                    {"role": "system", "content": SYSTEM},
                    {"role": "user", "content": base_prompt},
                    {"role": "assistant", "content": f"```python\n{code}\n```"},
                    {"role": "user", "content": arm_feedback(arm, step, result)},
                ]
            else:
                messages = [{"role": "system", "content": SYSTEM},
                            {"role": "user", "content": base_prompt}]
        total = len(step["test_cases"])
        best = incumbent or {"passed": 0, "total": total, "all_passed": False, "code": ""}
        best_code = best.get("code") or ""
        previous_code.append(best_code)
        step_records.append({
            "step_number": step["step_number"],
            "rounds_used": len(attempts),
            "passed": best["passed"],
            "total": total,
            "all_passed": bool(best["all_passed"]),
            "first_round_passed": attempts[0]["passed"] if attempts and "passed" in attempts[0] else 0,
            "first_round_all_passed": attempts[0]["all_passed"] if attempts and "all_passed" in attempts[0] else False,
            "n_errors": sum(1 for a in attempts if "error" in a),
            "attempts": attempts,
        })
    n_steps = len(problem["sub_steps"])
    steps_passed = sum(1 for s in step_records if s["all_passed"])
    tests_passed = sum(s["passed"] for s in step_records)
    tests_total = sum(s["total"] for s in step_records)
    return {
        "problem_id": problem["problem_id"],
        "problem_name": problem["problem_name"],
        "arm": arm,
        "n_steps": n_steps,
        "steps_passed": steps_passed,
        "step_pass_rate": steps_passed / n_steps if n_steps else 0.0,
        "test_pass_rate": tests_passed / tests_total if tests_total else 0.0,
        "problem_solved": steps_passed == n_steps,
        "first_round_steps_passed": sum(1 for s in step_records if s["first_round_all_passed"]),
        "n_step_errors": sum(s["n_errors"] for s in step_records),
        "steps": step_records,
    }


def _attempt_step(problem: dict, step_index: int, step: dict, prefix_codes: list[str],
                  messages: list[dict], model: str, max_tokens: int, temperature: float,
                  deps: str) -> tuple[dict, str, dict]:
    """One model call + evaluation, with the same guards as run_problem."""
    reply = chat(messages, model=model, max_tokens=max_tokens, temperature=temperature,
                 allow_expand=True, max_tokens_cap=16384, timeout=480,
                 extra_body={"chat_template_kwargs": {"enable_thinking": False}})
    code = extract_code(reply["text"])
    prior_names = {_function_name(st["function_header"])
                   for st in problem["sub_steps"][:step_index] if _function_name(st["function_header"])}
    code = strip_prior_functions(code, prior_names)
    result = evaluate_accumulated(deps, prefix_codes, code, step)
    return reply, code, result


RESTART_HEADER = (
    "COHERENT RESTART. The chain of sub-steps up to here was kept, but everything after "
    "sub-step {j} has been discarded and is being rewritten from scratch, because "
    "sub-step {j} failed its hidden checks and every later sub-step had been written "
    "against that broken prefix. Write THIS sub-step fresh for the new prefix. Your own "
    "earlier attempt at this sub-step is summarised below (the hidden expected values are "
    "never shown); use it as evidence, not as code to patch."
)


def run_problem_restart(problem: dict, arm: str, rounds: int, model: str,
                        max_tokens: int, temperature: float) -> dict:
    """Compute-matched: (rounds-1) diagnostic rounds per sub-step, then one coherent
    restart of the suffix that follows the first failing sub-step.

    Total model calls stay within the same per-problem budget ``n_steps * rounds`` as the
    other arms, so the contrast against S3 is purely "3 diagnostic rounds per step" versus
    "2 diagnostic rounds per step + re-plan the poisoned suffix once".
    """
    deps = problem["required_dependencies"] or ""
    steps = problem["sub_steps"]
    n = len(steps)
    budget = n * rounds
    forward_rounds = max(1, rounds - 1)
    used = 0
    state: list[dict] = []

    def blank(step, base_prompt):
        return {"step_number": step["step_number"], "code": "", "passed": 0,
                "total": len(step["test_cases"]), "all_passed": False, "attempts": [],
                "rounds_used": 0, "base_prompt": base_prompt, "last_code": "",
                "last_result": None, "suffix_rechecks": 0, "extra_repairs": 0,
                "restarted": 0}

    for i, step in enumerate(steps):
        prefix = [st["code"] for st in state]
        base_prompt = build_step_prompt(problem, prefix, i, arm)
        st = blank(step, base_prompt)
        messages = [{"role": "system", "content": SYSTEM},
                    {"role": "user", "content": base_prompt}]
        for r in range(forward_rounds):
            if used >= budget:
                break
            try:
                reply, code, result = _attempt_step(problem, i, step, prefix, messages,
                                                    model, max_tokens, temperature, deps)
            except Exception as exc:
                st["attempts"].append({"round": r + 1, "error": f"{type(exc).__name__}: {exc}"})
                break
            used += 1
            st["rounds_used"] += 1
            st["attempts"].append({"round": r + 1, "code": code, "passed": result["passed"],
                                   "total": result["total"], "all_passed": result["all_passed"],
                                   "errors": result["errors"][:3],
                                   "failed": result.get("failed", [])[:3],
                                   "first_failure": str(result.get("first_failure", ""))[:600],
                                   "prompt_tokens": reply["prompt_tokens"],
                                   "completion_tokens": reply["completion_tokens"],
                                   "elapsed_s": reply["elapsed_s"]})
            st["last_code"], st["last_result"] = code, result
            if result["passed"] > st["passed"]:
                st["code"], st["passed"], st["all_passed"] = code, result["passed"], result["all_passed"]
            if st["all_passed"]:
                break
            messages = [{"role": "system", "content": SYSTEM},
                        {"role": "user", "content": base_prompt},
                        {"role": "assistant", "content": f"```python\n{code}\n```"},
                        {"role": "user", "content": arm_feedback(arm, step, result)}]
        state.append(st)

    first_fail = next((i for i, st in enumerate(state) if not st["all_passed"]), None)
    if first_fail is not None:
        for i in range(first_fail, n):
            if used >= budget:
                break
            step = steps[i]
            prefix = [state[k]["code"] for k in range(i)]
            prompt = build_step_prompt(problem, prefix, i, arm)
            st = state[i]
            evidence = ""
            if not st["all_passed"] and st["last_result"] is not None:
                evidence = (RESTART_HEADER.format(j=steps[first_fail]["step_number"]) + "\n"
                            + arm_feedback(arm, step, st["last_result"]))
            messages = [{"role": "system", "content": SYSTEM},
                        {"role": "user", "content": prompt + ("\n\n" + evidence if evidence else "")}]
            try:
                reply, code, result = _attempt_step(problem, i, step, prefix, messages,
                                                    model, max_tokens, temperature, deps)
            except Exception as exc:
                st["attempts"].append({"round": "restart",
                                       "error": f"{type(exc).__name__}: {exc}"})
                continue
            used += 1
            st["restarted"] += 1
            st["attempts"].append({"round": "restart", "code": code, "passed": result["passed"],
                                   "total": result["total"], "all_passed": result["all_passed"],
                                   "errors": result["errors"][:3],
                                   "failed": result.get("failed", [])[:3],
                                   "first_failure": str(result.get("first_failure", ""))[:600],
                                   "prompt_tokens": reply["prompt_tokens"],
                                   "completion_tokens": reply["completion_tokens"],
                                   "elapsed_s": reply["elapsed_s"]})
            if result["passed"] > st["passed"] or (result["all_passed"] and not st["all_passed"]):
                st["code"], st["passed"], st["all_passed"] = code, result["passed"], result["all_passed"]

    steps_passed = sum(1 for st in state if st["all_passed"])
    tests_passed = sum(st["passed"] for st in state)
    tests_total = sum(st["total"] for st in state)
    tried = [st["attempts"][0] for st in state if st["attempts"]]
    return {
        "problem_id": problem["problem_id"], "problem_name": problem["problem_name"], "arm": arm,
        "n_steps": n, "steps_passed": steps_passed,
        "step_pass_rate": steps_passed / n if n else 0.0,
        "test_pass_rate": tests_passed / tests_total if tests_total else 0.0,
        "problem_solved": steps_passed == n,
        "first_round_steps_passed": sum(1 for a in tried if a.get("all_passed")),
        "n_step_errors": sum(1 for st in state for a in st["attempts"] if "error" in a),
        "calls_used": used, "budget": budget,
        "first_fail_index": first_fail,
        "restarted_steps": sum(st["restarted"] for st in state),
        "steps": state,
    }


def run_problem_backtracking(problem: dict, arm: str, rounds: int, model: str,
                             max_tokens: int, temperature: float) -> dict:
    """EGAB with cascade-aware backtracking repair.

    Forward pass is identical to the other arms (up to `rounds` calls per sub-step).
    Because most sub-steps pass on round 1 the per-problem budget `n_steps * rounds`
    is usually far from exhausted; this arm spends the *leftover* budget repairing the
    earliest still-failing sub-step, and after each such repair re-evaluates the whole
    downstream suffix for free (no extra model calls). A wrong early sub-step otherwise
    cascades and sinks every later one, so backtracking is the cheapest lever available.
    """
    deps = problem["required_dependencies"] or ""
    steps = problem["sub_steps"]
    n = len(steps)
    state: list[dict] = []
    for i, step in enumerate(steps):
        prefix = [st["code"] for st in state]
        base_prompt = build_step_prompt(problem, prefix, i, arm)
        messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": base_prompt}]
        st = {"step_number": step["step_number"], "code": "", "passed": 0,
              "total": len(step["test_cases"]), "all_passed": False, "attempts": [],
              "rounds_used": 0, "base_prompt": base_prompt, "last_code": "",
              "last_result": None, "suffix_rechecks": 0, "extra_repairs": 0}
        for r in range(rounds):
            try:
                reply, code, result = _attempt_step(problem, i, step, prefix, messages,
                                                    model, max_tokens, temperature, deps)
            except Exception as exc:
                st["attempts"].append({"round": r + 1, "error": f"{type(exc).__name__}: {exc}"})
                break
            st["rounds_used"] += 1
            st["attempts"].append({"round": r + 1, "code": code, "passed": result["passed"],
                                   "total": result["total"], "all_passed": result["all_passed"],
                                   "errors": result["errors"][:3], "failed": result.get("failed", [])[:3],
                                   "first_failure": str(result.get("first_failure", ""))[:600],
                                   "prompt_tokens": reply["prompt_tokens"],
                                   "completion_tokens": reply["completion_tokens"],
                                   "elapsed_s": reply["elapsed_s"]})
            st["last_code"], st["last_result"] = code, result
            if result["passed"] > st["passed"]:
                st["code"], st["passed"], st["all_passed"] = code, result["passed"], result["all_passed"]
            if st["all_passed"]:
                break
            messages = [{"role": "system", "content": SYSTEM},
                        {"role": "user", "content": base_prompt},
                        {"role": "assistant", "content": f"```python\n{code}\n```"},
                        {"role": "user", "content": arm_feedback(arm, step, result)}]
        state.append(st)

    budget = n * rounds
    used = sum(st["rounds_used"] for st in state)
    while used < budget:
        cand = [i for i in range(n) if not state[i]["all_passed"] and state[i]["extra_repairs"] < 2]
        if not cand:
            break
        j = cand[0]
        st, step = state[j], steps[j]
        if st["last_result"] is None:
            st["extra_repairs"] += 1
            used += 1
            continue
        prefix = [state[k]["code"] for k in range(j)]
        repair_msg = arm_feedback(arm, step, st["last_result"])
        if arm in CASC_ARMS:
            repair_msg = downstream_impact(state, steps, j) + repair_msg
        messages = [{"role": "system", "content": SYSTEM},
                    {"role": "user", "content": st["base_prompt"]},
                    {"role": "assistant", "content": f"```python\n{st['last_code']}\n```"},
                    {"role": "user", "content": repair_msg}]
        try:
            reply, code, result = _attempt_step(problem, j, step, prefix, messages,
                                                model, max_tokens, temperature, deps)
        except Exception:
            st["extra_repairs"] += 1
            used += 1
            continue
        used += 1
        st["extra_repairs"] += 1
        st["attempts"].append({"round": f"back-{st['extra_repairs']}", "code": code,
                               "passed": result["passed"], "total": result["total"],
                               "all_passed": result["all_passed"], "errors": result["errors"][:3],
                               "failed": result.get("failed", [])[:3],
                               "first_failure": str(result.get("first_failure", ""))[:600],
                               "prompt_tokens": reply["prompt_tokens"],
                               "completion_tokens": reply["completion_tokens"],
                               "elapsed_s": reply["elapsed_s"]})
        st["last_code"], st["last_result"] = code, result
        if result["passed"] > st["passed"]:
            st["code"], st["passed"], st["all_passed"] = code, result["passed"], result["all_passed"]
            for k in range(j + 1, n):  # free suffix re-evaluation with the new prefix
                r2 = evaluate_accumulated(deps, [state[m]["code"] for m in range(k)],
                                          state[k]["code"], steps[k])
                if r2["passed"] != state[k]["passed"] or r2["all_passed"] != state[k]["all_passed"]:
                    state[k]["passed"], state[k]["all_passed"] = r2["passed"], r2["all_passed"]
                    state[k]["suffix_rechecks"] += 1

    steps_passed = sum(1 for st in state if st["all_passed"])
    tests_passed = sum(st["passed"] for st in state)
    tests_total = sum(st["total"] for st in state)
    return {
        "problem_id": problem["problem_id"], "problem_name": problem["problem_name"], "arm": arm,
        "n_steps": n, "steps_passed": steps_passed,
        "step_pass_rate": steps_passed / n if n else 0.0,
        "test_pass_rate": tests_passed / tests_total if tests_total else 0.0,
        "problem_solved": steps_passed == n,
        "first_round_steps_passed": sum(1 for st in state
                                        if st["attempts"] and st["attempts"][0].get("all_passed")),
        "n_step_errors": sum(1 for st in state for a in st["attempts"] if "error" in a),
        "calls_used": used, "budget": budget,
        "extra_repairs": sum(st["extra_repairs"] for st in state),
        "suffix_rechecks": sum(st["suffix_rechecks"] for st in state),
        "steps": state,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True, choices=list(ARMS))
    ap.add_argument("--outdir", default=str(OUTDIR))
    ap.add_argument("--seed", type=int, default=20261005)
    ap.add_argument("--limit", type=int, default=0, help="0 = all problems")
    ap.add_argument("--ids", default="", help="comma-separated problem ids")
    ap.add_argument("--split", default="dev", choices=["dev", "test"])
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--model", default="glm-flash")
    ap.add_argument("--max-tokens", type=int, default=4096)
    ap.add_argument("--temperature", type=float, default=0.6)
    ap.add_argument("--jobs", type=int, default=2)
    args = ap.parse_args()

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    problems = load_problems(args.split)
    ids = [x for x in args.ids.split(",") if x.strip()] or None
    chosen = select_problems(problems, args.limit or None, args.seed, ids)

    out_file = outdir / f"runs_{args.arm}.jsonl"
    done: set[str] = set()
    if out_file.exists():
        for line in out_file.open():
            try:
                done.add(str(json.loads(line)["problem_id"]))
            except Exception:
                pass
    todo = [p for p in chosen if str(p["problem_id"]) not in done]
    print(f"[{args.arm}] {len(todo)} problems to run ({len(done)} already done)", flush=True)

    handle = out_file.open("a")
    write_lock = threading.Lock()

    def work(problem: dict) -> dict | None:
        try:
            if args.arm in RESTART_ARMS:
                record = run_problem_restart(problem, args.arm, args.rounds, args.model,
                                             args.max_tokens, args.temperature)
            elif args.arm in BACK_ARMS:
                record = run_problem_backtracking(problem, args.arm, args.rounds, args.model,
                                                  args.max_tokens, args.temperature)
            else:
                record = run_problem(problem, args.arm, args.rounds, args.model,
                                     args.max_tokens, args.temperature)
        except Exception as exc:  # keep one bad problem from killing the arm
            print(f"[{args.arm}] p{problem['problem_id']} CRASHED: {type(exc).__name__}: {exc}",
                  flush=True)
            return None
        with write_lock:
            handle.write(json.dumps(record) + "\n")
            handle.flush()
        print(f"[{args.arm}] p{record['problem_id']:<3s} {record['problem_name'][:28]:<28s} "
              f"steps={record['steps_passed']}/{record['n_steps']} "
              f"tests={record['test_pass_rate']*100:.0f}% errs={record['n_step_errors']}"
              + (f" calls={record.get('calls_used')}/{record.get('budget')} "
                 f"back={record.get('extra_repairs')}" if args.arm in BACK_ARMS else ""),
              flush=True)
        return record

    try:
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            list(pool.map(work, todo))
    finally:
        handle.close()


if __name__ == "__main__":
    main()
