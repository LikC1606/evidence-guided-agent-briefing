#!/usr/bin/env python3
"""DS-1000 x EGAB — compute-matched 2x2 (prior x feedback), glm-flash backend.

DS-1000 (Lai et al., 2023) is a data-science code-generation benchmark: the
model receives a documentation-style problem statement and must complete code
so that a set of *hidden* unit tests passes. That hidden test signal is what
makes it a ScienceAgentBench-like research framework: it has an objective,
executable endpoint and a public feedback channel.

Four arms share one model, one prompt scaffold, and one compute budget (R model
calls per problem):

                 | no prior          | EGAB prior
    no feedback  | base (best-of-R)  | prior (best-of-R)
    feedback     | feedback          | egab

  base     : R independent samples, keep the best (no knowledge, no feedback)
  prior    : R independent samples with the EGAB-structured brief, keep the best
  free_text: like `prior`, but the same evidence rendered as ordinary prose
  feedback : R rounds; each round sees the previous round's test failure and the
             incumbent is retained (no brief)
  egab     : R rounds; EGAB-structured brief + test-failure feedback +
             incumbent retention
  free_text_feedback: like `egab`, but with the prose brief instead of the
             structured one (isolates structure from content under feedback)

Every arm reports the incumbent (best) solution, so a worse later round cannot
lower the score. Endpoints: pass@1 (all hidden tests pass) and per-test pass
rate. The model is called through an OpenAI-compatible completions endpoint with
no tools, so it cannot read the dataset or the tests.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from ds1000_eval import evaluate_solution  # noqa: E402
from ds1000_protocol_v2 import PROTOCOL_UNITS, render_protocol, render_prose_v2  # noqa: E402
from egab_llm_client import chat  # noqa: E402

DATASET = (
    "/run/determined/workdir/.cache/huggingface/hub/datasets--xlangai--DS-1000/"
    "snapshots/4416080ac5cb80bdf7576aefb8f9a0b4d5426a44/test.jsonl"
)
VENV_PY = "/run/determined/workdir/data/EGABnew/artifacts/pmlbmini-venv/bin/python"
OUTDIR = ROOT / "plan/egab-multiframework-r2-20260929/ds1000"
ARMS = ("base", "prior", "free_text", "feedback", "egab", "free_text_feedback",
        "egab_v2", "free_text_v2", "mismatched_prior", "mismatched_feedback")
FEEDBACK_ARMS = {"feedback", "egab", "free_text_feedback", "egab_v2", "free_text_v2",
                 "mismatched_feedback"}
# `prior`/`egab` get the EGAB-structured brief; `free_text` gets the same
# guidance rendered as ordinary prose, so the contrast isolates structure.
PRIOR_ARMS = {"prior", "egab"}
PROSE_ARMS = {"free_text", "free_text_feedback"}
# EGAB-2: operational protocol brief (routing + selection + self-check) vs the
# same sentences as prose. See scripts/ds1000_protocol_v2.py.
STRUCTURED_V2_ARMS = {"egab_v2"}
PROSE_V2_ARMS = {"free_text_v2"}
MISMATCH_ARMS = {"mismatched_prior", "mismatched_feedback"}
MISMATCH_LIBRARY = {"Numpy": "Pandas", "Pandas": "Scipy", "Scipy": "Sklearn", "Sklearn": "Numpy"}

SYSTEM = (
    "You are an expert Python programmer solving a data-science coding problem. "
    "The user prompt ends mid-program: everything before the final `<code>` tag is given, "
    "and you must supply the continuation that makes the program correct. "
    "The continuation is executed in the same scope; it must assign the answer to "
    "`result` when the problem asks for one. "
    "Reply with the continuation only, inside a single ```python code block. No prose."
)

# Evidence-guided prior: per-library practice units. These are generic,
# documentation-level idioms for each library (not answers to any problem).
PRIOR_UNITS: dict[str, str] = {
    "Pandas": """### Method Unit 1: indexing discipline
- Select with `.loc` / `.iloc` rather than chained `df[a][b]` indexing, which silently
  returns a copy and raises `SettingWithCopyWarning`.
- The evaluator compares frames with `check_dtype=False`, so dtype-preserving choices
  are safer than implicit casts.

### Method Unit 2: vectorisation over iteration
- Prefer vectorised column/c frame operations (`groupby().transform`, `map`, `merge`,
  `pivot_table`) over row-wise `apply` loops.

### Method Unit 3: shape and index invariants
- Preserve the row order/index the problem's example shows unless it is explicitly
  re-indexed. `reset_index(drop=True)` only when the example is positional.

### Method Unit 4: in-place vs copy
- Return a new object when the example shows the original untouched; the prompt's
  scaffold calls your function on a deep copy, so mutating in place is acceptable
  only when the example does not require the input to survive.
