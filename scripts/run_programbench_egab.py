#!/usr/bin/env python3
"""mini-swe-agent v2 <-> ProgramBench x EGAB pilot.

mini-swe-agent's ProgramBench entrypoint is a black-box reimplementation task
(recreate a program's behavior from documented examples; full Docker benchmark needs
the `programbench` package + task_cleanroom images). Here we apply the same task-channel
EGAB injection on a representative set of self-contained coding problems, graded by
held-out hidden test cases (pass rate). This is an honest pilot of the injection, NOT
the full Docker benchmark.

Arms:
  native : task description + example I/O only
  egab   : + structured evidence-guided brief (algorithm choice, edge cases, test checklist)

The agent generates a python solution file; we import it and run hidden tests.
"""
import argparse, importlib.util, json, re, sys, time, traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "artifacts/external/ScienceAgentBench"))
from engine.codex_engine import _run_codex, _parse_jsonl

OUTDIR = ROOT / "plan/egab-multiframework-20260927/programbench/runs"
OUTDIR.mkdir(parents=True, exist_ok=True)

# Representative task registry. Each: fn name, description w/ examples, brief,
# public (0) + hidden (1) test cases.
TASKS = [
    {
        "id": "max_subarray",
        "fn": "max_subarray_sum",
        "prompt": """Implement a function `max_subarray_sum(arr)` that returns the maximum
sum of any contiguous subarray of a list of integers.
Examples:
  max_subarray_sum([-2, 1, -3, 4, -1, 2, 1, -5, 4]) -> 6
  max_subarray_sum([1]) -> 1
  max_subarray_sum([-1, -2, -3]) -> -1
Write a complete python file defining the function. Return only the code in a ```python block.""",
        "brief": """## EGAB Evidence-Guided Brief
Apply these units to your implementation:
- Method Unit 1 (algorithm): use Kadane's algorithm (linear scan, running best-sum, reset at 0).
- Method Unit 2 (edge case): when ALL elements are negative, the answer is the single largest
  element (max), NOT 0 — do not default to 0.
- Method Unit 3 (test checklist): verify with [all-negative], [single element], [mixed signs]
  before finalizing.
Adopt these units directly; they are the established, sourced solution pattern.""",
        "tests_public": [
            {"args": [[-2, 1, -3, 4, -1, 2, 1, -5, 4]], "exp": 6},
            {"args": [[1]], "exp": 1},
        ],
        "tests_hidden": [
            {"args": [[-1, -2, -3, -4]], "exp": -1},
            {"args": [[1, 2, 3, -2, 5]], "exp": 9},
            {"args": [[-2, -3, -1, -5]], "exp": -1},
            {"args": [[5, -1, -1, -1, -1, 5]], "exp": 8},
        ],
    },
    {
        "id": "roman_parse",
        "fn": "roman_to_int",
        "prompt": """Implement a function `roman_to_int(s)` that converts a Roman numeral string
to an integer (1..3999).
Examples:
  roman_to_int("III") -> 3
  roman_to_int("LVIII") -> 58
  roman_to_int("MCMXCIV") -> 1994
Write a complete python file defining the function. Return only the code in a ```python block.""",
        "brief": """## EGAB Evidence-Guided Brief
Apply these units:
- Method Unit 1 (rule): iterate left-to-right; if the current value < next value, SUBTRACT it
  (e.g. IV=4, IX=9, XL=40, XC=90, CD=400, CM=900); otherwise ADD it.
- Method Unit 2 (map): I=1 V=5 X=10 L=50 C=100 D=500 M=1000.
- Method Unit 3 (validation edge): handle subtractive forms correctly; test "IV","IX","XL",
  "MCMXCIV" before finalizing.
Adopt these units directly.""",
        "tests_public": [
            {"args": ["III"], "exp": 3},
            {"args": ["LVIII"], "exp": 58},
        ],
        "tests_hidden": [
            {"args": ["MCMXCIV"], "exp": 1994},
            {"args": ["IV"], "exp": 4},
            {"args": ["IX"], "exp": 9},
            {"args": ["XLIV"], "exp": 44},
            {"args": ["CMXCIX"], "exp": 999},
        ],
    },
    {
        "id": "running_median",
        "fn": "running_medians",
        "prompt": """Implement a function `running_medians(arr)` that returns a list where element i
is the median of arr[0..i] (use upper median for even length, i.e. the (n/2)-th 0-indexed element
of sorted prefix).
Examples:
  running_medians([5, 15, 1, 3]) -> [5, 15, 5, 5]
  running_medians([2, 1, 5, 7, 2]) -> [2, 2, 2, 5, 2]
Write a complete python file defining the function. Return only the code in a ```python block.""",
        "brief": """## EGAB Evidence-Guided Brief
Apply these units:
- Method Unit 1 (precise rule): for prefix length n, median = the element at 0-indexed index
  (n-1)//2 of the sorted prefix (i.e. lower median of a returned list is NOT what we want for even;
  use this explicit index rule).
- Method Unit 2 (robustness): the function must be correct AND deterministic for arbitrary input
  order and repeated values; test with even/odd length prefixes and duplicates.
- Method Unit 3 (test checklist): verify [5,15,1,3] and a duplicate-heavy case.
Adopt these units directly.""",
        "tests_public": [
            {"args": [[5, 15, 1, 3]], "exp": [5, 15, 5, 5]},
            {"args": [[2, 1, 5, 7, 2]], "exp": [2, 2, 2, 5, 2]},
        ],
        "tests_hidden": [
            {"args": [[1, 2, 3, 4, 5]], "exp": [1, 2, 2, 2, 3]},
            {"args": [[3, 2, 1]], "exp": [3, 2, 2]},
            {"args": [[0, 0, 0]], "exp": [0, 0, 0]},
            {"args": [[-5, 7, 2, 3]], "exp": [-5, 7, -5, 2]},
        ],
    },
]
HIDDEN_KEY = "tests_hidden"


