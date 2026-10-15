#!/usr/bin/env python3
"""Post-hoc paired accounting of frozen outcomes; no calls or rescoring."""
import json
from collections import Counter
from itertools import product
from pathlib import Path

from run_hidden_prior import REPO, digest
from run_prior_information_factorial import write_csv


NUMERIC = {"correct_mapping", "inverse_mapping", "single_seed", "other_numeric"}
COMPARISONS = (
    ("added_report", "dual_s0p0", "source_s0p0"),
    ("acceptance", "dual_s0p1", "dual_s0p0"),
    ("acceptance_vs_source", "dual_s0p1", "source_s0p0"),
)


def decompose(pairs, score):
    field = "category" if score == "primary" else "strict_category"
    classes = Counter((b[field], a[field]) for a, b in pairs)
    numeric_wins = sum(n for (old, new), n in classes.items()
                       if old in NUMERIC - {"correct_mapping"} and new == "correct_mapping")
    numeric_losses = sum(n for (old, new), n in classes.items()
                         if old == "correct_mapping" and new in NUMERIC - {"correct_mapping"})
    invalid_wins = classes[("invalid_code", "correct_mapping")]
    invalid_losses = classes[("correct_mapping", "invalid_code")]
    unknown_wins = classes[("transport_unknown", "correct_mapping")]
    unknown_losses = classes[("correct_mapping", "transport_unknown")]
    wins = numeric_wins + invalid_wins + unknown_wins
    losses = numeric_losses + invalid_losses + unknown_losses
    baseline = sum(b[field] == "correct_mapping" for _, b in pairs)
    intervention = sum(a[field] == "correct_mapping" for a, _ in pairs)
    assert intervention - baseline == wins - losses
    assert sum(classes.values()) == len(pairs)
    a_length = sum(a[field] == "invalid_code" and a["length_terminated"] for a, _ in pairs)
    b_length = sum(b[field] == "invalid_code" and b["length_terminated"] for _, b in pairs)
    return dict(
        denominator=len(pairs), baseline_current=baseline,
        intervention_current=intervention, wins=wins, losses=losses,
        ties=len(pairs)-wins-losses, net=wins-losses,
        numerical_wins=numeric_wins, numerical_losses=numeric_losses,
        numerical_net=numeric_wins-numeric_losses,
        invalid_wins=invalid_wins, invalid_losses=invalid_losses,
        invalid_net=invalid_wins-invalid_losses,
        unknown_net=unknown_wins-unknown_losses,
        invalid_length_lower=wins-losses-b_length,
        invalid_length_upper=wins-losses+a_length,
        category_pairs=json.dumps({f"{old} -> {new}": n
                                   for (old, new), n in sorted(classes.items())}, sort_keys=True),
    )


