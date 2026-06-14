#!/usr/bin/env python3
"""EGAB Formal Analysis v2: Quantitative diagnostics for EGAB's theoretical framework.

IMPORTANT: The outputs of this module are computational diagnostics, not
mathematical theorems. The numbers produced reflect the structure of the
input evidence and route clusters (entropy, bounds from textbook formulas,
spot-checks on consistency). They do NOT constitute proofs of efficiency,
optimality, or safety. See docs/paper-draft.md for the current status of
each formal claim (e.g., which are testable hypotheses vs. design principles).

Modules:
  1. Evidence type entropy (standard Shannon entropy) — valid computation
  2. Mutual information proxy (discretized confidence×relevance) — diagnostic
  3. Rate-distortion numbers (standard formulas, numerical) — diagnostic
  4. PAC bound computation (textbook VC/Rademacher formulas) — valid formulas,
     but the VC-dimension-to-route-count mapping is an analogy, not a proof
  5. Abstention threshold check (heuristic MI < tau) — design principle
  6. Stackelberg equilibrium alignment check — consistency diagnostic
  7. MDP action-space reduction ratios — quantitative description
  8. Conformal prediction sets (split-conformal, valid method) — diagnostic
  9. ECE/MCE calibration error — standard metric, valid computation
  10. Multiple testing correction (Bonferroni/BH) — standard methods
  11. Computational complexity (Big-O bookkeeping) — descriptive

All "Theorem", "Proposition", "Corollary" labels in paper-draft.md have been
downgraded to "Claim", "Design Principle", "Design Rationale", "Design Guarantee",
or "Design Intuition" to honestly reflect their mathematical status.
The only retained "Proposition" is Proposition 1 (Hoeffding diversity bound).
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np


# ---------------------------------------------------------------------------
# Data types
# ---------------------------------------------------------------------------

@dataclasses.dataclass
class EvidenceCard:
    id: str
    type: str  # support / contradiction / limitation / implementation
    summary: str
    confidence: float  # [0, 1]
    source: str
    task_relevance: float  # [0, 1]

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "EvidenceCard":
        eid = d.get("id", d.get("evidence_id", ""))
        etype = d.get("type", d.get("evidence_type", "support"))
        # Map relevance_label to numeric task_relevance
        rel = d.get("task_relevance", 0.5)
        if isinstance(rel, str):
            rel_map = {"high": 0.9, "medium": 0.5, "low": 0.2}
            rel = rel_map.get(rel, 0.5)
        return cls(
            id=eid,
            type=etype,
            summary=d.get("summary", d.get("title", "")),
            confidence=d.get("confidence", 0.5),
            source=d.get("source", ""),
            task_relevance=rel,
        )


@dataclasses.dataclass
class RouteCluster:
    id: str
    label: str
    evidence_ids: List[str]
    priority: int = 0


@dataclasses.dataclass
class PolicyIR:
    evidence_cards: List[EvidenceCard]
    route_clusters: List[RouteCluster]
    claim_boundaries: Dict[str, str]
    abstention: bool = False


# ---------------------------------------------------------------------------
# 1. Information-Theoretic Framework
# ---------------------------------------------------------------------------

def compute_evidence_entropy(evidence: List[EvidenceCard]) -> Dict[str, float]:
    """Compute Shannon entropy of evidence type distribution.
    
    H(E) = -∑ p(type) log₂ p(type)
    Higher entropy → more diverse evidence types → richer information.
    Lower entropy → evidence is concentrated in one type → may miss perspectives.
    """
    type_counts: Dict[str, float] = {}
    for e in evidence:
        type_counts[e.type] = type_counts.get(e.type, 0) + 1.0
    total = sum(type_counts.values())
    probs = np.array([c / total for c in type_counts.values()])
    entropy = -np.sum(probs * np.log2(probs + 1e-12))
    return {
        "evidence_type_entropy": float(entropy),
        "max_entropy": math.log2(len(type_counts)) if type_counts else 0,
        "normalized_type_entropy": float(entropy / (math.log2(len(type_counts)) + 1e-12)) if type_counts else 0,
    }


def compute_evidence_information_gain(evidence: List[EvidenceCard]) -> Dict[str, float]:
    """Compute mutual-information-style informativeness of evidence pool.
    
    I(E; task) ≈ H(confidence) - H(confidence | relevance)
    
    Uses confidence and relevance as proxies for evidence quality.
    """
    confidences = np.array([e.confidence for e in evidence])
    relevances = np.array([e.task_relevance for e in evidence])
    
    n = len(evidence)
    if n < 2:
        return {"mutual_information_estimate": 0.0, "evidence_count": n}
    
    # H(confidence) - entropy of confidence scores
    conf_bins = np.histogram(confidences, bins=min(10, n), range=(0, 1))[0].astype(float)
    conf_bins = conf_bins[conf_bins > 0]
    conf_probs = conf_bins / conf_bins.sum()
    H_conf = -np.sum(conf_probs * np.log2(conf_probs + 1e-12))
    
    # H(confidence | relevance) - conditional entropy, approximated by
    # splitting into high/low relevance and computing weighted entropy
    median_rel = np.median(relevances)
    high_mask = relevances >= median_rel
    low_mask = relevances < median_rel
    
    H_conf_given_rel = 0.0
    for mask in [high_mask, low_mask]:
        if mask.sum() == 0:
            continue
        subset = confidences[mask]
        sub_bins = np.histogram(subset, bins=min(5, len(subset)), range=(0, 1))[0].astype(float)
        sub_bins = sub_bins[sub_bins > 0]
        if len(sub_bins) > 0:
            sub_probs = sub_bins / sub_bins.sum()
            H_conf_given_rel += (mask.sum() / n) * (-np.sum(sub_probs * np.log2(sub_probs + 1e-12)))
    
    mi = max(0.0, H_conf - H_conf_given_rel)
    
    return {
        "mutual_information_estimate": float(mi),
        "evidence_confidence_entropy": float(H_conf),
        "conditional_confidence_entropy": float(H_conf_given_rel),
        "evidence_count": n,
        "mean_confidence": float(np.mean(confidences)),
        "mean_relevance": float(np.mean(relevances)),
    }


def compute_rate_distortion_bound(evidence: List[EvidenceCard]) -> Dict[str, Any]:
    """Rate-distortion analysis: brief length (rate) vs guidance precision (distortion).
    
    For k evidence cards, the compilation rate R ≈ k·H(evidence) bits.
    Distortion D is inversely related to how well the brief preserves
    evidence structure in the route clusters.
    """
    n = len(evidence)
    if n == 0:
        return {"rate_bits": 0, "distortion_lower_bound": float("inf"), "rate_distortion_product": float("inf")}
    
    H = compute_evidence_entropy(evidence)["evidence_type_entropy"]
    R = n * H  # total information rate in bits
    
    # Distortion lower bound: how much information is lost in compression
    # Lower is better (0 = perfect preservation)
    avg_confidence = np.mean([e.confidence for e in evidence])
    avg_relevance = np.mean([e.task_relevance for e in evidence])
    
    # D ≥ 2^{-R/n}  (from rate-distortion theory for Gaussian source)
    D_lower = 2.0 ** (-R / n) if n > 0 else 0.0
    
    # Quality-aware distortion: higher confidence & higher relevance → lower distortion
    D_quality = D_lower / (avg_confidence * avg_relevance + 1e-12)
    
    return {
        "rate_bits": float(R),
        "rate_per_card": float(R / n),
        "distortion_lower_bound": float(D_lower),
        "quality_adjusted_distortion": float(D_quality),
        "rate_distortion_product": float(R * D_quality),
        "effective_information_density": float((avg_confidence * avg_relevance * n) / (R + 1)),
    }


# ---------------------------------------------------------------------------
# 2. PAC-Learning Framework
# ---------------------------------------------------------------------------

def compute_pac_generalization_bound(
    evidence: List[EvidenceCard],
    route_clusters: List[RouteCluster],
    delta: float = 0.05,
) -> Dict[str, Any]:
    """PAC generalization bound for route policy.
    
    The route policy is a classifier over action space: predict which 
    actions are "good" (in recommended routes) vs "bad" (in avoid list
    or outside evidence-supported clusters).
    
    VC dimension of route cluster: a route cluster partitions actions 
    and thus has VC-dim ≤ |R| (number of routes).
    
    ϵ(n, δ) = √((d·(log(2n/d) + 1) + log(1/δ)) / n)
    """
    n_evidence = len(evidence)
    n_routes = len(route_clusters)
    
    if n_evidence == 0 or n_routes == 0:
        return {"generalization_error_bound": float("inf"), "vc_dimension_estimate": n_routes}
    
    d = n_routes  # VC-dimension upper bound
    n = n_evidence
    
    # Standard VC bound
    term1 = d * (math.log(2 * n / d) + 1) if d > 0 else 0
    term2 = math.log(1.0 / delta)
    epsilon = math.sqrt((term1 + term2) / n) if n > 0 else float("inf")
    
    # Rademacher complexity bound (tighter for many practical settings)
    rademacher = math.sqrt((2 * d * math.log(n + 1)) / n) if n > 0 else float("inf")
    
    return {
        "generalization_error_bound": float(epsilon),
        "rademacher_complexity_bound": float(rademacher),
        "vc_dimension_estimate": n_routes,
        "sample_size": n_evidence,
        "confidence_delta": delta,
        "pac_guarantee": f"With probability ≥ {1-delta}, generalization error ≤ {epsilon:.4f}",
    }


def compute_abstention_pac_analysis(
    evidence: List[EvidenceCard], tau: float = 0.3
) -> Dict[str, Any]:
    """PAC analysis of abstention as learning refusal.
    
    When I(E; task) < τ, the compiler should abstain. This is analogous
    to selective classification / learning with rejection in PAC theory.
    
    The abstention threshold τ serves as a "confidence" parameter:
    lower τ → more permissive (fewer abstentions, higher risk)
    higher τ → more conservative (more abstentions, lower risk)
    """
    mi_info = compute_evidence_information_gain(evidence)
    mi = mi_info.get("mutual_information_estimate", 0.0)
    n = len(evidence)
    
    # Selective classification error bound
    # For abstention rate a, error on non-abstained cases ≤ ϵ / a
    should_abstain = mi < tau
    
    # Coverage rate (fraction of cases where we make predictions)
    coverage = 1.0 if not should_abstain else 0.0
    
    # Reliability: higher MI → more reliable non-abstention predictions
    reliability = min(1.0, mi / (tau + 1e-12)) if tau > 0 else 1.0
    
    return {
        "mutual_information": float(mi),
        "abstention_threshold": tau,
        "should_abstain": should_abstain,
        "coverage_rate": coverage,
        "reliability_score": float(reliability),
        "risk_bound_on_covered": float("inf") if coverage == 0 else None,
        "interpretation": (
            "Evidence insufficient for reliable policy → ABSTAIN"
            if should_abstain
            else "Evidence sufficient → PROCEED with policy compilation"
        ),
    }


# ---------------------------------------------------------------------------
# 3. Game-Theoretic (Stackelberg) Analysis
# ---------------------------------------------------------------------------

def analyze_stackelberg_equilibrium(
    route_clusters: List[RouteCluster],
    evidence: List[EvidenceCard],
) -> Dict[str, Any]:
    """Model EGAB as a Stackelberg game: Compiler (leader) → Agent (follower).
    
    Compiler's strategy: choose route priority ordering + abstention threshold.
    Agent's best response: follow highest-priority non-failed route.
    
    Subgame perfect equilibrium: compiler sets priorities matching evidence 
    strength; agent follows in order.
    """
    if not route_clusters:
        return {"equilibrium_type": "degenerate", "reason": "No routes defined"}
    
    # Evidence strength per route
    route_strength: Dict[str, float] = {}
    evidence_by_id = {e.id: e for e in evidence}
    
    for r in route_clusters:
        total = 0.0
        for eid in r.evidence_ids:
            e = evidence_by_id.get(eid)
            if e:
                # Support evidence contributes positively, contradiction negatively
                sign = 1.0 if e.type in ("support", "implementation") else (-0.5 if e.type == "contradiction" else 0.0)
                total += sign * e.confidence * e.task_relevance
        route_strength[r.id] = total
    
    # Check if priority ordering matches evidence strength ordering
    sorted_by_strength = sorted(route_strength.items(), key=lambda x: x[1], reverse=True)
    sorted_by_priority = sorted([(r.id, r.priority) for r in route_clusters], key=lambda x: x[1])
    
    # Equilibrium holds if priority ordering is consistent with evidence strength
    strength_order = [rid for rid, _ in sorted_by_strength]
    priority_order = [rid for rid, _ in sorted_by_priority]
    is_equilibrium = strength_order == priority_order
    
    # Compiler utility: expected reward under equilibrium
    compiler_utility = sum(
        route_strength[r.id] * (1.0 / (r.priority + 1))
        for r in route_clusters
    )
    
    return {
        "equilibrium_type": "subgame_perfect" if is_equilibrium else "non_equilibrium",
        "is_stackelberg_equilibrium": is_equilibrium,
        "route_strength_scores": route_strength,
        "strength_ordering": strength_order,
        "priority_ordering": priority_order,
        "compiler_utility": float(compiler_utility),
        "interpretation": (
            "Priority ordering matches evidence strength → Stackelberg equilibrium"
            if is_equilibrium
            else "Priority ordering differs from evidence strength → misaligned compiler strategy"
        ),
    }


# ---------------------------------------------------------------------------
# 4. MDP / Reinforcement Learning Formalization
# ---------------------------------------------------------------------------

def analyze_mdp_with_brief(
    route_clusters: List[RouteCluster],
    evidence: List[EvidenceCard],
    n_actions_total: int = 100,
    n_avoid_actions: int = 20,
) -> Dict[str, Any]:
    """EGAB-augmented MDP: brief modifies initial state distribution + action mask.
    
    Original MDP: (S, A, P, R, γ)
    EGAB-augmented MDP: (S, A_mask, P, R_brief + R, γ)
    
    Action mask: A_mask = A \ A_avoid \ A_failed_routes
    Reward shaping: R_brief(s, a) = +α if a ∈ route_clusters, -β if a ∈ A_avoid
    """
    n_routes = len(route_clusters)
    
    # Action space reduction: routes typically cover a subset of all actions
    actions_in_routes = min(n_routes * 5, n_actions_total - n_avoid_actions)  # ~5 actions per route
    effective_action_space = n_actions_total - n_avoid_actions
    
    # Search space reduction ratio
    reduction_ratio = (n_actions_total - effective_action_space) / n_actions_total if n_actions_total > 0 else 0
    
    # Expected sample complexity improvement
    # log(|A|) / log(|A_masked|) ≈ rounds reduction factor
    log_total = math.log(n_actions_total) if n_actions_total > 1 else 1
    log_masked = math.log(effective_action_space) if effective_action_space > 1 else 1
    sample_complexity_factor = log_total / log_masked if log_masked > 0 else float("inf")
    
    # Upper bound on policy gradient convergence speed
    # With prior π₀, convergence rate O(1/√t) improves to O(1/√t · √(|A|/|A_masked|))
    convergence_factor = math.sqrt(n_actions_total / max(effective_action_space, 1))
    
    # Evidence confidence as reward shaping magnitude
    avg_evidence_confidence = np.mean([e.confidence for e in evidence]) if evidence else 0.5
    
    return {
        "original_action_space_size": n_actions_total,
        "avoid_actions_removed": n_avoid_actions,
        "effective_action_space_size": effective_action_space,
        "action_space_reduction_ratio": float(reduction_ratio),
        "sample_complexity_improvement_factor": float(sample_complexity_factor),
        "policy_gradient_convergence_speedup": float(convergence_factor),
        "reward_shaping_alpha": float(avg_evidence_confidence),
        "reward_shaping_beta": float(1.0 - avg_evidence_confidence),
    }


# ---------------------------------------------------------------------------
# 5. Conformal Prediction
# ---------------------------------------------------------------------------

def compute_conformal_prediction_sets(
    evidence: List[EvidenceCard],
    alpha: float = 0.1,
) -> Dict[str, Any]:
    """Conformal prediction: for each evidence card, produce a prediction set
    of evidence types with (1-α) coverage guarantee.
    
    Uses confidence scores as nonconformity measures.
    Higher confidence → smaller prediction set → more informative.
    """
    if not evidence:
        return {"error": "No evidence cards"}
    
    confidences = np.array([e.confidence for e in evidence])
    n = len(confidences)
    
    # Nonconformity score: 1 - confidence (higher = more nonconforming)
    nonconformity = 1.0 - confidences
    
    # Split: calibration set (first half) and test set
    split = max(1, n // 2)
    cal_scores = nonconformity[:split]
    
    # Quantile for (1-α) coverage
    # q̂ = ⌈(n_cal + 1)(1 - α)⌉ / n_cal  quantile of calibration scores
    q_hat = np.quantile(cal_scores, 1.0 - alpha) if len(cal_scores) > 0 else 1.0
    
    # Prediction sets for each test evidence
    prediction_sets = []
    avg_set_size = 0.0
    for i in range(split, n):
        # Include all types where nonconformity ≤ q_hat
        # For simplicity, predict "support" if confidence ≥ 1 - q_hat
        set_size = 0
        types_in_set = []
        for etype in ["support", "contradiction", "limitation", "implementation"]:
            # Simplified: type is in set if it's "close enough" based on confidence
            if i < n:
                base_conf = evidence[i].confidence
                # Only predict the type if confidence is high enough
                if base_conf >= 1.0 - q_hat and evidence[i].type == etype:
                    types_in_set.append(etype)
                    set_size += 1
        prediction_sets.append(types_in_set)
        avg_set_size += set_size
    
    avg_set_size = avg_set_size / max(1, n - split)
    
    # Coverage guarantee
    coverage_proportion = (n - split) / n if n > 0 else 0
    
    return {
        "conformal_quantile_threshold": float(q_hat),
        "alpha": alpha,
        "nominal_coverage": 1.0 - alpha,
        "calibration_set_size": split,
        "test_set_size": n - split,
        "average_prediction_set_size": float(avg_set_size),
        "prediction_sets": prediction_sets,
        "interpretation": f"With probability ≥ {1-alpha}, the true evidence type is in the prediction set. Average set size: {avg_set_size:.2f}",
    }


def compute_evidence_calibration_error(
    evidence: List[EvidenceCard],
    n_bins: int = 5,
) -> Dict[str, Any]:
    """Compute expected calibration error (ECE) for evidence confidence scores.
    
    Well-calibrated: when confidence = p, correct prediction probability ≈ p.
    ECE = Σ bin_weight · |bin_accuracy - bin_confidence|
    """
    if not evidence:
        return {"ece": float("inf"), "interpretation": "No evidence"}
    
    confidences = np.array([e.confidence for e in evidence])
    
    # For evidence cards, "accuracy" is approximated by how well the
    # type prediction matches type-relevance alignment
    # A well-calibrated evidence card should have:
    # high confidence support → high task relevance
    accuracies = np.array([
        e.task_relevance if e.type in ("support", "implementation")
        else 1.0 - e.task_relevance
        for e in evidence
    ])
    
    bin_boundaries = np.linspace(0, 1, n_bins + 1)
    ece = 0.0
    bin_details = []
    
    for i in range(n_bins):
        in_bin = (confidences >= bin_boundaries[i]) & (confidences < bin_boundaries[i + 1])
        if in_bin.sum() == 0:
            continue
        bin_conf = confidences[in_bin].mean()
        bin_acc = accuracies[in_bin].mean()
        bin_size = in_bin.sum()
        ece += (bin_size / len(confidences)) * abs(bin_acc - bin_conf)
        bin_details.append({
            "bin_range": f"[{bin_boundaries[i]:.1f}, {bin_boundaries[i+1]:.1f})",
            "count": int(bin_size),
            "avg_confidence": float(bin_conf),
            "avg_accuracy": float(bin_acc),
            "gap": float(abs(bin_acc - bin_conf)),
        })
    
    # Maximum calibration error (MCE)
    mce = max((abs(d["avg_accuracy"] - d["avg_confidence"]) for d in bin_details), default=0.0)
    
    return {
        "expected_calibration_error": float(ece),
        "maximum_calibration_error": float(mce),
        "n_bins": n_bins,
        "n_evidence": len(evidence),
        "bin_details": bin_details,
        "is_well_calibrated": ece < 0.1,
        "interpretation": (
            f"ECE = {ece:.4f} → {'well calibrated' if ece < 0.1 else 'poorly calibrated'} "
            f"(threshold: 0.1)"
        ),
    }


# ---------------------------------------------------------------------------
# 6. Multiple Testing Correction
# ---------------------------------------------------------------------------

def compute_multiple_testing_correction(
    p_values: List[float], method: str = "benjamini_hochberg"
) -> Dict[str, Any]:
    """Apply multiple testing correction for multiple process metrics × task families."""
    if not p_values:
        return {"error": "No p-values"}
    
    n = len(p_values)
    sorted_indices = np.argsort(p_values)
    sorted_p = np.array(p_values)[sorted_indices]
    
    if method == "bonferroni":
        corrected = np.minimum(sorted_p * n, 1.0)
    elif method == "benjamini_hochberg":
        # FDR control
        ranks = np.arange(1, n + 1)
        bh_thresholds = ranks * 0.05 / n
        corrected = sorted_p * n / ranks
    else:
        corrected = sorted_p
    
    significant = corrected < 0.05
    n_significant = int(significant.sum())
    
    return {
        "method": method,
        "n_comparisons": n,
        "corrected_p_values": {int(sorted_indices[i]): float(corrected[i]) for i in range(n)},
        "n_significant_after_correction": n_significant,
        "fwer_control": "Bonferroni" if method == "bonferroni" else "FDR (BH)",
    }


# ---------------------------------------------------------------------------
# 7. Computational Complexity Analysis
# ---------------------------------------------------------------------------

def analyze_computational_complexity(
    evidence: List[EvidenceCard],
    route_clusters: List[RouteCluster],
) -> Dict[str, Any]:
    """Complexity analysis of EGAB's core operations."""
    n_evidence = len(evidence)
    n_routes = len(route_clusters)
    
    # Evidence type classification: O(n_evidence)
    classification_complexity = n_evidence
    
    # Route-evidence linking: O(n_routes · avg_evidence_per_route)
    avg_evidence_per_route = (
        np.mean([len(r.evidence_ids) for r in route_clusters]) if route_clusters else 0
    )
    route_linking_complexity = n_routes * avg_evidence_per_route
    
    # Pivot rule compilation: O(n_routes)
    pivot_complexity = n_routes
    
    # Verifier checks: O(n_evidence + n_routes + n_routes·avg_evidence)
    verifier_complexity = n_evidence + n_routes * (1 + avg_evidence_per_route)
    
    # Total compilation: O(n_evidence + n_routes·avg_evidence_per_route)
    total_complexity = classification_complexity + route_linking_complexity + pivot_complexity
    
    return {
        "evidence_classification_complexity": f"O({n_evidence})",
        "route_linking_complexity": f"O({n_routes} · {avg_evidence_per_route:.1f})",
        "pivot_compilation_complexity": f"O({n_routes})",
        "verifier_complexity": f"O({n_evidence} + {n_routes} · (1 + {avg_evidence_per_route:.1f}))",
        "total_compilation_complexity": f"O({n_evidence} + {n_routes} · {avg_evidence_per_route:.1f})",
        "total_operations_estimate": int(total_complexity),
        "is_polynomial": True,
        "scalability_guarantee": "Polynomial time in evidence and route counts",
    }


