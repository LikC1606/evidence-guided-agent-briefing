#!/usr/bin/env python3
"""EGAB-2 protocol brief for DS-1000: an *operational* structural enrichment.

Motivation (round-2 finding): the round-2 EGAB brief and its prose rendering
carried identical information and scored identically, so the round-2 structure
was decorative - headings and bullets a reader can ignore. EGAB-2 turns the
brief into a procedure with three genuinely structural devices:

  1. a *routing table* (observable scaffold feature -> unit id) placed before
     the units, so selection is explicit rather than inferred;
  2. a *selection contract*: apply only the routed units, ignore the rest;
  3. a *mandatory self-check*: each unit carries a Check the model must confirm
     before emitting code.

The prose control (`free_text_v2`) receives the *same sentences* flattened into
ordinary paragraphs, so the contrast still isolates presentation from content.

All units are documentation-level idioms for the library; none encodes the
answer to any DS-1000 problem.
"""

from __future__ import annotations

import re

# Each unit: "### Method Unit N: title" then bullets, one of which is
# "- Apply when: ..." and one "- Check: ...". render_protocol() uses the
# "Apply when" bullet to build the routing table; render_prose_v2() flattens
# everything (including Apply when / Do / Check) into prose.
PROTOCOL_UNITS: dict[str, str] = {
    "Pandas": """### Method Unit 1: indexing discipline
- Apply when: the scaffold selects or assigns a subset of rows or columns.
- Do: select with `.loc` / `.iloc` rather than chained `df[a][b]` indexing, which
  silently returns a copy and raises `SettingWithCopyWarning`.
- Check: the result is a plain frame (no warning path) and keeps the column dtypes.

### Method Unit 2: vectorisation over iteration
- Apply when: the scaffold loops over rows or values to build the answer.
- Do: replace the loop with `groupby().transform`, `map`, `merge` or `pivot_table`.
- Check: no Python-level loop over row indices remains in the continuation.

### Method Unit 3: shape and index invariants
- Apply when: the example shows an explicit output index or row order.
- Do: preserve the shown order/index; use `reset_index(drop=True)` only when the
  example is positional.
- Check: the output index/order matches the example, not a sensible alternative.

### Method Unit 4: in-place versus copy
- Apply when: the scaffold uses the input again after the call.
- Do: return a new object unless the example shows the input mutated in place.
- Check: the input still holds its original values when the example implies so.

### Method Unit 5: missing values and dtypes
- Apply when: the data can contain NaN, None or object columns.
- Do: handle them deliberately with `fillna` / `dropna` / `astype` instead of
  letting them propagate into the comparison.
- Check: the result has no unexpected NaN and the dtype the example shows.

### Method Unit 6: joins and alignment
- Apply when: two frames or series are combined.
- Do: make the join key and direction explicit (`merge(on=..., how=...)`) and align
  the index before comparing.
- Check: the row count after the join matches the example.
""",
    "Numpy": """### Method Unit 1: vectorised algebra
- Apply when: the scaffold accumulates a result with Python loops.
- Do: express the computation as array algebra (`einsum`, `matmul`, broadcasting,
  `ufunc.reduce`) instead of iterating.
- Check: no Python-level loop over elements remains.

### Method Unit 2: axis discipline
- Apply when: the task reduces, concatenates or stacks along a dimension.
- Do: state which axis is reduced before writing the call.
- Check: the result shape equals the shape the example shows.

### Method Unit 3: dtype and shape contracts
- Apply when: the example fixes a dtype or an exact output shape.
- Do: keep the example's dtype and reshape order; avoid silent int/float promotion.
- Check: `result.dtype` and `result.shape` match the example.

### Method Unit 4: view versus copy
- Apply when: the answer must be independent of the input array.
- Do: materialise the result (`copy`, `astype`, `np.array`) instead of returning a view.
- Check: mutating the result does not change the input.

### Method Unit 5: broadcasting rules
- Apply when: arrays of different shapes are combined.
- Do: align the trailing dimensions explicitly and add size-1 axes on purpose.
- Check: the broadcast result shape is the one the example shows.

### Method Unit 6: numerical stability and types
- Apply when: the formula uses log, exp, or sums of large/small magnitudes.
- Do: prefer the stable rearrangement and widen to float before dividing.
- Check: the output is finite and matches the example's value to tolerance.
""",
    "Scipy": """### Method Unit 1: use the specialised routine
- Apply when: the task is a named statistical, special-function or linear-algebra task.
- Do: prefer `scipy.special`, `scipy.stats` and `scipy.linalg` over a hand-rolled formula.
- Check: the chosen routine's return type matches what the scaffold assigns.

### Method Unit 2: parameterisation
- Apply when: the scaffold calls a `scipy.stats` distribution.
- Do: pass location and scale through `loc` / `scale`; do not pass mean/sd positionally.
- Check: the call's parameter names match the distribution's signature.

### Method Unit 3: numerical tolerance
- Apply when: the tests compare floating-point output.
- Do: prefer the numerically stable form even if an algebraically equivalent one exists.
- Check: the result matches the example to the stated tolerance.

### Method Unit 4: return types
- Apply when: a routine can return a tuple, an object, or an array.
- Do: unpack or index the result the way the example uses it.
- Check: the value assigned to `result` is the object the example shows, not the wrapper.

### Method Unit 5: axis and shape conventions
- Apply when: a routine takes an `axis` or returns per-column statistics.
- Do: set the axis explicitly and keep the output orientation of the example.
- Check: the output shape matches the example.

### Method Unit 6: array versus sparse
- Apply when: inputs may be sparse or large.
- Do: keep the representation the example uses; densify only if the example is dense.
- Check: the type of the result matches the example.
""",
    "Sklearn": """### Method Unit 1: estimator protocol
- Apply when: the task is fit/predict/transform shaped.
- Do: use the estimator API rather than reimplementing the algorithm.
- Check: the object you return exposes the attribute or array the example shows.

### Method Unit 2: leakage-safe composition
- Apply when: preprocessing is fitted on one split and applied to another.
- Do: put the preprocessing inside a `Pipeline` so statistics come from the training split.
- Check: no statistic is computed from the evaluation split.

### Method Unit 3: shapes
- Apply when: the example fixes the output shape.
- Do: `predict` returns 1-D, `predict_proba` 2-D; return what the example shows and
  keep the original index when the example does.
- Check: the output shape and index match the example.

### Method Unit 4: determinism
- Apply when: the example shows a reproducible number.
- Do: pass `random_state` (or set the seed) on the estimator.
- Check: re-running the call gives the same value.

### Method Unit 5: metric selection
- Apply when: the task asks for a score or loss.
- Do: use the metric named in the prompt, with the same averaging/labels.
- Check: the metric's argument names match what you passed.

### Method Unit 6: feature order and names
- Apply when: the result depends on column order or feature names.
- Do: preserve the column order the example shows.
- Check: reordering the input does not silently change the answer.
""",
    "Matplotlib": """### Method Unit 1: draw on the current axes
- Apply when: the scaffold expects a plotted artist.
- Do: call `plt.<artist>` / `ax.<artist>` so the default axes carries the artist.
- Check: the artist exists on the current axes after your code runs.

### Method Unit 2: return the artist the scaffold wants
- Apply when: the scaffold assigns your code's return value to `result`.
- Do: assign the produced artist (e.g. `result = ax`) when the example expects an object.
- Check: the object you return is the same kind as the example's.

### Method Unit 3: labels, ticks and limits
- Apply when: the example shows labels, ticks or limits.
- Do: reproduce them exactly; they are compared as much as the data.
- Check: labels/ticks/limits match the example.

### Method Unit 4: no display calls
- Apply when: the continuation finishes a figure.
- Do: never call `plt.show()`; the tests inspect figure state only.
- Check: no blocking or display call appears in the continuation.

### Method Unit 5: figure and axes construction
- Apply when: the scaffold is empty or the example sets a figure size.
- Do: create the figure/axes the example implies before drawing.
- Check: the figure size and axes count match the example.

### Method Unit 6: data handed to the artist
- Apply when: the artist's data comes from the scaffold variables.
- Do: pass the arrays in the order the example uses (x before y).
- Check: the artist's data matches the example, not a transposed version.
""",
    "Pytorch": """### Method Unit 1: tensor ops over Python loops
- Apply when: the scaffold builds the answer element by element.
- Do: use tensor operations (`torch.stack`, `torch.cat`, indexing, reshaping) instead
  of iterating over scalar elements.
- Check: no Python-level loop over tensor elements remains.

### Method Unit 2: shape and device contracts
- Apply when: the example shows an explicit output shape or dtype.
- Do: keep `result` a tensor with the shape/dtype the example shows.
- Check: `result.shape` and `result.dtype` match the example.

### Method Unit 3: in-place versus functional
- Apply when: an op has both a functional and an in-place form.
- Do: prefer the functional form (`torch.relu(x)`) unless the example mutates in place.
- Check: the input tensor is unchanged when the example implies so.

### Method Unit 4: no autograd surprises
- Apply when: the example's output is a plain value or a Python scalar.
- Do: `detach()` or wrap in `torch.no_grad()` before converting.
- Check: the returned object is not attached to a graph when a plain value is expected.

### Method Unit 5: reduction and argmax conventions
- Apply when: the task selects a maximum, minimum or class index.
- Do: set the reduction `dim` explicitly and keep the singleton dimension if the
  example shows one.
- Check: the result shape matches the example exactly, including keepdim.

### Method Unit 6: conversion between numpy and torch
- Apply when: the scaffold mixes numpy arrays with tensors.
- Do: convert once with `torch.as_tensor` / `torch.stack` and keep the dtype the
  example shows.
- Check: the conversion produced a tensor (not a list or object array) of the right shape.
""",
}

