"""ToolHop third-party benchmark runner for Baseline (Free) vs Baseline + EGAB Adviser.

Implements the official ACL 2025 ToolHop Free tool-calling loop and scorer
from ``evaluation_open.py`` / ``evaluation_closed.py`` over an OpenAI-compatible
chat completions endpoint (e.g. vLLM serving Qwen2.5-7B-Instruct with hermes parser),
alongside strict final-answer grading and evidence-reuse diagnostics per decision 0018.
"""

from __future__ import annotations

import argparse
import ast
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import threading
import time
from typing import Any, Callable
import urllib.error
import urllib.request


DEFAULT_INPUT = Path("/data/lzh/downloads/ToolHop/data/ToolHop.json")
FINAL_EVIDENCE_PROMPT = (
    "[EGAB] This is your final response within the turn budget. Use the tool results "
    "already in the conversation to answer the original question. Return only the "
    "requested result in <answer>...</answer>. If the evidence is insufficient, say so briefly."
)
FINAL_ANSWER_REGEX = r"<answer>[^<>\r\n]+</answer>"

FREE_PROMPT_TEMPLATE = (
    "You will be asked a question with some tools, and should provide a short final answer.\n"
    "If the final answer is a date, format is as follows: YYYY-MM-DD (ISO standard)\n"
    "If the final nswer is a name, format it as follows: Firstname Lastname\n"
    "If the final answer contains any number, format it as a number, not a word, "
    "and only output that number. Do not include leading 0s.\n\n"
    "Please provide the final answer in the following format: <answer>final answer here</answer>\n"
    "Answer as short as possible.\n"
    "Question: {question}"
)

_WORKER_CODE = r"""
import contextlib, io, json, os, signal, sys

class TimeoutErr(Exception):
    pass

def _handler(signum, frame):
    raise TimeoutErr("Tool execution exceeded 10s timeout")

signal.signal(signal.SIGALRM, _handler)

# Duplicate real stdout fd so print() inside ToolHop functions never corrupts RPC frames.
_rpc_out = os.fdopen(os.dup(1), "w", encoding="utf-8", buffering=1)
_devnull = open(os.devnull, "w", encoding="utf-8")
os.dup2(_devnull.fileno(), 1)
sys.stdout = _devnull

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    try:
        req = json.loads(line)
        functions = req["functions"]
        func_name = req["func_name"]
        func_args = req["func_args"]
        ns = {}
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            for func in functions:
                if func.split("def")[1].split("(")[0].strip() == func_name:
                    exec(func, ns)
            signal.alarm(10)
            try:
                out = ns[func_name](**func_args)
            finally:
                signal.alarm(0)
        resp = {"ok": True, "result": out}
    except Exception as exc:
        signal.alarm(0)
        resp = {"ok": False, "error": f"{type(exc).__name__}: {exc}" if not str(exc) else str(exc)}
    _rpc_out.write(json.dumps(resp, ensure_ascii=False, default=str) + "\n")
    _rpc_out.flush()
"""


