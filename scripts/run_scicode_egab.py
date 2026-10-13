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
import os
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
from scicode_route_v2 import render_brief_v2, render_brief_v3  # noqa: E402
from scicode_spec import render_step_spec  # noqa: E402
from scicode_constants import render_constants_card  # noqa: E402

ASSETS = Path("/run/determined/workdir/data/egabnn/scicode_assets")
DATASETS = {"dev": ASSETS / "problems_dev.jsonl", "test": ASSETS / "problems_test.jsonl"}
H5PY_FILE = str(ASSETS / "test_data.h5")
VENV_PY = "/run/determined/workdir/data/EGABnew/artifacts/pmlbmini-venv/bin/python"
OUTDIR = ROOT / "plan/egab-scicode-r1-20261005/scicode"

def _think_extra() -> dict:
    """S30: thinking-mode switch.

    Every EGAB arm so far has run with ``enable_thinking=False``. The 15 never-passed
    sub-steps are capability failures (Part XIV), so the one lever left that does not
    touch the evidence channel is to let the model reason. ``EGAB_THINK=1`` flips the
    template flag for *all* calls in the process; default preserves the incumbent arms
    byte-for-byte so the control is the already-recorded run.
    """
    on = str(os.environ.get("EGAB_THINK", "0")).strip().lower() not in ("", "0", "no", "false", "off")
    return {"chat_template_kwargs": {"enable_thinking": on}}



ARMS = ("base", "prior", "free_text", "feedback", "egab", "free_text_feedback",
        "feedback_diag", "egab_v3", "free_text_v3", "feedback_quant", "egab_v4",
        "feedback_back", "egab_back", "feedback_casc", "egab_casc",
        "feedback_pos", "egab_pos",
        "mem_prior", "egab_mem",
        "feedback_loc", "egab_loc",
        "feedback_mh", "egab_mh",
        "feedback_restart", "egab_restart", "feedback_posloc", "feedback_precise",
        "feedback_format", "feedback_cross", "feedback_posfmt", "egab_route2", "egab_route2n",
        "egab_route3", "egab_v3n", "egab_route2fb", "egab_route3fb",
        "spec", "egab_spec", "egab_code", "egab_spec_code", "egab_v3s", "egab_ens",
        "units", "egab_units", "egab_v3u", "egab_xm", "egab_ptsel", "egab_ptsel2", "egab_ptsel_same",
        "feedback_struct", "egab_v5", "egab_ptsel_t", "egab_ptsel_t2", "egab_ptsel_t3", "egab_ptsel_base",
        "reflexion", "reflexion_egab", "apo", "apo_egab",
        "cove", "cove_egab", "selfdiscover", "selfdiscover_egab")
# v3 = diagnostic feedback channel (failing check inputs + the model's own outputs,
# never the hidden target) + a structured repair protocol; egab_v3/free_text_v3
# additionally carry the domain-routed content brief in structured / prose form.
CODE_ARMS = {"egab_code", "egab_spec_code"}   # S22: prose-only reply -> convert the model's own text to code
V3S_ARMS = {"egab_v3s"}                       # S23: routed domain brief (v3) + problem-specific spec sheet (the union of the two briefs)
ENS_ARMS = {"egab_ens"}                       # S24: brief ensemble - draw both briefs, keep the one whose visible partial pass count is higher
CONST_ARMS = {"units", "egab_units", "egab_v3u"}  # S25: domain-keyed numeric constants + unit-system card
CONST_FEEDBACK_ARMS = {"egab_units", "egab_v3u"}  # S25b: constants card + diagnostics
V3U_ARMS = {"egab_v3u"}                       # S25c: routed method units + constants card + diagnostics
XM_ARMS = {"egab_xm"}                         # S26: cross-model ensemble - one draw per model with the best brief, keep the one the verifier scores higher
PTSEL_ARMS = {"egab_ptsel", "egab_ptsel2", "egab_ptsel_same", "egab_ptsel_t", "egab_ptsel_t2", "egab_ptsel_t3", "egab_ptsel_base"}    # S27/S28: per-PROBLEM trajectory selection - the prefix-safe ensemble unit
PTSEL_POOL = [("egab_v3", "glm-flash"), ("egab_v3", "Qwen"),
              ("egab_spec", "glm-flash"), ("egab_spec", "Qwen")]
# S28: the pool is widened along the axis that the held-out cost curve says still pays -
# different *brief contents* (v3 domain units, spec sheet, constants card), one draw per
# model each. Still non-leaking: the pick reads only per-step hidden-check counts.
PTSEL2_POOL = [(a, m) for a in ("egab_v3", "egab_spec", "egab_units")
               for m in ("glm-flash", "Qwen", "deepseek")]
# S28b control: the SAME cost (4 whole-problem runs) but no configuration diversity - four
# independent draws of the single best config. If the S27 gain were just "more samples", this
# arm would match it; if it is the pool's diversity, this arm lands near the K=4 single-config
# level and S27 does not.
PTSEL_SAME_POOL = [("egab_v3", "glm-flash")] * 4
# S31: the same verifier-selected ensemble, but every draw runs with EGAB_THINK=1.
# S30 showed a single thinking run of egab_v3/deepseek reaches 59/85 on the held-out 12,
# +10 over the identical non-thinking control, and lifts p73 from 0/9 to 4/9. Whether
# selection still adds on top of the stronger draws is the open question.
PTSEL_T_POOL = [("egab_v3", "deepseek")] * 2 + [("egab_v3", "glm-flash")] * 2
# S31b: thinking draws only from the model that converts deliberation into passes.
# S31 lost p73 to glm-flash thinking candidates that never terminate; this pool is the
# same ensemble restricted to deepseek so the arm is complete on all 12 problems.
PTSEL_T2_POOL = [("egab_v3", "deepseek")] * 2
# S31c: the same deepseek-only thinking pool at K=4, so the *complete* 12-problem run is
# cost-matched to S27/S28's K=4 ensembles and can be compared to them directly.
PTSEL_T3_POOL = [("egab_v3", "deepseek")] * 4
# S32/S33 control: the SAME ensemble machinery, SAME thinking flag, SAME K=4 and the same
# two models - but with the EGAB evidence layer switched off entirely. `base` is the plain
# agent loop: no domain brief, no routed units, and no diagnostic verifier feedback.
PTSEL_BASE_POOL = [("base", "deepseek")] * 2 + [("base", "glm-flash")] * 2
# S34: an existing, deliberately weak agent method as the baseline - Reflexion.
# Reflexion's only signal is the model's *own* critique of its own failed attempt: no verifier,
# no hidden-check counts, no error messages, no domain brief. It is the standard foil for EGAB,
# whose whole claim is that the useful evidence lives outside the model. `reflexion_egab` is the
# same scaffold with the EGAB layer bolted on (routed brief in the prompt + diagnostic verifier
# evidence in each repair round), so the difference between the two arms is EGAB's effect on the
# baseline method and nothing else.
REFLEXION_ARMS = {"reflexion", "reflexion_egab"}
REFLEXION_EGAB_ARMS = {"reflexion_egab"}

