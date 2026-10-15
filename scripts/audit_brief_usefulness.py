#!/usr/bin/env python3
"""Is the EGAB brief actually about the problem it is attached to?

Two content questions, measured separately from the score question:

* **on-topic / correct** - which knowledge unit does the router attach, and does it state the
  quantity the step's own header/return line asks for?
* **redundant** - what fraction of the brief's sentences are already present (fuzzy) in the prompt,
  and how many *numeric* facts does it add that the prompt does not contain?

The score effect of these same briefs is measured in Parts IX-XI; this script answers the prior
question of whether the content is relevant at all.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scicode_constants import render_constants_card, _resolve_system, detect_unit_system, _text  # noqa: E402
from scicode_route_v2 import route_problem_v2  # noqa: E402
from scicode_spec import render_step_spec  # noqa: E402

ASSETS = Path("/run/determined/workdir/data/egabnn/scicode_assets")
IDS = ["11", "58", "57", "63", "60", "64", "65", "66", "68", "71", "69", "73"]
_WORD = re.compile(r"[a-z0-9_]+")


def sentences(text: str) -> list[str]:
    text = re.sub(r"^#{2,4} .*$", "", text, flags=re.M)      # drop headings
    out = []
    for line in text.splitlines():
        line = line.strip().lstrip("-*").strip()
        for piece in re.split(r"(?<=[.;:])\s+", line):
            piece = piece.strip(" -")
            if len(_WORD.findall(piece.lower())) >= 4:
                out.append(piece)
    return out


def toks(s: str) -> set[str]:
    return set(_WORD.findall(s.lower()))


def overlap(a: str, b: str) -> float:
    ta, tb = toks(a), toks(b)
    if not ta:
        return 0.0
    return len(ta & tb) / len(ta)


def redundancy(brief: str, prompt: str) -> tuple[float, int, int]:
    psents = sentences(prompt)
    ss = sentences(brief)
    if not ss:
        return 0.0, 0, 0
    redundant = sum(1 for s in ss if any(overlap(s, p) >= 0.75 for p in psents))
    return redundant / len(ss), redundant, len(ss)


def numbers(text: str) -> set[str]:
    """Numeric literals with >=3 significant digits - i.e. real constants, not indices."""
    return {m.group(0) for m in re.finditer(r"\d+\.\d{3,}", text)}


def main() -> None:
    probs = {}
    for line in open(ASSETS / "problems_test.jsonl"):
        p = json.loads(line)
        if str(p["problem_id"]) in IDS:
            probs[str(p["problem_id"])] = p
    print(f"{'pid':>4s} {'problem':<27s} {'step':>4s} {'routed':<26s} {'unit system':<14s} "
          f"{'redundant':>9s} {'novel nums':>10s}")
    for pid in IDS:
        p = probs[pid]
        for si in (0, len(p["sub_steps"]) // 2):
            step = p["sub_steps"][si]
            prompt = "\n".join([p.get("problem_description_main") or "", p.get("problem_io") or "",
                                step.get("step_description_prompt") or "",
                                step.get("step_background") or "",
                                step.get("function_header") or "",
                                step.get("return_line") or ""])
            names = route_problem_v2(p, si)
            card = render_constants_card(p, si)
            system = _resolve_system(detect_unit_system(_text(p, si)), names)
            brief = card + "\n" + render_step_spec(p, si)
            red, nred, ntot = redundancy(brief, prompt)
            novel = numbers(brief) - numbers(prompt)
            print(f"{pid:>4s} {p['problem_name'][:27]:<27s} {step['step_number']:>4s} "
                  f"{','.join(names) or '-':<26s} {system:<14s} "
                  f"{nred}/{ntot} ({100*red:.0f}%) {len(novel):>10d}")


if __name__ == "__main__":
    main()