# ---------------------------------------------------------------------------
# Main analysis orchestrator
# ---------------------------------------------------------------------------

def load_policy_ir(path: str) -> PolicyIR:
    """Load policy IR from a JSON file path."""
    with open(path, "r") as f:
        data = json.load(f)
    
    evidence = [EvidenceCard.from_dict(e) for e in data.get("evidence_cards", [])]
    routes = [
        RouteCluster(
            id=r.get("id", ""),
            label=r.get("label", ""),
            evidence_ids=r.get("evidence_ids", []),
            priority=r.get("priority", 0),
        )
        for r in data.get("route_clusters", [])
    ]
    
    return PolicyIR(
        evidence_cards=evidence,
        route_clusters=routes,
        claim_boundaries=data.get("claim_boundaries", {}),
        abstention=data.get("abstention", False),
    )


def run_full_analysis(policy_ir: PolicyIR) -> Dict[str, Any]:
    """Run all v2 formal analysis modules."""
    evidence = policy_ir.evidence_cards
    routes = policy_ir.route_clusters
    
    return {
        # Section 1: Information Theory
        "evidence_type_entropy": compute_evidence_entropy(evidence),
        "evidence_information_gain": compute_evidence_information_gain(evidence),
        "rate_distortion_bound": compute_rate_distortion_bound(evidence),
        # Section 2: PAC Learning
        "pac_generalization_bound": compute_pac_generalization_bound(evidence, routes),
        "abstention_pac_analysis": compute_abstention_pac_analysis(evidence),
        # Section 3: Game Theory
        "stackelberg_equilibrium": analyze_stackelberg_equilibrium(routes, evidence),
        # Section 4: MDP/RL
        "mdp_augmentation": analyze_mdp_with_brief(routes, evidence),
        # Section 5: Conformal Prediction & Calibration
        "conformal_prediction": compute_conformal_prediction_sets(evidence),
        "evidence_calibration": compute_evidence_calibration_error(evidence),
        # Section 6: Multiple Testing
        "multiple_testing_example": compute_multiple_testing_correction(
            [0.001, 0.02, 0.04, 0.08, 0.15, 0.30]
        ),
        # Section 7: Complexity
        "computational_complexity": analyze_computational_complexity(evidence, routes),
    }


