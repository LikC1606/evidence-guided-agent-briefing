#!/usr/bin/env python3
"""BixBench task selection, EGAB briefs, and official-style answer verification.

BixBench (FutureHouse) asks a bioinformatics question over a *data capsule* (the
paper's raw data files, without the paper's analysis notebook). Answers are
checked objectively: ``str_verifier`` compares against the ideal string and
``range_verifier`` checks a numeric interval, so no judge model is needed.

This module deliberately excludes two leakage channels:

* only ``CapsuleData-*/`` is extracted from a capsule; ``CapsuleNotebook-*/``
  contains the paper's executed analysis and is never written to a workspace;
* the question table is read into memory and its cached copy is deleted before
  any agent runs.
"""

from __future__ import annotations

import ast
import re
import zipfile
from pathlib import Path

# Questions that need R/Bioconductor tooling are out of scope on this host.
R_ONLY = re.compile(
    r"deseq2|enrichgo|clusterprofiler|seurat|limma|edger|bioconductor|deseq|"
    r"r package|ggplot|findmarkers|gsea|fgsea|monocle|cellranger|salmon|"
    r"\bgatk\b|\bplink\b|\bsamtools\b|\bstar\b\s+alignment",
    re.I,
)
OBJECTIVE_MODES = {"str_verifier", "range_verifier"}


def python_feasible(record: dict) -> bool:
    return record["eval_mode"] in OBJECTIVE_MODES and not R_ONLY.search(record["question"])


def select(records: list[dict], per_category: int, seed: int, max_questions: int) -> list[dict]:
    """Deterministically pick objectively-verifiable, Python-feasible questions."""
    import random

    rng = random.Random(seed)
    feasible = [r for r in records if python_feasible(r)]
    buckets: dict[str, list[dict]] = {}
    for record in feasible:
        category = _primary_category(record)
        buckets.setdefault(category, []).append(record)
    chosen: list[dict] = []
    for category in sorted(buckets):
        pool = sorted(buckets[category], key=lambda r: r["short_id"])
        chosen.extend(rng.sample(pool, min(per_category, len(pool))))
    chosen.sort(key=lambda r: (r["short_id"], str(r["ideal"])))
    return chosen[:max_questions]


def _primary_category(record: dict) -> str:
    text = str(record.get("categories", "")).replace("[", "").replace("]", "").replace("'", "")
    parts = [p.strip() for p in text.split(",") if p.strip()]
    for part in parts:
        if part in CATEGORY_BRIEFS:
            return part
    if any(k in record["question"] for k in ("regression", "correlation", "chi-square", "p-value", "odds ratio")):
        return "Statistics"
    return "Other"


def extract_data(capsule_zip: Path, dest: Path) -> list[str]:
    dest.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    with zipfile.ZipFile(capsule_zip) as archive:
        for name in archive.namelist():
            if "CapsuleNotebook" in name:
                continue  # the paper's executed analysis: never expose
            if name.endswith("/"):
                continue
            target = dest / Path(name).name
            with archive.open(name) as source:
                target.write_bytes(source.read())
            written.append(target.name)
    return sorted(written)


# --- verification -----------------------------------------------------------

def _normalise(text: str) -> str:
    text = str(text).strip().lower()
    text = re.sub(r"[\s,]+", " ", text)
    text = text.replace("$", "").replace("%", "").strip()
    return text