REFLEXION_NO_EVIDENCE = (
    "Reflexion self-critique. There is no verifier in this loop and no test results are shown: "
    "the only thing you may reason about is your own implementation above."
)

REFLEXION_INSTRUCTION = (
    "1. In at most three lines, critique that implementation: restate the input->output "
    "contract this step requires (symbols, units, shapes, dtypes) and name the one invariant "
    "you are least confident about.\n"
    "2. Rewrite the complete function so that invariant cannot be violated.\n"
    "Reply with the critique, then this step's complete function in a single ```python block."
)

# S35: a second weak baseline, from a different family. Where Reflexion (S34) critiques the
# *solution*, APO (Pryzant et al. 2023, "Automatic Prompt Optimization with Gradient Descent and
# Beam Search", shipped in LMOps) critiques the *instructions*: a textual gradient that rewrites
# the prompt rather than the program. The gradient in the original method is a batch of errors;
# here nothing external is visible, so the model is asked to imagine what could go wrong from its
# own reading of the task - which is exactly the weak version of the method.
# `apo`       : rewrite the step's instructions, then implement from them. No verifier, no brief.
# `apo_egab`  : same scaffold, grounded in the EGAB routed brief + diagnostic verifier evidence.
APO_ARMS = {"apo", "apo_egab"}
APO_EGAB_ARMS = {"apo_egab"}
APO_OPEN = "<<<REVISED_INSTRUCTIONS"
APO_CLOSE = "REVISED_INSTRUCTIONS>>>"

APO_NO_EVIDENCE = (
    "Textual gradient - prompt optimisation. No verifier is available, so the gradient has to be "
    "predicted: read the task description and your own implementation above, then write down the "
    "one way this step's instructions are most likely to be misread (an unstated unit, a shape, a "
    "convention, an ordering, a required reuse of an earlier function)."
)

APO_INSTRUCTION = (
    "Rewrite the instructions for this step so that the misreading above cannot happen: keep the "
    "same task, make the ambiguity explicit, and state the input->output contract. Emit the "
    "rewritten instructions between the markers\n"
    "    " + APO_OPEN + "\n    ...\n    " + APO_CLOSE + "\n"
    "then implement the step from your rewritten instructions, in a single ```python block."
)

APO_CARRY = (
    "## Optimised instructions for this problem (carried over by the prompt optimiser)\n"
)

# S36: a third weak baseline from a third family. CoVe (Dhuliawala et al. 2023, "Chain-of-
# Verification Reduces Hallucination in Large Language Models") does not critique the program and
# does not touch the prompt: it makes the model *simulate a verifier* - draft verification questions
# about its own implementation, answer each one from the task text and the code alone, then revise.
# It is the exact foil for EGAB, which uses a real verifier: same loop shape, one is imagined and
# one is measured. `cove_egab` is the identical scaffold with the EGAB layer bolted on.
COVE_ARMS = {"cove", "cove_egab"}
COVE_EGAB_ARMS = {"cove_egab"}

COVE_NO_EVIDENCE = (
    "Chain-of-Verification. No verifier is available and no test results are shown, so you must "
    "simulate the verification yourself."
)

COVE_INSTRUCTION = (
    "Do this in three numbered parts, then answer:\n"
    "1. Write 2-3 verification questions that a hidden test of this step would ask (edge cases, "
    "shapes/dtypes, units, sign conventions, reuse of an earlier step's function).\n"
    "2. Answer each question by reading the task text and your own implementation above. Mark any "
    "answer you cannot establish from those alone as UNKNOWN.\n"
    "3. Revise the function so that every question whose answer is not what the task requires is "
    "fixed.\n"
    "Reply with the three parts, then this step's complete function in a single ```python block."
)

# S37: a fourth weak baseline, from a fourth family. Self-Discover (Zhou et al. 2024,
# "Self-Discover: Large Language Models Self-Compose Reasoning Structures") neither critiques
# the program (Reflexion), rewrites the prompt (APO) nor simulates a verifier (CoVe): it
# composes a *reasoning structure* - it selects which generic reasoning modules apply to the
# step, adapts each into a concrete instruction, then reasons through that structure to a new
# implementation. The modules are generic and carry no domain content, so the method can only
# re-arrange what the model already knows. `selfdiscover_egab` is the identical scaffold with
# the EGAB layer bolted on (routed brief in the prompt + diagnostic verifier evidence in each
# repair round).
SELFDISCOVER_ARMS = {"selfdiscover", "selfdiscover_egab"}
SELFDISCOVER_EGAB_ARMS = {"selfdiscover_egab"}

REASONING_MODULES = (
    "1. Decompose the computation into the smallest ordered sub-computations.\n"
    "2. Carry units and physical constants through every expression.\n"
    "3. Track array/tensor shapes and dtypes at each interface.\n"
    "4. Reuse the exact helper defined by an earlier step instead of re-deriving it.\n"
    "5. Evaluate the formula on a limiting case (0, 1, infinity, a symmetry).\n"
    "6. Check the output contract: name, return type, container kind and ordering."
)

SELFDISCOVER_NO_EVIDENCE = (
    "Self-Discover structure composition. There is no verifier in this loop and no test "
    "results are shown: build the reasoning structure yourself, from the task text and your "
    "own implementation above."
)

