#!/usr/bin/env python3
"""SciBench x EGAB — compute-matched 2x2 (prior x feedback), glm-flash backend.

SciBench (Wang et al., 2023) collects college-level physics, chemistry and
mathematics problems that require quantitative reasoning; every problem has a
gold numeric answer, so the endpoint is an objective exact/near match rather
than a judge score. The agent solves each problem by writing a Python program.

As in the DS-1000 driver the four arms share one model, one prompt scaffold and
one compute budget (R calls per problem):

                 | no prior        | EGAB prior
    no feedback  | base            | prior
    feedback     | feedback        | egab

  base/prior   : R independent samples, keep the best (no feedback)
  feedback/egab: R rounds; the later rounds see the previous program's execution
                 trace (stdout/stderr) and the incumbent answer is retained.

The prior is a set of discipline-level method units (unit discipline, constants,
sanity checks). It is advisory: the task contract always wins.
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

from egab_llm_client import chat  # noqa: E402
from scibench_eval import extract_program, parse_answer, run_program, score  # noqa: E402

VENV_PY = "/run/determined/workdir/data/EGABnew/artifacts/pmlbmini-venv/bin/python"
OUTDIR = ROOT / "plan/egab-multiframework-r2-20260929/scibench"
ARMS = ("base", "prior", "feedback", "egab")
FEEDBACK_ARMS = {"feedback", "egab"}
PRIOR_ARMS = {"prior", "egab"}
SOURCES = ["atkins", "chemmc", "diff", "class", "thermo", "quan", "stat", "calculus", "fund", "matter"]

SYSTEM = (
    "You are a scientist who solves quantitative problems by writing Python. "
    "Write a single self-contained Python program that computes the answer and prints "
    "exactly one line of the form `ANSWER: <value>` with the numeric value in the unit "
    "the problem asks for. No plotting, no network, no file reads. "
    "Reply with the program inside a single ```python code block and nothing else."
)

PRIOR_BASE = """## EGAB Evidence-Guided Brief (quantitative method units)
### Method Unit 1: unit discipline
- Convert every quantity to SI before computing, then convert the result back to the
  unit the problem asks for. A dimensionally inconsistent expression almost always
  means a conversion was skipped.
- Report the magnitude the question implies (kJ vs J, nm vs m) exactly as asked.

### Method Unit 2: constants
- Take physical constants from `scipy.constants` (or CODATA values) instead of
  recalling them; the answer is compared to the gold value at 1% relative tolerance,
  so a stale constant can decide correctness.

### Method Unit 3: sanity check before answering
- Print the intermediate quantity with its unit and check its order of magnitude
  against the physical situation. If the number is implausible, re-derive.

### Method Unit 4: numerical hygiene
- Use floats (not integer division), and let Python's full precision reach the printed
  value rather than rounding it down early.