def main():
    root = REPO / "paper/analysis/results"
    results, sources = [], {}
    for study in ("prior_reference_components", "prior_target_identifiability"):
        paths = [root / f"{study}_analysis.json",
                 root / f"{study}_raw/manifest.json", root / f"{study}_raw/runs.jsonl"]
        analysis = json.loads(paths[0].read_text())
        hashes = {str(p.relative_to(REPO)): digest(p) for p in paths}
        assert analysis["audit"]["manifest_sha256"] == hashes[str(paths[1].relative_to(REPO))]
        assert analysis["audit"]["raw_sha256"] == hashes[str(paths[2].relative_to(REPO))]
        assert analysis["audit"]["frozen_sources_manifest_prompts_code"] == "matched"
        candidates = analysis["candidates"]
        by = {(x["model"], x["seed_type"], x["family"], x["codebook"],
               x["material"], x["repeat"]): x for x in candidates}
        assert len(by) == len(candidates) == analysis["audit"]["planned"]
        models = sorted({x["model"] for x in candidates})
        seeds = sorted({x["seed_type"] for x in candidates})
        families = sorted({x["family"] for x in candidates})
        assert len(families) == 6
        comparisons = COMPARISONS
        if study == "prior_reference_components":
            comparisons += (("scope", "dual_s1p0", "dual_s0p0"),)
        for model, seed, score, draw in product(models, seeds, ("primary", "strict"), ("pooled", "0", "1")):
            repeats = (0, 1) if draw == "pooled" else (int(draw),)
            for name, a, b in comparisons:
                pairs = [(by[(model, seed, family, codebook, a, repeat)],
                          by[(model, seed, family, codebook, b, repeat)])
                         for family, codebook, repeat in product(families, (0, 1), repeats)]
                row = dict(study=study, model=model, seed_type=seed,
                           score=score, repeat=draw, comparison=name,
                           intervention=a, baseline=b, **decompose(pairs, score))
                # Reconcile the accounting with the existing prospective contrast.
                if score == "primary":
                    old = [x for x in analysis["contrasts"]
                           if (x["model"], x["seed_type"], x["repeat"], x["intervention"], x["baseline"])
                           == (model, seed, draw, a, b)]
                    assert len(old) == 1
                    assert row["net"] == old[0]["success_count_difference"]
                    assert row["category_pairs"] == old[0]["category_pairs"]
                results.append(row)
        sources.update(hashes)
    sources[str(Path(__file__).resolve().relative_to(REPO))] = digest(Path(__file__).resolve())
    output = dict(status="post_hoc_no_calls_repairs_or_rescoring", source_hashes=sources, contrasts=results)
    prefix = root / "prior_delivery_decomposition"
    Path(str(prefix)+".json").write_text(json.dumps(output, indent=2)+"\n")
    write_csv(Path(str(prefix)+".csv"), results)
    lines = ["# Paired output accounting", "",
             "Post-hoc analysis of two completed cohorts. No new calls, repairs, extraction changes or rescoring. Cohorts are kept separate; denominators are generations on reused identities.", "",
             "For each matched separate-call pair, the current-correct count difference equals the numerical contribution plus the invalid-output contribution plus the transport-unknown contribution. These are outcome-category contributions, not causal mechanisms or within-run transitions. No complete-case subset is used.", "",
             "| Cohort | Model | Seed | Contrast | Baseline current | Intervention current | Numerical wins/losses | Invalid wins/losses | Net / 24 | Length assignments |",
             "|---|---|---|---|---:|---:|---:|---:|---:|---|"]
    for x in results:
        if x["score"] == "primary" and x["repeat"] == "pooled":
            cohort = "components" if x["study"] == "prior_reference_components" else "destinations"
            lines.append(f"| {cohort} | {x['model']} | {x['seed_type']} | {x['comparison']} | {x['baseline_current']} | {x['intervention_current']} | {x['numerical_wins']}/{x['numerical_losses']} | {x['invalid_wins']}/{x['invalid_losses']} | {x['net']} | [{x['invalid_length_lower']},{x['invalid_length_upper']}] |")
    lines += ["", "Primary and strict scores, pooled and per-draw contrasts are provided in the JSON and CSV. Strict outcomes use the already frozen strict classification; they are interface diagnostics, not a second efficacy estimate.", "",
              "Length assignments change only invalid length endpoints; all other classifications are held fixed. They are neither confidence intervals nor larger-budget outcomes. A positive numerical contribution does not identify numerical reasoning as the cause. Invalid-to-current differences indicate changed delivered outputs, not latent model ability. Matching does not share API randomness. Candidate states bundle code, correction burden, report observations and status."]
    Path(str(prefix)+".md").write_text("\n".join(lines)+"\n")
    selected = [x for x in results if x["score"] == "primary" and x["repeat"] == "pooled"
                and x["comparison"] == "acceptance" and x["seed_type"] != "correct"]
    print(json.dumps(dict(contrast_rows=len(results), acceptance=selected)))


if __name__ == "__main__":
    main()