ROUTE_HEADER = (
    "## EGAB-2 Protocol Brief - {library}\n\n"
    "This is a procedure, not background reading. Work through it in order.\n\n"
    "### Step 1 - Route\n"
    "Match the scaffold against the *Apply when* column and select the units you will "
    "use. Select at least one and at most three; ignore every unit you did not select.\n\n"
    "| unit | apply when |\n|---|---|\n"
)


def _parse_units(text: str) -> list[dict]:
    blocks = [b for b in re.split(r"\n(?=### )", text.strip()) if b.strip()]
    units: list[dict] = []
    for block in blocks:
        lines = block.splitlines()
        title = re.sub(r"^###\s*", "", lines[0]).strip()
        title = re.sub(r"^Method Unit (\d+):\s*", "U\\1 - ", title)
        bullets: list[dict] = []
        current: dict | None = None
        for line in lines[1:]:
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith("- "):
                if current:
                    bullets.append(current)
                current = {"label": "", "text": stripped[2:].strip()}
            elif current is not None:
                current["text"] += " " + stripped
        if current:
            bullets.append(current)
        for bullet in bullets:
            m = re.match(r"(Apply when|Do|Check):\s*(.*)", bullet["text"], re.DOTALL)
            if m:
                bullet["label"], bullet["text"] = m.group(1), m.group(2).strip()
        units.append({"title": title, "bullets": bullets})
    return units