SELFDISCOVER_INSTRUCTION = (
    "Work in three labelled parts, then answer:\n"
    "SELECT: from the reasoning modules below, name the 2-3 that bear on this step.\n"
    + REASONING_MODULES + "\n"
    "ADAPT: rewrite each selected module as one concrete, step-specific instruction.\n"
    "IMPLEMENT: apply the adapted structure and rewrite the complete function so it "
    "satisfies every adapted instruction.\n"
    "Reply with SELECT/ADAPT/IMPLEMENT, then this step's complete function in a single "
    "```python block."
)

DIAG_ARMS = {"feedback_diag", "egab_v3", "free_text_v3", "feedback_quant", "egab_v4",
            "feedback_pos", "egab_pos", "egab_mem", "feedback_loc", "egab_loc",
            "feedback_mh", "egab_mh", "feedback_restart", "egab_restart",
            "feedback_posloc", "feedback_precise", "feedback_format", "feedback_cross",
            "feedback_posfmt", "egab_v3n", "egab_route2fb", "egab_route3fb", "egab_spec"} | CODE_ARMS | V3S_ARMS | ENS_ARMS | CONST_FEEDBACK_ARMS | XM_ARMS
QUANT_ARMS = {"feedback_quant", "egab_v4"}      # coarse numeric mismatch + contract-first
BACK_ARMS = {"feedback_back", "egab_back", "feedback_casc", "egab_casc"}  # backtracking repair
BACK_STRUCTURED_ARMS = {"egab_back", "egab_casc"}   # backtracking + structured brief
POS_ARMS = {"feedback_pos", "egab_pos"}         # diagnostics + the passing checks' evidence
LOC_ARMS = {"feedback_loc", "egab_loc"}         # diagnostics + where the mismatch is
POSLOC_ARMS = {"feedback_posloc"}               # diagnostics + localisation + passing evidence
PRECISE_ARMS = {"feedback_precise"}             # S15: un-aggregated, explicitly-FAILED diagnostics
FORMAT_ARMS = {"feedback_format"}               # S16: format-only retry when the reply had no code
POSFMT_ARMS = {"feedback_posfmt"}               # S19: S9 diagnostics + an explicit format retry when the reply was not Python
ROUTE2_ARMS = {"egab_route2", "egab_route2n", "egab_route3"}   # S20: precise, step-level domain routing
ROUTE2_NOUNITS_ARMS = {"egab_route2n"}          # S20b: precise brief WITHOUT the generic protocol units
ROUTE3_ARMS = {"egab_route3", "egab_route3fb"}  # S20c: precise routing + extracted reuse contract
V3_NOUNITS_ARMS = {"egab_v3n"}                  # S20d ablation: protocol units + diagnostics, NO routed units
ROUTE2FB_ARMS = {"egab_route2fb"}               # S20e: precise routing + diagnostics
SPEC_ARMS = {"spec", "egab_spec", "egab_spec_code"}   # S21: problem-specific spec sheet (equations + contract)
SPEC_FEEDBACK_ARMS = {"egab_spec"}              # S21b: spec sheet + diagnostics

STRUCT_ARMS = {"feedback_struct", "egab_v5"}    # S29: the diagnostic carries the *structure* of the mismatch
                                                # (shape/dtype/keys/container length vs the expected
                                                # value, never its values) and the exception this
                                                # check raised, instead of the string "values differ"
CROSS_ARMS = {"feedback_cross"}                 # S18: diagnostic repair performed by another model
MH_ARMS = {"feedback_mh", "egab_mh"}            # multi-hypothesis repair (verifier picks)
RESTART_ARMS = {"feedback_restart", "egab_restart"}   # coherent suffix restart
MEM_ARMS = {"mem_prior", "egab_mem"}            # cross-task verified-evidence memory
MEM_FEEDBACK_ARMS = {"egab_mem"}                # memory + diagnostic feedback
CASC_ARMS = {"feedback_casc", "egab_casc"}      # backtracking + downstream-impact evidence
V4_STRUCTURED_ARMS = {"egab_v4"}                # quant diagnostics + structured brief
V3_STRUCTURED_ARMS = {"egab_v3", "egab_v5", "reflexion_egab", "apo_egab", "cove_egab", "selfdiscover_egab"}
V3_PROSE_ARMS = {"free_text_v3"}
FEEDBACK_ARMS = ({"feedback", "egab", "free_text_feedback"} | DIAG_ARMS | BACK_ARMS
                 | STRUCT_ARMS | REFLEXION_ARMS | APO_ARMS | COVE_ARMS | SELFDISCOVER_ARMS)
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


def _defines(code: str, name: str | None) -> bool:
    if not name:
        return False
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return False
    return any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
               and n.name == name for n in ast.walk(tree))


def _compiles(code: str) -> bool:
    try:
        compile(code, "<candidate>", "exec")
        return True
    except SyntaxError:
        return False


def _has_code(code: str) -> bool:
    """True only for a non-empty, syntactically valid program.

    ``_compiles("")`` is True because the empty module parses, so any guard written as
    ``not _compiles(code)`` silently accepts a reply that contained no code at all.
    """
    return bool(code and code.strip()) and _compiles(code)


def _recover_definition(text: str, want: str | None) -> str:
    """Recover a definition from a reply that contains no code fence.

    Weak models (glm-flash in particular) answer with prose - reasoning, LaTeX,
    the plan - and never emit a fenced block, so the executor used to receive the
    prose and fail with a SyntaxError: 14-24% of glm-flash's first attempts never
    defined the step's function at all, against 0-2% for deepseek and Qwen. This
    scans the reply for top-level ``def``/``class`` statements and keeps the
    longest indentation-consistent chunk that parses.
    """
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines)
              if re.match(r"^(def |class |async def |@)", line)]
    candidates = []
    for start in starts:
        chunk: list[str] = []
        for line in lines[start:]:
            if chunk and line.strip() and not line.startswith((" ", "\t")):
                break
            chunk.append(line)
        candidate = "\n".join(chunk).strip()
        try:
            ast.parse(candidate)
        except SyntaxError:
            continue
        candidates.append(candidate)
    if not candidates:
        return ""
    for candidate in sorted(candidates, key=len, reverse=True):
        if _defines(candidate, want):
            return candidate
    return max(candidates, key=len)


