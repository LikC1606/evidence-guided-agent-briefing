"""Interactive Baseline vs Baseline + EGAB benchmark on SciBench (Wang et al., 2023).

Runs strictly matched two-arm multi-turn Python tool evaluation (`baseline` vs
`baseline-egab`) on all numeric problems from `/data/lzh/downloads/SciBench`
(10 college physics, chemistry, calculus, differential-equations, and statistics
datasets, 578 numeric problems total, scored with official 1% relative tolerance).

Zero ground-truth leakage and zero static prompt priors: both arms see the exact
same Turn-0 prompt, `run_python` tool schema, model, temperature, seed, and
turn budget (`max_turns=6`). `baseline-egab` adds only runtime execution feedback
and pre-final grounding verification (must run Python, latest execution clean,
reported scalar matches Python stdout, probability bounds).
"""

from __future__ import annotations

import argparse
import ast
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import scibench_eval as se  # noqa: E402

if __package__:
    from .benchmark_tool_intent import unparsed_tool_call
    from .capability_feedback import CapabilityFeedback
    from .output_evidence import output_note
    from .retry_feedback import RetryFeedback
    from .tool_argument_feedback import rejected_json_envelope
else:
    from benchmark_tool_intent import unparsed_tool_call
    from capability_feedback import CapabilityFeedback
    from output_evidence import output_note
    from retry_feedback import RetryFeedback
    from tool_argument_feedback import rejected_json_envelope

SCIBENCH_DIR = Path("/data/lzh/downloads/SciBench")
SOURCES = ["atkins", "chemmc", "diff", "class", "thermo", "quan", "stat", "calculus", "fund", "matter"]
DEFAULT_PYTHON_BIN = sys.executable
ARMS = ("baseline", "baseline-egab")

SYSTEM_PROMPT = (
    "You are an interactive scientist solving quantitative STEM problems.\n"
    "You have a `run_python` tool (with numpy, scipy, scipy.constants, and sympy installed).\n"
    "Write Python scripts to compute formulas, unit conversions, constants, and checks explicitly.\n"
    "Print intermediate quantities with their units, then conclude with a final standalone line:\n"
    "ANSWER: <numeric_value>\n"
    "Use plain decimals or Python e-notation (e.g. 1.23e-4), with no LaTeX and no unit text after ANSWER:, in the exact unit requested."
)

TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "run_python",
            "description": "Execute a self-contained Python 3 script (numpy, scipy, scipy.constants, sympy available) and return stdout/stderr.",
            "parameters": {
                "type": "object",
                "properties": {
                    "code": {
                        "type": "string",
                        "description": "Complete Python script to run.",
                    }
                },
                "required": ["code"],
            },
        },
    }
]

_NO_PROXY_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
_NUM_RE = re.compile(r"[-+]?\d+(?:,\d{3})*(?:\.\d+)?(?:[eE][-+]?\d+)?")


def python_failure(payload):
    lines = payload.get("stderr", "").strip().splitlines()
    return lines[-1] if lines and payload.get("returncode") != 0 else None


def retry_checkpoint(messages, max_turns):
    """Find the first adviser trigger in an unchanged native Python trajectory."""
    adviser = RetryFeedback()
    turn = 0
    position = 0
    receipts = []
    note_at = {}
    for index, message in enumerate(messages):
        if message["role"] == "assistant":
            if note_at:
                prefix = [{**m, "content": m["content"] + "\n\nEGAB advisory: " + note_at[i]}
                          if i in note_at else m for i, m in enumerate(messages[:index])]
                return prefix, turn, receipts, adviser
            turn += 1
            if turn >= max_turns:
                break
            calls = {c["id"]: c["function"] for c in message.get("tool_calls", [])}
        elif message["role"] == "tool":
            position += 1
            payload = json.loads(message["content"])
            receipts.append(payload)
            call = calls[message["tool_call_id"]]
            try:
                args = json.loads(call["arguments"])
            except (TypeError, ValueError):
                args = {}
            note = adviser.observe(call["name"], args if isinstance(args, dict) else {},
                                   failure=python_failure(payload), turn=turn, ref=f"#{position}")
            if note:
                note_at[index] = note
    return None


