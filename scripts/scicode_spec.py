#!/usr/bin/env python3
"""Extract the *problem-specific* knowledge a sub-step needs, as an explicit spec sheet.

The SciCode prompt already contains the step description and its background, but the
knowledge that actually decides the answer is buried in LaTeX prose and in the header
docstring: the exact formula with its symbols, and the exact units/shapes of every
argument. This module extracts exactly those, for the *current* step only:

* ``symbols``  - the signature/docstring table: name -> type/unit/shape description.
* ``equations``- every displayed equation that appears in this step's description or
  background (verbatim, cleaned of prose around it).
* ``contract`` - the declared return line and the declared output description.
* ``conventions`` - explicit unit/convention sentences stated for this problem or step.

Nothing here is invented: every line is quoted from the problem's own text.
"""
from __future__ import annotations

import re

_MATH_HINT = ("$", "\\begin{", "\\frac", "\\sum", "\\left", "\\right", "\\operatorname",
              "\\sqrt", "\\exp", "\\int", "^{", "_{", "\\mathbf", "\\rho", "\\lambda",
              "\\Delta", "\\sigma", "\\omega", "\\times", "\\cdot")


def _is_math_line(line: str) -> bool:
    s = line.strip()
    if not s or len(s) < 4:
        return False
    return any(h in s for h in _MATH_HINT)


def equations(text: str, limit: int = 6) -> list[str]:
    """Displayed equations, one entry per '$$ ... $$' block or per math-bearing line."""
    if not text:
        return []
    out: list[str] = []
    for block in re.findall(r"\$\$(.+?)\$\$", text, flags=re.S):
        b = re.sub(r"\s+", " ", block).strip()
        if b:
            out.append(f"$$ {b} $$")
    for m in re.findall(r"\\begin\{(?:align|equation|array|aligned)\*?\}(.+?)\\end\{"
                        r"(?:align|equation|array|aligned)\*?\}", text, flags=re.S):
        b = re.sub(r"\s+", " ", m).strip()
        if b:
            out.append("\\begin{aligned} " + b + " \\end{aligned}")
    if not out:
        for line in text.splitlines():
            if _is_math_line(line) and "=" in line:   # a real expression, not prose with inline math
                out.append(re.sub(r"\s+", " ", line).strip())
    seen, uniq = set(), []
    for e in out:
        if _is_prose(e):
            continue
        k = e[:120]
        if k not in seen:
            seen.add(k)
            uniq.append(e)
    return uniq[:limit]


def _parse_docstring(header: str) -> list[tuple[str, str]]:
    """(name, description) rows from an Input/Output or Args/Returns docstring."""
    if not header:
        return []
    m = re.search(r"('''|\"\"\")(.*?)\1", header, flags=re.S)
    body = m.group(2) if m else header
    rows: list[tuple[str, str]] = []
    skip = {"input", "inputs", "output", "outputs", "args", "returns", "return",
            "parameters", "args:", "returns:", "inputs:", "outputs:"}
    for line in body.splitlines():
        line = line.strip().lstrip("-*").strip()
        if not line or line.lower().rstrip(":") in skip:
            continue
        mm = re.match(r"([A-Za-z_][\w\s,\'\*]*?)\s*[:\(]\s*(.+)$", line)
        if not mm:
            mm = re.match(r"([A-Za-z_][\w\'\*]*),\s*(.+)$", line)
        if mm:
            name = mm.group(1).strip().rstrip(",")
            desc = mm.group(2).strip().rstrip(".")
            if name and desc and len(name) < 40:
                rows.append((name, re.sub(r"\s+", " ", desc)))
    return rows


_CONV = re.compile(r"\b(unit|units|in the unit of|dimensionless|in degrees|in radians|"
                   r"radians|degrees|normalis|normaliz|increasing order|decreasing order|"
                   r"shape|dtype|complex|must be|note that)\b", re.I)


def conventions(problem: dict, step: dict, limit: int = 6) -> list[str]:
    text = " ".join([problem.get("problem_io") or "", problem.get("problem_description_main") or "",
                     step.get("step_description_prompt") or "", step.get("step_background") or ""])
    out: list[str] = []
    for sent in re.split(r"(?<=[.;])\s+", re.sub(r"\s+", " ", text)):
        s = sent.strip()
        if 20 < len(s) < 240 and _CONV.search(s) and "$" not in s:
            out.append(s)
        if len(out) >= limit:
            break
    return out


def _is_prose(e: str) -> bool:
    """True for an entry that is really a sentence, not a displayed expression."""
    words = len(re.findall(r"[A-Za-z]{3,}", e))
    marks = sum(e.count(h) for h in ("\\", "^", "_", "=", "\\left", "\\sum", "\\frac"))
    return words > 22 and marks < 3


def _clean(eq: str) -> str:
    """Drop the wrapper dollars and collapse whitespace; keep LaTeX untouched."""
    e = eq.strip()
    if e.startswith("$$") and e.endswith("$$"):
        e = e[2:-2].strip()
    return re.sub(r"\s+", " ", e)


def render_step_spec(problem: dict, step_index: int) -> str:
    """The problem-specific knowledge brief for one sub-step."""
    steps = problem.get("sub_steps") or []
    if not (0 <= step_index < len(steps)):
        return ""
    step = steps[step_index]
    name = re.search(r"def\s+([A-Za-z_]\w*)", step.get("function_header") or "")
    lines = [f"## EGAB spec sheet for step {step['step_number']}"
             + (f" (`{name.group(1)}`)" if name else "")
             + " - extracted verbatim from this problem's own text"]

    eqs: list[str] = []
    for src in (step.get("step_description_prompt") or "", step.get("step_background") or "",
                problem.get("problem_description_main") or "", problem.get("problem_io") or ""):
        for e in equations(src, limit=4):
            if e not in eqs:
                eqs.append(e)
    if eqs:
        lines.append("\n### Equations this step must implement (given in the problem text)")
        for i, e in enumerate(eqs[:6], 1):
            lines.append(f"{i}. {_clean(e)}")

    rows = _parse_docstring(step.get("function_header") or "")
    if rows:
        lines.append("\n### Argument/output contract (name -> meaning, type, unit)")
        for n, d in rows[:20]:
            lines.append(f"- `{n}`: {d}")

    conv = conventions(problem, step)
    if conv:
        lines.append("\n### Stated units and conventions (quoted)")
        for c in conv:
            lines.append(f"- {c}")

    rl = (step.get("return_line") or "").strip()
    if rl:
        lines.append(f"\n### Required return line\n```python\n{rl}\n```")

    lines.append("\nImplement the equations above using exactly these symbols and units; the hidden "
                 "checks compare numbers, so a symbol, unit or index-convention slip is the failure.")
    return "\n".join(lines)