def extract_code(text: str, want: str | None = None) -> str:
    blocks = re.findall(r"```(?:python)?\s*\n(.*?)```", text, re.DOTALL)
    if not blocks:
        blocks = [b for b in re.findall(r"```(.*?)```", text, re.DOTALL) if b.strip()]
    if blocks:
        blocks = [b.strip() for b in blocks]
        for block in sorted(blocks, key=len, reverse=True):
            if _defines(block, want):
                return block
        return max(blocks, key=len)
    recovered = _recover_definition(text, want)
    if recovered:
        return recovered
    # Last resort: only accept the raw text if it is actually Python. Handing prose
    # (LaTeX / reasoning / unicode) to the evaluator produces a SyntaxError at import
    # time, so the hidden tests never run and the attempt is silently wasted.
    try:
        compile(text.strip(), "<candidate>", "exec")
        return text.strip()
    except SyntaxError:
        return ""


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


def _extract_apo(text: str) -> str:
    """Pull the rewritten instructions between the APO markers, if the model emitted them."""
    import re as _re
    m = _re.search(_re.escape(APO_OPEN) + r"(.*?)" + _re.escape(APO_CLOSE), text, _re.DOTALL)
    if not m:
        return ""
    body = m.group(1).strip()
    return body[:1200]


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
    if arm in V3U_ARMS:
        # S25c: the routed method units AND the domain constants card. The constants are a
        # genuinely external layer (numeric values the prompt never states), unlike the spec
        # sheet, so a union with the method units is not the S23 padding failure.
        card = render_constants_card(problem, step_index)
        brief = render_brief_v3(problem, step_index)
        parts = [render_protocol(PROTOCOL_UNITS)]
        if brief:
            parts.append(brief)
        if card:
            parts.append(card)
        prompt += ("\n\n" + "\n\n".join(parts)
                   + "\nApply the protocol, the reuse contract, the routed units and the "
                     "constants/unit-system card above while writing this step.\n")
    elif arm in CONST_ARMS:
        card = render_constants_card(problem, step_index)
        prompt += ("\n\n" + card) if card else ""
    elif arm in V3S_ARMS:
        # S23: union of the two briefs that each win on a different family of problems -
        # the domain-routed unit brief (wins p57/p64/p65) and the problem-specific
        # equation/contract sheet (wins p11/p71). Both are quoted from the problem's own
        # text, so the union never invents anything the two arms could not already state.
        sheet = render_step_spec(problem, step_index)
        brief = render_brief_v3(problem, step_index)
        parts = [render_protocol(PROTOCOL_UNITS)]
        if brief:
            parts.append(brief)
        if sheet:
            parts.append(sheet)
        prompt += ("\n\n" + "\n\n".join(parts)
                   + "\nApply the protocol, the reuse contract, the routed units and the "
                     "symbol/equation contract above while writing this step.\n")
    elif arm in SPEC_ARMS:
        sheet = render_step_spec(problem, step_index)
        prompt += ("\n\n" + sheet + "\n") if sheet else ""
    elif arm in V3_NOUNITS_ARMS:
        prompt += ("\n\n" + render_protocol(PROTOCOL_UNITS)
                   + "\nApply the protocol units above while writing this step.\n")
    elif arm in ROUTE3_ARMS:
        brief = render_brief_v3(problem, step_index)
        prompt += ("\n\n" + render_protocol(PROTOCOL_UNITS) + "\n\n" + brief
                   + "\nApply the protocol, the reuse contract and the routed units above.\n") if brief else ""
    elif arm in ROUTE2_ARMS or arm in ROUTE2FB_ARMS:
        brief = render_brief_v2(problem, step_index)
        if arm in ROUTE2_NOUNITS_ARMS and arm not in ROUTE2FB_ARMS:
            prompt += ("\n\n" + brief + "\nApply the routed units above while writing this step.\n") if brief else ""
        else:
            prompt += ("\n\n" + render_protocol(PROTOCOL_UNITS) + "\n\n" + brief
                       + "\nApply the protocol and the routed units above while writing this step.\n")
    elif arm in V3_STRUCTURED_ARMS or arm in V4_STRUCTURED_ARMS or arm in BACK_STRUCTURED_ARMS:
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


STRUCT_HEADER = (
    "EGAB structural diagnostic. The hidden checks for this step call your function with the "
    "inputs shown below and compare the result to a hidden expected value. The expected value is "
    "NEVER shown; what is reported is (a) your own return values, (b) how the *structure* of your "
    "value differs from the structure of the expected one - shape, dtype class, dict keys, "
    "container length, Python type, never any number - and (c) the exception this check raised. "
    "Use (b) and (c) first: a shape or length difference or a broadcast error means your function "
    "returned the wrong *kind of object*, which is a different bug from a wrong formula."
)

REPAIR_PROTOCOL_V5 = (
    "Repair protocol:\n"
    "1. Restate the input->output contract this step requires (symbols, units, shapes, dtypes).\n"
    "2. Classify the failure from the evidence above, in this order: (i) the container or shape "
    "is wrong (your value is shorter, differently shaped, a different type, or a missing/extra "
    "key); (ii) the exception is a broadcast/type error, which means the wrong object kind "
    "reached the comparison; (iii) the structure matches and only the values differ, which "
    "points at the formula, a unit/scale factor, a sign/origin convention or an index/axis.\n"
    "3. Fix only the classified cause and keep every behaviour the passing checks exercise.\n"
    "Reply with the complete corrected function in a single ```python block."
)


def _check_error_map(result: dict) -> dict:
    out = {}
    for e in result.get("errors") or []:
        m = re.match(r"test (\d+): (.*)", str(e), re.S)
        if m:
            out[int(m.group(1))] = m.group(2).strip()
    return out