def extract_program(text):
    m = re.search(r"```python(.*?)```", text, re.DOTALL)
    return m.group(1).strip() if m else None


def run_tests(program, fn_name, tests):
    # write & import the generated module
    mod_path = OUTDIR / "_sol.py"
    mod_path.write_text(program)
    spec = importlib.util.spec_from_file_location("sol", str(mod_path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    fn = getattr(mod, fn_name)
    passed = 0
    for t in tests:
        if fn(*t["args"]) == t["exp"]:
            passed += 1
    return passed, len(tests)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True, choices=["native", "egab"])
    ap.add_argument("--task", required=True, choices=[t["id"] for t in TASKS])
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--model", default="glm-flash")
    ap.add_argument("--timeout", type=int, default=900)
    args = ap.parse_args()

    task = next(t for t in TASKS if t["id"] == args.task)
    prompt = task["prompt"] + ("\n\n" + task["brief"] if args.arm == "egab" else "")

    text = None
    last_err = ""
    for attempt in range(5):
        out, err = _run_codex(args.model, prompt, str(OUTDIR), args.timeout)
        if not out:
            last_err = "timeout/noout"; time.sleep(20); continue
        try:
            text, _, _ = _parse_jsonl(out, err); break
        except RuntimeError as e:
            last_err = str(e); time.sleep(20 * (attempt + 1)); continue
    if text is None:
        print(json.dumps({"arm": args.arm, "task": args.task, "repeat": args.repeat, "ok": False, "err": last_err}))
        return

    program = extract_program(text)
    if program is None:
        print(json.dumps({"arm": args.arm, "task": args.task, "repeat": args.repeat, "ok": False, "err": "no python block", "raw": text[:200]}))
        return
    outdir = OUTDIR / f"{args.task}_{args.arm}_r{args.repeat}"
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "solution.py").write_text(program)

    # public tests (visible to agent) then hidden (held out)
    try:
        pub_passed, pub_total = run_tests(program, task["fn"], task["tests_public"])
        hid_passed, hid_total = run_tests(program, task["fn"], task[HIDDEN_KEY])
    except Exception as e:
        print(json.dumps({"arm": args.arm, "task": args.task, "repeat": args.repeat,
                          "ok": True, "compile": False, "err": repr(e)}))
        return

    print(json.dumps({"arm": args.arm, "task": args.task, "repeat": args.repeat,
                      "ok": True, "compile": True,
                      "public": f"{pub_passed}/{pub_total}",
                      "hidden": f"{hid_passed}/{hid_total}",
                      "solution": str(outdir / "solution.py")}))


if __name__ == "__main__":
    main()