def verify(record: dict, answer: str | None) -> bool:
    if answer is None:
        return False
    if record["eval_mode"] == "str_verifier":
        got, want = _normalise(answer), _normalise(record["ideal"])
        if got == want:
            return True
        if want and (got.endswith(want) or want in got):
            return True
        try:  # numeric answers such as "2.0" vs "2"
            return abs(float(got) - float(want)) <= 1e-9
        except ValueError:
            return False
    if record["eval_mode"] == "range_verifier":
        bounds = ast.literal_eval(str(record["ideal"]))
        low, high = float(bounds[0]), float(bounds[1])
        numbers = re.findall(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", str(answer))
        if not numbers:
            return False
        value = float(numbers[-1])
        return low <= value <= high
    return False


ANSWER_LINE = re.compile(r"ANSWER\s*[:=]\s*(.+)", re.IGNORECASE)


def parse_answer(execution_stdout: str, model_text: str) -> str | None:
    for blob in (execution_stdout, model_text):
        matches = ANSWER_LINE.findall(blob or "")
        if matches:
            return matches[-1].strip().strip("`*\"' .")
    return None


def extract_program(text: str) -> str | None:
    blocks = re.findall(r"```(?:python)?\s*\n(.*?)```", text, re.DOTALL)
    if blocks:
        return max(blocks, key=len).strip()
    return None


# --- EGAB briefs ------------------------------------------------------------

PROSE_BRIEF = """Advisory analysis brief for this bioinformatics question. It reflects
standard practice for the data types involved and is meant to change where you
look, not to replace reading the data. The question and the files always win.

Read the data files before deciding anything: check the columns, dtypes, units
and missing values, and confirm which rows the question actually refers to.
Filtering is usually the whole task - reference calls, intronic/intergenic or
UTR regions, low allele frequency, low library size, non-expressed genes. State
the filter you applied before reporting a number.

Use the test the question names and match its exact variant: one-sided versus
two-sided, paired versus unpaired, the specific correction (for example
Benjamini-Hochberg), the specific model (ordinary least squares, logistic,
ordinal logit). Report the quantity the question asks for, in the units it asks
for, and round it the way the question asks. Check the order of magnitude before
answering: a proportion must lie between 0 and 1, a percentage between 0 and 100.

Finally, write a program rather than answering from the top of your head, print
the intermediate numbers you rely on, and make the last line of output the exact
answer in the form `ANSWER: <value>`.
"""

CATEGORY_BRIEFS: dict[str, str] = {
    "Differential Expression Analysis": """### Method Unit 1: expression scale
- Work on log2(CPM+1) or variance-stabilised values, not raw counts; report fold
  changes on the log2 scale unless the question says otherwise.

### Method Unit 2: filtering before testing
- Drop genes with low counts across samples before testing; a filter on mean CPM
  or on the number of samples with non-zero counts changes the multiple-testing
  denominator and therefore every adjusted p-value.

### Method Unit 3: the stated test variant
- If the question names a method (Welch t-test, Wilcoxon, limma-style moderated
  t), use that test's assumptions rather than a generic one.
- Apply the correction the question names (Benjamini-Hochberg is not Bonferroni).

### Method Unit 4: thresholds and counting
- "Significantly differentially expressed" means every stated threshold holds at
  once (fold-change cut AND adjusted-p cut). Count after the intersection, not before.
""",
    "Genomic Variant Analysis": """### Method Unit 1: what counts as a variant
- Decide explicitly whether the reference allele call ("0/0", "ref", ".") is a
  variant; questions usually mean it is not, and leaving it in inflates counts.

### Method Unit 2: region and consequence filters
- Intronic, intergenic and UTR calls are commonly excluded; check the annotation
  column for the consequence terms the question names before counting.

### Method Unit 3: allele frequency
- VAF is alt depth divided by total depth at that site; apply the stated VAF cut
  to that ratio, and drop sites with zero coverage.

### Method Unit 4: per-patient versus per-variant
- "How many ... per patient" needs a group-by-then-count, then a median or mean of
  the per-patient counts, not a single global count.
""",
    "Genomics": """### Method Unit 1: identifier discipline
- Chromosome, position and genome build must agree across files before joining;
  a silently mismatched build turns every join into an empty table.

### Method Unit 2: coverage and quality
- Apply the quality/coverage thresholds the question states before any summary.

### Method Unit 3: counting semantics
- Distinguish unique regions from overlapping intervals, and count a feature once
  per unit the question names (per gene, per transcript, per sample).

### Method Unit 4: sanity check
- Compare a derived count with the raw row count; a large discrepancy means a
  filter or a join silently dropped rows.
""",
    "Sequence Analysis": """### Method Unit 1: alignment identity
- Compute identity over aligned positions, and decide explicitly how gaps count
  (the denominator changes the percentage substantially).

### Method Unit 2: the metric the question names
- Identity, similarity and coverage are different numbers; use the one asked for.

### Method Unit 3: weighting
- If the question says "average" or "median" over sequences, decide whether long
  sequences should dominate; report the statistic named, not the other one.

### Method Unit 4: reported precision
- Report the value in the unit and precision the question asks for.
""",
    "Imaging": """### Method Unit 1: intensity normalisation
- Raw microscope intensities are rarely comparable across images; normalise before
  comparing conditions and say which normalisation you used.

### Method Unit 2: segmentation and area
- Define the object boundary before measuring area/intensity; a different threshold
  changes every downstream number.

### Method Unit 3: aggregate of the right unit
- Aggregate per cell, per field or per image as the question requires, then take
  the named summary statistic across biological replicates.

### Method Unit 4: colour channels and units
- Confirm the channel and the physical unit (microns, pixels) before reporting.
""",
    "Machine Learning and Artificial Intelligence": """### Method Unit 1: evaluation protocol
- Split before fitting any transformer, and report the metric on the held-out
  split; a fit on the full data before splitting inflates the score.

### Method Unit 2: class balance and leakage
- Check class balance, and make sure no feature is derived from the label or from
  the evaluation fold.

### Method Unit 3: the metric the question names
- Accuracy, balanced accuracy, AUC and F1 differ on imbalanced data; compute the
  one asked for.

### Method Unit 4: determinism
- Fix the random seed and report the seed, so the number is reproducible.
""",
    "Statistics": """### Method Unit 1: variable types drive the test
- Ordinal outcome means ordinal logit, not linear regression; a 2x2 categorical
  association means a chi-square (or Fisher when counts are small).

### Method Unit 2: the exact test variant
- Match one-sided versus two-sided, paired versus unpaired, and the named
  correction; these change the p-value by large factors.

### Method Unit 3: effect size versus significance
- Odds ratios, risk ratios and p-values are different outputs; report the one the
  question names, and keep the reference category explicit for odds ratios.

### Method Unit 4: units of the answer
- Check whether the question wants a ratio, a percentage or a probability, and
  report that unit.
""",
    "Other": """### Method Unit 1: read the data first
- Inspect columns, dtypes, units and missing values before choosing a method.

### Method Unit 2: apply the stated filter
- Most questions turn on which rows are included; state the filter explicitly.

### Method Unit 3: use the named statistic
- Use the test, model or summary statistic the question names, with its stated
  variant and correction.

### Method Unit 4: report the asked quantity
- Report the value in the requested unit and precision.
""",
}


def structured_brief(record: dict) -> str:
    category = _primary_category(record)
    units = CATEGORY_BRIEFS.get(category, CATEGORY_BRIEFS["Other"])
    return (
        "## EGAB Evidence-Guided Brief (structured analysis protocol)\n"
        f"Category: {category}\n"
        "Each unit is advisory: the question text and the data files override it.\n\n"
        f"{units}\n"
        "### Reporting contract\n"
        "- Print the intermediate numbers you rely on, then finish with exactly one\n"
        "  line `ANSWER: <value>` in the unit the question asks for.\n"
    )