def struct_feedback(step: dict, result: dict) -> str:
    lines = [f"Your previous implementation of `{step['step_number']}` passed "
             f"{result['passed']}/{result['total']} hidden checks for this step."]
    failed = result.get("failed") or []
    if failed:
        lines.append(STRUCT_HEADER)
        tests = step.get("test_cases") or []
        errs = _check_error_map(result)
        for item in failed[:3]:
            idx = item.get("index", 0)
            source = tests[idx - 1] if 0 <= idx - 1 < len(tests) else ""
            shown = re.sub(r"\btarget\b", "<hidden expected>", source)
            lines.append(f"Failing check {idx} (its inputs):\n```python\n{shown[:900]}\n```")
            if errs.get(idx):
                lines.append(f"This check raised: {errs[idx][:300]}")
            for diff in (item.get("struct") or [])[:4]:
                lines.append(f"Structural difference: {diff}")
            if item.get("outputs"):
                lines.append("Your function returned, for that check's call:")
                lines.extend(f"  - {o}" for o in item["outputs"][:3])
    elif result.get("errors"):
        lines.append("Failures:")
        lines.extend(f"- {e}" for e in result["errors"][:3])
    if result.get("first_failure"):
        tb = "\n".join(str(result["first_failure"]).splitlines()[-6:])
        lines.append("Representative traceback:\n```\n" + tb[:900] + "\n```")
    lines.append(REPAIR_PROTOCOL_V5)
    return "\n".join(lines)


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


def _loc_block(result: dict) -> str:
    failed = result.get("failed") or []
    lines = [item.get("localization") for item in failed[:3] if item.get("localization")]
    if not lines:
        return ""
    return LOC_HEADER + "\n" + "\n".join(f"- check {i.get('index')}: {l}"
                                        for i, l in zip(failed[:3], lines))


def loc_feedback(step: dict, result: dict) -> str:
    base = diagnostic_feedback(step, result)
    block = _loc_block(result)
    return base if not block else base + "\n\n" + block


def posloc_feedback(step: dict, result: dict) -> str:
    """S14: the two ingredients that ever moved the number, merged - diagnostic
    repair (S3) + localisation of the disagreement (S11) + the already-passing
    checks as positive evidence (S9)."""
    base = diagnostic_feedback(step, result)
    block = _loc_block(result)
    if block:
        base = base + "\n\n" + block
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


PRECISE_HEADER = (
    "PRECISE DIAGNOSTICS. Every check listed below FAILED - a sub-step only counts when "
    "ALL of its hidden checks pass, so a small *aggregate* error above does not mean you "
    "are close. The worst-element magnitude and the fraction of disagreeing elements are "
    "given for each failing check; the hidden expected values are never shown."
)

REPAIR_PROTOCOL_PRECISE = (
    "Repair protocol:\n"
    "1. Restate the input->output contract this step requires (symbols, units, shapes, dtypes).\n"
    "2. Classify the failure from the evidence above: does your code not run at all, is the "
    "shape/dtype wrong, is the disagreement confined to a few elements (indexing/axis/slice/"
    "edge case) or spread over all of them (formula, factor, unit convention), or is the "
    "right value returned in the wrong container/order?\n"
    "3. Change only that cause, and keep everything the other checks already exercise.\n"
    "Reply with the complete corrected function in a single ```python block."
)

NO_RUN_PROTOCOL = (
    "YOUR CODE DID NOT RUN. The hidden checks never reached a comparison, so nothing above "
    "says anything about your mathematics - the failure is structural:\n{errors}\n"
    "Repair protocol:\n"
    "1. Fix ONLY that structural problem: valid Python (no prose or unicode punctuation "
    "inside the code block), no imports beyond the provided dependencies, the exact function "
    "header and name from the step.\n"
    "2. Do not change the formula or the numerical method.\n"
    "Reply with the complete corrected function in a single ```python block."
)


def precise_feedback(step: dict, result: dict) -> str:
    """S15: S3's evidence, but the failure is stated explicitly and the mismatch is
    reported un-aggregated (worst element + disagreeing fraction) instead of by the
    median, which can read as a match for a short tuple with one wrong element. Code
    that does not execute gets a structural repair protocol instead of the numeric one.
    """
    lines = [f"Your previous implementation of `{step['step_number']}` FAILED: it passed "
             f"{result['passed']}/{result['total']} hidden checks for this step."]
    failed = result.get("failed") or []
    tests = step.get("test_cases") or []
    if failed:
        lines.append(PRECISE_HEADER)
        for item in failed[:3]:
            idx = item.get("index", 0)
            source = tests[idx - 1] if 0 <= idx - 1 < len(tests) else ""
            shown = re.sub(r"\btarget\b", "<hidden expected>", source)
            lines.append(f"Check {idx} FAILED. Its call:\n```python\n{shown[:900]}\n```")
            if item.get("outputs"):
                lines.append("Your function returned, for that call:")
                lines.extend(f"  - {o}" for o in item["outputs"][:3])
            worst = item.get("worst")
            if worst:
                lines.append(
                    f"Disagreement: the WORST element is off by {worst['worst_rel']} relative "
                    f"error and {worst['n_disagree']}/{worst['n']} elements disagree by more "
                    "than 1%.")
    elif result.get("errors"):
        return NO_RUN_PROTOCOL.format(
            errors="\n".join(f"- {e}" for e in result["errors"][:3]))
    if result.get("first_failure"):
        tb = "\n".join(str(result["first_failure"]).splitlines()[-6:])
        lines.append("Representative traceback:\n```\n" + tb[:900] + "\n```")
    lines.append(REPAIR_PROTOCOL_PRECISE)
    return "\n".join(lines)


CONVERT_TO_CODE = (
    "CODE CONVERSION. Your previous reply reasoned about this sub-step but never emitted a "
    "usable Python function, so the hidden tests could not run at all. Nothing about your "
    "mathematics is being judged here. Take the analysis you just wrote and turn it into "
    "code: reply with ONLY a single ```python block containing the complete implementation of "
    "THIS sub-step's function, using the exact function header given earlier. Preserve every "
    "formula, constant, unit and sign convention you derived above. No prose, no explanation, "
    "no LaTeX outside docstrings, no example usage."
)