""",
    "Numpy": """### Method Unit 1: vectorised algebra
- Express the computation as array algebra (`einsum`, `matmul`, broadcasting,
  `ufunc.reduce`) instead of Python loops.

### Method Unit 2: axis discipline
- State which axis is reduced before writing the call. Most failures come from an
  `axis` off by one, not from a wrong formula.

### Method Unit 3: dtype and shape contracts
- Keep the dtype the example shows; avoid silent int/float promotion and avoid
  `copy()` unless aliasing is the point of the task.

### Method Unit 4: view vs copy
- Reshape/transpose return views; if the answer must be independent of the input,
  materialise it.
""",
    "Scipy": """### Method Unit 1: use the specialised routine
- Prefer `scipy.special`, `scipy.stats` and `scipy.linalg` over hand-rolled formulas;
  the tests check numerical agreement.

### Method Unit 2: parameterisation
- `scipy.stats` distributions take `loc`/`scale`; do not pass mean/sd directly.

### Method Unit 3: numerical tolerance
- The tests compare with tolerances, so an algebraically equivalent but
  numerically unstable form can fail. Prefer the stable formulation.

### Method Unit 4: return types
- Know whether the routine returns a tuple, an object with attributes, or an array.
""",
    "Sklearn": """### Method Unit 1: estimator protocol
- Use `fit`/`predict`/`transform` through estimators rather than reimplementing them.

### Method Unit 2: leakage-safe composition
- Put preprocessing inside a `Pipeline` when the example fits on one split and
  applies to another, so statistics come from the training split only.

### Method Unit 3: shapes
- `predict` returns a 1-D array; `predict_proba` a 2-D one. Return what the example
  shows, and keep the original index when the example does.

### Method Unit 4: determinism
- Pass `random_state` when the example shows a reproducible result.
""",
    "Matplotlib": """### Method Unit 1: draw on the current axes
- Call `plt.<artist>` / `ax.<artist>` so the default axes carries the artist; tests
  compare rendered artists, not printed values.

### Method Unit 2: set the data before the comparison
- Assign the produced artist (e.g. `result = ax`) when the scaffold expects an object.

### Method Unit 3: labels, ticks and limits
- Matching the example's labels/ticks matters as much as the data.

### Method Unit 4: no display calls
- Never call `plt.show()`; it blocks and the tests only inspect the figure state.
""",
    "Pytorch": """### Method Unit 1: tensor ops over Python loops
- Use torch tensor operations (`torch.stack`, `torch.cat`, indexing, `einops`-style
  reshaping) instead of iterating over scalar elements.

### Method Unit 2: shape and device contracts
- Keep `result` a tensor with the shape/dtype the example shows.

### Method Unit 3: in-place vs functional
- Prefer functional ops (`torch.relu(x)`) over in-place (`x.relu_()`) unless the
  example mutates in place.

