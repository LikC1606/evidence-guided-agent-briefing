# When to Review Executable SQL Under a Fixed Budget

This ACL-format draft uses the complete BIRD Dev, Spider 1.0 Test, and
Spider 1.0 Dev splits. It fixes the first executable draft and the
independent reviewer within each allocation comparison, then measures
repairs, regressions, and inference cost under matched budgets.

[Manuscript](main.tex) · [Analysis protocol](../review-allocation-protocol.md)
· [Paired results](../results/sql-review-allocation-20261119.md)

The existing BIRD and Spider Test rollouts are retrospective replays.
Spider Dev includes a new Qwen transfer run with a frozen receipt rule,
plus two follow-up controls crossing the generator and reviewer. Both
Spider splits are scored on the original SQLite databases. The BASS
baseline adapts the verifier, and all its model calls count toward cost.

The analysis needs Python 3.12 and the pinned Python packages in
[requirements.txt](requirements.txt). The commands below read the six
rollout archives and the BASS scoring records. They do not call a model
server or open a benchmark database. Run them from the EGAB root. For
the packaged replay inputs, use its directory as the working directory
and set `archives` to its `inputs` subdirectory. Set `review_python` to
the Python executable in the analysis environment.

~~~sh
archives=/data/lzh/workspace/outputs/research
study="$archives/egab-review-allocation-20261119"
review_build="$study/paper-build"
review_python="$study/.venv/bin/python"

OPENBLAS_NUM_THREADS=1 "$review_python" -B paper/analysis/sql_review_allocation.py \
  --bird "$archives/egab-bird-full-20261119/full" \
  --bird-lookup "$archives/bird-sql-skill-evidence-20261119/full" \
  --spider "$archives/spider-sql-skill-test-20261119" \
  --spider-dev "$archives/spider-dev-review-qwen-20261119" \
  --spider-dev-cross "$archives/spider-dev-review-cross-20261119" \
  --spider-dev-gemma "$archives/spider-dev-review-gemma-20261119" \
  --bass "$study/bass" --out "$study/final-replay.json"

MPLCONFIGDIR="$study/matplotlib" "$review_python" -B \
  paper/analysis/render_sql_review_allocation.py \
  --report "$study/final-replay.json" --out "$review_build"
~~~

To build the PDF, place `main.tex`, `allocation.bib`, and
[references.bib](../acl-feedback/references.bib) beside the generated tables
and figure in the build directory. Make the official
[ACL style files](https://github.com/acl-org/acl-style-files/tree/d5adc823ff0f80f98c80405ca0ab66c68e684409)
available there or on the TeX search path. Run `pdflatex main`, `bibtex main`,
then `pdflatex main` until references resolve. The LaTeX installation
needs the `lineno` package for the review format.

To regenerate rollout scores with the original databases, see the
[BIRD run](../results/ecc-bird-full-20261119.md),
[BIRD lookup](../results/bird-sql-skill-20261119.md) and
[Spider Test](../results/spider-sql-skill-test-20261119.md) commands.
The three full Spider Dev run directories include frozen drivers, protocols,
model and evaluator digests, and preparation and scoring logs.

The draft is for author review. Before ARR submission, review the
manuscript and supplement for anonymization, complete the Responsible NLP
Checklist, and disclose AI drafting and coding assistance under the
[ARR policy](https://aclrollingreview.org/cfp#ai-writingcoding-assistance-policy).