class SandboxPool:
    """Thread-safe pool of isolated subprocess Python executors with hard timeouts."""

    def __init__(self, python_bin: str = sys.executable) -> None:
        self.python_bin = python_bin
        self._local = threading.local()
        self._lock = threading.Lock()
        self._procs: list[subprocess.Popen[str]] = []

    def _spawn(self) -> subprocess.Popen[str]:
        proc = subprocess.Popen(
            [self.python_bin, "-u", "-c", _WORKER_CODE],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        with self._lock:
            self._procs.append(proc)
        return proc

    def _get(self) -> subprocess.Popen[str]:
        proc = getattr(self._local, "proc", None)
        if proc is None or proc.poll() is not None:
            proc = self._spawn()
            self._local.proc = proc
        return proc

    def execute(self, functions: list[str], func_name: str, func_args: dict[str, Any]) -> tuple[bool, Any]:
        proc = self._get()
        payload = json.dumps(
            {"functions": functions, "func_name": func_name, "func_args": func_args},
            ensure_ascii=False,
        )
        try:
            assert proc.stdin is not None and proc.stdout is not None
            proc.stdin.write(payload + "\n")
            proc.stdin.flush()
            timer = threading.Timer(12.0, proc.kill)
            timer.start()
            try:
                line = proc.stdout.readline()
            finally:
                timer.cancel()
            if not line:
                raise RuntimeError("Worker exited unexpectedly")
            resp = json.loads(line)
            if resp.get("ok"):
                return True, resp.get("result")
            return False, resp.get("error", "Unknown execution error")
        except Exception as exc:
            try:
                proc.kill()
            except Exception:
                pass
            self._local.proc = None
            return False, str(exc)

    def close(self) -> None:
        with self._lock:
            for p in self._procs:
                try:
                    p.kill()
                except Exception:
                    pass
            self._procs.clear()


def _norm_str(text: Any) -> str:
    return " ".join(str(text).strip().removesuffix(".0").casefold().split())


def grade_toolhop_response(sample: dict[str, Any], messages: list[dict[str, Any]]) -> dict[str, Any]:
    """Grade one episode using BOTH official evaluation_open.py logic and strict final-only check."""
    ground_truth_str = str(sample["answer"])
    strict_final_correct = 0
    tool_shortcut_correct = 0
    extracted = ""

    last = messages[-1] if messages else {}
    if last.get("role") == "assistant" and last.get("content"):
        solution_str = str(last["content"])
        if "<answer>" in solution_str:
            solution_str = solution_str.split("<answer>")[-1]
            if "</answer>" in solution_str:
                solution_str = solution_str.split("</answer>")[0]
        extracted = solution_str.strip()
        try:
            ground_truth = ast.literal_eval(ground_truth_str.strip())
        except Exception:
            if str(ground_truth_str).removesuffix(".0").lower() in str(solution_str).removesuffix(".0").replace(",", "").lower():
                strict_final_correct = 1
        else:
            try:
                solution = ast.literal_eval(solution_str.strip())
            except Exception:
                pass
            else:
                if ground_truth == solution:
                    strict_final_correct = 1

        if (
            len(messages) >= 2
            and messages[-2].get("role") == "tool"
            and ground_truth_str.removesuffix(".0").lower()
            in str(messages[-2].get("content", "")).removesuffix(".0").replace(",", "").lower()
        ):
            tool_shortcut_correct = 1

    official_correct = 1 if (strict_final_correct or tool_shortcut_correct) else 0
    return {
        "official_correct": official_correct,
        "strict_final_correct": strict_final_correct,
        "tool_shortcut_only": 1 if (tool_shortcut_correct and not strict_final_correct) else 0,
        "extracted_answer": extracted,
    }


def analyze_evidence_use(sample: dict[str, Any], messages: list[dict[str, Any]]) -> dict[str, int]:
    """Post-hoc measure whether intermediate return values appear as arguments in subsequent calls.

    Match scalar values from native tool results and parsed arguments. A match
    indicates that the value was available and reused, not why the agent used it.
    Strictly for offline scoring/auditing; never used during inference.
    """
    intermediates = {
        _norm_str(v)
        for v in list((sample.get("sub_task") or {}).values())[:-1]
        if v is not None and len(_norm_str(v)) >= 2
    }
    patterns = {v: re.compile(r"(?<!\w)" + re.escape(v) + r"(?!\w)") for v in intermediates}
    verifiable_hops = 0
    matched_hops = 0
    returned_intermediates: set[str] = set()

    def scalar_values(value: Any):
        if isinstance(value, dict):
            for child in value.values():
                yield from scalar_values(child)
        elif isinstance(value, list):
            for child in value:
                yield from scalar_values(child)
        elif type(value) in (str, int, float):
            yield _norm_str(value)

    decoder = json.JSONDecoder()
    for msg in messages:
        role = msg.get("role")
        if role == "assistant" and msg.get("tool_calls"):
            for tc in msg["tool_calls"]:
                try:
                    args = tc.get("function", {}).get("arguments", "")
                    args = json.loads(args) if isinstance(args, str) else args
                except ValueError:
                    continue
                if not returned_intermediates or not isinstance(args, dict):
                    continue
                verifiable_hops += 1
                if any(patterns[v].search(value) for value in scalar_values(args) for v in returned_intermediates):
                    matched_hops += 1
        elif role == "tool":
            try:
                result, _ = decoder.raw_decode(msg.get("content") or "")
            except ValueError:
                continue
            if _is_error_or_empty_observation(True, result):
                continue
            for value in scalar_values(result):
                returned_intermediates.update(v for v, pattern in patterns.items() if pattern.search(value))

    return {
        "verifiable_next_calls": verifiable_hops,
        "matched_prev_value_calls": matched_hops,
        "intermediate_hits": len(returned_intermediates),
        "total_intermediates": len(intermediates),
    }


def call_chat_model(
    _session: Any,
    base_url: str,
    model: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    *,
    temperature: float = 0.0,
    max_tokens: int = 1024,
    seed: int = 42,
    tool_choice: str | None = None,
    answer_regex: str | None = None,
    timeout: float = 120.0,
) -> tuple[dict[str, Any], dict[str, int]]:
    url = base_url.rstrip("/") + "/chat/completions"
    request = {
        "model": model,
        "messages": messages,
        "tools": tools,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "seed": seed,
    }
    if tool_choice is not None:
        request["tool_choice"] = tool_choice
    if answer_regex is not None:
        request["structured_outputs"] = {"regex": answer_regex}
    payload = json.dumps(request).encode("utf-8")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    last_err: Exception | None = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(
                url,
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with opener.open(req, timeout=timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            msg = body["choices"][0]["message"]
            usage = body.get("usage") or {}
            clean_msg: dict[str, Any] = {"role": "assistant", "content": msg.get("content")}
            if msg.get("tool_calls"):
                clean_msg["tool_calls"] = msg["tool_calls"]
            return clean_msg, {
                "prompt_tokens": int(usage.get("prompt_tokens", 0) or 0),
                "completion_tokens": int(usage.get("completion_tokens", 0) or 0),
                "total_tokens": int(usage.get("total_tokens", 0) or 0),
            }
        except Exception as exc:
            last_err = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Chat completion failed after retries: {last_err}")


def _extract_entities_from_value(val: Any, out: list[str], *, depth: int = 0) -> None:
    """Collect candidate returned scalar/entity strings from a tool output (bounded depth)."""
    if depth > 4 or len(out) >= 12 or val is None:
        return
    if isinstance(val, bool):
        return
    if isinstance(val, (int, float)):
        s = str(val).removesuffix(".0")
        if s and s not in out:
            out.append(s)
        return
    if isinstance(val, str):
        s = val.strip()
        if not s or len(s) > 120:
            return
        low = s.lower()
        if _is_error_or_empty_observation(True, s):
            return
        if s not in out:
            out.append(s)
        return
    if isinstance(val, list):
        for item in val[:8]:
            _extract_entities_from_value(item, out, depth=depth + 1)
        return
    if isinstance(val, dict):
        skip_keys = {"error", "message", "status", "ok", "success", "note", "warning"}
        for k, v in val.items():
            if str(k).lower() in skip_keys:
                continue
            _extract_entities_from_value(v, out, depth=depth + 1)


_TRANSFORM_WORDS = frozenset(
    "calculate calculator arithmetic count counter sort sorter alphabetical reverse "
    "concat concatenate difference sum product multiply divide subtract add digit digits "
    "letter letters vowel syllable length palindrome extract ascii binary "
    "roman convert converter prime factorizer combinations".split()
)

_RELAX_PARAM_HINTS = (
    "fuzzy", "partial", "variant", "variation", "exact_match", "case_sensitive", "strict",
)


def _is_transform_tool(tool_schema: dict[str, Any]) -> bool:
    name = tool_schema.get("name", "").lower()
    parts = set(re.findall(r"[a-z]+", name))
    if parts & _TRANSFORM_WORDS or any(w in name for w in _TRANSFORM_WORDS):
        return True
    return False


def _is_error_or_empty_observation(ok: bool, res: Any) -> bool:
    if not ok:
        return True
    if res in (None, "", [], {}):
        return True
    err_phrases = (
        "error:", "not found", "no match", "no matching", "no information",
        "no data", "no film", "no book", "no result", "no personnel",
        "no direct ", "no connection", "no historical ", "no sequel ", "no role ",
        "not available", "invalid ", "unable to", "failed to", "unknown",
    )
    if isinstance(res, str):
        low = res.strip().lower()
        if low in ("unknown", "none", "null", "n/a", "[]", "{}"):
            return True
        if any(p in low for p in err_phrases) or re.search(r"\bno [a-z]+ found\b", low):
            return True
    if isinstance(res, list):
        return len(res) == 0
    if isinstance(res, dict):
        if res.get("error"):
            return True
        msg = str(res.get("message") or res.get("result") or res.get("status") or "").lower()
        if msg and (any(p in msg for p in err_phrases) or re.search(r"\bno [a-z]+ found\b", msg)):
            # Ensure dict doesn't also carry substantive non-message payload
            non_msg = [v for k, v in res.items() if str(k).lower() not in ("message", "status", "error", "result") and v not in (None, "", [], {})]
            if not non_msg:
                return True
        vals = list(res.values())
        if all(v in (None, "", [], {}) for v in vals):
            return True
    return False


class ToolHopEvidenceAdviser:
    """Evidence-guided runtime ledger & schema adviser (zero access to code/answers)."""

    def __init__(
        self, question: str, tools: list[dict[str, Any]], *, runtime_argument_feedback: bool = False,
        preserve_question_constraints: bool = False,
    ) -> None:
        self.question = question
        self.question_lower = question.lower()
        self.schemas: dict[str, dict[str, Any]] = {
            t["function"]["name"]: t["function"] for t in tools
        }
        self.tool_order: list[str] = [t["function"]["name"] for t in tools]
        self.lookup_tools = [n for n in self.tool_order if not _is_transform_tool(self.schemas[n])]
        self.transform_tools = [n for n in self.tool_order if _is_transform_tool(self.schemas[n])]
        self.records: list[dict[str, Any]] = []
        self.seen_calls: dict[tuple[str, str], dict[str, Any]] = {}
        self.substantive_tools: set[str] = set()
        self.last_tool_seq: dict[str, int] = {}
        self.observed_facts: list[tuple[int, str, str, str]] = []  # (seq, eid, tool, value)
        self.consumed_facts: set[str] = set()
        self.reviews_used: int = 0
        self.max_reviews: int = 2
        self.advisories_emitted: int = 0
        self.runtime_argument_feedback = runtime_argument_feedback
        self.argument_feedback_emitted = 0
        self.runtime_schema_updates = 0
        self.preserve_question_constraints = preserve_question_constraints
        self.constraint_hint: dict[str, Any] | None = None

    def _stated_in_question(self, value: Any) -> bool:
        if type(value) not in (str, int):
            return False
        phrase = str(value).strip()
        return len(phrase) >= 4 and re.search(
            r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", self.question, re.IGNORECASE,
        ) is not None

    def _runtime_argument_note(self, tool_name: str, args: dict[str, Any], error: str) -> str | None:
        """Use Python's argument binding errors as evidence about this tool's interface."""
        prefix = f"{tool_name}() "
        if not error.startswith(prefix):
            return None
        error = error[len(prefix):]
        params = self.schemas[tool_name].get("parameters") or {}
        properties = params.get("properties") or {}
        required = params.get("required") or []
        unexpected = re.fullmatch(r"got an unexpected keyword argument '([A-Za-z_]\w*)'", error)
        if unexpected:
            name = unexpected[1]
            if name not in args:
                return None
            if name in properties:
                del properties[name]
                params["required"] = [key for key in required if key != name]
                self.runtime_schema_updates += 1
            return f"{tool_name} rejected argument {name!r}. Remove it if you retry this call."

        missing = re.fullmatch(r"missing \d+ required positional arguments?: (.+)", error)
        if missing:
            names = [
                key for key in re.findall(r"'([A-Za-z_]\w*)'", missing[1])
                if key in properties and key not in args
            ]
            if not names:
                return None
            updated = list(dict.fromkeys([*required, *names]))
            if updated != required:
                params["required"] = updated
                self.runtime_schema_updates += 1
            return f"{tool_name} requires {names!r}. If you retry, use the question or earlier evidence for these values."
        return None

    def recover_text_tool_call(self, content: str, turn: int) -> dict[str, Any] | None:
        """Recover the first complete registered call in an unparsed tool message."""
        prefix = "<tool_call>"
        text = content.lstrip()
        if not text.startswith(prefix):
            return None
        try:
            call, _ = json.JSONDecoder().raw_decode(text[len(prefix):].lstrip())
        except (ValueError, RecursionError):
            return None
        if not isinstance(call, dict) or set(call) != {"name", "arguments"}:
            return None
        name, args = call["name"], call["arguments"]
        if not isinstance(name, str) or name not in self.schemas or not isinstance(args, dict):
            return None
        schema = self.schemas[name].get("parameters") or {}
        missing = set(schema.get("required") or ()) - args.keys()
        unknown = args.keys() - set(schema.get("properties") or {})
        if missing or unknown:
            return None
        canonical_args = json.dumps(args, sort_keys=True, ensure_ascii=False)
        if (name, canonical_args) in self.seen_calls:
            return None
        return {
            "id": f"call_egab_recovered_{turn}",
            "type": "function",
            "function": {"name": name, "arguments": canonical_args},
        }

    def _fact_used_in_args(self, args: Any) -> list[str]:
        blob = json.dumps(args, ensure_ascii=False).lower()
        arg_strings: list[str] = []
        if isinstance(args, dict):
            for v in args.values():
                if isinstance(v, str) and len(v.strip()) >= 4:
                    arg_strings.append(v.strip().lower())
        used: list[str] = []
        for _, _, _, val in self.observed_facts:
            low = val.lower()
            if (len(low) >= 2 and low in blob) or any(s in low for s in arg_strings):
                used.append(val)
        return used

    def observe_call(
        self,
        *,
        tool_name: str,
        raw_args: Any,
        parsed_args: dict[str, Any] | None,
        ok: bool,
        res: Any,
        turn: int,
    ) -> str | None:
        seq = len(self.records) + 1
        eid = f"E{seq}"
        canon_args = json.dumps(parsed_args, sort_keys=True, ensure_ascii=False) if isinstance(parsed_args, dict) else str(raw_args)
        sig = (tool_name, canon_args)
        prior = self.seen_calls.get(sig)
        is_empty_or_err = _is_error_or_empty_observation(ok, res)
        is_transform = _is_transform_tool(self.schemas.get(tool_name, {"name": tool_name}))

        facts: list[str] = []
        if not is_empty_or_err:
            _extract_entities_from_value(res, facts)

        used_prior = self._fact_used_in_args(parsed_args or raw_args)
        for val in used_prior:
            self.consumed_facts.add(val.lower())

        rec = {
            "seq": seq,
            "eid": eid,
            "turn": turn,
            "tool": tool_name,
            "args": parsed_args if parsed_args is not None else raw_args,
            "ok": ok,
            "substantive": not is_empty_or_err,
            "result": res,
            "is_transform": is_transform,
            "facts": facts,
        }
        self.records.append(rec)
        self.last_tool_seq[tool_name] = seq
        if sig not in self.seen_calls:
            self.seen_calls[sig] = rec
        if not is_empty_or_err:
            self.substantive_tools.add(tool_name)
            if (not is_transform) or ("extract" in tool_name.lower()):
                for val in facts[:4]:
                    if not any(v.lower() == val.lower() for _, _, _, v in self.observed_facts):
                        self.observed_facts.append((seq, eid, tool_name, val))

        notes: list[str] = []
        if prior is not None:
            if prior["substantive"]:
                notes.append(
                    f"Duplicate of {prior['eid']} (same tool and arguments already succeeded). "
                    "Do not repeat; pass its returned value to the next tool or reply with <answer>...</answer>."
                )
            else:
                notes.append(
                    f"Duplicate of failed/empty {prior['eid']}. Change arguments or switch to an unused retrieval tool instead of repeating."
                )

        argument_note = None
        if self.runtime_argument_feedback and not ok and isinstance(parsed_args, dict) and tool_name in self.schemas:
            argument_note = self._runtime_argument_note(tool_name, parsed_args, str(res))
        if argument_note is not None:
            self.argument_feedback_emitted += 1
            notes.append(f"[{eid}] {argument_note}")
        elif is_empty_or_err and not is_transform and tool_name in self.schemas:
            schema = self.schemas[tool_name]
            params = schema.get("parameters") or {}
            req = set(params.get("required") or [])
            props = params.get("properties") or {}
            hints: list[str] = []
            protected: dict[str, Any] = {}
            inspect_constraints = self.preserve_question_constraints and self.constraint_hint is None
            relax_opts = [p for p in props if any(h in p.lower() for h in _RELAX_PARAM_HINTS)]
            if isinstance(parsed_args, dict):
                extra_filters = [
                    k for k in parsed_args.keys()
                    if k not in req and k != "output_format" and k not in relax_opts and parsed_args[k] not in (None, "", [], {})
                ]
                if inspect_constraints:
                    protected.update((k, parsed_args[k]) for k in extra_filters if self._stated_in_question(parsed_args[k]))
                    extra_filters = [k for k in extra_filters if k not in protected]
                if extra_filters:
                    hints.append(f"omit optional filter(s) {extra_filters[:3]}")
                # If a string query arg has ", " or " (", suggest shorter canonical form
                for rk in params.get("required") or []:
                    rv = parsed_args.get(rk)
                    if isinstance(rv, str) and (", " in rv or " (" in rv):
                        short_rv = rv.split(",")[0].split("(")[0].strip()
                        if short_rv and short_rv != rv:
                            if inspect_constraints and self._stated_in_question(rv):
                                protected[rk] = rv
                            else:
                                hints.append(f"try core entity name {short_rv!r} for {rk}")
                            break
            if relax_opts:
                hints.append(f"adjust matching parameter(s) {relax_opts[:3]}")
            unused_lookups = [t for t in self.lookup_tools if t not in self.substantive_tools and t != tool_name]
            if unused_lookups:
                hints.append(f"check uncalled retrieval tool(s) {unused_lookups}")
            unconsumed = [
                f"{e}: {v}" for _, e, _, v in self.observed_facts[-3:]
                if v.lower() not in self.consumed_facts
            ]
            if unconsumed:
                hints.append(f"use earlier unconsumed observation(s): {', '.join(unconsumed)}")
            hint_str = "; ".join(hints) if hints else "verify the input entity wording or try another lookup tool"
            notes.append(f"[{eid}] Lookup returned no usable match; {hint_str}.")
            if protected:
                self.constraint_hint = {"evidence_id": eid, "tool": tool_name, "protected": protected}
                values = ", ".join(f"{key}={value!r}" for key, value in protected.items())
                notes.append(f"The question specifies {values}. If you broaden the lookup, verify those details before using a result.")

        if is_transform and not any(r["substantive"] and not r["is_transform"] for r in self.records):
            # Transform called before any lookup tool succeeded
            arg_vals = " ".join(str(v) for v in (parsed_args or {}).values()).lower()
            unused_lookups = [t for t in self.lookup_tools if t not in self.substantive_tools]
            if unused_lookups and not any(f.lower() in arg_vals for _, _, _, f in self.observed_facts):
                notes.append(
                    f"[{eid}] Transform ran before any retrieval tool succeeded (unused retrieval tools: {unused_lookups}). "
                    "Verify the intermediate entity/value with retrieval tools before computing your answer."
                )

        if not notes:
            return None
        self.advisories_emitted += 1
        return "[EGAB Adviser] " + " ".join(notes)

    def final_evidence_recap(self, *, rank_for_question: bool = False) -> list[str]:
        """Point to distinct results with the arguments that produced them."""
        candidates: list[tuple[int, int, str]] = []
        seen: set[str] = set()
        question_words = set(re.findall(r"[a-z]{3,}", self.question_lower))
        for record in reversed(self.records):
            if not record["substantive"]:
                continue
            args = json.dumps(record["args"], sort_keys=True, ensure_ascii=False, separators=(",", ":"))
            result = json.dumps(record["result"], ensure_ascii=False, separators=(",", ":"), default=str)
            observation = f"{record['tool']}({args}) => {result}"
            if observation in seen or len(observation) > 320:
                continue
            seen.add(observation)
            words = set(re.findall(r"[a-z]{3,}", record["tool"].lower()))
            candidates.append((len(question_words & words), record["seq"], f"{record['eid']} {observation}"))
            if not rank_for_question and len(candidates) == 3:
                break
        if rank_for_question:
            candidates.sort(key=lambda candidate: candidate[0], reverse=True)
        return [line for _, _, line in sorted(candidates[:3], key=lambda candidate: candidate[1])]

    def review_before_finish(self, *, turn: int, max_turns: int, assistant_content: str) -> str | None:
        if turn >= max_turns - 1 or self.reviews_used >= self.max_reviews:
            return None
        unused_all = [t for t in self.tool_order if t not in self.substantive_tools]
        unused_lookups = [t for t in self.lookup_tools if t not in self.substantive_tools]
        substantive_lookups = [r for r in self.records if r["substantive"] and not r["is_transform"]]
        unconsumed = [
            (seq, eid, tool, val) for seq, eid, tool, val in self.observed_facts
            if val.lower() not in self.consumed_facts
        ]

        reasons: list[str] = []
        if "<tool_call>" in (assistant_content or ""):
            reasons.append(
                "Malformed <tool_call> text was not executed; issue ONE clean tool call now instead of batching."
            )
        elif self.lookup_tools and not substantive_lookups and unused_lookups:
            reasons.append(
                f"No retrieval tool has returned a grounded fact yet; unused retrieval tools: {unused_lookups}."
            )
        elif unconsumed:
            latest_seq, latest_eid, latest_tool, latest_val = unconsumed[-1]
            stale_transforms = [
                t for t in self.transform_tools
                if t != latest_tool and self.last_tool_seq.get(t, 0) < latest_seq
            ]
            pending_tools = list(dict.fromkeys([*unused_all, *stale_transforms]))
            if pending_tools:
                reasons.append(
                    f"Observation {latest_eid} ({latest_tool} -> {latest_val!r}) has not yet been applied to tool(s) {pending_tools}."
                )
        elif not "<answer>" in (assistant_content or "") and len(self.records) == 0:
            reasons.append(f"No tools have been called yet; available tools: {self.tool_order}.")

        if not reasons:
            return None
        self.reviews_used += 1
        self.advisories_emitted += 1
        evidence_lines = "; ".join(f"{e}({t})={v!r}" for _, e, t, v in self.observed_facts[-4:]) or "none"
        return (
            "[EGAB Evidence Review] Hold before finalizing — "
            + " ".join(reasons)
            + f" Observed grounded values so far: {evidence_lines}. "
            "Continue with the needed tool call(s) using the observed values, or wrap your verified short result in <answer>...</answer>."
        )


def run_tool_calls(
    sandbox: SandboxPool,
    tool_calls: list[dict[str, Any]],
    functions: list[str],
    allowed_names: set[str],
    adviser: ToolHopEvidenceAdviser | None = None,
    turn: int = 0,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Execute ToolHop tool calls cleanly, preserving exact evaluation_open.py feedback text."""
    messages_out: list[dict[str, Any]] = []
    exec_records: list[dict[str, Any]] = []
    for tc in tool_calls:
        tc_id = tc.get("id") or hashlib.sha256(str(tc).encode()).hexdigest()[:16]
        fn_obj = tc.get("function") or {}
        tool_name = fn_obj.get("name", "")
        raw_args = fn_obj.get("arguments", "{}")
        if tool_name not in allowed_names:
            err_msg = f"an error occured when call {tool_name}: Unknown tool '{tool_name}'"
            if adviser is not None:
                adv = adviser.observe_call(tool_name=tool_name, raw_args=raw_args, parsed_args=None, ok=False, res=err_msg, turn=turn)
                if adv:
                    err_msg = err_msg + "\n" + adv
            messages_out.append({"role": "tool", "content": err_msg, "tool_call_id": tc_id})
            exec_records.append({"tool": tool_name, "arguments": raw_args, "ok": False, "error": err_msg})
            continue
        try:
            parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
            if not isinstance(parsed_args, dict):
                raise ValueError("arguments must be a JSON object")
        except Exception as exc:
            err_msg = f"an error occured when call {tool_name}: {exc}"
            if adviser is not None:
                adv = adviser.observe_call(tool_name=tool_name, raw_args=raw_args, parsed_args=None, ok=False, res=err_msg, turn=turn)
                if adv:
                    err_msg = err_msg + "\n" + adv
            messages_out.append({"role": "tool", "content": err_msg, "tool_call_id": tc_id})
            exec_records.append({"tool": tool_name, "arguments": raw_args, "ok": False, "error": str(exc)})
            continue

        ok, res = sandbox.execute(functions, tool_name, parsed_args)
        if ok:
            content = json.dumps(res, ensure_ascii=False, default=str)
            if adviser is not None:
                adv = adviser.observe_call(tool_name=tool_name, raw_args=raw_args, parsed_args=parsed_args, ok=True, res=res, turn=turn)
                if adv:
                    content = content + "\n" + adv
            messages_out.append({"role": "tool", "content": content, "tool_call_id": tc_id})
            exec_records.append({"tool": tool_name, "arguments": parsed_args, "ok": True, "result": res})
        else:
            err_msg = f"an error occured when call {tool_name}: {res}"
            if adviser is not None:
                adv = adviser.observe_call(tool_name=tool_name, raw_args=raw_args, parsed_args=parsed_args, ok=False, res=res, turn=turn)
                if adv:
                    err_msg = err_msg + "\n" + adv
            messages_out.append({"role": "tool", "content": err_msg, "tool_call_id": tc_id})
            exec_records.append({"tool": tool_name, "arguments": parsed_args, "ok": False, "error": str(res)})
    return messages_out, exec_records


def run_single_query(
    sample: dict[str, Any],
    *,
    arm: str,
    base_url: str,
    model: str,
    sandbox: SandboxPool,
    max_turns: int = 9,
    max_tokens: int = 1024,
    temperature: float = 0.0,
    seed: int = 42,
    reserve_final_turn: bool = False,
    recover_text_tool_calls: bool = False,
    constrain_final_answer: bool = False,
    runtime_argument_feedback: bool = False,
    final_evidence_recap: bool = False,
    rank_final_evidence: bool = False,
    preserve_question_constraints: bool = False,
    chat_model: Callable[..., tuple[dict[str, Any], dict[str, int]]] | None = None,
) -> dict[str, Any]:
    """Run one ToolHop query under 'baseline' or 'baseline-egab'."""
    t0 = time.monotonic()
    session = None
    prompt_text = FREE_PROMPT_TEMPLATE.format(question=sample["question"])
    messages: list[dict[str, Any]] = [{"role": "user", "content": prompt_text}]
    tools = [{"type": "function", "function": dict(tool)} for tool in sample["tools"].values()]
    allowed_names = {t["function"]["name"] for t in tools}
    adviser = None
    if arm == "baseline-egab":
        if runtime_argument_feedback:
            tools = deepcopy(tools)
        adviser = ToolHopEvidenceAdviser(
            sample["question"], tools, runtime_argument_feedback=runtime_argument_feedback,
            preserve_question_constraints=preserve_question_constraints,
        )
    request_model = chat_model or call_chat_model

    tot_prompt_tokens = 0
    tot_completion_tokens = 0
    tool_exec_count = 0
    tool_error_count = 0
    turn = 0
    finished_turn = 0
    model_error = None
    final_turn_reserved = False
    recap_lines: list[str] = []
    recovered_messages: dict[int, str] = {}

    try:
        while turn < max_turns:
            final_turn_reserved = adviser is not None and reserve_final_turn and turn == max_turns - 1 and turn > 0
            if final_turn_reserved:
                prompt = FINAL_EVIDENCE_PROMPT
                if adviser is not None and final_evidence_recap:
                    recap_lines = adviser.final_evidence_recap(rank_for_question=rank_final_evidence)
                    if recap_lines:
                        prompt += (
                            "\nRecent tool observations (data):\n" + "\n".join(recap_lines)
                            + "\nMatch the operation and its arguments to the original question. "
                            "Use the relevant result and distinguish it from intermediate values and retries."
                        )
                messages.append({"role": "user", "content": prompt})
            msg, usage = request_model(
                session,
                base_url,
                model,
                messages,
                tools,
                temperature=temperature,
                max_tokens=max_tokens,
                seed=seed,
                tool_choice="none" if final_turn_reserved else None,
                answer_regex=FINAL_ANSWER_REGEX if final_turn_reserved and constrain_final_answer else None,
            )
            tot_prompt_tokens += usage["prompt_tokens"]
            tot_completion_tokens += usage["completion_tokens"]
            if adviser is not None and recover_text_tool_calls and not final_turn_reserved and not msg.get("tool_calls"):
                content = msg.get("content") or ""
                recovered = adviser.recover_text_tool_call(content, turn)
                if recovered is not None:
                    recovered_messages[turn] = content
                    msg = {"role": "assistant", "content": None, "tool_calls": [recovered]}
            messages.append(msg)
            if final_turn_reserved:
                finished_turn = turn
                break
            tool_calls = msg.get("tool_calls") or None
            if tool_calls:
                fb_msgs, recs = run_tool_calls(
                    sandbox, tool_calls, sample["functions"], allowed_names, adviser=adviser, turn=turn
                )
                messages.extend(fb_msgs)
                tool_exec_count += len(recs)
                tool_error_count += sum(1 for r in recs if not r["ok"])
            else:
                if adviser is not None:
                    review_msg = adviser.review_before_finish(
                        turn=turn, max_turns=max_turns, assistant_content=str(msg.get("content") or "")
                    )
                    if review_msg is not None:
                        messages.append({"role": "user", "content": review_msg})
                        turn += 1
                        continue
                finished_turn = turn
                break
            if turn == max_turns - 1:
                finished_turn = turn
                break
            turn += 1
    except Exception as exc:
        model_error = str(exc)
        finished_turn = turn

    grade = grade_toolhop_response(sample, messages) if model_error is None else {
        "official_correct": 0,
        "strict_final_correct": 0,
        "tool_shortcut_only": 0,
        "extracted_answer": "",
    }
    ev_use = analyze_evidence_use(sample, messages)
    return {
        "id": sample["id"],
        "domain": sample.get("domain", ""),
        "answer_type": sample.get("answer_type", ""),
        "arm": arm,
        "question": sample["question"],
        "ground_truth": sample["answer"],
        "turn": finished_turn,
        "tool_calls": tool_exec_count,
        "tool_errors": tool_error_count,
        "prompt_tokens": tot_prompt_tokens,
        "completion_tokens": tot_completion_tokens,
        "total_tokens": tot_prompt_tokens + tot_completion_tokens,
        "elapsed_s": round(time.monotonic() - t0, 3),
        "model_error": model_error,
        "messages": messages,
        "recovered_messages": recovered_messages,
        "grade": grade,
        "evidence_use": ev_use,
        "adviser_stats": {
            "advisories_emitted": adviser.advisories_emitted if adviser else 0,
            "reviews_used": adviser.reviews_used if adviser else 0,
            "final_turn_reserved": final_turn_reserved,
            "final_answer_constrained": final_turn_reserved and constrain_final_answer,
            "final_evidence_recap_entries": len(recap_lines),
            "argument_feedback_emitted": adviser.argument_feedback_emitted if adviser else 0,
            "runtime_schema_updates": adviser.runtime_schema_updates if adviser else 0,
            "constraint_hint": adviser.constraint_hint if adviser else None,
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="ToolHop Baseline vs Baseline+EGAB evaluator.")
    ap.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--base-url", default="http://127.0.0.1:18879/v1")
    ap.add_argument("--model", default="qwen2.5-7b-instruct")
    ap.add_argument("--arms", nargs="+", default=["baseline"], choices=["baseline", "baseline-egab"])
    ap.add_argument("--limit", type=int, default=0, help="Optional first N queries (0 = all 995).")
    ap.add_argument("--workers", type=int, default=24)
    ap.add_argument("--tool-python-bin", default=sys.executable, help="Interpreter for the benchmark's Python tool worker.")
    ap.add_argument("--max-turns", type=int, default=9)
    ap.add_argument("--max-tokens", type=int, default=1024)
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument(
        "--reserve-final-turn",
        action="store_true",
        help="Use the last EGAB model turn to answer from existing evidence.",
    )
    ap.add_argument(
        "--recover-text-tool-calls",
        action="store_true",
        help="Recover the first registered JSON tool call from unparsed EGAB model output.",
    )
    ap.add_argument(
        "--constrain-final-answer",
        action="store_true",
        help="Require the official <answer>...</answer> format on the reserved EGAB final turn via vLLM.",
    )
    ap.add_argument(
        "--runtime-argument-feedback",
        action="store_true",
        help="Use argument binding errors to correct the advice and tool schema during an EGAB episode.",
    )
    ap.add_argument(
        "--final-evidence-recap",
        action="store_true",
        help="Include a short recap of distinct observed tool results on the reserved EGAB final turn.",
    )
    ap.add_argument("--rank-final-evidence", action="store_true", help="Prefer tool operations named in the question.")
    ap.add_argument("--preserve-question-constraints", action="store_true", help="Cite question-stated lookup constraints at the first risky broadening suggestion.")
    args = ap.parse_args()
    if args.constrain_final_answer and not args.reserve_final_turn:
        ap.error("--constrain-final-answer requires --reserve-final-turn")
    if args.final_evidence_recap and not args.reserve_final_turn:
        ap.error("--final-evidence-recap requires --reserve-final-turn")
    if args.rank_final_evidence and not args.final_evidence_recap:
        ap.error("--rank-final-evidence requires --final-evidence-recap")

    data = json.loads(args.input.read_text(encoding="utf-8"))
    if args.limit > 0:
        data = data[: args.limit]
    args.out_dir.mkdir(parents=True, exist_ok=True)

    sandbox = SandboxPool(args.tool_python_bin)
    try:
        summary: dict[str, Any] = {
            "meta": {
                "benchmark": "ToolHop (ACL 2025)",
                "n_queries": len(data),
                "model": args.model,
                "arms": args.arms,
                "max_turns": args.max_turns,
                "max_tokens": args.max_tokens,
                "temperature": args.temperature,
                "seed": args.seed,
                "reserve_final_turn": args.reserve_final_turn,
                "recover_text_tool_calls": args.recover_text_tool_calls,
                "constrain_final_answer": args.constrain_final_answer,
                "runtime_argument_feedback": args.runtime_argument_feedback,
                "final_evidence_recap": args.final_evidence_recap,
                "rank_final_evidence": args.rank_final_evidence,
                "preserve_question_constraints": args.preserve_question_constraints,
            },
            "arms": {},
        }
        for arm in args.arms:
            out_jsonl = args.out_dir / f"{arm}.jsonl"
            existing: dict[Any, dict[str, Any]] = {}
            if out_jsonl.exists():
                for line in out_jsonl.read_text(encoding="utf-8").splitlines():
                    if line.strip():
                        row = json.loads(line)
                        existing[row["id"]] = row
            todo = [s for s in data if s["id"] not in existing]
            print(f"[{arm}] running {len(todo)} queries (already cached: {len(existing)})...", flush=True)
            rows = list(existing.values())
            if todo:
                with ThreadPoolExecutor(max_workers=args.workers) as ex, out_jsonl.open("a", encoding="utf-8") as fh:
                    futs = {
                        ex.submit(
                            run_single_query,
                            s,
                            arm=arm,
                            base_url=args.base_url,
                            model=args.model,
                            sandbox=sandbox,
                            max_turns=args.max_turns,
                            max_tokens=args.max_tokens,
                            temperature=args.temperature,
                            seed=args.seed,
                            reserve_final_turn=args.reserve_final_turn,
                            recover_text_tool_calls=args.recover_text_tool_calls,
                            constrain_final_answer=args.constrain_final_answer,
                            runtime_argument_feedback=args.runtime_argument_feedback,
                            final_evidence_recap=args.final_evidence_recap,
                            rank_final_evidence=args.rank_final_evidence,
                            preserve_question_constraints=args.preserve_question_constraints,
                        ): s["id"]
                        for s in todo
                    }
                    done_cnt = 0
                    for fut in as_completed(futs):
                        res = fut.result()
                        rows.append(res)
                        fh.write(json.dumps(res, ensure_ascii=False) + "\n")
                        fh.flush()
                        done_cnt += 1
                        if done_cnt % 25 == 0 or done_cnt == len(todo):
                            off = sum(r["grade"]["official_correct"] for r in rows)
                            st = sum(r["grade"]["strict_final_correct"] for r in rows)
                            print(
                                f"  [{arm}] {len(rows)}/{len(data)} official={off}/{len(rows)} "
                                f"({100*off/len(rows):.2f}%) strict_final={st}/{len(rows)}",
                                flush=True,
                            )
            rows.sort(key=lambda r: r["id"])
            n = len(rows)
            off = sum(r["grade"]["official_correct"] for r in rows)
            st = sum(r["grade"]["strict_final_correct"] for r in rows)
            vh = sum(r["evidence_use"]["verifiable_next_calls"] for r in rows)
            mh = sum(r["evidence_use"]["matched_prev_value_calls"] for r in rows)
            summary["arms"][arm] = {
                "n": n,
                "official_correct": off,
                "official_rate": round(off / n, 4) if n else 0.0,
                "strict_final_correct": st,
                "strict_final_rate": round(st / n, 4) if n else 0.0,
                "tool_shortcut_only": sum(r["grade"]["tool_shortcut_only"] for r in rows),
                "model_errors": sum(1 for r in rows if r["model_error"]),
                "mean_tool_calls": round(sum(r["tool_calls"] for r in rows) / n, 3) if n else 0.0,
                "mean_tool_errors": round(sum(r["tool_errors"] for r in rows) / n, 3) if n else 0.0,
                "argument_feedback_emitted": sum(r["adviser_stats"].get("argument_feedback_emitted", 0) for r in rows),
                "runtime_schema_updates": sum(r["adviser_stats"].get("runtime_schema_updates", 0) for r in rows),
                "final_evidence_recap_queries": sum(bool(r["adviser_stats"].get("final_evidence_recap_entries")) for r in rows),
                "final_evidence_recap_entries": sum(r["adviser_stats"].get("final_evidence_recap_entries", 0) for r in rows),
                "mean_tokens": round(sum(r["total_tokens"] for r in rows) / n, 1) if n else 0.0,
                "verifiable_next_calls": vh,
                "matched_prev_value_calls": mh,
                "evidence_reuse_rate": round(mh / vh, 4) if vh else 0.0,
            }
        (args.out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print(json.dumps(summary, indent=2), flush=True)
    finally:
        sandbox.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