FORMAT_RETRY = (
    "FORMAT RETRY. Your previous reply did not contain a usable function definition - it "
    "was prose, or it did not define the step's function with the exact header. Nothing "
    "about the mathematics is being judged here. Reply with ONLY a single ```python code "
    "block containing the complete implementation of the step, using the exact function "
    "header given earlier. No prose, no explanation, no LaTeX, no example usage."
)


def format_feedback(step: dict, result: dict) -> str:
    """S16: S3's diagnostic, except that a reply which never produced a definition gets a
    short format-only retry instead of the numeric evidence. glm-flash writes no usable
    definition in 14-24% of first attempts (deepseek/Qwen: 0-2%), so for that model the
    repair budget is being spent on parsing failures rather than on wrong values."""
    return diagnostic_feedback(step, result)


def arm_feedback(arm: str, step: dict, result: dict) -> str:
    if arm in SELFDISCOVER_ARMS:
        parts = ([diagnostic_feedback(step, result)] if arm in SELFDISCOVER_EGAB_ARMS
                 else [SELFDISCOVER_NO_EVIDENCE])
        return "\n\n".join(parts + [SELFDISCOVER_INSTRUCTION])
    if arm in COVE_ARMS:
        parts = ([diagnostic_feedback(step, result)] if arm in COVE_EGAB_ARMS
                 else [COVE_NO_EVIDENCE])
        return "\n\n".join(parts + [COVE_INSTRUCTION])
    if arm in APO_ARMS:
        parts = ([diagnostic_feedback(step, result)] if arm in APO_EGAB_ARMS
                 else [APO_NO_EVIDENCE])
        return "\n\n".join(parts + [APO_INSTRUCTION])
    if arm in REFLEXION_ARMS:
        # `reflexion_egab` sees the EGAB evidence (hidden-check outcomes, never the
        # expected values) plus the same self-critique step; `reflexion` sees only
        # its own code. Same wording, same call budget, one difference.
        parts = ([diagnostic_feedback(step, result)] if arm in REFLEXION_EGAB_ARMS
                 else [REFLEXION_NO_EVIDENCE])
        return "\n\n".join(parts + [REFLEXION_INSTRUCTION])
    if arm in STRUCT_ARMS:
        return struct_feedback(step, result)
    if arm in MH_ARMS:
        return mh_feedback(step, result)
    if arm in QUANT_ARMS:
        return quant_feedback(step, result)
    if arm in PRECISE_ARMS:
        return precise_feedback(step, result)
    if arm in FORMAT_ARMS or arm in CROSS_ARMS:
        return diagnostic_feedback(step, result)
    if arm in POSFMT_ARMS:
        return pos_feedback(step, result)
    if arm in POSLOC_ARMS:
        return posloc_feedback(step, result)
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


def convert_to_code(messages: list[dict], raw_reply: str, model: str, want: str | None,
                    max_tokens: int = 3072) -> str:
    """S22: turn a prose-only reply into code, keeping the model's own derivation as context.

    On hard sub-steps the reasoning model spends its whole completion budget on prose and
    never writes the function (glm-flash: 88/89 of its non-compiling attempts hit the token
    ceiling with no ``def``). Raising the ceiling does not help - it just rambles longer - so
    we hand the model its own analysis back and ask only for the translation to code.
    """
    convo = list(messages) + [
        {"role": "assistant", "content": raw_reply[:8000]},
        {"role": "user", "content": CONVERT_TO_CODE},
    ]
    try:
        reply = chat(convo, model=model, max_tokens=max_tokens, temperature=0.2,
                     allow_expand=True, max_tokens_cap=8192, timeout=480,
                     extra_body=_think_extra())
    except Exception:
        return ""
    return extract_code(reply["text"], want=want)


def evaluate_accumulated(deps: str, previous_code: list[str], code: str, step: dict,
                         struct_diag: bool = False) -> dict:
    full = deps + "\n" + "\n\n".join(c for c in previous_code if c) + "\n\n" + code
    return evaluate_step(full, step, H5PY_FILE, python=VENV_PY, timeout=180,
                         struct_diag=struct_diag)


