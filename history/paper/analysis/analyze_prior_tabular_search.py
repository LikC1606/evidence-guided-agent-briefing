"""Post-hoc search diagnostics from audited scores, with zero calls or fits."""

import hashlib
import itertools
import json
from collections import Counter
from pathlib import Path
from statistics import mean


ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "paper" / "analysis" / "results"
RAW = RESULTS / "prior_tabular_transfer_raw"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    audit_path = RAW / "episode_and_endpoint_audit.json"
    audit = json.loads(audit_path.read_text())
    assert audit["status"] == "passed_zero_model_calls_zero_fits"
    sources = {str(audit_path.relative_to(ROOT)): digest(audit_path)}
    for name in ("analysis.json", "design.json", "fits.jsonl"):
        path = RAW / name
        relative = str(path.relative_to(ROOT))
        sources[relative] = digest(path)
        assert sources[relative] == audit["source_hashes"][relative], relative
    analysis = json.loads((RAW / "analysis.json").read_text())
    design = json.loads((RAW / "design.json").read_text())
    fits = [json.loads(line) for line in (RAW / "fits.jsonl").read_text().splitlines()]
    validation = {(r["dataset"], r["split_seed"], r["candidate"]): r["validation_nmae"] for r in fits}
    candidates = design["registry"]
    targets = design["targets"]
    seeds = design["split_seeds"]
    assert len(targets) == 12 and len(seeds) == 2

    def scores(dataset, seed):
        return {c: analysis["final_metrics"][f"{dataset}:{seed}:{c}"]["nmae"] for c in candidates}

    def decomposition(dataset, seed, evaluated, choice):
        final = scores(dataset, seed)
        available = min(final[c] for c in evaluated)
        oracle = min(final.values())
        search_gap = available - oracle
        selection_gap = final[choice] - available
        total = final[choice] - oracle
        assert search_gap >= -1e-12 and selection_gap >= -1e-12
        assert abs(search_gap + selection_gap - total) < 1e-12
        return dict(dataset=dataset, split_seed=seed, final_nmae=final[choice],
                    global_final_minimum=oracle, search_gap=search_gap,
                    selection_gap=selection_gap, total_regret=total)

    def summarize(rows, policy, per_dataset):
        assert len(rows) == len(targets) * per_dataset
        dataset_means = []
        for target in targets:
            group = [r for r in rows if r["dataset"] == target]
            assert len(group) == per_dataset
            values = {key: mean(r[key] for r in group) for key in
                      ("final_nmae", "global_final_minimum", "search_gap", "selection_gap", "total_regret")}
            assert abs(values["search_gap"] + values["selection_gap"] - values["total_regret"]) < 1e-12
            dataset_means.append(dict(dataset=target, **values))
        return dict(policy=policy, datasets=len(targets), decisions=len(rows),
                    **{key: mean(r[key] for r in dataset_means) for key in
                       ("final_nmae", "global_final_minimum", "search_gap", "selection_gap", "total_regret")},
                    by_dataset=dataset_means)

    agent_summary, evaluated_sets = [], {}
    for arm in ("N", "W", "F"):
        episodes = [r for r in analysis["rows"] if r["model"] == "deepseek-flash" and r["arm"] == arm]
        assert len(episodes) == 48 and all(r["final_valid"] and r["proposal_valid"] == 2 for r in episodes)
        assert len({(r["dataset"], r["split_seed"], r["draw"]) for r in episodes}) == 48
        rows = []
        for episode in episodes:
            assert len(episode["evaluated"]) == 3 and "ridge" in episode["evaluated"]
            assert episode["final_choice"] == min(episode["evaluated"], key=episode["evaluated"].get)
            result = decomposition(episode["dataset"], episode["split_seed"], episode["evaluated"], episode["final_choice"])
            assert abs(result["final_nmae"] - episode["final_nmae"]) < 1e-12
            rows.append(result)
        agent_summary.append(summarize(rows, f"DeepSeek {arm}", 4))
        evaluated_sets[arm] = dict(Counter(",".join(sorted(r["evaluated"])) for r in episodes))

    fixed_pairs = []
    for pair in itertools.combinations([c for c in candidates if c != "ridge"], 2):
        rows = []
        evaluated = ["ridge", *pair]
        for target in targets:
            for seed in seeds:
                choice = min(evaluated, key=lambda c: validation[(target, seed, c)])
                rows.append(decomposition(target, seed, evaluated, choice))
        summary = summarize(rows, ",".join(pair), 2)
        summary["proposals"] = list(pair)
        summary["prespecified_comparator"] = set(pair) == {"forest", "svr"}
        fixed_pairs.append(summary)
    assert len(fixed_pairs) == 6
    fixed = next(r for r in fixed_pairs if r["prespecified_comparator"])
    original_fixed = next(r for r in audit["policy_totals"] if r["policy"] == "fixed_forest_svr")
    assert abs(fixed["final_nmae"] - original_fixed["mean_final_nmae"]) < 1e-12

    validation_winners, final_winners = Counter(), Counter()
    hist_better_than_ridge = Counter()
    for target in targets:
        for seed in seeds:
            final = scores(target, seed)
            validation_winners[min(candidates, key=lambda c: validation[target, seed, c])] += 1
            final_winners[min(candidates, key=final.get)] += 1
            hist_better_than_ridge["validation"] += validation[target, seed, "hist"] < validation[target, seed, "ridge"]
            hist_better_than_ridge["final"] += final["hist"] < final["ridge"]
    output = dict(
        status="passed_zero_calls_zero_fits_retrospective_diagnostics",
        design="Retrospective decomposition and exhaustive pair sensitivity, after inspecting this cohort.",
        global_final_minimum=agent_summary[0]["global_final_minimum"],
        decomposition=agent_summary + [dict(fixed, policy="Fixed forest, svr")],
        fixed_pair_sensitivity=fixed_pairs, evaluated_sets=evaluated_sets,
        target_splits=24, validation_winners=dict(validation_winners), final_winners=dict(final_winners),
        hist_better_than_ridge=dict(hist_better_than_ridge), source_hashes=sources,
        analyzer_sha256=digest(Path(__file__).resolve()),
        limitations="Final minima use unavailable test information and are diagnostic bounds, not deployable policies. "
                    "All six pairs are shown; selecting their best after inspecting endpoints is not prospective evidence. "
                    "Differences are not causal mediation; datasets are deliberately selected and splits/draws are repetitions.",
    )
    (RESULTS / "prior_tabular_search_diagnostics.json").write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps({key: output[key] for key in
                      ("status", "global_final_minimum", "validation_winners", "final_winners", "hist_better_than_ridge")}))
    print(json.dumps({r["policy"]: {key: r[key] for key in
                      ("search_gap", "selection_gap", "total_regret")} for r in output["decomposition"]}))


if __name__ == "__main__":
    main()