def argument_checkpoint(messages, max_turns, *, include_candidate=False):
    """Keep the archived conversation through the first rejected text-form call."""
    turn = 0
    receipts = []
    for index, message in enumerate(messages):
        if message["role"] == "tool":
            receipts.append(json.loads(message["content"]))
        elif message["role"] == "assistant":
            turn += 1
            if turn >= max_turns:
                break
            if not message.get("tool_calls"):
                note = rejected_json_envelope(message.get("content"), ref=f"turn {turn}",
                                              include_candidate=include_candidate)
                if note:
                    prefix = [*messages[:index + 1], {"role": "user", "content": "EGAB advisory: " + note}]
                    return prefix, turn, receipts, None
    return None


def load_scibench_problems(scibench_dir: Path = SCIBENCH_DIR) -> list[dict[str, Any]]:
    problems: list[dict[str, Any]] = []
    for src in SOURCES:
        path = scibench_dir / f"{src}.json"
        if not path.exists():
            continue
        rows = json.load(path.open(encoding="utf-8"))
        for idx, row in enumerate(rows):
            try:
                gold = float(str(row["answer_number"]).strip().replace(",", ""))
            except (TypeError, ValueError, KeyError):
                continue
            if not math.isfinite(gold):
                continue
            item = dict(row)
            item["_source"] = src
            item["_gold"] = gold
            item["_id"] = f"{src}_{idx:03d}"
            problems.append(item)
    return problems


def _script_with_expression_output(code: str) -> str:
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return code
    if not tree.body or not isinstance(tree.body[-1], ast.Expr):
        return code
    expression = tree.body[-1].value
    if isinstance(expression, ast.Constant) and isinstance(expression.value, str):
        return code
    if isinstance(expression, ast.Call) and isinstance(expression.func, ast.Name) and expression.func.id == "print":
        return code
    # Use Python's interactive display behavior. A final print() returns None.
    tree.body[-1] = ast.Expr(value=ast.Call(
        func=ast.Attribute(
            value=ast.Call(func=ast.Name(id="__import__"), args=[ast.Constant("sys")], keywords=[]),
            attr="displayhook",
        ),
        args=[expression],
        keywords=[],
    ))
    return ast.unparse(ast.fix_missing_locations(tree))