"""

PRIOR_SOURCE = {
    "quan": "### Discipline unit: quantum\n- Use `hbar`/`h` from `scipy.constants`; de Broglie, hydrogen levels and box energies are algebraic in these constants.\n",
    "thermo": "### Discipline unit: thermodynamics\n- Keep absolute temperature in kelvin inside formulas; convert to Celsius only for reporting.\n- For ideal-gas problems use R = 8.314462618 J/(mol*K) from `scipy.constants`.\n",
    "stat": "### Discipline unit: statistics\n- Distinguish population from sample standard deviation and use the one the wording implies.\n- For hypothesis-style questions state the test statistic before the p-value.\n",
    "calculus": "### Discipline unit: calculus\n- If a closed form is not obvious, use `sympy` for the symbolic step and `numpy` for the numeric evaluation, then report the numeric value.\n",
    "diff": "### Discipline unit: differential equations\n- Identify the equation type first (separable, linear first order, constant coefficients); solve analytically where possible and check by differentiating back.\n",
    "atkins": "### Discipline unit: physical chemistry\n- Track moles and stoichiometric ratios explicitly; state the sign convention for enthalpy and work.\n",
    "chemmc": "### Discipline unit: general chemistry\n- Balance the reaction before converting to moles; report the quantity the question asks for, not the intermediate one.\n",
    "class": "### Discipline unit: classical mechanics\n- Draw the free-body picture first, then project onto axes; keep signs consistent.\n",
    "fund": "### Discipline unit: fundamentals\n- Write the governing principle before substituting numbers.\n",
    "matter": "### Discipline unit: states of matter\n- Check which phase the conditions imply before applying an equation of state.\n",
}


def load_problems(per_source: int, seed: int) -> list[dict]:
    from huggingface_hub import hf_hub_download

    rng = random.Random(seed)
    chosen: list[dict] = []
    for source in SOURCES:
        path = hf_hub_download("xw27/scibench", f"{source}.json", repo_type="dataset")
        rows = json.load(open(path))
        usable = []
        for row in rows:
            try:
                gold = float(str(row["answer_number"]).strip().replace(",", ""))
            except (TypeError, ValueError):
                continue
            row["_source"] = source
            row["_gold"] = gold
            usable.append(row)
        usable.sort(key=lambda r: str(r.get("problemid", "")))
        chosen.extend(rng.sample(usable, min(per_source, len(usable))))
    return chosen


def build_prompt(problem: dict, arm: str) -> str:
    prompt = f"Problem:\n{problem['problem_text']}\n"
    if problem.get("unit"):
        prompt += f"\nReport the answer in {str(problem['unit']).strip()}.\n"
    if arm in PRIOR_ARMS:
        prompt += "\n" + PRIOR_BASE + "\n" + PRIOR_SOURCE.get(problem["_source"], "")
    return prompt


def run_problem(problem: dict, arm: str, rounds: int, model: str, max_tokens: int, temperature: float) -> dict:
    base = build_prompt(problem, arm)
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": base}]
    attempts: list[dict] = []
    incumbent: dict | None = None
    for round_idx in range(rounds):
        try:
            reply = chat(messages, model=model, max_tokens=max_tokens, temperature=temperature)
        except Exception as exc:
            attempts.append({"round": round_idx + 1, "error": f"{type(exc).__name__}: {exc}"})
            break
        text = reply["text"]
        program = extract_program(text)
        execution = run_program(program, python=VENV_PY) if program else {"ok": False, "stdout": "", "stderr": "no python block emitted", "returncode": -1}
        answer = parse_answer(execution["stdout"]) if execution["stdout"] else None
        if answer is None:
            answer = parse_answer(text)
        correct = score(answer, problem["_gold"])
        attempt = {
            "round": round_idx + 1,
            "program": program,
            "execution_ok": execution["ok"],
            "answer": answer,
            "correct": correct,
            "stdout_tail": execution["stdout"][-400:],
            "stderr_tail": execution["stderr"][-400:],
            "prompt_tokens": reply["prompt_tokens"],
            "completion_tokens": reply["completion_tokens"],
            "elapsed_s": reply["elapsed_s"],
        }
        attempts.append(attempt)
        if incumbent is None or (correct, -round_idx) > (incumbent["correct"], -incumbent["round"]):
            incumbent = attempt
        if correct:
            break
        if arm in FEEDBACK_ARMS:
            trace = execution["stderr"].strip() or execution["stdout"].strip() or "(program produced no output)"
            messages = [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": base},
                {"role": "assistant", "content": f"```python\n{program or ''}\n```"},
                {"role": "user", "content": (
                    f"Your program ran with exit code {execution['returncode']}. "
                    f"Observed output:\n```\n{trace[:800]}\n```\n"
                    f"It printed the answer `{answer}`. "
                    "Fix the program or the reasoning and reply with the complete corrected program."
                )},
            ]
        else:
            messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": base}]
    best = incumbent or {"correct": False, "answer": None, "execution_ok": False}
    return {
        "problemid": problem.get("problemid"),
        "source": problem["_source"],
        "arm": arm,
        "rounds_used": len(attempts),
        "gold": problem["_gold"],
        "incumbent_answer": best.get("answer"),
        "incumbent_correct": best["correct"],
        "incumbent_execution_ok": best.get("execution_ok", False),
        "pass_at_1": attempts[0].get("correct", False) if attempts else False,
        "pass_at_budget": best["correct"],
        "attempts": attempts,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True, choices=list(ARMS))
    ap.add_argument("--per-source", type=int, default=3)
    ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--seed", type=int, default=20260929)
    ap.add_argument("--model", default="glm-flash")
    ap.add_argument("--max-tokens", type=int, default=4096)
    ap.add_argument("--temperature", type=float, default=0.6)
    ap.add_argument("--outdir", default=str(OUTDIR))
    ap.add_argument("--jobs", type=int, default=2)
    args = ap.parse_args()

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    out_file = outdir / f"runs_{args.arm}.jsonl"
    problems = load_problems(args.per_source, args.seed)

    def key(problem: dict) -> str:
        return f"{problem['_source']}:{problem.get('problemid')}"

    done: set[str] = set()
    if out_file.exists():
        with out_file.open() as finished:
            for line in finished:
                try:
                    record = json.loads(line)
                    done.add(f"{record['source']}:{record['problemid']}")
                except Exception:
                    pass

    todo = [p for p in problems if key(p) not in done]
    handle = out_file.open("a")
    write_lock = threading.Lock()

    def work(problem: dict) -> dict:
        record = run_problem(problem, args.arm, args.rounds, args.model, args.max_tokens, args.temperature)
        with write_lock:
            handle.write(json.dumps(record) + "\n")
            handle.flush()
        print(
            f"[{args.arm}] {record['source']}:{record['problemid']} "
            f"pass@1={int(record['pass_at_1'])} incumbent={int(record['incumbent_correct'])} "
            f"ans={record['incumbent_answer']} gold={record['gold']} rounds={record['rounds_used']}",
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