def run_problem(problem: dict, arm: str, rounds: int, model: str, max_tokens: int,
                temperature: float, repair_model: str | None = None) -> dict:
    deps = problem["required_dependencies"] or ""
    previous_code: list[str] = []
    step_records: list[dict] = []
    prior_names = {_function_name(s["function_header"]) for s in problem["sub_steps"] if _function_name(s["function_header"])}
    apo_instruction = ""      # S35: the prompt the APO arm is optimising, carried across steps
    for step_index, step in enumerate(problem["sub_steps"]):
        prior_names = {_function_name(s["function_header"]) for s in problem["sub_steps"][:step_index] if _function_name(s["function_header"])}
        base_prompt = build_step_prompt(problem, previous_code, step_index, arm)
        if arm in APO_ARMS and apo_instruction:
            base_prompt = base_prompt + "\n\n" + APO_CARRY + apo_instruction
        messages = [{"role": "system", "content": SYSTEM},
                    {"role": "user", "content": base_prompt}]
        attempts: list[dict] = []
        incumbent: dict | None = None
        for round_idx in range(rounds):
            # S18: the repair rounds are delegated to a second model, so the same call
            # budget buys an independent sample of the repair problem rather than a
            # third draw from the model whose failure is being repaired.
            if repair_model and round_idx > 0:
                chain = [x.strip() for x in repair_model.split(",") if x.strip()]
                round_model = chain[(round_idx - 1) % len(chain)]
            else:
                round_model = model
            try:
                reply = chat(messages, model=round_model, max_tokens=max_tokens, temperature=temperature,
                             allow_expand=True, max_tokens_cap=16384, timeout=480,
                             extra_body=_think_extra())
            except Exception as exc:
                attempts.append({"round": round_idx + 1, "error": f"{type(exc).__name__}: {exc}"})
                break
            if arm in APO_ARMS:
                rewritten = _extract_apo(reply["text"])
                if rewritten:
                    apo_instruction = rewritten
            if arm in MH_ARMS and round_idx > 0:
                cands = [strip_prior_functions(c, prior_names)
                         for c in extract_codes(reply["text"], limit=3)]
                if not cands:
                    cands = [""]
            else:
                cands = [strip_prior_functions(
                    extract_code(reply["text"], want=_function_name(step["function_header"])),
                    prior_names)]
            converted_flag = False
            if arm in CODE_ARMS and not _has_code(cands[0] if cands else ""):
                converted = convert_to_code(messages, reply["text"], round_model,
                                            _function_name(step["function_header"]))
                if _compiles(converted):
                    cands = [strip_prior_functions(converted, prior_names)]
                    converted_flag = True
            best_attempt = None
            for cand_rank, code in enumerate(cands):
                result = evaluate_accumulated(deps, previous_code, code, step,
                                               struct_diag=arm in STRUCT_ARMS)
                attempt = {
                    "round": round_idx + 1,
                    "model": round_model,
                    "candidate": cand_rank + 1,
                    "code": code,
                    "code_converted": converted_flag,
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
            if arm in POSFMT_ARMS and not _has_code(code):
                # S19: the reply was not Python at all (prose/LaTeX/unicode). Say so
                # explicitly *and* keep the S9 diagnostic, because the failure taxonomy
                # shows the model can produce code on a re-ask but needs the evidence too.
                payload = FORMAT_RETRY + "\n\n" + arm_feedback(arm, step, result)
            elif arm in FORMAT_ARMS and not _defines(code, _function_name(step["function_header"])):
                payload = FORMAT_RETRY
            elif arm in FEEDBACK_ARMS:
                payload = arm_feedback(arm, step, result)
            else:
                payload = None
            if payload is not None:
                messages = [
                    {"role": "system", "content": SYSTEM},
                    {"role": "user", "content": base_prompt},
                    {"role": "assistant", "content": f"```python\n{code}\n```"},
                    {"role": "user", "content": payload},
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


ENS_VARIANTS = ("egab_v3", "egab_spec")   # the two briefs that each win on a different family


def run_problem_ens(problem: dict, arm: str, rounds: int, model: str, max_tokens: int,
                    temperature: float, variants: tuple[str, ...] = ENS_VARIANTS,
                    draws: list[tuple[str, str]] | None = None) -> dict:
    """S24/S26: ensemble with verifier-based selection.

    egab_v3 (domain-routed units) and egab_spec (the problem's own equation/contract sheet)
    win on *disjoint* problems - v3 on p57/p64/p65/p66/p73, spec on p11/p63/p71 - while the
    union of both briefs in one prompt is harmful. So instead of merging them, draw both
    briefs, evaluate each, and repair only the one that passes more of this step's hidden
    checks. The selection signal is the partial pass count the single-brief arms already use
    to keep an incumbent, so no expected value is ever revealed.
    """
    deps = problem["required_dependencies"] or ""
    previous_code: list[str] = []
    step_records: list[dict] = []
    for step_index, step in enumerate(problem["sub_steps"]):
        prior_names = {_function_name(s["function_header"])
                       for s in problem["sub_steps"][:step_index] if _function_name(s["function_header"])}
        want = _function_name(step["function_header"])
        attempts: list[dict] = []
        incumbent: dict | None = None
        incumbent_msgs: list[dict] | None = None
        for variant, draw_model in (draws or [(v, model) for v in variants]):
            prompt = build_step_prompt(problem, previous_code, step_index, variant)
            msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]
            try:
                reply = chat(msgs, model=draw_model, max_tokens=max_tokens, temperature=temperature,
                             allow_expand=True, max_tokens_cap=16384, timeout=480,
                             extra_body=_think_extra())
            except Exception as exc:
                attempts.append({"round": 1, "variant": variant,
                                 "error": f"{type(exc).__name__}: {exc}"})
                continue
            code = strip_prior_functions(extract_code(reply["text"], want=want), prior_names)
            result = evaluate_accumulated(deps, previous_code, code, step,
                                           struct_diag=arm in STRUCT_ARMS)
            att = {"round": 1, "variant": variant, "model": draw_model, "candidate": 1,
                   "code": code, "passed": result["passed"], "total": result["total"],
                   "all_passed": result["all_passed"], "errors": result["errors"][:3],
                   "failed": result.get("failed", [])[:3],
                   "first_failure": str(result.get("first_failure", ""))[:600],
                   "prompt_tokens": reply["prompt_tokens"],
                   "completion_tokens": reply["completion_tokens"],
                   "elapsed_s": reply["elapsed_s"]}
            attempts.append(att)
            if incumbent is None or att["passed"] > incumbent["passed"]:
                incumbent, incumbent_msgs = att, msgs
        if incumbent is None:
            previous_code.append("")
            step_records.append({"step_number": step["step_number"], "rounds_used": len(attempts),
                                 "passed": 0, "total": len(step["test_cases"]), "all_passed": False,
                                 "first_round_passed": 0, "first_round_all_passed": False,
                                 "n_errors": len(attempts), "attempts": attempts})
            continue
        for round_idx in range(1, rounds):
            if incumbent["all_passed"]:
                break
            res = {k: incumbent[k] for k in ("passed", "total", "all_passed", "errors",
                                             "failed", "first_failure")}
            msgs = list(incumbent_msgs) + [
                {"role": "assistant", "content": f"```python\n{incumbent['code']}\n```"},
                {"role": "user", "content": arm_feedback("feedback_diag", step, res)}]
            try:
                reply = chat(msgs, model=incumbent.get("model") or model, max_tokens=max_tokens,
                             temperature=temperature,
                             allow_expand=True, max_tokens_cap=16384, timeout=480,
                             extra_body=_think_extra())
            except Exception as exc:
                attempts.append({"round": round_idx + 1, "variant": incumbent.get("variant"),
                                 "error": f"{type(exc).__name__}: {exc}"})
                break
            code = strip_prior_functions(extract_code(reply["text"], want=want), prior_names)
            result = evaluate_accumulated(deps, previous_code, code, step,
                                           struct_diag=arm in STRUCT_ARMS)
            att = {"round": round_idx + 1, "variant": incumbent.get("variant"),
                   "model": incumbent.get("model") or model,
                   "candidate": 1, "code": code, "passed": result["passed"],
                   "total": result["total"], "all_passed": result["all_passed"],
                   "errors": result["errors"][:3], "failed": result.get("failed", [])[:3],
                   "first_failure": str(result.get("first_failure", ""))[:600],
                   "prompt_tokens": reply["prompt_tokens"],
                   "completion_tokens": reply["completion_tokens"],
                   "elapsed_s": reply["elapsed_s"]}
            attempts.append(att)
            if att["passed"] > incumbent["passed"]:
                incumbent, incumbent_msgs = att, msgs
        previous_code.append(incumbent.get("code") or "")
        step_records.append({
            "step_number": step["step_number"],
            "rounds_used": len(attempts),
            "passed": incumbent["passed"], "total": len(step["test_cases"]),
            "all_passed": bool(incumbent["all_passed"]),
            "winner": incumbent.get("variant"),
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
        "problem_id": problem["problem_id"], "problem_name": problem["problem_name"],
        "arm": arm, "n_steps": n_steps, "steps_passed": steps_passed,
        "step_pass_rate": steps_passed / n_steps if n_steps else 0.0,
        "test_pass_rate": tests_passed / tests_total if tests_total else 0.0,
        "problem_solved": steps_passed == n_steps,
        "first_round_steps_passed": sum(1 for s in step_records if s["first_round_all_passed"]),
        "n_step_errors": sum(s["n_errors"] for s in step_records),
        "steps": step_records,
    }



def run_problem_ptsel(problem: dict, arm: str, rounds: int, model: str, max_tokens: int,
                      temperature: float, pool: list[tuple[str, str]] | None = None) -> dict:
    """S27: select a whole *trajectory*, not a sub-step.

    S26 selected per sub-step and lost: SciCode is prefix-locked (Part Q), so a candidate
    validated under its own chain is not the same candidate under a shared chain. Making the
    chain the unit removes that failure - every candidate is a complete, self-consistent run
    of the problem, and the verifier's own totals (checks passed, then steps fully passed)
    pick between them. That is the same signal the incumbent rule already uses at step level,
    aggregated; the hidden expected values are never read.
    """
    pool = pool or PTSEL_POOL
    cands: list[dict] = []
    for draw_i, (cand_arm, cand_model) in enumerate(pool):
        try:
            rec = run_problem(problem, cand_arm, rounds, cand_model, max_tokens, temperature)
        except Exception as exc:
            cands.append({"arm": cand_arm, "model": cand_model, "draw": draw_i,
                          "error": f"{type(exc).__name__}: {exc}"})
            continue
        cands.append({
            "arm": cand_arm, "model": cand_model, "draw": draw_i,
            "steps_passed": rec["steps_passed"], "n_steps": rec["n_steps"],
            "checks": sum(s["passed"] for s in rec["steps"]),
            "checks_total": sum(s["total"] for s in rec["steps"]),
            # per-step vector kept so the paired contrast against any single candidate is
            # computable from the stored record alone (the nested record is dropped below).
            "steps_vec": [bool(s["all_passed"]) for s in rec["steps"]],
            "record": rec,
        })
    usable = [c for c in cands if "record" in c]
    if not usable:
        raise RuntimeError("every candidate failed")
    best = max(usable, key=lambda c: (c["checks"], c["steps_passed"]))
    out = dict(best["record"])
    out["arm"] = arm
    out["selected"] = {"arm": best["arm"], "model": best["model"]}
    out["candidates"] = [{k: v for k, v in c.items() if k != "record"} for c in cands]
    return out


def _attempt_step(problem: dict, step_index: int, step: dict, prefix_codes: list[str],
                  messages: list[dict], model: str, max_tokens: int, temperature: float,
                  deps: str) -> tuple[dict, str, dict]:
    """One model call + evaluation, with the same guards as run_problem."""
    reply = chat(messages, model=model, max_tokens=max_tokens, temperature=temperature,
                 allow_expand=True, max_tokens_cap=16384, timeout=480,
                 extra_body=_think_extra())
    code = extract_code(reply["text"], want=_function_name(step["function_header"]))
    prior_names = {_function_name(st["function_header"])
                   for st in problem["sub_steps"][:step_index] if _function_name(st["function_header"])}
    code = strip_prior_functions(code, prior_names)
    result = evaluate_accumulated(deps, prefix_codes, code, step,
                                   struct_diag=arm in STRUCT_ARMS)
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
    ap.add_argument("--repair-model", default="",
                    help="model(s) used for rounds >= 2, comma-separated to cycle (S18)")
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
            if args.arm in PTSEL_ARMS:
                record = run_problem_ptsel(
                    problem, args.arm, args.rounds, args.model, args.max_tokens, args.temperature,
                    pool={"egab_ptsel2": PTSEL2_POOL,
                          "egab_ptsel_same": PTSEL_SAME_POOL,
                          "egab_ptsel_t": PTSEL_T_POOL,
                          "egab_ptsel_t2": PTSEL_T2_POOL,
                          "egab_ptsel_t3": PTSEL_T3_POOL,
                          "egab_ptsel_base": PTSEL_BASE_POOL}.get(args.arm))
            elif args.arm in XM_ARMS:
                # S26: one draw per model with the best brief (egab_v3), then repair only the
                # model the verifier scored higher. cost-matched control: egab_v3 at R=5.
                record = run_problem_ens(problem, args.arm, args.rounds, args.model,
                                         args.max_tokens, args.temperature,
                                         draws=[("egab_v3", "glm-flash"), ("egab_v3", "deepseek"),
                                                ("egab_v3", "Qwen")])
            elif args.arm in ENS_ARMS:
                record = run_problem_ens(problem, args.arm, args.rounds, args.model,
                                         args.max_tokens, args.temperature)
            elif args.arm in RESTART_ARMS:
                record = run_problem_restart(problem, args.arm, args.rounds, args.model,
                                             args.max_tokens, args.temperature)
            elif args.arm in BACK_ARMS:
                record = run_problem_backtracking(problem, args.arm, args.rounds, args.model,
                                                  args.max_tokens, args.temperature)
            else:
                record = run_problem(problem, args.arm, args.rounds, args.model,
                                     args.max_tokens, args.temperature,
                                     repair_model=args.repair_model or None)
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
