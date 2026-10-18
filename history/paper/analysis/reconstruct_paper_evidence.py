"""Reconstruct the prior-material paper from frozen results.

This command is intentionally zero-call: it reads saved analyses, checks the
planned denominators and selected values used in the five main tables, verifies
frozen source hashes, and writes an evidence manifest. It does not fit models,
execute candidates, or contact a service. ``--figure`` keeps the historical
supplement figure reproducible without affecting the main paper.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np

PAPER = Path(__file__).resolve().parents[1]
ROOT = PAPER.parent
RESULTS = PAPER / "analysis" / "results"
SOURCES: dict[str, str] = {}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def local_path(name: str) -> Path:
    p = Path(name)
    if p.is_absolute():
        marker = "/evidence-guided-agent-briefing/"
        return ROOT / name.split(marker, 1)[1] if marker in name else p
    return ROOT / name


def load(rel: str):
    path = local_path(rel)
    SOURCES[str(path.relative_to(ROOT))] = sha(path)
    return json.loads(path.read_text())


def check_source_attestations(manifest_rel: str) -> None:
    manifest = load(manifest_rel)
    for name, expected in manifest.get("source_hashes", {}).items():
        path = local_path(name)
        assert path.exists(), name
        actual = sha(path)
        assert actual == expected, f"source hash mismatch: {name}"
        SOURCES[str(path.relative_to(ROOT))] = actual


def norm(s: str) -> str:
    return "".join(s.split())


def row_in(text: str, cells: list[object], table: str) -> None:
    row = "| " + " | ".join(str(x) for x in cells) + " |"
    assert norm(row) in norm(table), row


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--figure", action="store_true")
    args = parser.parse_args()
    manuscript_path = PAPER / "prior_material_analysis.md"
    manuscript = manuscript_path.read_text()

    # Check the multi-target transfer cohort, four diagnostics, supplementary
    # condition-transfer evidence, and replication.
    tabular_manifest = load("paper/analysis/results/prior_tabular_transfer_raw/manifest.json")
    tabular = load("paper/analysis/results/prior_tabular_transfer_raw/analysis.json")
    assert len(tabular_manifest["episodes"]) == 288
    assert tabular["completed_episodes"] == tabular["planned_episodes"] == 288
    assert tabular["final_valid"] == 276
    rows = tabular["rows"]
    deepseek_means = {
        arm: round(sum(r["final_nmae"] for r in rows
                       if r["model"] == "deepseek-flash" and r["arm"] == arm
                       and r["final_nmae"] is not None) /
                  sum(1 for r in rows if r["model"] == "deepseek-flash" and r["arm"] == arm
                      and r["final_nmae"] is not None), 6)
        for arm in ("N", "W", "F")
    }
    assert deepseek_means == {"N": 0.306129, "W": 0.304970, "F": 0.302568}
    tabular_search = load("paper/analysis/results/prior_tabular_search_diagnostics.json")
    fixed = next(x for x in tabular_search["decomposition"]
                 if x["policy"] == "Fixed forest, svr")
    assert round(fixed["final_nmae"], 6) == 0.300441

    # The 480-cell condition-transfer result is supplementary evidence cited
    # in the abstract and limitations. Verify its frozen denominator and the
    # delivery-conditioned interpretation without re-executing candidates.
    condition_summary = load(
        "paper/analysis/results/prior_condition_transfer_recovery_47_raw/summary.json")
    condition_paired = load(
        "paper/analysis/results/prior_condition_transfer_recovery_47_raw/paired_analysis.json")
    assert condition_summary["planned"] == condition_summary["completed"] == 480
    assert condition_summary["complete"] is True
    assert len(condition_summary["arm_summary"]) == 40
    assert condition_paired["planned_cells"] == condition_paired["completed_block_cells"] == 480
    assert len(condition_paired["arm_summary"]) == 40
    assert condition_paired["structural_limitation"]

    hidden_manifest = load("paper/analysis/results/hidden_prior_raw/manifest.json")
    assert hidden_manifest["planned_initial"] == 144
    assert len(hidden_manifest["main_cells"]) == 120
    assert len(hidden_manifest["calibration_cells"]) == 24
    factorial = load("paper/analysis/results/prior_information_factorial_analysis.json")
    factorial_rows = {(a["model"], a["material"]): a for a in factorial["arms"]}
    expected_factorial = {
        ("deepseek", "none"): (1, 0), ("deepseek", "mapping_only"): (6, 1),
        ("deepseek", "formulas_only"): (7, 1), ("deepseek", "both"): (12, 0),
        ("glm-flash", "none"): (2, 8), ("glm-flash", "mapping_only"): (10, 2),
        ("glm-flash", "formulas_only"): (4, 5), ("glm-flash", "both"): (12, 0),
    }
    for key, (correct, invalid) in expected_factorial.items():
        arm = factorial_rows[key]
        assert arm["planned"] == 12
        assert (arm["correct_mapping"], arm["invalid_code"]) == (correct, invalid)
    assert len(factorial.get("candidates", [])) == 96

    field_manifest = load("paper/analysis/results/prior_field_ablation_raw_westlake_20261004/manifest.json")
    assert len(field_manifest["cells"]) == 320
    with (RESULTS / "prior_field_ablation_arm_summary.csv").open() as f:
        field_rows = list(csv.DictReader(f))
    field = {(r["model"], r["arm"], r["regime"]): r for r in field_rows}
    for model in ("deepseek", "glm-flash"):
        for arm in ("none", "action", "boundary", "check", "full"):
            for regime in ("applicable", "inapplicable"):
                r = field[(model, arm, regime)]
                assert int(r["planned"]) == 16
                assert int(r["original_correct"]) == int(r["normalized_correct"])
    assert int(field[("deepseek", "none", "inapplicable")]["original_correct"]) == 14
    assert int(field[("deepseek", "action", "inapplicable")]["original_correct"]) == 6
    assert int(field[("deepseek", "boundary", "inapplicable")]["original_correct"]) == 16
    assert all(int(field[("glm-flash", arm, regime)]["original_correct"]) == 16
               for arm in ("none", "action", "boundary", "check", "full")
               for regime in ("applicable", "inapplicable"))

    open_manifest = load("paper/analysis/results/open_prior_fit_raw/manifest.json")
    assert open_manifest["planned_total"] == 352
    open_fit = load("paper/analysis/results/open_prior_fit_inference.json")
    open_totals = {(a["model"], a["material"]): a for a in open_fit["main_totals"]}
    for model in ("deepseek", "glm-flash"):
        for material in ("none", "topical", "boundary"):
            assert open_totals[(model, material)]["planned"] == 16
            assert open_totals[(model, material)]["hidden_pass"] == (
                15 if (model, material) == ("deepseek", "none") else 16)
    assert all(x["boundary_minus_topical"] == 0.0 for x in open_fit["contrasts"])
    assert open_fit["cost"]["planned_cells"] == 352
    assert open_fit["cost"]["call_statuses"] == {"response": 352}

    target_manifest = load("paper/analysis/results/prior_target_identifiability_raw/manifest.json")
    assert target_manifest["planned_initial"] == 288
    target = load("paper/analysis/results/prior_target_identifiability_analysis.json")
    target_rows = {(a["model"], a["seed_type"], a["material"]): a for a in target["arms"]}
    expected_target = {
        ("deepseek", "inverse", "source_s0p0"): (22, 2, 0),
        ("deepseek", "inverse", "dual_s0p0"): (18, 6, 0),
        ("deepseek", "inverse", "dual_s0p1"): (20, 4, 0),
        ("deepseek", "single", "source_s0p0"): (23, 0, 1),
        ("deepseek", "single", "dual_s0p0"): (24, 0, 0),
        ("deepseek", "single", "dual_s0p1"): (23, 1, 0),
        ("glm-flash", "inverse", "source_s0p0"): (24, 0, 0),
        ("glm-flash", "inverse", "dual_s0p0"): (0, 21, 3),
        ("glm-flash", "inverse", "dual_s0p1"): (18, 3, 3),
        ("glm-flash", "single", "source_s0p0"): (15, 0, 9),
        ("glm-flash", "single", "dual_s0p0"): (1, 4, 19),
        ("glm-flash", "single", "dual_s0p1"): (15, 0, 9),
    }
    for key, values in expected_target.items():
        a = target_rows[key]
        assert a["planned"] == 24
        assert tuple(a[k] for k in ("correct_mapping", "inverse_mapping", "invalid_code")) == values
    assert sum(a["length_terminated"] for a in target["arms"]) == 43
    assert sum(a["extraction_changed"] for a in target["arms"]) == 56

    delivery = load("paper/analysis/results/prior_delivery_decomposition.json")
    selected = [x for x in delivery["contrasts"]
                if x["study"] == "prior_target_identifiability"
                and x["model"] == "glm-flash" and x["seed_type"] == "inverse"
                and x["score"] == "primary" and x["repeat"] == "pooled"
                and x["comparison"] == "acceptance"]
    assert len(selected) == 1
    assert (selected[0]["numerical_net"], selected[0]["invalid_net"], selected[0]["net"]) == (15, 3, 18)
    reference = load("paper/analysis/results/reference_discriminability_audit.json")
    assert reference["summary"]["component_and_target_reports"]["all_cases_discriminating"]

    replication = load("paper/analysis/results/prior_real_science_replication_raw/analysis.json")
    assert (replication["planned_cells"], replication["calls"],
            replication["valid_predictors"]) == (16, 16, 9)
    assert replication["aggregate"]["B"]["paired_valid_draws"] == 1
    assert replication["aggregate"]["M"]["paired_valid_draws"] == 1
    assert replication["aggregate"]["B"]["paired_final_mae_delta_mean"] == -0.00030088774642597627
    assert replication["aggregate"]["M"]["paired_final_mae_delta_mean"] == 0.0
    replication_reference = load(
        "paper/analysis/results/prior_real_science_replication_raw/reference.json")
    assert replication_reference["public"]["mae"] == 0.09798141011383919
    assert replication_reference["final"]["mae"] == 0.08719655471245881
    completion = load(
        "paper/analysis/results/prior_real_science_replication_raw/completion_audit.json")
    assert completion["started"] == completion["recorded"] == 16
    assert completion["unresolved"] == []

    # Audit treatment-dependent validity without rerunning or rescoring the
    # saved scientific programs. This keeps operational policy loss separate
    # from the descriptive common-valid artifact contrast.
    selection = load("paper/analysis/results/prior_validity_selection.json")
    assert selection["status"] == "passed_zero_model_calls_zero_fits_zero_candidate_execution"
    assert selection["total_valid_predictions_verified"] == 9
    assert selection["analyzer_sha256"] == sha(PAPER / "analysis" / "analyze_prior_validity_selection.py")
    for name, expected in selection["source_hashes"].items():
        path = local_path(name)
        assert sha(path) == expected, f"selection source hash mismatch: {name}"
        SOURCES[name] = expected
    expected_selection = {
        "B-N": ({"both_valid": 1, "prior_only": 1, "baseline_only": 1, "neither_valid": 1},
                 -0.00030088774642597627, -0.0004778795745970371),
        "M-N": ({"both_valid": 1, "prior_only": 1, "baseline_only": 1, "neither_valid": 1},
                 0.0, -7.192425804147806e-05),
    }
    assert len(selection["contrasts"]) == 2
    assert {row["contrast"] for row in selection["contrasts"]} == set(expected_selection)
    for contrast in selection["contrasts"]:
        expected = expected_selection[contrast["contrast"]]
        assert contrast["validity_partition"] == expected[0]
        assert contrast["common_valid_loss_delta_mean"] == expected[1]
        assert contrast["policy_loss_delta_intercept"] == expected[2]
        assert contrast["policy_loss_delta_failure_cost_slope"] == 0.0
    assert len(selection["constructed_witnesses"]) == 2
    assert selection["model_calls"] == selection["fits"] == selection["candidate_executions"] == 0
    assert "−0.000478" in manuscript and "−0.000072" in manuscript

    # The PDE screen and subsequent program interventions remain separate from
    # the six headline tables. Verify saved evidence, never rerun or rescore.
    pde_root = "artifacts/pde-prior-cross-family-screen-20261007"
    pde_complete = load(f"{pde_root}/search_complete.json")
    pde_endpoint = load(f"{pde_root}/endpoint_analysis/analysis.json")
    pde_audit = load("artifacts/pde-prior-cross-family-audit-20261007/audit.json")
    pde_cells = load("artifacts/pde-prior-cross-family-audit-20261007/cells.json")
    assert pde_complete["request_count"] == pde_audit["cell_count"] == len(pde_cells["rows"]) == 56
    assert pde_complete["status"] == pde_audit["status"] == pde_endpoint["status"] == "complete"
    assert pde_audit["search_complete_hash"].removeprefix("sha256:") == sha(local_path(f"{pde_root}/search_complete.json"))
    assert pde_audit["analysis_hash"].removeprefix("sha256:") == sha(local_path(f"{pde_root}/endpoint_analysis/analysis.json"))
    pde_audit_script = "paper/analysis/audit_prior_pde_screen.py"
    assert pde_audit["audit_script_hash"].removeprefix("sha256:") == sha(local_path(pde_audit_script))
    SOURCES[pde_audit_script] = sha(local_path(pde_audit_script))
    assert pde_audit["shared_initial_and_feedback_prompts_verified"]
    assert pde_audit["completed_artifact_count_verified"] == len(pde_complete["artifact_hashes"]) == 893
    assert {arm: row["valid"] for arm, row in pde_audit["by_arm"].items()} == {"initial": 9, "N": 10, "B": 10, "M": 11}
    assert all(row["planned"] == 14 for row in pde_audit["by_arm"].values())
    assert round(pde_endpoint["case_equal_M_minus_N_loss"], 9) == -0.071445178
    assert round(pde_endpoint["family_equal_M_minus_N_loss"], 9) == -0.125014450
    assert pde_endpoint["common_valid_quality"]["validity_partitions"] == {"both": 9, "M_only": 2, "N_only": 1, "neither": 2}
    assert pde_audit["registration_ambiguity"]
    trace_root = "artifacts/pde-prior-stokes-trace-20261007"
    probe_root = "artifacts/pde-prior-stokes-backend-probe-20261007"
    trace = load(f"{trace_root}/trace_summary.json")
    probe = load(f"{probe_root}/probe_summary.json")
    assert trace["model_calls"] == probe["model_calls"] == 0
    assert trace["candidate_replays"] == probe["candidate_executions"] == 2
    for record, key, filename in ((trace, "trace_script_hash", "trace_prior_pde_stokes.py"),
                                  (probe, "probe_script_hash", "probe_prior_pde_stokes_backend.py")):
        name = f"paper/analysis/{filename}"
        assert record[key].removeprefix("sha256:") == sha(local_path(name))
        assert record["original_search_complete_hash"] == pde_audit["search_complete_hash"]
        SOURCES[name] = sha(local_path(name))
    for row, reason in zip(trace["rows"], (-11, 4)):
        assert row["trace"]["events"][0]["converged_reason"] == reason
        assert row["output_equivalence"]["identical_including_nan"]
        assert row["source_hash"] == row["copied_source_hash"]
    for row, reason in zip(probe["rows"], (4, -11)):
        assert row["trace"]["events"][0]["converged_reason"] == reason
    def saved_field(relative):
        path = local_path(relative)
        SOURCES[relative] = sha(path)
        with np.load(path, allow_pickle=False) as archive:
            return archive["u"]
    original_m = saved_field(f"{pde_root}/runs/stokes_basic/draw-1/M/prediction.npz")
    recovered_n = saved_field(f"{probe_root}/N_mumps/prediction.npz")
    failed_m = saved_field(f"{probe_root}/M_default/prediction.npz")
    assert np.array_equal(original_m, recovered_n)
    assert np.all(failed_m == 0) and not np.all(original_m == 0)
    result_doc = "docs/prior-pde-cross-family-screen-result-20261007.md"
    SOURCES[result_doc] = sha(local_path(result_doc))
    assert "-0.071445" in manuscript and "MUMPS" in manuscript

    # Verify the supplementary multi-library stress test used to motivate the
    # interface-equivalence and parser-replay gate. This remains a read-only
    # audit: the cached responses are never re-executed.
    stage4 = load("paper/analysis/results/stage4_analysis_manifest.json")
    assert stage4["recorded_cells"] == 576
    assert stage4["task_count"] == 48
    assert stage4["family_count"] == 44
    stage4_audit = load("paper/analysis/results/stage4_audit_manifest.json")
    assert stage4_audit["new_model_calls"] == 0
    assert stage4_audit["recorded_cells"] == 576
    stage4_contrasts = list(csv.DictReader(
        (RESULTS / "stage4_contrasts.csv").open()))
    anchor = next(r for r in stage4_contrasts
                  if r["model"] == "deepseek"
                  and r["contrast"] == "matched_vs_base"
                  and r["budget"] == "1")
    assert (anchor["paired_delta"], anchor["bootstrap_low"], anchor["bootstrap_high"]) == (
        "-0.0833", "-0.2453", "0.087")
    stage4_audit_rows = list(csv.DictReader(
        (RESULTS / "stage4_audit_parser_contrasts.csv").open()))
    replay_anchor = next(r for r in stage4_audit_rows
                         if r["model"] == "deepseek"
                         and r["contrast"] == "matched_vs_base"
                         and r["budget"] == "1")
    assert (replay_anchor["original_net_tasks"], replay_anchor["replay_net_tasks"],
            replay_anchor["strict_sign_reversal"]) == ("-4", "2", "True")
    assert "interface-equivalence" in manuscript
    assert "parser replay" in manuscript

    # Verify protocol/source hashes attached to the core diagnostic cohorts.
    for rel in ("paper/analysis/results/open_prior_fit_raw/manifest.json",
                "paper/analysis/results/prior_field_ablation_raw_westlake_20261004/manifest.json",
                "paper/analysis/results/prior_target_identifiability_raw/manifest.json"):
        check_source_attestations(rel)

    # Check the compact manuscript's displayed rows and citation closure.
    tables = {}
    # Table 1 is the new primary transfer result; the diagnostic factorial is
    # Table 2 and subsequent diagnostic tables shift by one.
    for n in ("1", "2", "3", "4", "5", "6"):
        marker = f"**Table {n}."
        after = manuscript.split(marker, 1)[1]
        tables[n] = after.split("\n\n", 1)[1].split("\n\n", 1)[0]
    row_in(tables["1"], ["Full comparison (F)", "0.302568", "0.010225", "0.001370", "0.011595"], tables["1"])
    row_in(tables["1"], ["Fixed forest/SVR rule", "0.300441", "0.006369", "0.003099", "0.009468"], tables["1"])
    row_in(tables["2"], ["DeepSeek", "1/12 (0)", "6/12 (1)", "7/12 (1)", "12/12 (0)"], tables["2"])
    row_in(tables["2"], ["GLM-Flash", "2/12 (8)", "10/12 (2)", "4/12 (5)", "12/12 (0)"], tables["2"])
    row_in(tables["3"], ["DeepSeek", "Inapplicable", "14/16", "6/16", "16/16", "16/16", "16/16"], tables["3"])
    row_in(tables["4"], ["DeepSeek", "15/16", "16/16", "16/16", "0/16"], tables["4"])
    row_in(tables["5"], ["GLM-Flash", "Inverse", "24 / 0 / 0", "0 / 21 / 3", "18 / 3 / 3"], tables["5"])
    row_in(tables["6"], ["B−N", "9/16 overall cohort", "1/4", "−0.000301", "0"], tables["6"])
    citations = {int(x) for x in __import__("re").findall(r"\[(\d+)\]", manuscript)}
    references = {int(x) for x in __import__("re").findall(r"^(\d+)\. ", manuscript.split("## References", 1)[1], __import__("re").M)}
    assert citations == references == set(range(1, 17))

    manifest = {
        "status": "passed_zero_model_calls_zero_fits_zero_candidate_execution",
        "manuscript_sha256": sha(manuscript_path),
        "reconstructor_sha256": sha(Path(__file__).resolve()),
        "planned_requests": {"tabular_transfer": 864, "hidden_prior": 144, "factorial": 96, "field_ablation": 320,
                             "open_prior_fit": 352, "target_identifiability": 288,
                             "condition_transfer_supplement": 480,
                             "stage4_stress_test": 576,
                             "real_science_replication": 16,
                             "pde_cross_family_screen": 56},
        "table_rows_verified": 6,
        "validity_selection_verified": True,
        "pde_screen_and_program_diagnostics_verified": True,
        "source_hashes": SOURCES,
        "delivery_audit": {"length_terminated": 43, "extraction_changed": 56,
                           "glm_inverse_acceptance": {"numerical_net": 15,
                                                       "invalid_net": 3, "net": 18}},
        "citation_count": len(citations),
    }
    (RESULTS / "paper_evidence_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")

    if args.figure:
        # Keep the historical utility figure available to the supplement.
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        utility = load("paper/analysis/results/prior_utility_transfer_raw/analysis.json")
        design = load("paper/analysis/results/prior_utility_transfer_raw/design.json")
        rows = []
        for block in ("composition", "neighbor"):
            for seed in design["seeds"]:
                inc = utility["predictor_metrics"][f"{block}:include:{seed}"]["final"]["mae"]
                omit = utility["predictor_metrics"][f"{block}:omit:{seed}"]["final"]["mae"]
                rows.append((block, seed, omit - inc))
        fig, axes = plt.subplots(1, 2, figsize=(8.1, 2.8), layout="constrained")
        for ax, block in zip(axes, ("composition", "neighbor")):
            sub = [r for r in rows if r[0] == block]
            ax.bar(range(3), [r[2] for r in sub], color=["#245b86", "#7ea0bd", "#7ea0bd"])
            ax.axhline(0, color="#333", linewidth=.8)
            ax.set_xticks(range(3), [str(r[1]) for r in sub])
            ax.set_xlabel("Forest seed (42 primary)")
            ax.set_ylabel("Final MAE: omit − include")
            ax.set_title(block.title())
        out = PAPER / "figures"
        out.mkdir(exist_ok=True)
        for ext in ("svg", "pdf", "png"):
            fig.savefig(out / f"prior_utility_transfer.{ext}", dpi=200)
        plt.close(fig)

    print(json.dumps({"status": manifest["status"], "tables": 6,
                      "planned_requests": manifest["planned_requests"],
                      "figure": args.figure}))


if __name__ == "__main__":
    main()
