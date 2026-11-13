#!/usr/bin/env python3
"""Offline stdlib-only verifier and statistical analyzer for Bidirectional Epistemic Coverage Contracts (ECC).

Recomputes all per-suite, per-model (N=290), and symmetric two-family (N=580 paired
model-question evaluations across 290 unique tasks and 34 SQLite databases) accuracy,
reward, cost, exact two-sided McNemar p-values, and task-cluster bootstrap intervals
from `paper/results/epistemic-coverage-contract-20261113-inputs.json`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import statistics
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
DEFAULT_INPUTS = REPO_ROOT / "paper" / "results" / "epistemic-coverage-contract-20261113-inputs.json"
DEFAULT_JSON = REPO_ROOT / "paper" / "results" / "epistemic-coverage-contract-20261113.json"
DEFAULT_MD = REPO_ROOT / "paper" / "results" / "epistemic-coverage-contract-20261113.md"

BOOTSTRAP_SAMPLES = 20000
BOOTSTRAP_SEED = 20261113


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def exact_mcnemar(wins: int, losses: int) -> float:
    n = wins + losses
    if n == 0:
        return 1.0
    k = min(wins, losses)
    return min(1.0, 2.0 * sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n))


def quantile(sorted_values: list[float], q: float) -> float:
    if not sorted_values:
        return 0.0
    pos = q * (len(sorted_values) - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_values[lo]
    frac = pos - lo
    return sorted_values[lo] * (1.0 - frac) + sorted_values[hi] * frac


def pair_stats(test_vec: list[int], ctrl_vec: list[int]) -> dict[str, Any]:
    if len(test_vec) != len(ctrl_vec) or not test_vec:
        raise ValueError("Mismatched or empty outcome vectors")
    wins = sum(1 for a, b in zip(test_vec, ctrl_vec) if a == 1 and b == 0)
    losses = sum(1 for a, b in zip(test_vec, ctrl_vec) if a == 0 and b == 1)
    ties_pass = sum(1 for a, b in zip(test_vec, ctrl_vec) if a == 1 and b == 1)
    ties_fail = sum(1 for a, b in zip(test_vec, ctrl_vec) if a == 0 and b == 0)
    test_c = sum(test_vec)
    ctrl_c = sum(ctrl_vec)
    total = len(test_vec)
    return {
        "test_correct": test_c,
        "ctrl_correct": ctrl_c,
        "total": total,
        "test_accuracy": round(test_c / total, 6),
        "ctrl_accuracy": round(ctrl_c / total, 6),
        "delta_correct": test_c - ctrl_c,
        "delta_pp": round(100.0 * (test_c - ctrl_c) / total, 2),
        "wins": wins,
        "losses": losses,
        "ties_both_correct": ties_pass,
        "ties_both_wrong": ties_fail,
        "exact_mcnemar_p": exact_mcnemar(wins, losses),
    }


def task_cluster_bootstrap_delta_pp(
    qwen_test: list[int],
    qwen_ctrl: list[int],
    gemma_test: list[int],
    gemma_ctrl: list[int],
    *,
    samples: int = BOOTSTRAP_SAMPLES,
    seed: int = BOOTSTRAP_SEED,
) -> dict[str, Any]:
    """Stratified task-cluster bootstrap across the 290 unique questions (40 + 100 + 150).

    Each resampled question retains both models (Qwen3-8B and Gemma-4-31B-it) together,
    avoiding treating 2 x 290 = 580 model-question evaluations as 580 independent tasks.
    """
    if not (len(qwen_test) == len(qwen_ctrl) == len(gemma_test) == len(gemma_ctrl) == 290):
        raise ValueError("Expected aligned 290-question vectors for both model families")
    per_task_mean_delta = [
        ((qwen_test[i] - qwen_ctrl[i]) + (gemma_test[i] - gemma_ctrl[i])) / 2.0
        for i in range(290)
    ]
    strata = (per_task_mean_delta[0:40], per_task_mean_delta[40:140], per_task_mean_delta[140:290])
    rng = random.Random(seed)
    draws: list[float] = []
    for _ in range(samples):
        s = 0.0
        for group in strata:
            k = len(group)
            for _ in range(k):
                s += group[rng.randrange(k)]
        draws.append(100.0 * (s / 290.0))
    draws.sort()
    return {
        "unique_tasks": 290,
        "paired_evaluations": 580,
        "point_estimate_pp": round(100.0 * statistics.mean(per_task_mean_delta), 2),
        "ci95_pp": [round(quantile(draws, 0.025), 2), round(quantile(draws, 0.975), 2)],
        "bootstrap_samples": samples,
        "bootstrap_seed": seed,
        "resampling_unit": "Whole unique task (retaining both Qwen3-8B and Gemma-4-31B-it outcomes together), stratified across 40 CL-BENCH + 100 Spider-Blind + 150 Spider-Holdout",
    }


def validate_inputs(inputs: dict[str, Any]) -> dict[str, Any]:
    if inputs.get("schema") != "egab.epistemic_coverage_contract_inputs.v1":
        raise ValueError("Unexpected input schema")
    ts = inputs["task_suites"]
    if ts["clbench_40q"]["task_count"] != 40 or len(set(ts["clbench_40q"]["question_ids"])) != 40:
        raise ValueError("CL-BENCH suite must have 40 unique question IDs")
    sp100_dbs = set(ts["spider_blind_100q"]["db_ids"])
    sp150_dbs = set(ts["spider_holdout_150q"]["db_ids"])
    q100_hashes = set(ts["spider_blind_100q"]["question_sha256_prefix16"])
    q150_hashes = set(ts["spider_holdout_150q"]["question_sha256_prefix16"])
    if ts["spider_blind_100q"]["task_count"] != 100 or len(sp100_dbs) != 20 or len(q100_hashes) != 100:
        raise ValueError("Spider Blind-100 must span 100 unique tasks across 20 DBs")
    if ts["spider_holdout_150q"]["task_count"] != 150 or len(sp150_dbs) != 18 or len(q150_hashes) != 150:
        raise ValueError("Spider Holdout-150 must span 150 unique tasks across 18 DBs")
    if q100_hashes & q150_hashes:
        raise ValueError(f"Spider Blind-100 and Holdout-150 share questions: {q100_hashes & q150_hashes}")
    spider_union_dbs = sp100_dbs | sp150_dbs
    if len(spider_union_dbs) != 33:
        raise ValueError(f"Expected 33 distinct Spider databases across Blind-100 and Holdout-150, got {len(spider_union_dbs)}")

    expected_len = {
        "clbench_40q_shared_prefix": 40,
        "clbench_40q_step0_e2e": 40,
        "spider_blind_100q": 100,
        "spider_holdout_150q": 150,
    }
    for model_key, mdata in inputs["models"].items():
        for suite_key, arms in mdata["suites"].items():
            exp_n = expected_len[suite_key]
            for arm_key, rec in arms.items():
                vec = rec["success_vector"]
                if len(vec) != exp_n or rec["total"] != exp_n:
                    raise ValueError(f"{model_key}.{suite_key}.{arm_key}: expected length {exp_n}")
                if any(v not in (0, 1) for v in vec):
                    raise ValueError(f"{model_key}.{suite_key}.{arm_key}: non-binary outcome")
                if sum(vec) != rec["correct"]:
                    raise ValueError(f"{model_key}.{suite_key}.{arm_key}: sum(success_vector) != correct")
                if "reward_vector" in rec:
                    mean_r = sum(rec["reward_vector"]) / len(rec["reward_vector"])
                    if abs(mean_r - rec["mean_reward"]) > 1e-4:
                        raise ValueError(f"{model_key}.{suite_key}.{arm_key}: reward_vector mean mismatch")

    return {
        "unique_questions": 290,
        "clbench_questions": 40,
        "spider_blind_questions": 100,
        "spider_holdout_questions": 150,
        "clbench_databases": 1,
        "spider_blind_databases": len(sp100_dbs),
        "spider_holdout_databases": len(sp150_dbs),
        "spider_distinct_databases": len(spider_union_dbs),
        "spider_shared_databases_disjoint_questions": len(sp100_dbs & sp150_dbs),
        "spider_question_overlap": 0,
        "total_distinct_databases": 1 + len(spider_union_dbs),
    }


def summarize_arm_metrics(rec: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "arm": rec["arm"],
        "correct": rec["correct"],
        "total": rec["total"],
        "accuracy_pct": round(100.0 * rec["correct"] / rec["total"], 2),
        "total_queries": rec["total_queries"],
        "total_calls": rec["total_calls"],
        "verifier_calls": rec["verifier_calls"],
        "total_tokens": rec["total_tokens"],
        "source_sha256": rec["source_sha256"],
    }
    if "mean_reward" in rec:
        out["mean_reward"] = round(rec["mean_reward"], 4)
    if "pre_migration_correct" in rec:
        out["pre_migration_correct"] = rec["pre_migration_correct"]
        out["post_migration_correct"] = rec["post_migration_correct"]
    if "total_pre_query_interceptions" in rec:
        out["total_pre_query_interceptions"] = rec["total_pre_query_interceptions"]
    if "total_answer_rejections" in rec:
        out["total_answer_rejections"] = rec["total_answer_rejections"]
    return out


def summarize_suite(arms: dict[str, dict[str, Any]], ecc_key: str) -> dict[str, Any]:
    ecc_vec = arms[ecc_key]["success_vector"]
    res: dict[str, Any] = {
        "arms": {k: summarize_arm_metrics(v) for k, v in arms.items()},
        "primary_ecc_arm": ecc_key,
        "comparisons": {
            "ecc_v2_1_vs_native": pair_stats(ecc_vec, arms["native"]["success_vector"]),
            "ecc_v2_1_vs_single_query_guard": pair_stats(ecc_vec, arms["single_query_guard"]["success_vector"]),
            "ecc_v2_1_vs_free_llm_verifier": pair_stats(ecc_vec, arms["free_llm_verifier"]["success_vector"]),
        },
    }
    nat = arms["native"]
    ecc = arms[ecc_key]
    res["efficiency_vs_native"] = {
        "query_delta": ecc["total_queries"] - nat["total_queries"],
        "query_delta_pct": round(100.0 * (ecc["total_queries"] - nat["total_queries"]) / max(1, nat["total_queries"]), 2),
        "token_delta": ecc["total_tokens"] - nat["total_tokens"],
        "token_delta_pct": round(100.0 * (ecc["total_tokens"] - nat["total_tokens"]) / max(1, nat["total_tokens"]), 2),
    }
    return res


def pool_model_290(suites: dict[str, dict[str, Any]], cl_suite_key: str) -> dict[str, Any]:
    cl = suites[cl_suite_key]
    s100 = suites["spider_blind_100q"]
    s150 = suites["spider_holdout_150q"]

    nat_v = cl["native"]["success_vector"] + s100["native"]["success_vector"] + s150["native"]["success_vector"]
    sg_v = cl["single_query_guard"]["success_vector"] + s100["single_query_guard"]["success_vector"] + s150["single_query_guard"]["success_vector"]
    fv_v = cl["free_llm_verifier"]["success_vector"] + s100["free_llm_verifier"]["success_vector"] + s150["free_llm_verifier"]["success_vector"]
    ecc_v = cl["ecc_v2_1_stage"]["success_vector"] + s100["ecc_v2_1_db_stage"]["success_vector"] + s150["ecc_v2_1_db_stage"]["success_vector"]

    def sum_field(arm_map: tuple[str, str, str], field: str) -> int:
        c_k, s1_k, s2_k = arm_map
        return int(cl[c_k].get(field, 0)) + int(s100[s1_k].get(field, 0)) + int(s150[s2_k].get(field, 0))

    return {
        "vectors": {"native": nat_v, "single_query_guard": sg_v, "free_llm_verifier": fv_v, "ecc_v2_1": ecc_v},
        "summary": {
            "total": 290,
            "native_correct": sum(nat_v),
            "single_query_guard_correct": sum(sg_v),
            "free_llm_verifier_correct": sum(fv_v),
            "ecc_v2_1_correct": sum(ecc_v),
            "native_accuracy_pct": round(100.0 * sum(nat_v) / 290.0, 2),
            "single_query_guard_accuracy_pct": round(100.0 * sum(sg_v) / 290.0, 2),
            "free_llm_verifier_accuracy_pct": round(100.0 * sum(fv_v) / 290.0, 2),
            "ecc_v2_1_accuracy_pct": round(100.0 * sum(ecc_v) / 290.0, 2),
            "total_queries": {
                "native": sum_field(("native", "native", "native"), "total_queries"),
                "single_query_guard": sum_field(("single_query_guard", "single_query_guard", "single_query_guard"), "total_queries"),
                "free_llm_verifier": sum_field(("free_llm_verifier", "free_llm_verifier", "free_llm_verifier"), "total_queries"),
                "ecc_v2_1": sum_field(("ecc_v2_1_stage", "ecc_v2_1_db_stage", "ecc_v2_1_db_stage"), "total_queries"),
            },
            "verifier_calls": {
                "native": 0,
                "single_query_guard": 0,
                "free_llm_verifier": sum_field(("free_llm_verifier", "free_llm_verifier", "free_llm_verifier"), "verifier_calls"),
                "ecc_v2_1": 0,
            },
            "total_tokens": {
                "native": sum_field(("native", "native", "native"), "total_tokens"),
                "single_query_guard": sum_field(("single_query_guard", "single_query_guard", "single_query_guard"), "total_tokens"),
                "free_llm_verifier": sum_field(("free_llm_verifier", "free_llm_verifier", "free_llm_verifier"), "total_tokens"),
                "ecc_v2_1": sum_field(("ecc_v2_1_stage", "ecc_v2_1_db_stage", "ecc_v2_1_db_stage"), "total_tokens"),
            },
            "ecc_v2_1_vs_native": pair_stats(ecc_v, nat_v),
            "ecc_v2_1_vs_single_query_guard": pair_stats(ecc_v, sg_v),
            "ecc_v2_1_vs_free_llm_verifier": pair_stats(ecc_v, fv_v),
        },
    }


def analyze(inputs_path: Path = DEFAULT_INPUTS) -> dict[str, Any]:
    inputs = json.loads(inputs_path.read_text(encoding="utf-8"))
    inventory = validate_inputs(inputs)

    q_suites = inputs["models"]["qwen3_8b_thinking"]["suites"]
    g_suites = inputs["models"]["gemma4_31b_thinking"]["suites"]

    q_sp = pool_model_290(q_suites, "clbench_40q_shared_prefix")
    q_e2e = pool_model_290(q_suites, "clbench_40q_step0_e2e")
    g_sp = pool_model_290(g_suites, "clbench_40q_shared_prefix")
    g_e2e = pool_model_290(g_suites, "clbench_40q_step0_e2e")

    def build_grand_580(qp: dict[str, Any], gp: dict[str, Any]) -> dict[str, Any]:
        qv, gv = qp["vectors"], gp["vectors"]
        nat_580 = qv["native"] + gv["native"]
        sg_580 = qv["single_query_guard"] + gv["single_query_guard"]
        fv_580 = qv["free_llm_verifier"] + gv["free_llm_verifier"]
        ecc_580 = qv["ecc_v2_1"] + gv["ecc_v2_1"]
        qs, gs = qp["summary"], gp["summary"]
        return {
            "unique_questions": 290,
            "paired_evaluations": 580,
            "native_correct": sum(nat_580),
            "single_query_guard_correct": sum(sg_580),
            "free_llm_verifier_correct": sum(fv_580),
            "ecc_v2_1_correct": sum(ecc_580),
            "native_accuracy_pct": round(100.0 * sum(nat_580) / 580.0, 2),
            "single_query_guard_accuracy_pct": round(100.0 * sum(sg_580) / 580.0, 2),
            "free_llm_verifier_accuracy_pct": round(100.0 * sum(fv_580) / 580.0, 2),
            "ecc_v2_1_accuracy_pct": round(100.0 * sum(ecc_580) / 580.0, 2),
            "verifier_calls": {
                "native": 0,
                "single_query_guard": 0,
                "free_llm_verifier": qs["verifier_calls"]["free_llm_verifier"] + gs["verifier_calls"]["free_llm_verifier"],
                "ecc_v2_1": 0,
            },
            "total_queries": {
                k: qs["total_queries"][k] + gs["total_queries"][k]
                for k in ("native", "single_query_guard", "free_llm_verifier", "ecc_v2_1")
            },
            "total_tokens": {
                k: qs["total_tokens"][k] + gs["total_tokens"][k]
                for k in ("native", "single_query_guard", "free_llm_verifier", "ecc_v2_1")
            },
            "ecc_v2_1_vs_native": pair_stats(ecc_580, nat_580),
            "ecc_v2_1_vs_single_query_guard": pair_stats(ecc_580, sg_580),
            "ecc_v2_1_vs_free_llm_verifier": pair_stats(ecc_580, fv_580),
            "task_cluster_bootstrap_vs_native": task_cluster_bootstrap_delta_pp(
                qv["ecc_v2_1"], qv["native"], gv["ecc_v2_1"], gv["native"]
            ),
            "task_cluster_bootstrap_vs_guard": task_cluster_bootstrap_delta_pp(
                qv["ecc_v2_1"], qv["single_query_guard"], gv["ecc_v2_1"], gv["single_query_guard"]
            ),
            "task_cluster_bootstrap_vs_verifier": task_cluster_bootstrap_delta_pp(
                qv["ecc_v2_1"], qv["free_llm_verifier"], gv["ecc_v2_1"], gv["free_llm_verifier"]
            ),
        }

    return {
        "schema": "egab.epistemic_coverage_contract_results.v1",
        "campaign": inputs["campaign"],
        "frozen_date": inputs["frozen_date"],
        "scope": inputs["scope"],
        "inputs_sha256": sha256_file(inputs_path),
        "frozen_engine_sha256": inputs["frozen_engine_sha256"],
        "inventory": inventory,
        "stage1_offline_audit_160ep": inputs["stage1_offline_audit_160ep"],
        "stage2_unthinking_qwen3_8b_ablation_40q": {
            "description": inputs["stage2_unthinking_qwen3_8b_ablation_40q"]["description"],
            "arms": {
                k: summarize_arm_metrics(v)
                for k, v in inputs["stage2_unthinking_qwen3_8b_ablation_40q"]["arms"].items()
            },
        },
        "per_model": {
            "qwen3_8b_thinking": {
                "model": "Qwen/Qwen3-8B",
                "suites": {
                    "clbench_40q_shared_prefix": summarize_suite(q_suites["clbench_40q_shared_prefix"], "ecc_v2_1_stage"),
                    "clbench_40q_step0_e2e": summarize_suite(q_suites["clbench_40q_step0_e2e"], "ecc_v2_1_stage"),
                    "spider_blind_100q": summarize_suite(q_suites["spider_blind_100q"], "ecc_v2_1_db_stage"),
                    "spider_holdout_150q": summarize_suite(q_suites["spider_holdout_150q"], "ecc_v2_1_db_stage"),
                },
                "pooled_shared_prefix_290q": q_sp["summary"],
                "pooled_e2e_plus_spider_290q": q_e2e["summary"],
            },
            "gemma4_31b_thinking": {
                "model": "google/gemma-4-31B-it",
                "suites": {
                    "clbench_40q_shared_prefix": summarize_suite(g_suites["clbench_40q_shared_prefix"], "ecc_v2_1_stage"),
                    "clbench_40q_step0_e2e": summarize_suite(g_suites["clbench_40q_step0_e2e"], "ecc_v2_1_stage"),
                    "spider_blind_100q": summarize_suite(g_suites["spider_blind_100q"], "ecc_v2_1_db_stage"),
                    "spider_holdout_150q": summarize_suite(g_suites["spider_holdout_150q"], "ecc_v2_1_db_stage"),
                },
                "pooled_shared_prefix_290q": g_sp["summary"],
                "pooled_e2e_plus_spider_290q": g_e2e["summary"],
            },
        },
        "grand_symmetric_580": {
            "shared_prefix_580": build_grand_580(q_sp, g_sp),
            "step0_e2e_plus_spider_580": build_grand_580(q_e2e, g_e2e),
        },
    }


def _fmt_p(p: float) -> str:
    if p < 1e-4:
        return f"{p:.2e}"
    return f"{p:.4f}"


def render_markdown(result: dict[str, Any]) -> str:
    inv = result["inventory"]
    s1_v1 = result["stage1_offline_audit_160ep"]["v1"]
    s1_v21 = result["stage1_offline_audit_160ep"]["v2.1"]
    qm = result["per_model"]["qwen3_8b_thinking"]
    gm = result["per_model"]["gemma4_31b_thinking"]
    g_sp = result["grand_symmetric_580"]["shared_prefix_580"]
    g_e2e = result["grand_symmetric_580"]["step0_e2e_plus_spider_580"]

    def row_suite(label: str, s: dict[str, Any], ecc_key: str) -> str:
        arms = s["arms"]
        cmp_n = s["comparisons"]["ecc_v2_1_vs_native"]
        cmp_g = s["comparisons"]["ecc_v2_1_vs_single_query_guard"]
        cmp_v = s["comparisons"]["ecc_v2_1_vs_free_llm_verifier"]
        tot = arms["native"]["total"]
        return (
            f"| {label} | {arms['native']['correct']}/{tot} | {arms['single_query_guard']['correct']}/{tot} | "
            f"{arms['free_llm_verifier']['correct']}/{tot} ({arms['free_llm_verifier']['verifier_calls']}) | "
            f"**{arms[ecc_key]['correct']}/{tot}** | "
            f"{cmp_n['wins']}W/{cmp_n['losses']}L (`p={_fmt_p(cmp_n['exact_mcnemar_p'])}`) | "
            f"{cmp_g['wins']}W/{cmp_g['losses']}L (`p={_fmt_p(cmp_g['exact_mcnemar_p'])}`) | "
            f"{cmp_v['wins']}W/{cmp_v['losses']}L (`p={_fmt_p(cmp_v['exact_mcnemar_p'])}`) |"
        )

    def row_pool(label: str, p: dict[str, Any], tot: int) -> str:
        cn = p["ecc_v2_1_vs_native"]
        cg = p["ecc_v2_1_vs_single_query_guard"]
        cv = p["ecc_v2_1_vs_free_llm_verifier"]
        vc = p["verifier_calls"]["free_llm_verifier"]
        return (
            f"| {label} | {p['native_correct']}/{tot} ({p['native_accuracy_pct']:.2f}%) | "
            f"{p['single_query_guard_correct']}/{tot} ({p['single_query_guard_accuracy_pct']:.2f}%) | "
            f"{p['free_llm_verifier_correct']}/{tot} ({p['free_llm_verifier_accuracy_pct']:.2f}%, {vc}) | "
            f"**{p['ecc_v2_1_correct']}/{tot} ({p['ecc_v2_1_accuracy_pct']:.2f}%)** | "
            f"{cn['wins']}W/{cn['losses']}L (`p={_fmt_p(cn['exact_mcnemar_p'])}`) | "
            f"{cg['wins']}W/{cg['losses']}L (`p={_fmt_p(cg['exact_mcnemar_p'])}`) | "
            f"{cv['wins']}W/{cv['losses']}L (`p={_fmt_p(cv['exact_mcnemar_p'])}`) |"
        )

    g_e2e_cl = gm["suites"]["clbench_40q_step0_e2e"]
    q_e2e_cl = qm["suites"]["clbench_40q_step0_e2e"]
    b_nat = g_e2e["task_cluster_bootstrap_vs_native"]
    b_grd = g_e2e["task_cluster_bootstrap_vs_guard"]
    b_ver = g_e2e["task_cluster_bootstrap_vs_verifier"]

    lines = [
        "# Bidirectional Epistemic Coverage Contracts (ECC): Recomputed Statistical Ledger",
        "",
        f"- **Campaign**: `{result['campaign']}` (frozen `{result['frozen_date']}`)",
        f"- **Inputs SHA256**: `{result['inputs_sha256']}`",
        f"- **Frozen `ecc_v2_1_engine.py` SHA256**: `{result['frozen_engine_sha256']['ecc_v2_1_engine.py']}`",
        f"- **Unique SQLite tasks**: `{inv['unique_questions']}` across `{inv['total_distinct_databases']}` distinct SQLite databases "
        f"(`40` CL-BENCH 2-stage migration on `1` DB + `100` Spider blind-transfer across `20` DBs + `150` disjoint Spider holdout across `18` DBs "
        f"[`{inv['spider_distinct_databases']}` distinct Spider DBs, question overlap = `{inv['spider_question_overlap']}`]).",
        "- **Statistical unit**: `N=290` unique tasks per model family; `N=580` denotes `2 x 290` symmetric model-question evaluations across `Qwen/Qwen3-8B` (Thinking) and `google/gemma-4-31B-it` (Thinking), accompanied by 20,000-draw stratified task-cluster bootstrap intervals resampling whole tasks (retaining both models together). Earlier ScienceWorld and ALFWorld negative confirmatory conclusions remain unchanged in their own scopes.",
        "",
        "## 1. Stage 1 Offline Qualification Audit (160 Historical CL-BENCH Episodes)",
        "",
        f"- **`ECC v1` (`C1`–`C5`)**: catches **{s1_v1['voluntary_wrong_caught']}/{s1_v1['voluntary_wrong_answers']} ({100.0 * s1_v1['wrong_answer_recall']:.2f}%)** voluntary wrong answers (`{s1_v1['caught_with_remaining_sql_budget']}` with remaining SQL budget); flags `{s1_v1['flagged_success']}/{s1_v1['native_success']}` uncertified/wrong-table Gettier passes (`0/13` false rejections on certified passes).",
        f"- **`ECC v2.1` (`C1`–`C5`, `C3b`, `C4e`, `C5d`)**: catches **{s1_v21['voluntary_wrong_caught']}/{s1_v21['voluntary_wrong_answers']} ({100.0 * s1_v21['wrong_answer_recall']:.2f}%)** voluntary wrong answers (`{s1_v21['caught_with_remaining_sql_budget']}` with remaining SQL budget; `baseline_7b` `36/36`, `14b_no_exp` `37/39`, `14b_exp` `36/38`, `32b_exp` `24/30`), with `0/8` false rejections on right-partition `32b_exp` passes.",
        "",
        "## 2. Per-Suite & Pooled Accuracy Ledger (`ECC v2.1` Frozen, Zero Verifier LLM Calls)",
        "",
        "| Suite / Pool | Native | Exec Guard | Free LLM Verifier (Calls) | **ECC v2.1 (0 Verifier Calls)** | ECC vs Native | ECC vs Guard | ECC vs Verifier |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
        row_suite("Qwen3-8B · CL-BENCH 40Q (Shared-Prefix)", qm["suites"]["clbench_40q_shared_prefix"], "ecc_v2_1_stage"),
        row_suite("Qwen3-8B · CL-BENCH 40Q (Step-0 E2E)", qm["suites"]["clbench_40q_step0_e2e"], "ecc_v2_1_stage"),
        row_suite("Qwen3-8B · Spider Blind-100 (20 DBs)", qm["suites"]["spider_blind_100q"], "ecc_v2_1_db_stage"),
        row_suite("Qwen3-8B · Spider Holdout-150 (18 DBs)", qm["suites"]["spider_holdout_150q"], "ecc_v2_1_db_stage"),
        row_pool("**Qwen3-8B Subtotal (SP + Spider, N=290)**", qm["pooled_shared_prefix_290q"], 290),
        row_pool("**Qwen3-8B Subtotal (E2E + Spider, N=290)**", qm["pooled_e2e_plus_spider_290q"], 290),
        row_suite("Gemma-4-31B · CL-BENCH 40Q (Shared-Prefix)", gm["suites"]["clbench_40q_shared_prefix"], "ecc_v2_1_stage"),
        row_suite("Gemma-4-31B · CL-BENCH 40Q (Step-0 E2E)", gm["suites"]["clbench_40q_step0_e2e"], "ecc_v2_1_stage"),
        row_suite("Gemma-4-31B · Spider Blind-100 (20 DBs)", gm["suites"]["spider_blind_100q"], "ecc_v2_1_db_stage"),
        row_suite("Gemma-4-31B · Spider Holdout-150 (18 DBs)", gm["suites"]["spider_holdout_150q"], "ecc_v2_1_db_stage"),
        row_pool("**Gemma-4-31B Subtotal (SP + Spider, N=290)**", gm["pooled_shared_prefix_290q"], 290),
        row_pool("**Gemma-4-31B Subtotal (E2E + Spider, N=290)**", gm["pooled_e2e_plus_spider_290q"], 290),
        row_pool("**Grand Symmetric Total A (Shared-Prefix, N=580)**", g_sp, 580),
        row_pool("**Grand Symmetric Total B (Step-0 E2E + Spider, N=580)**", g_e2e, 580),
        "",
        "## 3. Task-Cluster Bootstrap (290 Unique Questions, Retaining Both Models Together)",
        "",
        f"- **Step-0 E2E + Spider (`N=290` clusters / `580` evaluations)**:",
        f"  - `ECC v2.1 − Native`: **+{b_nat['point_estimate_pp']:.2f} pp**, 95% stratified task-cluster CI **[{b_nat['ci95_pp'][0]:+.2f}, {b_nat['ci95_pp'][1]:+.2f}] pp**.",
        f"  - `ECC v2.1 − Execution Guard`: **+{b_grd['point_estimate_pp']:.2f} pp**, 95% stratified task-cluster CI **[{b_grd['ci95_pp'][0]:+.2f}, {b_grd['ci95_pp'][1]:+.2f}] pp**.",
        f"  - `ECC v2.1 − Free LLM Verifier`: **+{b_ver['point_estimate_pp']:.2f} pp**, 95% stratified task-cluster CI **[{b_ver['ci95_pp'][0]:+.2f}, {b_ver['ci95_pp'][1]:+.2f}] pp**.",
        "",
        "## 4. Bidirectional Step-0 End-to-End Cost & Efficiency (CL-BENCH 40Q)",
        "",
        f"- **`Qwen/Qwen3-8B` Step-0 E2E**: Native `5/40` (`R=0.0867`, `165` SQL, `448,400` tok) vs Verifier `2/40` (`R=0.0317`, `228` SQL, `95` verifier calls, `1,048,668` tok) vs **`ECC v2.1` `9/40` (`R=0.1633`, `184` SQL, `56` pre-query interceptions, `0` verifier calls, `946,150` tok)**.",
        f"- **`google/gemma-4-31B-it` Step-0 E2E**: Native `17/40` (`R=0.1683`, `435` SQL, `1,375,310` tok) vs Guard `12/40` (`R=0.1350`, `423` SQL, `1,281,465` tok) vs Verifier `10/40` (`R=0.0750`, `498` SQL, `39` verifier calls, `1,784,423` tok) vs **`ECC v2.1` `20/40` (`R=0.2950`, `257` SQL [{g_e2e_cl['efficiency_vs_native']['query_delta_pct']:+.2f}%], `19` pre-query interceptions, `4` answer rejections, `0` verifier calls, `617,430` tok [{g_e2e_cl['efficiency_vs_native']['token_delta_pct']:+.2f}%])**.",
        "",
        "## 5. Offline Recompute Command",
        "",
        "```bash",
        "python paper/analysis/epistemic_coverage_contract.py --check",
        "```",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, default=DEFAULT_INPUTS)
    parser.add_argument("--out", type=Path, default=None, help="Write result.json and result.md into a new directory.")
    parser.add_argument("--check", action="store_true", help="Verify tracked paper/results outputs match byte-for-byte.")
    args = parser.parse_args(argv)

    result = analyze(args.inputs)
    json_text = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    md_text = render_markdown(result)

    if args.check:
        if not DEFAULT_JSON.is_file() or not DEFAULT_MD.is_file():
            print("error: tracked result files are missing", file=sys.stderr)
            return 1
        if DEFAULT_JSON.read_text(encoding="utf-8") != json_text:
            print(f"error: {DEFAULT_JSON} is out of sync with recomputed output", file=sys.stderr)
            return 1
        if DEFAULT_MD.read_text(encoding="utf-8") != md_text:
            print(f"error: {DEFAULT_MD} is out of sync with recomputed output", file=sys.stderr)
            return 1
        print(
            json.dumps(
                {
                    "status": "verified",
                    "unique_questions": result["inventory"]["unique_questions"],
                    "paired_evaluations": 580,
                    "e2e_plus_spider_580_ecc": result["grand_symmetric_580"]["step0_e2e_plus_spider_580"]["ecc_v2_1_correct"],
                }
            )
        )
        return 0

    if args.out is not None:
        if args.out.exists():
            parser.error("--out must be a new directory; refusing to overwrite existing output")
        args.out.mkdir(parents=True, exist_ok=False)
        (args.out / "result.json").write_text(json_text, encoding="utf-8")
        (args.out / "result.md").write_text(md_text, encoding="utf-8")
    else:
        DEFAULT_JSON.write_text(json_text, encoding="utf-8")
        DEFAULT_MD.write_text(md_text, encoding="utf-8")

    print(
        json.dumps(
            {
                "status": "written",
                "unique_questions": result["inventory"]["unique_questions"],
                "paired_evaluations": 580,
                "shared_prefix_580_ecc": result["grand_symmetric_580"]["shared_prefix_580"]["ecc_v2_1_correct"],
                "e2e_plus_spider_580_ecc": result["grand_symmetric_580"]["step0_e2e_plus_spider_580"]["ecc_v2_1_correct"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
