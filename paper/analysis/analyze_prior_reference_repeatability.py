#!/usr/bin/env python3
"""Post-hoc repeatability of identical inverse prompts; no calls or rescoring."""
import json
from collections import Counter
from itertools import product
from pathlib import Path

from analyze_prior_delivery_decomposition import COMPARISONS, decompose
from run_hidden_prior import REPO, digest
from run_prior_information_factorial import write_csv


STUDIES = ("prior_reference_components", "prior_target_identifiability")
ARMS = ("source_s0p0", "dual_s0p0", "dual_s0p1")


def sign(value):
    return "gain" if value > 0 else "loss" if value < 0 else "flat"


def main():
    root = REPO / "paper/analysis/results"
    analyses, manifests, records, cells, hashes = [], [], [], [], {}
    for study in STUDIES:
        paths = [root / f"{study}_analysis.json", root / f"{study}_raw/manifest.json",
                 root / f"{study}_raw/runs.jsonl"]
        analysis, manifest = [json.loads(p.read_text()) for p in paths[:2]]
        for path in paths:
            hashes[str(path.relative_to(REPO))] = digest(path)
        assert analysis["audit"]["manifest_sha256"] == digest(paths[1])
        assert analysis["audit"]["raw_sha256"] == digest(paths[2])
        assert analysis["audit"]["frozen_sources_manifest_prompts_code"] == "matched"
        selected = [x for x in analysis["candidates"]
                    if x["seed_type"] == "inverse" and x["material"] in ARMS]
        by = {(x["model"], x["family"], x["codebook"], x["material"], x["repeat"]): x
              for x in selected}
        selected_cells = {}
        for cell in manifest["main_cells"]:
            task = manifest["tasks"][cell["task_id"]]
            if task["seed_type"] == "inverse" and cell["material"] in ARMS:
                key = (cell["model"], task["family"], task["codebook"], cell["material"], cell["repeat"])
                selected_cells[key] = cell
                assert by[key]["cell_id"] == cell["cell_id"]
        assert len(by) == len(selected_cells) == 144
        analyses.append(analysis)
        manifests.append(manifest)
        records.append(by)
        cells.append(selected_cells)
    assert set(cells[0]) == set(cells[1])
    settings = ("models", "max_tokens", "temperature", "timeout_s", "request_attempts", "workers")
    assert all(manifests[0][key] == manifests[1][key] for key in settings)
    templates = set()
    for key in cells[0]:
        old, new = cells[0][key], cells[1][key]
        assert old["messages"] == new["messages"]
        assert old["message_sha256"] == new["message_sha256"]
        task_old = manifests[0]["tasks"][old["task_id"]]
        task_new = manifests[1]["tasks"][new["task_id"]]
        assert all(task_old[k] == task_new[k] for k in (
            "seed_code", "seed_sha256", "checks", "seed_outcome", "dual_report", "briefing", "source_record"))
        templates.add((task_old["family"], task_old["codebook"], old["material"]))
    assert len(templates) == 36
    models = manifests[0]["models"]
    families = sorted({key[1] for key in cells[0]})
    identities = list(product(families, (0, 1)))
    assert len(identities) == 12
    arm_rows, identity_rows, contrast_rows, family_rows = [], [], [], []
    for model, score in product(models, ("primary", "strict")):
        field = "category" if score == "primary" else "strict_category"
        for arm in ARMS:
            destinations = []
            for family, codebook in identities:
                outputs = [by[(model, family, codebook, arm, draw)][field]
                           for by in records for draw in (0, 1)]
                counts = Counter(outputs)
                destinations.append(dict(family=family, codebook=codebook, classes=outputs))
            group = [x["classes"] for x in destinations]
            paired = [(records[1][key], records[0][key]) for key in cells[0]
                      if key[0] == model and key[3] == arm]
            accounting = decompose(paired, score)
            arm_rows.append(dict(model=model, score=score, material=arm, identities=12,
                                 draws_per_identity=4,
                                 four_current=sum(x.count("correct_mapping") == 4 for x in group),
                                 four_briefing=sum(x.count("inverse_mapping") == 4 for x in group),
                                 four_invalid=sum(x.count("invalid_code") == 4 for x in group),
                                 mixed_categories=sum(len(set(x)) > 1 for x in group),
                                 cohort_current_counts=[sum(by[(model, f, c, arm, d)][field] == "correct_mapping"
                                                           for f, c, d in product(families, (0, 1), (0, 1)))
                                                        for by in records],
                                 paired_cohort_changes=accounting, identity_outputs=destinations))
        for name, intervention, baseline in COMPARISONS:
            local = []
            for family, codebook in identities:
                values = []
                for by in records:
                    pairs = [(by[(model, family, codebook, intervention, d)],
                              by[(model, family, codebook, baseline, d)]) for d in (0, 1)]
                    values.append(decompose(pairs, score))
                row = dict(model=model, score=score, comparison=name,
                           family=family, codebook=codebook,
                           components_net=values[0]["net"], destinations_net=values[1]["net"],
                           components_sign=sign(values[0]["net"]), destinations_sign=sign(values[1]["net"]),
                           components_numerical_net=values[0]["numerical_net"],
                           destinations_numerical_net=values[1]["numerical_net"],
                           components_invalid_net=values[0]["invalid_net"],
                           destinations_invalid_net=values[1]["invalid_net"])
                local.append(row)
                identity_rows.append(row)
            signs = Counter((x["components_sign"], x["destinations_sign"]) for x in local)
            pooled = []
            for i, by in enumerate(records):
                pairs = [(by[(model, f, c, intervention, d)], by[(model, f, c, baseline, d)])
                         for f, c, d in product(families, (0, 1), (0, 1))]
                summary = decompose(pairs, score)
                if score == "primary":
                    old = [x for x in analyses[i]["contrasts"]
                           if (x["model"], x["seed_type"], x["repeat"], x["intervention"], x["baseline"])
                           == (model, "inverse", "pooled", intervention, baseline)]
                    assert len(old) == 1 and old[0]["category_pairs"] == summary["category_pairs"]
                pooled.append(summary)
            contrast_rows.append(dict(model=model, score=score, comparison=name, identities=12,
                                      components_net=pooled[0]["net"], destinations_net=pooled[1]["net"],
                                      gain_both=signs[("gain", "gain")], loss_both=signs[("loss", "loss")],
                                      flat_both=signs[("flat", "flat")],
                                      opposite_nonzero=signs[("gain", "loss")]+signs[("loss", "gain")],
                                      signs=json.dumps({f"{a}/{b}": n for (a, b), n in sorted(signs.items())}),
                                      components_contrast=pooled[0], destinations_contrast=pooled[1]))
            for omitted in families:
                family_contrasts, retained_contrasts = [], []
                for by in records:
                    pairs = [(by[(model, f, c, intervention, d)], by[(model, f, c, baseline, d)])
                             for f, c, d in product(families, (0, 1), (0, 1))]
                    family_pairs = [(a, b) for a, b in pairs if a["family"] == omitted]
                    retained = [(a, b) for a, b in pairs if a["family"] != omitted]
                    family_contrasts.append(decompose(family_pairs, score))
                    retained_contrasts.append(decompose(retained, score))
                family_rows.append(dict(model=model, score=score, comparison=name, family=omitted,
                                        family_denominator=4, retained_denominator=20,
                                        components_family_net=family_contrasts[0]["net"],
                                        destinations_family_net=family_contrasts[1]["net"],
                                        components_without_family_net=retained_contrasts[0]["net"],
                                        destinations_without_family_net=retained_contrasts[1]["net"],
                                        components_without_family_length_lower=retained_contrasts[0]["invalid_length_lower"],
                                        destinations_without_family_length_lower=retained_contrasts[1]["invalid_length_lower"]))
    hashes[str(Path(__file__).resolve().relative_to(REPO))] = digest(Path(__file__).resolve())
    helper = Path(__file__).with_name("analyze_prior_delivery_decomposition.py").resolve()
    hashes[str(helper.relative_to(REPO))] = digest(helper)
    audit = dict(status="post_hoc_no_calls_repairs_or_rescoring", shared_inverse_prompt_templates=36,
                 matched_cells_per_cohort=144, outputs_across_cohorts=288,
                 candidate_code_checks_reports_messages="identical",
                 common_request_settings={key: manifests[0][key] for key in settings},
                 schedule_seeds=[m["schedule_seed"] for m in manifests],
                 frozen_at=[m["frozen_at"] for m in manifests],
                 limitations="Reused authored identities, different execution times and shuffled mixtures, mutable aliases, no API model seed. Draw indices are arbitrary matching labels, not shared randomness.")
    output = dict(audit=audit, source_hashes=hashes, arms=arm_rows,
                  contrasts=contrast_rows, identity_contrasts=identity_rows, family_contrasts=family_rows)
    prefix = root / "prior_reference_repeatability"
    Path(str(prefix)+".json").write_text(json.dumps(output, indent=2)+"\n")
    for label, rows in (("identity_contrasts", identity_rows), ("family_contrasts", family_rows)):
        write_csv(Path(str(prefix)+f"_{label}.csv"), rows)
    lines = ["# Repeated outcomes with identical inverse prompts", "",
             "Post-hoc audit: 36 byte-identical inverse prompt templates, 144 matched cells in each of two completed cohorts, 288 emitted outputs. Candidate code, checks, report observations and request parameters match. Different execution times, shuffled mixtures and mutable aliases prevent isolating a cause of cross-cohort changes. No calls, repairs or rescoring.", "",
             "## Four-output stability", "",
             "Each identity has two draws per cohort. Counts below are identities out of twelve, not generations or independent fresh tasks.", "",
             "| Model | Arm | Current in components / 24 | Current in destinations / 24 | Four current / 12 | Four briefing / 12 | Four invalid / 12 | Mixed / 12 |",
             "|---|---|---:|---:|---:|---:|---:|---:|"]
    for x in arm_rows:
        if x["score"] == "primary":
            a, b = x["cohort_current_counts"]
            lines.append(f"| {x['model']} | {x['material']} | {a} | {b} | {x['four_current']} | {x['four_briefing']} | {x['four_invalid']} | {x['mixed_categories']} |")
    lines += ["", "## Repeated paired-contrast direction", "",
              "Identity contrasts sum the two predetermined separate-call differences within each cohort. Gain/loss refers to current-correct count, not an internal process. Cohorts are kept separate.", "",
              "| Model | Contrast | Components net / 24 | Destinations net / 24 | Gain both / 12 | Loss both / 12 | Flat both / 12 | Opposite nonzero / 12 |",
              "|---|---|---:|---:|---:|---:|---:|---:|"]
    for x in contrast_rows:
        if x["score"] == "primary":
            lines.append(f"| {x['model']} | {x['comparison']} | {x['components_net']} | {x['destinations_net']} | {x['gain_both']} | {x['loss_both']} | {x['flat_both']} | {x['opposite_nonzero']} |")
    lines += ["", "## Family contribution and removal sensitivity", "",
              "All six authored families are retained in this descriptive sensitivity analysis. Removing one family is an arithmetic check of concentration, not validation on unseen families, a confidence interval or a new experiment.", "",
              "| Model | Contrast | Components family nets / 4 | Destinations family nets / 4 | Components without one: range / 20 | Destinations without one: range / 20 |",
              "|---|---|---|---|---|---|"]
    for model, (name, _, _) in product(models, COMPARISONS):
        group = [x for x in family_rows if x["model"] == model and x["score"] == "primary" and x["comparison"] == name]
        a = [x["components_without_family_net"] for x in group]
        b = [x["destinations_without_family_net"] for x in group]
        lines.append(f"| {model} | {name} | {','.join(str(x['components_family_net']) for x in group)} | {','.join(str(x['destinations_family_net']) for x in group)} | [{min(a)},{max(a)}] | [{min(b)},{max(b)}] |")
    lines += ["", "Family order: "+", ".join(families)+".", "",
              "JSON and identity/family CSVs preserve primary and strict classifications separately. Output stability is finite-probe stability under four delivered generations; it is not all-input equivalence, a success probability, a guarantee or a causal effect. Identical text does not mean identical backend state. No correct or single candidates are added to this cross-cohort comparison."]
    Path(str(prefix)+".md").write_text("\n".join(lines)+"\n")
    print(json.dumps(dict(audit=audit, arm_rows=len(arm_rows), contrasts=len(contrast_rows),
                          identity_rows=len(identity_rows), family_rows=len(family_rows))))


if __name__ == "__main__":
    main()