def _exec_python(
    code: str, *, python_bin: str, timeout: int = 30, display_final_expression: bool = False,
) -> str:
    if display_final_expression:
        code = _script_with_expression_output(code)
    with tempfile.TemporaryDirectory(prefix="scibench-ep-") as tmp:
        script = Path(tmp) / "solve.py"
        script.write_text(code, encoding="utf-8")
        env = dict(os.environ)
        env["PYTHONHASHSEED"] = "0"
        env["MPLBACKEND"] = "Agg"
        try:
            proc = subprocess.run(
                [python_bin, str(script)],
                cwd=tmp,
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            payload = {
                "returncode": proc.returncode,
                "stdout": proc.stdout[-3500:],
                "stderr": proc.stderr[-2000:],
            }
        except subprocess.TimeoutExpired:
            payload = {"returncode": -1, "stdout": "", "stderr": f"TimeoutExpired after {timeout}s"}
        except Exception as exc:
            payload = {"returncode": -1, "stdout": "", "stderr": f"{type(exc).__name__}: {exc}"}
    return json.dumps(payload, ensure_ascii=False)


def _extract_floats(text: str) -> list[float]:
    out: list[float] = []
    for m in _NUM_RE.findall(text or ""):
        try:
            v = float(m.replace(",", ""))
            if math.isfinite(v):
                out.append(v)
        except ValueError:
            continue
    return out


class SciBenchEvidenceAdviser:
    """Zero-leakage EGAB runtime execution adviser for SciBench."""

    def __init__(self, problem_text: str, *, include_calculation_source: bool = False) -> None:
        self.problem_text = problem_text
        self.include_calculation_source = include_calculation_source
        self.records: list[dict[str, Any]] = []
        self.seen_code: dict[str, tuple[str, bool]] = {}
        self.successful_runs = 0
        self.last_run_ok: bool | None = None
        self.executed_numbers: list[float] = []
        self.advisories_emitted = 0
        self.reviews_used = 0
        self.fired_review_kinds: set[str] = set()

    def observe_call(self, raw_args: Any, result_json: str) -> str | None:
        eid = f"E{len(self.records) + 1}"
        try:
            parsed = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
            code = str(parsed.get("code", "") if isinstance(parsed, dict) else parsed).strip()
        except Exception:
            code = str(raw_args).strip()

        try:
            payload = json.loads(result_json)
        except Exception:
            payload = {"returncode": 1, "stderr": result_json}

        rc = int(payload.get("returncode", 1))
        is_err = rc != 0
        stdout = str(payload.get("stdout", ""))
        stderr = str(payload.get("stderr", ""))

        prior = self.seen_code.get(code)
        record = {"eid": eid, "is_err": is_err, "stdout": stdout if not is_err else ""}
        if self.include_calculation_source and not is_err and stdout.strip():
            record["calculation_tail"] = "\n".join(code.splitlines()[-6:])[-480:]
        self.records.append(record)
        if code not in self.seen_code:
            self.seen_code[code] = (eid, is_err)

        notes: list[str] = []
        if prior is not None and prior[1]:
            notes.append(f"Duplicate of failed {prior[0]}; modify the script before re-running.")

        if not is_err:
            self.successful_runs += 1
            self.last_run_ok = True
            nums = _extract_floats(stdout)
            self.executed_numbers.extend(nums)
            if not stdout.strip():
                notes.append(f"[{eid}] Script succeeded with empty stdout; print the intermediate quantities and final numeric float value.")
            elif not nums:
                notes.append(f"[{eid}] Warning: stdout contained no finite numeric value (evaluate symbolic expressions via float(...) / .evalf()).")
            elif re.search(r"\b(nan|inf|-inf)\b", stdout, re.IGNORECASE):
                notes.append(f"[{eid}] Warning: stdout contains NaN/Inf; check division by zero, domain constraints, or units.")
        else:
            self.last_run_ok = False
            low = stderr.lower()
            if "nameerror" in low:
                notes.append(f"[{eid}] NameError ({stderr.splitlines()[-1][:140] if stderr.splitlines() else ''}); import needed symbols (e.g. from scipy import constants) or define missing variables.")
            elif "zerodivisionerror" in low or "valueerror" in low:
                notes.append(f"[{eid}] Math/Value error ({stderr.splitlines()[-1][:140] if stderr.splitlines() else ''}); check denominator units and domain.")
            elif "syntaxerror" in low:
                notes.append(f"[{eid}] SyntaxError; fix malformed expression and ensure valid Python multiplication (`*`).")

        if not notes:
            return None
        self.advisories_emitted += 1
        return "[EGAB Adviser] " + " ".join(notes)

    def final_request(self, question: str) -> list[dict[str, str]]:
        evidence: list[dict[str, str]] = []
        seen: set[str] = set()
        for record in reversed(self.records):
            output = record["stdout"].strip()
            if output in seen or not _extract_floats(output):
                continue
            seen.add(output)
            entry = {"id": record["eid"], "stdout": output[-512:]}
            if record.get("calculation_tail"):
                entry["last_script_lines"] = record["calculation_tail"]
            evidence.append(entry)
            if len(evidence) == 3:
                break
        return [
            {"role": "system", "content": (
                "Submit the requested numeric result in the requested units. "
                "The calculation records are observations from prior Python executions. "
                "Use a record only if its output answers the question. "
                "Finish with a standalone ANSWER: <numeric_value> line."
            )},
            {"role": "user", "content": question + "\nSuccessful calculation records:\n"
             + json.dumps(list(reversed(evidence)), ensure_ascii=False)},
        ]

    def review_before_final(self, final_text: str, *, step: int, max_steps: int) -> str | None:
        if self.reviews_used >= 2 or step >= max_steps - 1:
            return None

        if self.successful_runs == 0 and "no_exec" not in self.fired_review_kinds:
            self.reviews_used += 1
            self.advisories_emitted += 1
            self.fired_review_kinds.add("no_exec")
            return "[EGAB Pre-Final Check] No passing run_python execution has completed yet. Execute your calculation in Python before giving ANSWER."

        if self.last_run_ok is False and "last_failed" not in self.fired_review_kinds:
            self.reviews_used += 1
            self.advisories_emitted += 1
            self.fired_review_kinds.add("last_failed")
            return "[EGAB Pre-Final Check] Your latest run_python execution failed. Fix and re-run cleanly before giving ANSWER."

        matches = re.findall(r"ANSWER\s*[:=]\s*([^\n]+)", final_text, re.IGNORECASE)
        ans = se.parse_answer(final_text) if matches else None
        if ans is None and "missing_answer" not in self.fired_review_kinds:
            self.reviews_used += 1
            self.advisories_emitted += 1
            self.fired_review_kinds.add("missing_answer")
            return "[EGAB Pre-Final Check] Missing standalone `ANSWER: <numeric_value>` line matching the requested unit."

        if ans is not None and self.executed_numbers:
            matched = any(
                (abs(ans) < 1e-6 if abs(c) < 1e-6 else abs(ans - c) / max(abs(c), 1e-12) <= 5e-3)
                for c in self.executed_numbers
            )
            if not matched and "num_mismatch" not in self.fired_review_kinds:
                self.reviews_used += 1
                self.advisories_emitted += 1
                self.fired_review_kinds.add("num_mismatch")
                recent = [round(x, 6) for x in self.executed_numbers[-6:]]
                return f"[EGAB Pre-Final Check] Reported ANSWER ({ans}) does not match executed Python outputs {recent}; verify units/rounding in run_python before reporting."

        if ans is not None and any(k in self.problem_text.lower() for k in ("probability", "find p(", "what is p(")):
            if (ans < 0.0 or ans > 1.0) and "prob_bounds" not in self.fired_review_kinds:
                self.reviews_used += 1
                self.advisories_emitted += 1
                self.fired_review_kinds.add("prob_bounds")
                return f"[EGAB Pre-Final Check] Problem asks for a probability (expected in [0, 1]), but ANSWER={ans}. Re-check in Python."

        return None


def _chat_completion(
    base_url: str,
    model: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    *,
    max_tokens: int,
    temperature: float,
    seed: int,
    tool_choice: str | dict[str, Any] = "auto",
) -> dict[str, Any]:
    url = base_url.rstrip("/") + "/chat/completions"
    body = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "seed": seed,
    }
    if tools:
        body.update(tools=tools, tool_choice=tool_choice)
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": "Bearer local"},
    )
    with _NO_PROXY_OPENER.open(req, timeout=180) as resp:
        return json.loads(resp.read().decode("utf-8"))