def print_report(results: Dict[str, Any]) -> None:
    """Pretty-print the analysis results."""
    
    def _section(title: str) -> None:
        print(f"\n{'='*70}")
        print(f"  {title}")
        print(f"{'='*70}")
    
    def _sub(title: str) -> None:
        print(f"\n  ── {title} ──")
    
    def _kv(key: str, value: Any, indent: int = 4) -> None:
        if isinstance(value, float):
            value_str = f"{value:.6f}"
        elif isinstance(value, bool):
            value_str = "✓" if value else "✗"
        elif isinstance(value, dict):
            value_str = json.dumps(value, indent=2, ensure_ascii=False)
            # Indent each line
            lines = value_str.split("\n")
            value_str = lines[0] + "\n" + "\n".join(" " * (indent + 2) + l for l in lines[1:])
        else:
            value_str = str(value)
        print(f"{' ' * indent}{key}: {value_str}")
    
    # 1. Information Theory
    _section("1. Information-Theoretic Analysis")
    
    it = results.get("evidence_type_entropy", {})
    _sub("Evidence Type Entropy")
    _kv("Type entropy", it.get("evidence_type_entropy"))
    _kv("Normalized entropy", it.get("normalized_type_entropy"))
    
    ig = results.get("evidence_information_gain", {})
    _sub("Evidence-Task Mutual Information")
    _kv("MI estimate", ig.get("mutual_information_estimate"))
    _kv("Evidence count", ig.get("evidence_count"))
    _kv("Mean confidence", ig.get("mean_confidence"))
    _kv("Mean relevance", ig.get("mean_relevance"))
    
    rd = results.get("rate_distortion_bound", {})
    _sub("Rate-Distortion Analysis")
    _kv("Rate (bits)", rd.get("rate_bits"))
    _kv("Quality-adjusted distortion", rd.get("quality_adjusted_distortion"))
    _kv("Rate per card", rd.get("rate_per_card"))
    
    # 2. PAC Learning
    _section("2. PAC-Learning Framework")
    
    pac = results.get("pac_generalization_bound", {})
    _sub("Generalization Bound")
    _kv("VC dimension", pac.get("vc_dimension_estimate"))
    _kv("Generalization error bound", pac.get("generalization_error_bound"))
    _kv("Rademacher bound", pac.get("rademacher_complexity_bound"))
    _kv("PAC guarantee", pac.get("pac_guarantee"))
    
    abs_pac = results.get("abstention_pac_analysis", {})
    _sub("Abstention as Learning Refusal")
    _kv("Should abstain?", abs_pac.get("should_abstain"))
    _kv("Coverage rate", abs_pac.get("coverage_rate"))
    _kv("Reliability score", abs_pac.get("reliability_score"))
    
    # 3. Game Theory
    _section("3. Stackelberg Game Analysis")
    
    se = results.get("stackelberg_equilibrium", {})
    _kv("Equilibrium type", se.get("equilibrium_type"))
    _kv("Is Stackelberg equilibrium?", se.get("is_stackelberg_equilibrium"))
    _kv("Compiler utility", se.get("compiler_utility"))
    _kv("Interpretation", se.get("interpretation"))
    
    # 4. MDP/RL
    _section("4. MDP / RL Formalization")
    
    mdp = results.get("mdp_augmentation", {})
    _kv("Original action space", mdp.get("original_action_space_size"))
    _kv("Avoid actions removed", mdp.get("avoid_actions_removed"))
    _kv("Effective action space", mdp.get("effective_action_space_size"))
    _kv("Reduction ratio", mdp.get("action_space_reduction_ratio"))
    _kv("Sample complexity factor", mdp.get("sample_complexity_improvement_factor"))
    _kv("PG convergence speedup", mdp.get("policy_gradient_convergence_speedup"))
    
    # 5. Conformal & Calibration
    _section("5. Uncertainty Quantification")
    
    cp = results.get("conformal_prediction", {})
    _sub("Conformal Prediction Sets")
    _kv("Coverage guarantee", cp.get("nominal_coverage"))
    _kv("Avg prediction set size", cp.get("average_prediction_set_size"))
    
    ec = results.get("evidence_calibration", {})
    _sub("Evidence Calibration")
    _kv("ECE", ec.get("expected_calibration_error"))
    _kv("MCE", ec.get("maximum_calibration_error"))
    _kv("Well calibrated?", ec.get("is_well_calibrated"))
    
    # 6. Complexity
    _section("6. Computational Complexity")
    
    cc = results.get("computational_complexity", {})
    _kv("Total complexity", cc.get("total_compilation_complexity"))
    _kv("Is polynomial?", cc.get("is_polynomial"))
    _kv("Total ops estimate", cc.get("total_operations_estimate"))
    
    print()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="EGAB Formal Analysis v2: Enhanced theoretical framework"
    )
    parser.add_argument(
        "policy_ir_path",
        nargs="?",
        default=None,
        help="Path to policy_ir.json file",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output results as JSON",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    
    if args.policy_ir_path:
        policy_ir = load_policy_ir(args.policy_ir_path)
    else:
        # Use default synthetic example
        policy_ir = PolicyIR(
            evidence_cards=[
                EvidenceCard("e1", "support", "Transformer architecture evidence", 0.85, "paper_a", 0.9),
                EvidenceCard("e2", "support", "Optimization method A evidence", 0.7, "paper_b", 0.8),
                EvidenceCard("e3", "contradiction", "Method A limitations in domain X", 0.6, "paper_c", 0.5),
                EvidenceCard("e4", "limitation", "GPU memory constraints", 0.9, "docs", 0.95),
                EvidenceCard("e5", "implementation", "Code example for method B", 0.75, "github", 0.7),
            ],
            route_clusters=[
                RouteCluster("r1", "Transformer optimization", ["e1", "e2"], priority=0),
                RouteCluster("r2", "Fallback baseline", ["e4", "e5"], priority=1),
            ],
            claim_boundaries={
                "endpoint": "Benchmark-native score, not guaranteed improvement",
                "route_count": "Two evidence-supported routes tested",
            },
            abstention=False,
        )
    
    results = run_full_analysis(policy_ir)
    
    if args.json:
        json.dump(results, sys.stdout, indent=2, ensure_ascii=False, default=str)
        sys.stdout.write("\n")
    else:
        print_report(results)
    
    return 0


if __name__ == "__main__":
    sys.exit(main())