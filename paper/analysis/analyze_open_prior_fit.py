#!/usr/bin/env python3
"""Audit the frozen open-prior run without pooling calibration with main arms."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from open_prior_evaluator import public_feedback
from run_open_prior_fit import json_bytes, revision_messages, source_hashes, write_csv


def read_rows(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def passed(row, endpoint="hidden"):
    return row.get("status") == "response" and row.get("outcome", {}).get(endpoint + "_pass", False)


def summarize(rows, keys, tasks):
    groups = {}
    for row in rows:
        values = {**tasks[row["task_id"]], **row}
        groups.setdefault(tuple(values[k] for k in keys), []).append(row)
    result = []
    for key, group in sorted(groups.items()):
        calls = [c for r in group for c in r.get("reply", {}).get("calls", [])]
        result.append(dict(zip(keys, key), planned=len(group),
                           responses=sum(r["status"] == "response" for r in group),
                           public_pass=sum(passed(r, "public") for r in group),
                           hidden_pass=sum(passed(r) for r in group),
                           transport_unknown=sum(r["status"] != "response" for r in group),
                           prompt_tokens=sum(c.get("prompt_tokens", 0) for c in calls),
                           completion_tokens=sum(c.get("completion_tokens", 0) for c in calls)))
    return result


def audit(out):
    manifest = json.loads((out / "manifest.json").read_text())
    initial, revisions = read_rows(out / "runs.jsonl"), read_rows(out / "revisions.jsonl")
    tasks = manifest["tasks"]
    cells = manifest["calibration_cells"] + manifest["main_cells"]
    expected = {c["cell_id"]: c for c in cells}
    assert len(initial) == len(expected) == manifest["planned_initial"]
    assert len({r["cell_id"] for r in initial}) == len(initial)
    assert {r["cell_id"] for r in initial} == set(expected)
    assert manifest["source_hashes"] == source_hashes(), "frozen source changed"
    public_check_profile = {}
    for task_id, task in tasks.items():
        public = task["checks"]["public"]
        public_check_profile[task_id] = dict(total=len(public),
                                             separating=sum(abs(c["expected"] - c["rival"]) > 1e-12 for c in public))
    for row in initial:
        cell = expected[row["cell_id"]]
        assert row["message_sha256"] == cell["message_sha256"]
        assert cell["message_sha256"] == hashlib.sha256(json_bytes(cell["messages"])).hexdigest()
        assert cell["messages"] == tasks[cell["task_id"]]["prompts"][cell["material"]]
        assert all(row[k] == cell[k] for k in ("kind", "task_id", "model", "material", "repeat"))
    main = [r for r in initial if r["kind"] == "main"]
    calibration = [r for r in initial if r["kind"] == "calibration"]
    parents = {r["cell_id"]: r for r in main}
    expected_revision = {f"revision:{cid}:{f}" for cid in parents for f in manifest["feedback"]}
    assert len(revisions) == manifest["planned_revision"] == len(expected_revision)
    assert len({r["cell_id"] for r in revisions}) == len(revisions)
    assert {r["cell_id"] for r in revisions} == expected_revision
    for row in initial + revisions:
        if row["status"] == "response":
            assert row["outcome"]["code_sha256"] == hashlib.sha256(row["code"].encode()).hexdigest()
    for file, ids in (("started.jsonl", set(expected)), ("revision_started.jsonl", expected_revision)):
        starts = read_rows(out / file)
        assert len(starts) == len(ids) and {r["cell_id"] for r in starts} == ids
    for row in revisions:
        parent = parents[row["initial_id"]]
        assert all(row[k] == parent[k] for k in ("task_id", "model", "material"))
        if row["feedback"] == "public":
            # Reconstruction deliberately has no hidden inputs or expected answers.
            feedback = (public_feedback(parent["outcome"], {"public": tasks[parent["task_id"]]["checks"]["public"]})
                        if parent["status"] == "response" else
                        "The host execution was unavailable for the supplied candidate; revise from the task and candidate only.")
        else:
            feedback = "The host executed the visible examples, but the observations are withheld in this condition."
        assert row["feedback_sha256"] == hashlib.sha256(feedback.encode()).hexdigest()
        assert row["message_sha256"] == hashlib.sha256(json_bytes(revision_messages(manifest, parent, feedback))).hexdigest()
        assert row["initial_code_sha256"] == hashlib.sha256(parent.get("code", "").encode()).hexdigest()
    by_revision = {r["cell_id"]: r for r in revisions}
    pair_rows = []
    for cid, parent in sorted(parents.items()):
        pub = by_revision[f"revision:{cid}:public"]
        masked = by_revision[f"revision:{cid}:masked"]
        pair_rows.append(dict(initial_id=cid, model=parent["model"], material=parent["material"],
                              initial_hidden=passed(parent), public_hidden=passed(pub), masked_hidden=passed(masked),
                              public_changed=pub.get("code", "") != parent.get("code", ""),
                              masked_changed=masked.get("code", "") != parent.get("code", "")))
    pairs = []
    for model in manifest["models"]:
        group = [r for r in pair_rows if r["model"] == model]
        failures = [r for r in group if not r["initial_hidden"]]
        pairs.append(dict(model=model, n=len(group), initial_hidden=sum(r["initial_hidden"] for r in group),
                          public_hidden=sum(r["public_hidden"] for r in group),
                          masked_hidden=sum(r["masked_hidden"] for r in group),
                          public_only=sum(r["public_hidden"] and not r["masked_hidden"] for r in group),
                          masked_only=sum(r["masked_hidden"] and not r["public_hidden"] for r in group),
                          initial_failures=len(failures), public_recovered=sum(r["public_hidden"] for r in failures),
                          masked_recovered=sum(r["masked_hidden"] for r in failures),
                          public_regressed=sum(r["initial_hidden"] and not r["public_hidden"] for r in group),
                          masked_regressed=sum(r["initial_hidden"] and not r["masked_hidden"] for r in group),
                          public_changed=sum(r["public_changed"] for r in group),
                          masked_changed=sum(r["masked_changed"] for r in group)))
    main_summary = summarize(main, ("model", "variant", "material"), tasks)
    contrasts = []
    for model in manifest["models"]:
        for variant in manifest["variants"]:
            block = {r["material"]: r for r in main_summary if r["model"] == model and r["variant"] == variant}
            n = block["none"]["planned"]
            assert all(r["planned"] == n for r in block.values())
            contrasts.append(dict(model=model, variant=variant, n_per_arm=n,
                                  boundary_minus_topical=(block["boundary"]["hidden_pass"]-block["topical"]["hidden_pass"])/n,
                                  boundary_minus_none=(block["boundary"]["hidden_pass"]-block["none"]["hidden_pass"])/n))
    failures = []
    for row in initial + revisions:
        if passed(row):
            continue
        outcome = row.get("outcome", {})
        errors = sorted({r["error"] for r in outcome.get("public", []) + outcome.get("hidden", []) if r.get("error")})
        failures.append(dict(cell_id=row["cell_id"], stage=row.get("kind", "revision"),
                             reason="transport" if row["status"] != "response" else "execution" if errors or outcome.get("execution_error") else "numeric_mismatch",
                             errors=errors, fingerprint=outcome.get("behavior_fingerprint"),
                             code_sha256=outcome.get("code_sha256")))
    calls = [c for r in initial + revisions for c in r.get("reply", {}).get("calls", [])]
    material_words = {family: {arm: len(task["prompts"][arm][1]["content"].split("External material:\n", 1)[1].split())
                             for arm in manifest["materials"]}
                      for family, task in ((f, next(t for t in tasks.values() if t["family"] == f))
                                           for f in sorted({t["family"] for t in tasks.values()}))}
    result = dict(manifest_sha256=hashlib.sha256((out / "manifest.json").read_bytes()).hexdigest(),
                  audit=dict(unique_cells=len(initial)+len(revisions), source_hashes_match=True,
                             initial_prompt_hashes_checked=len(initial), revision_context_hashes_checked=len(revisions),
                             revision_feedback_reconstructed_without_hidden_checks=True,
                             protocol_visibility_discrepancy="Initial prompts supply one public INPUT, no expected OUTPUT. Both public expected outputs appear only in the public revision feedback.",
                             legacy_aggregation_discrepancy="The frozen runner aggregation routine would pool two calibration draws and one main draw for none. This analyzer keeps phases separate in both the report and initial-summary CSV.",
                             feedback_order="Revision scheduling lists public before masked for every candidate; branch order is not randomized."),
                  calibration=summarize(calibration, ("model", "variant"), tasks),
                  main=main_summary, main_totals=summarize(main, ("model", "material"), tasks),
                  family_main=summarize(main, ("model", "family", "material"), tasks),
                  contrasts=contrasts, revision=summarize(revisions, ("model", "material", "feedback"), tasks),
                  public_check_profile=public_check_profile,
                  paired_feedback=pairs, paired_rows=pair_rows, failures=failures, material_word_counts=material_words,
                  cost=dict(planned_cells=len(initial)+len(revisions), attempts=len(calls),
                            call_statuses=dict(Counter(c["status"] for c in calls)),
                            finish_reasons=dict(Counter(str(c.get("finish_reason")) for c in calls)),
                            response_models={model: dict(Counter(c.get("response_model") for r in initial+revisions
                                                                 if r["model"] == model for c in r.get("reply", {}).get("calls", [])))
                                             for model in manifest["models"]},
                            usage_missing=sum(not c.get("usage_available", False) for c in calls),
                            prompt_tokens=sum(c.get("prompt_tokens", 0) for c in calls),
                            completion_tokens=sum(c.get("completion_tokens", 0) for c in calls)),
                  public_hidden_discordance=dict(Counter(("public_only" if passed(r, "public") else "hidden_only")
                                                        for r in initial+revisions if passed(r, "public") != passed(r))))
    path = out.parent / "open_prior_fit_inference.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    write_csv(out.parent / "open_prior_fit_initial_summary.csv",
              summarize(initial, ("kind", "model", "material", "family", "regime", "variant"), tasks))
    revision_matrix = []
    for row in revisions:
        parent = parents[row["initial_id"]]
        task = tasks[row["task_id"]]
        revision_matrix.append(dict(cell_id=row["cell_id"], initial_id=row["initial_id"], model=row["model"],
                                    material=row["material"], family=task["family"], regime=task["regime"],
                                    variant=task["variant"], feedback=row["feedback"],
                                    initial_hidden=passed(parent), revised_hidden=passed(row),
                                    initial_public=passed(parent, "public"), revised_public=passed(row, "public"),
                                    changed=row.get("code", "") != parent.get("code", ""), status=row["status"]))
    write_csv(out.parent / "open_prior_fit_revision_matrix.csv", revision_matrix)
    lines = ["# Open-prior fit: audited interpretation", "", "Calibration and main material comparisons are separated below. All planned cells remain in denominators; one function must pass every hidden input to count as passing.", "", "## Calibration", "", "| Model | Formula availability | Hidden pass |", "|---|---|---:|"]
    for r in result["calibration"]:
        lines.append(f"| {r['model']} | {r['variant']} | {r['hidden_pass']}/{r['planned']} |")
    lines += ["", "## Main material comparison", "", "| Model | Formula availability | Material | Hidden pass |", "|---|---|---|---:|"]
    for r in main_summary:
        lines.append(f"| {r['model']} | {r['variant']} | {r['material']} | {r['hidden_pass']}/{r['planned']} |")
    lines += ["", "## Main prompt cost", "", "| Model | Material | Requests | Reported prompt tokens | Reported completion tokens |", "|---|---|---:|---:|---:|"]
    for r in result["main_totals"]:
        lines.append(f"| {r['model']} | {r['material']} | {r['planned']} | {r['prompt_tokens']} | {r['completion_tokens']} |")
    lines += ["", "Material word counts (measured after the run): " + json.dumps(material_words, sort_keys=True) + ".", "",
              "## Paired revision from identical initial candidates", "", "| Model | Initial hidden | Public feedback | Masked feedback | Public-only wins | Masked-only wins | Common initial failures | Public / masked recoveries | Public / masked regressions |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in pairs:
        lines.append(f"| {r['model']} | {r['initial_hidden']}/{r['n']} | {r['public_hidden']}/{r['n']} | {r['masked_hidden']}/{r['n']} | {r['public_only']} | {r['masked_only']} | {r['initial_failures']} | {r['public_recovered']} / {r['masked_recovered']} | {r['public_regressed']} / {r['masked_regressed']} |")
    lines += ["", "## Every failed candidate", "", "| Cell | Failure type | Fingerprint | Execution error |", "|---|---|---|---|"]
    for r in failures:
        lines.append(f"| {r['cell_id']} | {r['reason']} | {r['fingerprint']} | {'; '.join(r['errors'])} |")
    lines += ["", "## Integrity and limits", "",
              f"All {result['audit']['unique_cells']} unique planned cells are present; frozen source hashes, initial prompt hashes, candidate hashes, and all revision-context hashes match. Public revision contexts reconstruct using only public checks. No candidate is re-executed by this analysis.", "",
              result["audit"]["protocol_visibility_discrepancy"], "", result["audit"]["legacy_aggregation_discrepancy"], "", result["audit"]["feedback_order"], "",
              "Both public examples separate the target and rival estimators in the cluster family; in the other three families only the second separates them at numerical scoring tolerance. Feedback bundles public expected outputs with execution observations, so any advantage does not isolate execution from additional answer information. The task still names its estimand and assumptions when its formula is absent. This is not a manipulation of latent model knowledge.", "",
              "Four authored families, one main stochastic draw per condition, near-ceiling baselines, and no API model seed limit interpretation. Initial material differences compare separate candidates; only revision branches share a candidate. No significance or general Agent capability claim is justified.", "",
              "Reported cost: " + json.dumps(result["cost"], ensure_ascii=False) + ".",
              "", "Exact arm, family, contrast, failure, and pair records: `open_prior_fit_inference.json`."]
    report = out.parent / "open_prior_fit_inference.md"
    report.write_text("\n".join(lines) + "\n")
    print(json.dumps({"audit":result["audit"], "main_totals":result["main_totals"], "paired_feedback":pairs,
                      "failures":len(failures), "cost":result["cost"], "report":str(report)}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "results/open_prior_fit_raw")
    audit(parser.parse_args().out)
