# ACL review draft on targeted feedback for executable SQL

The draft compares four review policies on the whole BIRD development
split. Two controlled changes to stored values and a pilot on official
statistics examine how the policies handle changes in meaning.
[English manuscript](main.tex) · [Bibliography](references.bib)

- [Full BIRD Dev results and reproduction](../results/ecc-bird-full-20261119.md) · [Frozen protocol](../ecc-bird-full-protocol.md)
- [Strong baseline results](../results/ecc-strong-baselines-20261119.md) and [protocol](../ecc-strong-baselines-protocol.md)
- [Scale change results](../results/ecc-retry-control-20261118.md) and [protocol](../ecc-retry-control-protocol.md)
- [Code remapping results](../results/ecc-code-remapping-20261118.md) and [protocol](../ecc-code-remapping-protocol.md)
- [Official statistics results](../results/ecc-domain-followup-20261118.md) and [protocol](../ecc-domain-followup-protocol.md)
- [Annual and occupation coverage results](../results/ecc-domain-coverage-20261118.md) and [protocol](../ecc-domain-coverage-protocol.md)
- [Held-out ACS occupation splits and direct repair](../results/ecc-occupation-holdout-20261118.md) and [protocol](../ecc-occupation-holdout-protocol.md)

To build, use pdfLaTeX and BibTeX with the official
[ACL style files](https://github.com/acl-org/acl-style-files/tree/d5adc823ff0f80f98c80405ca0ab66c68e684409).
Make `acl.sty` and `acl_natbib.bst` available on the TeX search path, or
put them alongside the manuscript in a build directory. In that directory
run pdfLaTeX on `main.tex`, BibTeX on `main`, and pdfLaTeX twice more. The
review option renders an anonymous manuscript with line numbers.

The result reports link the offline inputs and commands to recompute the
accuracy, review coverage, and database sign-flip tests. They also record
how to regrade the archived rollouts.

Before submission, the authors should review the text and citations, package
the code and evaluation materials for anonymous replication, and complete
the ARR Responsible NLP Checklist. Disclose that a generative AI assistant
drafted this version from the existing protocols, results, and cited sources,
and report other uses as applicable under the
[ARR AI Writing/Coding Assistance Policy](https://aclrollingreview.org/cfp#ai-writingcoding-assistance-policy).