### Method Unit 4: no autograd surprises
- Detach or wrap in `torch.no_grad()` when the example's output is a plain value.
""",
}


def render_prose(units_text: str) -> str:
    """Render the method units as flowing prose with the EGAB scaffolding removed.

    The sentences are taken from the same source string the structured arm uses,
    so the two arms carry identical information and differ only in presentation.
    """
    blocks = [b for b in re.split(r"\n(?=### )", units_text.strip()) if b.strip()]
    pieces: list[str] = []
    for block in blocks:
        lines = block.splitlines()
        heading = ""
        if lines and lines[0].startswith("### "):
            heading = re.sub(r"^Method Unit \d+:\s*", "", lines[0][4:].strip())
            lines = lines[1:]
        bullets: list[str] = []
        current: str | None = None
        for line in lines:
            if not line.strip():
                continue
            if line.lstrip().startswith("- "):
                if current:
                    bullets.append(current)
                current = line.lstrip()[2:].strip()
            elif current is not None:
                current += " " + line.strip()
            else:
                current = line.strip()
        if current:
            bullets.append(current)
        if heading:
            pieces.append(heading[0].upper() + heading[1:] + ".")
        pieces.extend(b if b.endswith(".") else b + "." for b in bullets)
    return " ".join(pieces)


def load_problems() -> list[dict]:
    return [json.loads(line) for line in open(DATASET)]


def select_problems(problems: list[dict], libraries: list[str], per_library: int, seed: int) -> list[dict]:
    valid = json.loads(Path("/tmp/ds1000_valid_ids.json").read_text())
    rng = random.Random(seed)
    chosen: list[dict] = []
    for lib in libraries:
        ids = set(valid.get(lib, []))
        pool = [p for p in problems if p["metadata"]["library"] == lib
                and p["metadata"]["problem_id"] in ids]
        pool.sort(key=lambda p: p["metadata"]["problem_id"])
        chosen.extend(rng.sample(pool, min(per_library, len(pool))))
    chosen.sort(key=lambda p: (p["metadata"]["library"], p["metadata"]["problem_id"]))
    return chosen


def select_problem_ids(problems: list[dict], problem_ids: list[int]) -> list[dict]:
    by_id = {int(problem["metadata"]["problem_id"]): problem for problem in problems}
    missing = [problem_id for problem_id in problem_ids if problem_id not in by_id]
    if missing:
        raise ValueError(f"problem IDs not found in dataset: {missing}")
    return [by_id[problem_id] for problem_id in problem_ids]


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python)?\s*\n(.*?)```", text, re.DOTALL)
    if blocks:
        return max(blocks, key=len).strip()
    return text.strip()


def build_prompt(problem: dict, arm: str, protocol: str = "legacy") -> str:
    prompt = problem["prompt"]
    library = problem["metadata"]["library"]
    if protocol == "stage4":
        if arm in PRIOR_ARMS | MISMATCH_ARMS:
            source = MISMATCH_LIBRARY[library] if arm in MISMATCH_ARMS else library
            units = PRIOR_UNITS[source]
            units = units.replace(
                "- The evaluator compares frames with `check_dtype=False`, so dtype-preserving choices\n"
                "  are safer than implicit casts.",
                "- Preserve the dtype required by the problem; avoid implicit casts.",
            ).replace(
                "- Return a new object when the example shows the original untouched; the prompt's\n"
                "  scaffold calls your function on a deep copy, so mutating in place is acceptable\n"
                "  only when the example does not require the input to survive.",
                "- Return a new object when the problem requires the original to remain untouched.",
            )
            prompt += (
                "\n\n## Advisory library practice units\n" + units + "\n"
                "Use only guidance that applies to the task; ignore inapplicable guidance.\n"
            )
        return prompt
    if arm in STRUCTURED_V2_ARMS:
        brief = render_protocol(PROTOCOL_UNITS.get(library, "")).replace(
            "## EGAB-2 Protocol Brief -", f"## EGAB-2 Protocol Brief - {library}")
        prompt += (
            "\n\n" + brief + "\n"
            "Apply the procedure above; the routed units are the only guidance you use.\n"
        )
    elif arm in PROSE_V2_ARMS:
        prose = render_prose_v2(PROTOCOL_UNITS.get(library, ""))
        prompt += (
            f"\n\n## Advisory notes on library practice ({library})\n"
            f"{prose}\n"
            "Choose the notes that apply to this scaffold and ignore the others. "
            "Before the code, add a comment line naming the notes you used, then confirm "
            "each chosen note's check holds.\n"
        )
    elif arm in MISMATCH_ARMS:
        source_library = MISMATCH_LIBRARY.get(library, "Numpy")
        units = PRIOR_UNITS.get(source_library, "")
        prompt += (
            "\n\n## Advisory practice units (deliberately mismatched library)\n"
            f"These units describe {source_library}, while the scaffold uses {library}.\n"
            f"{units}\n"
            "Treat the material as a fallible suggestion; do not assume its library, "
            "API, or shape conventions apply to this task.\n"
        )
    elif arm in PRIOR_ARMS:
        units = PRIOR_UNITS.get(library, "")
        prompt += (
            "\n\n## EGAB Evidence-Guided Brief (library practice units)\n"
            f"{units}\n"
            "Apply the units above while writing the continuation.\n"
        )
    elif arm in PROSE_ARMS:
        prose = render_prose(PRIOR_UNITS.get(library, ""))
        prompt += (
            "\n\n## Advisory notes on library practice\n"
            f"{prose}\n"
            "Apply the notes above while writing the continuation.\n"
        )
    return prompt


def feedback_message(result: dict) -> str:
    lines = [
        f"Your previous continuation passed {result['passed']}/{result['total']} hidden tests.",
    ]
    if result["errors"]:
        lines.append("Failures:")
        lines.extend(f"- {e}" for e in result["errors"][:3])
    if result.get("first_failure"):
        tb = "\n".join(result["first_failure"].splitlines()[-6:])
        lines.append("Representative traceback:\n```\n" + tb[:900] + "\n```")
    lines.append(
        "Revise the continuation so that every hidden test passes. "
        "Reply with the complete corrected continuation in a single ```python block."
    )
    return "\n".join(lines)


def run_problem(problem: dict, arm: str, rounds: int, model: str, max_tokens: int, temperature: float,
                *, protocol: str = "legacy") -> dict:
    base = build_prompt(problem, arm, protocol)
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": base}]
    attempts: list[dict] = []
    incumbent: dict | None = None
    for round_idx in range(rounds):
        try:
            reply = chat(messages, model=model, max_tokens=max_tokens, temperature=temperature,
                         expand_on_length=protocol != "stage4")
        except Exception as exc:
            attempts.append({"round": round_idx + 1, "error": f"{type(exc).__name__}: {exc}",
                             "calls": getattr(exc, "calls", [])})
            break
        code = extract_code(reply["text"])
        result = evaluate_solution(code, problem, python=VENV_PY, timeout=90)
        attempt = {
            "round": round_idx + 1,
            "code": code,
            "passed": result["passed"],
            "total": result["total"],
            "all_passed": result["all_passed"],
            "errors": result["errors"][:3],
            "prompt_tokens": reply["prompt_tokens"],
            "completion_tokens": reply["completion_tokens"],
            "elapsed_s": reply["elapsed_s"],
            "finish_reason": reply.get("finish_reason"),
            "empty_content": not bool(reply["text"].strip()),
            "calls": reply.get("calls", []),
        }
        attempts.append(attempt)
        # incumbent retention: a worse round never replaces the incumbent
        if incumbent is None or (result["passed"], -round_idx) > (incumbent["passed"], -incumbent["round"]):
            incumbent = attempt
        if result["all_passed"]:
            break
        if arm in FEEDBACK_ARMS:
            messages = [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": base},
                {"role": "assistant", "content": f"```python\n{code}\n```"},
                {"role": "user", "content": feedback_message(result)},
            ]
        else:
            messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": base}]
    best = incumbent or {"passed": 0, "total": problem["metadata"]["test_case_cnt"], "all_passed": False}
    return {
        "problem_id": problem["metadata"]["problem_id"],
        "library": problem["metadata"]["library"],
        "arm": arm,
        "model": model,
        "protocol": protocol,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "max_rounds": rounds,
        "rounds_used": len(attempts),
        "incumbent_passed": best["passed"],
        "total_tests": problem["metadata"]["test_case_cnt"],
        "pass_at_1": attempts[0]["all_passed"] if attempts and "all_passed" in attempts[0] else False,
        "pass_at_budget": best["all_passed"],
        "incumbent_code": best.get("code"),
        "attempts": attempts,
    }


def main() -> None:
    global DATASET, VENV_PY
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True, choices=list(ARMS))
    ap.add_argument("--dataset", default=DATASET)
    ap.add_argument("--problem-ids", help="JSON list of task IDs for a frozen matched subset")
    ap.add_argument("--per-library", type=int, default=4)
    ap.add_argument("--libraries", default="Pandas,Numpy,Scipy,Sklearn,Matplotlib,Pytorch")
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--seed", type=int, default=20260929)
    ap.add_argument("--model", default="glm-flash")
    ap.add_argument("--max-tokens", type=int, default=4096)
    ap.add_argument("--temperature", type=float, default=0.6)
    ap.add_argument("--eval-python", default=VENV_PY)
    ap.add_argument("--outdir", default=str(OUTDIR))
    ap.add_argument("--jobs", type=int, default=6, help="concurrent problems")
    args = ap.parse_args()

    DATASET = args.dataset
    VENV_PY = args.eval_python
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    problems = load_problems()
    if args.problem_ids:
        problem_ids = json.loads(Path(args.problem_ids).read_text(encoding="utf-8"))
        if isinstance(problem_ids, dict):
            problem_ids = problem_ids["selected_ids"]
        chosen = select_problem_ids(problems, [int(problem_id) for problem_id in problem_ids])
    else:
        chosen = select_problems(problems, args.libraries.split(","), args.per_library, args.seed)

    out_file = outdir / f"runs_{args.arm}.jsonl"
    done: set[int] = set()
    if out_file.exists():
        with out_file.open() as finished:
            for line in finished:
                try:
                    done.add(json.loads(line)["problem_id"])
                except Exception:
                    pass

    todo = [p for p in chosen if p["metadata"]["problem_id"] not in done]
    handle = out_file.open("a")
    write_lock = threading.Lock()

    def work(problem: dict) -> dict:
        record = run_problem(problem, args.arm, args.rounds, args.model, args.max_tokens, args.temperature)
        with write_lock:
            handle.write(json.dumps(record) + "\n")
            handle.flush()
        print(
            f"[{args.arm}] p{record['problem_id']:<5d} {record['library']:<11s} "
            f"pass@1={int(record['pass_at_1'])} incumbent={record['incumbent_passed']}/"
            f"{record['total_tests']} rounds={record['rounds_used']}",
            flush=True,
        )
        return record

    try:
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            list(pool.map(work, todo))
    finally:
        handle.close()


if __name__ == "__main__":
    main()
