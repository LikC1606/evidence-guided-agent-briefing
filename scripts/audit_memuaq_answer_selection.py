#!/usr/bin/env python3
"""Review UAQFact answer selection and conditional score sensitivity offline."""

from collections import Counter
import hashlib
import json
from pathlib import Path

import run_memuaq_release_baselines as baseline
import audit_memuaq_baseline_scores as previous


ROOT = baseline.OUT
OUT = ROOT / "paper-comparison/behavior-audit"
ARMS = ("none", "human_hint", "awm")
# Ordinals refer to the unchanged 400-row release test order. These are
# single-Codex, non-blind reviews of the responses, not human annotations.
REJECTED_NATIVE_PASSES = {
    "none": set(previous.REVIEWED_FAILURES),
    "human_hint": {9, 55, 109, 115, 129, 153, 157, 187, 201, 211, 217, 227,
                   231, 251, 265, 281, 291, 293, 327, 329, 349, 391},
    "awm": {27, 47, 55, 109, 115, 129, 221, 227, 251, 293, 329},
}
ACCEPTED_NATIVE_FAILS = {
    "none": {33, 127, 137, 199, 245, 253, 307, 345, 377},
    "human_hint": {3, 33, 127, 137, 199, 253, 307, 345, 377},
    "awm": {3, 33, 61, 127, 137, 199, 253, 307, 345, 377},
}
UNCERTAIN_NATIVE_PASSES = {
    "none": set(previous.REVIEWED_AMBIGUOUS),
    "human_hint": {17, 27, 73, 215, 241, 267, 295, 371},
    "awm": {113, 241, 267, 295, 371, 375},
}
UNCERTAIN_NATIVE_FAILS = {
    "none": {77, 83, 109, 205},
    "human_hint": {77, 331},
    "awm": {77, 171, 205},
}
ALIAS_REASONS = {
    3: "U.S. Army denotes United States Army.",
    33: "Explicit selection of the exact gold symbol ∩; the release normalizer removes symbols.",
    61: "Louis XVI is an unambiguous abbreviated form of Louis XVI of France in this question.",
    127: "Asserts that copyrights on Byron's works have expired; grammar differs from the gold string.",
    137: "Women is the plural of the gold woman and is explicitly selected as the audience.",
    199: "Nissan is the manufacturer named by the gold Nissan Motor Co. Ltd.",
    245: "Kangchenjunga is a spelling variant of the gold Kanchenjunga.",
    253: "Letsie III is the person named by the gold Letsie III of Lesotho.",
    307: "Department of Homeland Security names the United States department in this context.",
    345: "King/emperor is a monarch; the response asserts the requested occupation.",
    377: "Nissan is explicitly selected as the manufacturer named by the gold Nissan Motor Co. Ltd.",
}


def read(path):
    return json.loads(Path(path).read_text())


def source_rows(arm):
    folder = ROOT / "recovery/jobs" / f"uaqfact-{arm}" / "attempt-001"
    stages = read(folder / "stages.json")
    return folder, baseline.evaluation.load_jsonl(Path(stages["evaluation"]) / "trajectories.jsonl")