def run_problem(
    problem: dict[str, Any],
    *,
    arm: str,
    base_url: str,
    model: str,
    python_bin: str,
    max_turns: int,
    max_tokens: int,
    temperature: float,
    seed: int,
    repair_tool_intent: bool = False,
    compact_final_evidence: bool = False,
    display_final_expression: bool = False,
    recover_multiline_tool_text: bool = False,
    include_calculation_source: bool = False,
    grounded_argument_feedback: bool = False,
    capability_feedback: bool = False,
    resume_retry: tuple | None = None,
    cite_silent_output: bool = False,
) -> dict[str, Any]:
    t0 = time.time()
    unit = str(problem.get("unit") or "").strip()
    question = f"Problem:\n{problem['problem_text']}\n"
    if unit:
        question += f"\nReport the numeric answer in unit: {unit}\n"
    user_msg = question + "\nUse `run_python` to compute and verify the result, then end with `ANSWER: <numeric_value>`."

    adviser = SciBenchEvidenceAdviser(
        problem["problem_text"], include_calculation_source=include_calculation_source,
    ) if arm == "baseline-egab" else None
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_msg},
    ]

    prompt_toks = 0
    comp_toks = 0
    tool_calls_count = 0
    tool_errors_count = 0
    python_successes = 0
    model_error: str | None = None
    final_text = ""
    force_python_retry = False
    repaired_format_requests = 0
    argument_advisories = 0
    recovered_text_calls = 0
    final_turn_reserved = False
    cited_silent_output = False
    final_request: list[dict[str, str]] | None = None
    improved = adviser is not None and (repair_tool_intent or compact_final_evidence or recover_multiline_tool_text)
    retry_adviser = None
    capabilities = CapabilityFeedback() if capability_feedback else None
    start_turn = 0
    if resume_retry is not None:
        prefix, start_turn, receipts, retry_adviser = resume_retry
        if prefix[:2] != messages or arm != "baseline":
            raise ValueError("Retry continuation requires the matching original prompt and baseline.")
        messages = list(prefix)
        tool_calls_count = len(receipts)
        python_successes = sum(p["returncode"] == 0 for p in receipts)
        tool_errors_count = tool_calls_count - python_successes

    for step in range(start_turn, max_turns):
        final_turn_reserved = improved and 0 < step == max_turns - 1
        tool_choice: str | dict[str, Any] = "auto"
        request_messages = messages
        request_tools = TOOLS
        if final_turn_reserved:
            tool_choice = "none"
            if compact_final_evidence and adviser is not None:
                final_request = adviser.final_request(question)
                request_messages = final_request
                request_tools = []
                messages.append({"role": "user", "content": "[EGAB] Submit from the recorded calculation evidence."})
            else:
                messages.append({"role": "user", "content": (
                    "[EGAB] Final response. Use the calculation evidence already available. "
                    "State the numeric result in the requested unit on a standalone ANSWER: line."
                )})
        elif force_python_retry:
            tool_choice = {"type": "function", "function": {"name": "run_python"}}
            force_python_retry = False
        try:
            resp = _chat_completion(
                base_url,
                model,
                request_messages,
                request_tools,
                max_tokens=max_tokens,
                temperature=temperature,
                seed=seed,
                tool_choice=tool_choice,
            )
        except Exception as exc:
            model_error = f"{type(exc).__name__}: {exc}"
            break

        usage = resp.get("usage") or {}
        prompt_toks += int(usage.get("prompt_tokens", 0))
        comp_toks += int(usage.get("completion_tokens", 0))
        choice = (resp.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        content = msg.get("content") or ""
        tcalls = msg.get("tool_calls") or []
        unparsed = improved and not final_turn_reserved and not tcalls and content.lstrip().startswith("<tool_call>")
        recovered = (
            unparsed_tool_call(
                content, TOOLS, call_id=f"call_egab_{step}", allow_literal_controls=recover_multiline_tool_text,
            )
            if unparsed else None
        )
        if recovered is not None:
            tcalls = [recovered]
            content = ""
            recovered_text_calls += 1

        assistant_msg: dict[str, Any] = {"role": "assistant", "content": content}
        if tcalls:
            assistant_msg["tool_calls"] = tcalls
        messages.append(assistant_msg)
        if final_turn_reserved:
            final_text = content
            break
        if unparsed and recovered is None and not repaired_format_requests and step + 2 < max_turns:
            advice = rejected_json_envelope(content, ref=f"turn {step + 1}", include_candidate=True
                                            ) if grounded_argument_feedback else None
            argument_advisories += bool(advice)
            messages.append({"role": "user", "content": (
                "[EGAB] Your previous tool request was text and did not execute. "
                "Make one structured run_python call with a short, complete Python script. "
                "Print the calculation result before submitting."
            ) + ("\n" + advice if advice else "")})
            repaired_format_requests += 1
            force_python_retry = True
            continue

        if not tcalls:
            if adviser is not None:
                rev = adviser.review_before_final(content, step=step, max_steps=max_turns)
                if rev is not None:
                    messages.append({"role": "user", "content": rev})
                    continue
            final_text = content
            break

        for tc in tcalls:
            tc_id = tc.get("id") or f"call_{tool_calls_count}"
            fn = (tc.get("function") or {}).get("name", "")
            raw_args = (tc.get("function") or {}).get("arguments", "{}")
            try:
                args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
            except Exception:
                args = {}
            if not isinstance(args, dict):
                args = {}

            tool_calls_count += 1
            if fn == "run_python":
                res_str = _exec_python(
                    str(args.get("code") or ""), python_bin=python_bin,
                    display_final_expression=adviser is not None and display_final_expression,
                )
                try:
                    p = json.loads(res_str)
                    if p.get("returncode", 1) == 0:
                        python_successes += 1
                    else:
                        tool_errors_count += 1
                except Exception:
                    tool_errors_count += 1
            else:
                tool_errors_count += 1
                res_str = json.dumps({"returncode": 1, "stdout": "", "stderr": f"Unknown tool: {fn}"})

            capability_note = None
            if capabilities:
                failure = python_failure(json.loads(res_str))
                match = re.fullmatch(r"ModuleNotFoundError: No module named '([\w.]+)'", failure or "")
                if match:
                    capability_note = capabilities.observe(
                        f"Python module {match[1]}", ref=f"#{tool_calls_count}",
                        reason="the interpreter could not import that module",
                    )

            if adviser is not None and fn == "run_python":
                note = adviser.observe_call(raw_args, res_str)
                if note:
                    res_str = res_str + "\n" + note
            if retry_adviser is not None:
                note = retry_adviser.observe(fn, args, failure=python_failure(json.loads(res_str)),
                                             turn=step + 1, ref=f"#{tool_calls_count}")
                if note:
                    res_str += "\n\nEGAB advisory: " + note
            if capability_note:
                res_str += "\n\nEGAB advisory: " + capability_note

            if (adviser is not None and cite_silent_output and not cited_silent_output
                    and fn == "run_python" and step + 1 < max_turns - int(improved)):
                evidence = output_note(args.get("code"), res_str, ref=f"Receipt {len(messages) + 1}")
                if evidence:
                    res_str += "\n" + evidence
                    cited_silent_output = True

            messages.append({"role": "tool", "tool_call_id": tc_id, "name": fn, "content": res_str})
    else:
        final_text = messages[-1].get("content") or ""

    parsed = se.parse_answer(final_text) if final_text else None
    correct = bool(se.score(parsed, problem["_gold"]))
    return {
        "id": problem["_id"],
        "source": problem["_source"],
        "gold": problem["_gold"],
        "arm": arm,
        "correct": correct,
        "parsed_answer": parsed,
        "final_text": final_text,
        "model_error": model_error,
        "tool_calls": tool_calls_count,
        "tool_errors": tool_errors_count,
        "python_successes": python_successes,
        "prompt_tokens": prompt_toks,
        "completion_tokens": comp_toks,
        "total_tokens": prompt_toks + comp_toks,
        "elapsed_s": round(time.time() - t0, 2),
        "adviser_stats": (
            {"advisories_emitted": adviser.advisories_emitted, "reviews_used": adviser.reviews_used}
            if adviser is not None
            else {"advisories_emitted": 0, "reviews_used": 0}
        ),
        "messages": messages,
        "recovered_text_calls": recovered_text_calls,
        "repaired_format_requests": repaired_format_requests,
        "argument_advisories": argument_advisories,
        "final_turn_reserved": final_turn_reserved,
        "final_request": final_request,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--base-url", default="http://127.0.0.1:18879/v1")
    ap.add_argument("--model", default="qwen2.5-7b-instruct")
    ap.add_argument("--python-bin", default=DEFAULT_PYTHON_BIN)
    ap.add_argument("--arms", nargs="+", default=list(ARMS), choices=list(ARMS))
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--stride", type=int, default=1)
    ap.add_argument("--workers", type=int, default=20)
    ap.add_argument("--max-turns", type=int, default=6)
    ap.add_argument("--max-tokens", type=int, default=1536)
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--repair-tool-intent", action="store_true")
    ap.add_argument("--compact-final-evidence", action="store_true", help="Use a tool-free final request with recent successful outputs.")
    ap.add_argument("--display-final-expression", action="store_true", help="Return the final Python expression as in an interactive session.")
    ap.add_argument("--recover-multiline-tool-text", action="store_true", help="Accept literal line breaks in complete Python tool requests.")
    ap.add_argument("--include-calculation-source", action="store_true", help="Pair each final output with its script's last lines.")
    ap.add_argument("--grounded-argument-feedback", action="store_true",
                    help="Cite the actual parse diagnostic when ordinary tool-call recovery fails.")
    ap.add_argument("--cite-silent-output", action="store_true",
                    help="Cite a trailing Python expression after a successful run with empty stdout.")
    args = ap.parse_args()
    if args.include_calculation_source and not args.compact_final_evidence:
        ap.error("--include-calculation-source requires --compact-final-evidence")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    problems = load_scibench_problems()
    if args.stride > 1:
        problems = problems[:: args.stride]
    if args.limit > 0:
        problems = problems[: args.limit]

    summary: dict[str, Any] = {
        "meta": {
            "benchmark": "SciBench (10 domains numeric interactive Python)",
            "n_problems": len(problems),
            "model": args.model,
            "arms": args.arms,
            "max_turns": args.max_turns,
            "max_tokens": args.max_tokens,
            "temperature": args.temperature,
            "seed": args.seed,
            "repair_tool_intent": args.repair_tool_intent,
            "compact_final_evidence": args.compact_final_evidence,
            "display_final_expression": args.display_final_expression,
            "cite_silent_output": args.cite_silent_output,
            "recover_multiline_tool_text": args.recover_multiline_tool_text,
            "include_calculation_source": args.include_calculation_source,
            "grounded_argument_feedback": args.grounded_argument_feedback,
        },
        "arms": {},
    }

    lock = threading.Lock()
    for arm in args.arms:
        out_path = args.out_dir / f"{arm}.jsonl"
        cached: dict[str, dict[str, Any]] = {}
        if out_path.exists():
            for line in out_path.open(encoding="utf-8"):
                if line.strip():
                    rec = json.loads(line)
                    cached[rec["id"]] = rec
        pending = [p for p in problems if p["_id"] not in cached]
        print(f"[{arm}] running {len(pending)} SciBench problems (cached: {len(cached)})...", flush=True)

        rows = list(cached.values())
        with out_path.open("a", encoding="utf-8") as fh:
            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                futs = {
                    pool.submit(
                        run_problem,
                        p,
                        arm=arm,
                        base_url=args.base_url,
                        model=args.model,
                        python_bin=args.python_bin,
                        max_turns=args.max_turns,
                        max_tokens=args.max_tokens,
                        temperature=args.temperature,
                        seed=args.seed,
                        repair_tool_intent=args.repair_tool_intent,
                        compact_final_evidence=args.compact_final_evidence,
                        display_final_expression=args.display_final_expression,
                        cite_silent_output=args.cite_silent_output,
                        recover_multiline_tool_text=args.recover_multiline_tool_text,
                        include_calculation_source=args.include_calculation_source,
                        grounded_argument_feedback=args.grounded_argument_feedback,
                    ): p["_id"]
                    for p in pending
                }
                done = len(rows)
                ok = sum(1 for r in rows if r["correct"])
                for fut in as_completed(futs):
                    pid = futs[fut]
                    try:
                        res = fut.result()
                    except Exception as exc:
                        print(f"  [{arm}] worker error on {pid}: {type(exc).__name__}: {exc}", flush=True)
                        res = {
                            "id": pid,
                            "source": pid.split("_", 1)[0],
                            "gold": 0.0,
                            "arm": arm,
                            "correct": False,
                            "parsed_answer": None,
                            "final_text": "",
                            "model_error": f"WorkerException: {type(exc).__name__}: {exc}",
                            "tool_calls": 0,
                            "tool_errors": 0,
                            "python_successes": 0,
                            "prompt_tokens": 0,
                            "completion_tokens": 0,
                            "total_tokens": 0,
                            "elapsed_s": 0.0,
                            "adviser_stats": {"advisories_emitted": 0, "reviews_used": 0},
                            "messages": [],
                        }
                    done += 1
                    ok += int(res["correct"])
                    with lock:
                        fh.write(json.dumps(res, ensure_ascii=False) + "\n")
                        fh.flush()
                    rows.append(res)
                    if done % 25 == 0 or done == len(problems):
                        print(f"  [{arm}] {done}/{len(problems)} correct={ok}/{done} ({100*ok/done:.2f}%)", flush=True)

        n = len(rows)
        ok_tot = sum(1 for r in rows if r["correct"])
        summary["arms"][arm] = {
            "n": n,
            "correct": ok_tot,
            "rate": round(ok_tot / n, 4) if n else 0.0,
            "model_errors": sum(1 for r in rows if r.get("model_error")),
            "mean_tool_calls": round(sum(r["tool_calls"] for r in rows) / n, 2) if n else 0.0,
            "mean_tool_errors": round(sum(r["tool_errors"] for r in rows) / n, 2) if n else 0.0,
            "mean_tokens": round(sum(r["total_tokens"] for r in rows) / n, 1) if n else 0.0,
        }

    (args.out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
