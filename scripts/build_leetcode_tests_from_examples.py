#!/usr/bin/env python3
"""Recover LeetCode-Hard problems whose LLM-written checks could not be made self-consistent.

The first pass (build_leetcode_tests.py) asks an LLM for a reference solution *and* checks for it,
and drops any problem where the reference cannot pass its own checks. Those drops are recoverable:
the statement itself carries official `Input:` / `Output:` example pairs, which are a real oracle
with no LLM in the loop. This script parses those pairs out of the statement and keeps a problem
as soon as an LLM-written reference `class Solution` reproduces every official example.

Rows are appended in the same schema, so the two passes are interchangeable to the driver.
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from egab_llm_client import chat  # noqa: E402
import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "reflexion_driver", Path(__file__).resolve().parent / "run_reflexion_multidata.py")
driver = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(driver)

SYSTEM = (
    "You write a correct reference implementation for a competitive programming problem. Reply "
    "with exactly one ```python block containing a complete `class Solution` with the required "
    "method and any imports it needs. No prints, no tests, no explanation."
)

TEMPLATE = """## Problem
{statement}

## Required interface
```python
{snippet}
```

It must reproduce these official examples exactly:
{examples}

Reply with one ```python block: the complete `class Solution`, nothing else.
"""

_EX_BLOCK = re.compile(r"Example\s*\d*\s*:?\s*(.*?)(?=\n\s*Example\s*\d*\s*:|\Z)", re.S)
_IN = re.compile(r"Input\s*:\s*(.*?)\s*Output\s*:\s*(.*?)(?=\n\s*Example|\Z)", re.S)


def _split_top(text: str) -> list[str]:
    out, depth, quote, cur = [], 0, "", []
    for ch in text:
        if quote:
            cur.append(ch)
            if ch == quote:
                quote = ""
            continue
        if ch in "\"'":
            quote = ch
            cur.append(ch)
            continue
        if ch in "[{(":
            depth += 1
        elif ch in "]})":
            depth -= 1
        if ch == "," and depth == 0:
            out.append("".join(cur))
            cur = []
            continue
        cur.append(ch)
    if cur:
        out.append("".join(cur))
    return out


def _eval(token: str):
    token = token.strip()
    token = re.sub(r"^(true|false|null)$",
                   lambda m: {"true": "True", "false": "False", "null": "None"}[m.group(1)],
                   token, flags=re.I)
    return ast.literal_eval(token)


def official_examples(statement: str, max_examples: int = 4) -> tuple[list[str], list[str]]:
    """Return (call-args snippets, expected values as source) from the statement's examples."""
    args_list, expected_list = [], []
    for block in _EX_BLOCK.findall(statement)[:max_examples * 2]:
        match = _IN.search(block)
        if not match:
            continue
        inputs, output = match.group(1), match.group(2)
        output = output.split("\nExplanation")[0].split("\nNote")[0].strip()
        output = output.splitlines()[0].strip()
        if not output:
            continue
        try:
            values = [_eval(part.split("=", 1)[1]) for part in _split_top(inputs) if "=" in part]
            _eval(output)
        except Exception:
            continue
        if not values:
            continue
        args_list.append(", ".join(repr(v) for v in values))
        expected_list.append(output)
    return args_list, expected_list


def method_name(snippet: str) -> str:
    match = re.search(r"def\s+(\w+)\s*\(", snippet)
    return match.group(1) if match else ""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--problems", required=True)
    ap.add_argument("--built", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="deepseek")
    ap.add_argument("--max-tokens", type=int, default=3072)
    ap.add_argument("--attempts", type=int, default=4)
    args = ap.parse_args()

    rows = [json.loads(l) for l in Path(args.problems).open()]
    built = set()
    for path in [Path(args.built), Path(args.out)]:
        if path.exists():
            built |= {json.loads(l)["id"] for l in path.open() if l.strip()}
    todo = [r for r in rows if r["id"] not in built]
    print(f"{len(rows)} problems, {len(todo)} to recover", flush=True)

    with Path(args.out).open("a") as fh:
        for i, row in enumerate(todo, 1):
            args_list, expected = official_examples(row["statement"])
            if not args_list:
                print(f"  [{i}] {row['id']} SKIP (no parseable official example)", flush=True)
                continue
            method = method_name(row["snippet"])
            # Float outputs are compared with a tolerance; everything else exactly.
            tests = []
            for a, e in zip(args_list, expected):
                body = f"Solution().{method}({a})"
                if re.fullmatch(r"-?\d+\.\d+([eE]-?\d+)?", e):
                    tests.append(f"assert abs({body} - ({e})) <= 1e-5")
                else:
                    tests.append(f"assert {body} == {e}")
            for attempt in range(args.attempts):
                try:
                    reply = chat([{"role": "system", "content": SYSTEM},
                                  {"role": "user", "content": TEMPLATE.format(
                                      statement=row["statement"][:9000],
                                      snippet=row["snippet"],
                                      examples="\n".join(
                                          f"  Solution().{method}({a}) == {e}"
                                          for a, e in zip(args_list, expected)))}],
                                 model=args.model, max_tokens=args.max_tokens, temperature=0.3)
                except Exception as exc:  # noqa: BLE001
                    print(f"  [{i}] {row['id']} llm error {exc}", flush=True)
                    time.sleep(5)
                    continue
                text, cur, inside, parts = reply["text"], [], False, []
                for line in text.splitlines():
                    if line.strip().startswith("```"):
                        if inside:
                            parts.append("\n".join(cur))
                            cur, inside = [], False
                        else:
                            inside = True
                        continue
                    if inside:
                        cur.append(line)
                if not parts:
                    continue
                reference = parts[0]
                if "class Solution" not in reference:
                    continue
                task = driver.CodeTask(row["id"], row["statement"], "", "\n".join(tests),
                                       driver.TY_IMPORTS)
                verdict = driver.run_hidden_tests(reference, task)
                if verdict["total"] and verdict["passed"] == verdict["total"]:
                    fh.write(json.dumps({
                        "id": row["id"], "slug": row["slug"], "title": row["title"],
                        "statement": row["statement"], "snippet": row["snippet"],
                        "tests": tests, "reference_tests": verdict["total"],
                        "attempt": attempt + 1, "oracle": "official-examples"}) + "\n")
                    fh.flush()
                    print(f"  [{i}/{len(todo)}] {row['id']} recovered "
                          f"({verdict['total']} official examples, attempt {attempt+1})",
                          flush=True)
                    break
            else:
                print(f"  [{i}] {row['id']} still DROPPED", flush=True)


if __name__ == "__main__":
    main()