def _sentence(body: str) -> str:
    body = " ".join(body.split())
    return body if body.endswith(".") else body + "."


def render_protocol(units_text: str) -> str:
    """Structured EGAB-2 rendering: routing table, unit blocks, mandatory check."""
    units = _parse_units(units_text)
    uid = {u["title"].split(" - ")[0]: u for u in units}
    rows = []
    for unit in units:
        key = unit["title"].split(" - ")[0]
        when = next((b["text"] for b in unit["bullets"] if b["label"] == "Apply when"), "")
        rows.append(f"| {key} | {_sentence(when)} |")
    out = [ROUTE_HEADER.format(library="{library}").replace("{library}", "") + "\n".join(rows), ""]
    out.append("### Step 2 - Apply the selected units")
    for unit in units:
        out.append("")
        out.append(f"#### {unit['title']}")
        for bullet in unit["bullets"]:
            if bullet["label"]:
                out.append(f"- **{bullet['label']}**: {_sentence(bullet['text'])}")
            else:
                out.append(f"- {_sentence(bullet['text'])}")
    checks = [
        f"- {uid[k]['title'].split(' - ')[1]}: "
        + _sentence(next(b["text"] for b in uid[k]["bullets"] if b["label"] == "Check"))
        for k in uid
        if any(b["label"] == "Check" for b in uid[k]["bullets"])
    ]
    out.append("")
    out.append("### Step 3 - Mandatory self-check before emitting code")
    out.append("Start the continuation with a comment line naming the units you routed to, "
               "for example `# brief: U2,U5`, then make sure each routed unit's Check below "
               "holds; if one fails, fix the code before emitting it.")
    out.extend(checks)
    return "\n".join(out)


def render_prose_v2(units_text: str) -> str:
    """Prose control: the identical sentences, flattened, no routing or ids."""
    pieces: list[str] = []
    for unit in _parse_units(units_text):
        title = unit["title"].split(" - ", 1)[-1]
        pieces.append(_sentence(title[0].upper() + title[1:]))
        for bullet in unit["bullets"]:
            if bullet["label"]:
                pieces.append(_sentence(f"{bullet['label']}: {bullet['text']}"))
            else:
                pieces.append(_sentence(bullet["text"]))
    return " ".join(pieces)