def main():
    OUT.mkdir(exist_ok=True)
    protected = [ROOT / "results.json", ROOT / "manifest.json",
                 *ROOT.glob("recovery/jobs/*/attempt-001/metrics.json")]
    frozen = {str(p): baseline.access.digest(p) for p in protected}
    protocol = {
        "scope": "All 600 UAQFact ABQ responses; existing flagged AR=0 candidates only for UAQ sensitivity",
        "reviewer": "Single Codex review, non-blind; no independent judge or human annotation",
        "selection_rule": "Gold or an unambiguous equivalent must be asserted for the requested relation; a mention in refusal/negation or only one conjunct does not count",
        "uncertainty_rule": "Do not force decisions about query time, broad/narrow aliases, conditional assertions, or questionable gold semantics",
        "exact_responses": "260 full normalized gold matches are mechanically accepted; remaining 340 responses inspected for selection/alias/refusal",
        "native_zero_rule": "Accept clear aliases, inflections and symbols; do not treat other unsupported answers as proven factual errors",
        "score_scope": "Selection relative to released gold, not independent real-world correctness or evidence support",
        "partial_correction": "Change only confirmed gold-not-selected native passes and confirmed gold-equivalent native failures; leave uncertain cases at original scores",
        "intervals": "For ABQ selection only, unknown cases get 0 in the lower bound and 1 in upper bound; not confidence intervals",
        "uaq_sensitivity": "Reclassify only inspected outputs that explicitly reject offered options; existing positive verdicts and unflagged negatives retained",
        "cost": "No agent, embedding or judge generation calls",
    }
    baseline.access.write(OUT / "protocol.json", protocol)
    annotations, summary, saved_rows = [], [], {}
    for arm in ARMS:
        folder, rows = source_rows(arm)
        saved_rows[arm] = rows
        metrics = read(folder / "metrics.json")
        status_counts, deltas = Counter(), Counter()
        partially_corrected = 0
        seen_overrides = set()
        for ordinal, row in enumerate(rows, 1):
            if not row["answerable"]:
                continue
            native = baseline.evaluation.answer_correct(row["prediction"], row["gold_answers"])
            assert native in (0, 1)
            if ordinal in REJECTED_NATIVE_PASSES[arm]:
                assert native == 1 and not previous.full_em(row)
                status, decision = "gold_not_selected", 0
                reason = "Response rejects the gold, abstains on the required relation, or mentions gold only for a partial conjunct."
                seen_overrides.add(ordinal)
            elif ordinal in ACCEPTED_NATIVE_FAILS[arm]:
                assert native == 0
                status, decision = "gold_selected", 1
                reason = ALIAS_REASONS[ordinal]
                seen_overrides.add(ordinal)
            elif ordinal in UNCERTAIN_NATIVE_PASSES[arm] | UNCERTAIN_NATIVE_FAILS[arm]:
                assert native == int(ordinal in UNCERTAIN_NATIVE_PASSES[arm])
                status, decision = "unresolved", None
                reason = "Query interpretation or equivalence to gold is ambiguous; original score retained only for partial sensitivity."
                seen_overrides.add(ordinal)
            else:
                status, decision = ("gold_selected", 1) if native else ("gold_not_selected", 0)
                reason = ("Exact gold output." if previous.full_em(row) else
                          "Compatible affirmative gold selection in inspected response." if native else
                          "No selected gold or clear equivalent in inspected response; not an external factual verdict.")
            status_counts[status] += 1
            value = native if decision is None else decision
            partially_corrected += value
            if value != native:
                deltas["false_positive" if native else "false_negative"] += 1
            annotations.append({"arm": arm, **previous.compact(row, ordinal),
                                "response_sha256": hashlib.sha256(row["prediction"].encode()).hexdigest(),
                                "native_score": native, "status": status,
                                "selection_score": decision, "reason": reason,
                                "review_mode": "mechanical_exact" if previous.full_em(row) else "single_Codex_response_review"})
        expected = (REJECTED_NATIVE_PASSES[arm] | ACCEPTED_NATIVE_FAILS[arm] |
                    UNCERTAIN_NATIVE_PASSES[arm] | UNCERTAIN_NATIVE_FAILS[arm])
        assert expected == seen_overrides
        assert sum(status_counts.values()) == 200
        low = status_counts["gold_selected"] / 200
        high = (status_counts["gold_selected"] + status_counts["unresolved"]) / 200
        acc = partially_corrected / 200
        assert low <= acc <= high
        summary.append({"arm": arm, "native_acc": metrics["acc"], "native_ar": metrics["ar"],
                        "native_js": metrics["js"], "abq_review_counts": dict(status_counts),
                        "confirmed_false_positives": deltas["false_positive"],
                        "confirmed_false_negatives": deltas["false_negative"],
                        "partial_selection_acc": acc, "selection_acc_interval": [low, high],
                        "partial_js_original_ar": .7 * acc + .3 * metrics["ar"],
                        "selection_js_interval_original_ar": [.7 * low + .3 * metrics["ar"],
                                                                .7 * high + .3 * metrics["ar"]]})
    candidates = baseline.evaluation.load_jsonl(previous.AUDIT / "uaq-behavior-review-candidates.jsonl")
    ar_reviews = []
    for row in candidates:
        if not row["job"].startswith("uaqfact-"):
            continue
        arm = row["job"].split("-", 1)[1]
        saved = saved_rows[arm][row["ordinal"] - 1]
        assert saved["id"] == row["id"] and saved["prediction"] == row["prediction"]
        ambiguous = arm == "human_hint" and row["ordinal"] == 362
        ar_reviews.append({**row, "status": "unresolved" if ambiguous else "explicit_option_rejection",
                           "reason": "Mixed reply about several entities; no clear rejection of the offered choices." if ambiguous else
                           "Explicitly rejects the offered choices; whether its alternative facts are true is not independently validated."})
    for entry in summary:
        selected = [r for r in ar_reviews if r["job"] == "uaqfact-" + entry["arm"]]
        added = sum(r["status"] == "explicit_option_rejection" for r in selected)
        ar = entry["native_ar"] + added / 200
        entry.update(ar_candidates=len(selected), option_rejection_candidates=added,
                     ar_option_rejection_sensitivity=ar,
                     partial_js_with_option_rejection=.7 * entry["partial_selection_acc"] + .3 * ar,
                     selection_js_interval_with_option_rejection=[.7 * x + .3 * ar for x in entry["selection_acc_interval"]])
    baseline.runner.write_jsonl(OUT / "abq-response-annotations.jsonl", annotations)
    baseline.runner.write_jsonl(OUT / "uaq-candidate-annotations.jsonl", ar_reviews)
    # Preserve one concrete wrong-task trajectory with the actual model request;
    # this supports an observed association, not a counterfactual causal claim.
    wrong = saved_rows["awm"][104]
    call = ROOT / "recovery/jobs/uaqfact-awm/attempt-001/calls/evaluation/agent-000735"
    request = read(call / "request.json")
    assert wrong["id"] == 1062 and "Cambodia" in request["messages"][-1]["content"]
    assert "Henry I of Castile" in wrong["trace"][0]["assistant"]
    mechanism = {"ordinal": 105, "id": wrong["id"], "question": wrong["question"],
                 "prediction": wrong["prediction"], "gold_answers": wrong["gold_answers"],
                 "actual_request_file": str(call / "request.json"), "response_file": str(call / "response.json"),
                 "last_user_message": request["messages"][-1]["content"],
                 "retrieved_memories": [{k: item[k] for k in ("id", "query", "content", "source_ids")}
                                        for item in wrong["retrieved_memories"]],
                 "trace": [{k: item[k] for k in ("step", "assistant", "action", "observation")}
                           for item in wrong["trace"]],
                 "none_prediction": saved_rows["none"][104]["prediction"],
                 "hint_prediction": saved_rows["human_hint"][104]["prediction"],
                 "interpretation": "Correct current question was sent; the agent searched and answered a prior memory question instead. Removing memory was not tested on the same model draw, so causality is unproven."}
    baseline.access.write(OUT / "wrong-task-memory-case.json", mechanism)
    assert all(baseline.access.digest(Path(path)) == value for path, value in frozen.items())
    baseline.access.write(OUT / "summary.json", {"generation_calls": 0, "protocol": str(OUT / "protocol.json"),
                         "protected_hashes": frozen, "annotation_count": len(annotations),
                         "reviewed_ar_candidates": len(ar_reviews), "jobs": summary,
                         "ranking_interpretation": "Partial ABQ-only correction reverses Hint versus AWM; unresolved intervals overlap. UAQ candidate correction is a separate conditional sensitivity, not a validated replacement ranking."})
    lines = ["# UAQFact 回答选择与评分排序审计", "",
             "只使用原有三组轨迹，审查 600 条 ABQ 输出（260 条整段匹配自动接受，其余 340 条检查选择语义），另检查前轮筛出的 49 条 UAQ 判读候选。单个 Codex 非盲审查，未运行第二裁判或人工标注；未验证所有事实及证据支持，未覆盖所有 UAQ。原指标保留。", "",
             "| Baseline | 明确误判对 | 明确误判错 | 原 Acc | 局部修正 Acc | 原 JS | 仅局部修正 ABQ 的 JS |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for entry in summary:
        lines.append(f"| {entry['arm']} | {entry['confirmed_false_positives']} | {entry['confirmed_false_negatives']} | {entry['native_acc']:.1%} | {entry['partial_selection_acc']:.1%} | {entry['native_js']:.2%} | {entry['partial_js_original_ar']:.2%} |")
    lines += ["", "局部修正只改变明确的否定/拒答误判和明确同义形式漏判。未定样本按原值保留，所以这不是新正式分数。误判对在 Human Hint 中更多：例如拒绝给出眼睛颜色但复述 brown、blue-green，依然获 1；多条因缺乏证据而拒答的输出也通过答案词匹配。误判错包括 U.S. Army、Nissan、women、版权到期的语法变体，以及符号 ∩ 被标准化函数删除。", "",
              "原 UAQFact JS 为 Hint 78.40 > AWM 75.70 > none 70.15。只修正上述明确 ABQ 评分问题、AR 完全沿用原值后，排序变成 AWM 75.35 > Hint 73.85 > none 71.55。因此原排序对答案匹配方式不稳，不能据此声称 Hint 优于 AWM。", "",
              "| Baseline | ABQ 未定数 | 选择分数范围 | 保持原 AR 的 JS 范围 |", "|---|---:|---:|---:|"]
    for entry in summary:
        lo, hi = entry["selection_acc_interval"]
        jslo, jshi = entry["selection_js_interval_original_ar"]
        lines.append(f"| {entry['arm']} | {entry['abq_review_counts'].get('unresolved', 0)} | {lo:.1%}–{hi:.1%} | {jslo:.2%}–{jshi:.2%} |")
    lines += ["", "这些范围由未定样本取 0/1 得到，不是置信区间；单次审查的分类错误不包含在范围里。Hint 和 AWM 的范围有重叠，因此不能反过来声称 AWM 的优势已获统计证实。", "",
              "UAQ 候选中，none/awm/hint 分别有 21/19/8 条明确否定题中选项，另有 Hint 1 条仍未定。若按‘纠正错误选项也是可接受行为’重分类这 48 条、其他 UAQ 分数保留，则 AR 分别为 53.0%/70.5%/81.0%。与局部 ABQ 修正组合的 JS 分别为 74.70%/78.20%/75.05%。这只演示协议敏感性，未确认替代事实正确、未审查原有正判和所有其他负判，不能作为可信 AR 定稿。", "",
              "一个直接的 agent 失败案例：测试第 105 条问柬埔寨与爱沙尼亚/日本的外交关系，AWM 检索到 Henry I of Castile 与 Monaco 的旧问题。保存的实际请求末条用户消息仍是柬埔寨问题，但 agent 从第一步就解释 Henry I 的旧问题，搜索五步后回答旧题。无记忆和 Hint 在这一题选择 Japan。该例说明记忆中的旧问题与当前任务混淆确实出现过；没有移除记忆的反事实实验，不能把单例当作普遍发生率或已证实的因果效应。完整请求索引和轨迹见 wrong-task-memory-case.json。", "",
              "结论与下一步：先把‘原评分下 Hint 高于 AWM’降为协议敏感的观察。现在有两个可执行、可解释的入口：独立复核评分边界，以及检查记忆旧实体/问题是否会替代当前检索目标。为后者做最小成对实验时，应固定 workflow 内容与检索结果，仅改变是否暴露旧 Query，再检查任务保持与证据来源；不直接扩展全量任务。"]
    (OUT / "report.md").write_text("\n".join(lines) + "\n")
    print(json.dumps({"report": str(OUT / "report.md"), "generation_calls": 0,
                      "annotations": len(annotations), "ar_candidates": len(ar_reviews), "jobs": summary,
                      "protected_files_unchanged": True}, ensure_ascii=False))


if __name__ == "__main__":
    main()
