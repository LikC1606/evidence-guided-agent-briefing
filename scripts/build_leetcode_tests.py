#!/usr/bin/env python3
"""Build the offline judge for the LeetCode-Hard problems.

The official LeetcodeHardGym grades by submitting to LeetCode's judge, which needs a signed-in
session. This script builds an equivalent *local* judge instead: for every problem an LLM writes
a reference `class Solution` plus a list of one-line `assert` checks derived from the statement
and its examples, and the reference must pass its own checks before the problem is kept. The
pair is therefore verified-consistent; a problem whose reference cannot be made to pass is
dropped rather than shipped with a broken judge.

All arms see the same tests, so this substitution changes comparability with the paper's absolute
pass@1, not with our own arm contrasts.
"""
from __future__ import annotations

import argparse
import json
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
    "You are building a test suite for a programming problem. Given the statement, write "
    "(1) a correct reference implementation of the required class, and (2) a list of assert "
    "statements that check it. Requirements: the asserts must be derived from the statement's "
    "examples; every assert is ONE line; no prints; no imports beyond the standard library "
    "(add them on their own line above the asserts); the asserts must call the class as "
    "`Solution().method(...)`."
)

TEMPLATE = """## Problem
{statement}

## Required class
```python
{snippet}
```

## Official example inputs (inputs only; outputs are in the statement)
{examples}

Reply with exactly two fenced blocks, in this order:

```python
# reference solution: a complete class Solution, nothing else
```

```python
# asserts: one `assert Solution().method(...) == ...` per line, 6-10 of them
```
"""


def blocks(text: str) -> list[str]:
    out, cur, inside = [], [], False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            if inside:
                out.append("\n".join(cur))
                cur, inside = [], False
            else:
                inside = True
            continue
        if inside:
            cur.append(line)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--problems", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="deepseek")
    ap.add_argument("--max-tokens", type=int, default=3072)
    ap.add_argument("--attempts", type=int, default=3)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    rows = [json.loads(l) for l in Path(args.problems).open()]
    if args.limit:
        rows = rows[:args.limit]
    out = Path(args.out)
    done = set()
    if out.exists():
        done = {json.loads(l)["id"] for l in out.open()}
    print(f"{len(rows)} problems, {len(done)} already built", flush=True)

    with out.open("a") as fh:
        for i, row in enumerate(rows, 1):
            if row["id"] in done:
                continue
            statement = row["statement"][:9000]
            examples = (row.get("examples_raw") or "").strip()[:2500]
            for attempt in range(args.attempts):
                try:
                    reply = chat([{"role": "system", "content": SYSTEM},
                                  {"role": "user", "content": TEMPLATE.format(
                                      statement=statement, snippet=row["snippet"],
                                      examples=examples or "(none provided)")}],
                                 model=args.model, max_tokens=args.max_tokens, temperature=0.3)
                except Exception as exc:  # noqa: BLE001
                    print(f"  [{i}] {row['id']} llm error {exc}", flush=True)
                    time.sleep(5)
                    continue
                parts = blocks(reply["text"])
                if len(parts) < 2:
                    continue
                reference, raw_asserts = parts[0], parts[1]
                tests = [l.strip() for l in raw_asserts.splitlines()
                         if l.strip().startswith("assert ")]
                if "class Solution" not in reference or len(tests) < 4:
                    continue
                task = driver.CodeTask(row["id"], row["statement"], "", "\n".join(tests))
                verdict = driver.run_hidden_tests(reference, task)
                if verdict["total"] and verdict["passed"] == verdict["total"]:
                    rec = {"id": row["id"], "slug": row["slug"], "title": row["title"],
                           "statement": row["statement"], "snippet": row["snippet"],
                           "tests": tests, "reference_tests": verdict["total"],
                           "attempt": attempt + 1}
                    fh.write(json.dumps(rec) + "\n")
                    fh.flush()
                    print(f"  [{i}/{len(rows)}] {row['id']} ok "
                          f"({verdict['total']} tests, attempt {attempt+1})", flush=True)
                    break
            else:
                print(f"  [{i}] {row['id']} DROPPED (reference never passed)", flush=True)


if __name__ == "__main__":
    main()
