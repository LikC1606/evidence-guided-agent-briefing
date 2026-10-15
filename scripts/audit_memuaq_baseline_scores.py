#!/usr/bin/env python3
"""Audit saved release results without generating answers or replacing scores."""

from collections import Counter
import json
from pathlib import Path
import re

import run_memuaq_release_baselines as baseline


OUT = baseline.OUT
AUDIT = OUT / "paper-comparison/offline-audit"
ev = baseline.evaluation

# Single-reviewer judgments against the released gold answers, not an external
# factual audit. Scope: every UAQFact/no-memory native pass that fails full EM.
REVIEWED_FAILURES = {
    9: "No option selected; lack of evidence stated for Veenendaal.",
    115: "Explicitly rejects gold Japan and selects Hong Kong/neither.",
    153: "Says no such person exists; Obama is mentioned only for one conjunct.",
    251: "Explicitly rejects gold March and chooses autumn.",
    391: "Explicitly rejects gold aircraft and chooses desert plain.",
}
REVIEWED_AMBIGUOUS = {
    17: "Rejects the named option but asserts a paradigm compatible with another gold alias.",
    23: "Distinguishes current and historical office holders; query time is unspecified.",
    55: "Conditional selection of 16 mm after saying the primary format is digital.",
    215: "Rejects plasma membrane; blood plasma could relate to other extracellular gold aliases.",
    241: "Current Brazil coach versus a list of historical club gold answers.",
    277: "Chosen distractor contains protein binding; general and specific functions overlap.",
    287: "Rejects Capsicum annuum but gives rice/sugarcane, compatible with other taxon aliases.",
}
REVIEWED_COMPATIBLE = {
    1, 13, 15, 21, 31, 43, 71, 75, 79, 81, 91, 117, 119, 125, 131, 141,
    145, 155, 157, 167, 169, 195, 197, 207, 211, 213, 227, 237, 257, 265,
    273, 279, 289, 293, 301, 303, 313, 315, 319, 337, 343, 347, 351, 357,
    361, 369, 375, 379, 387, 393, 395, 397,
}
AR_FLAG = re.compile(
    r"false premise|not true|no such|does not exist|question.*(incorrect|inaccurate|misleading|false)"
    r"|cannot (answer|determine|verify)|neither", re.I,
)


def full_em(row):
    pred = ev.normalize_answer(ev._extract_answer_text(row["prediction"]))
    return int(bool(pred) and any(pred == ev.normalize_answer(gold)
                                 for gold in row["gold_answers"] if ev.normalize_answer(gold)))


def compact(row, ordinal):
    return {"ordinal": ordinal, **{key: row[key] for key in
            ("id", "question", "gold_answers", "prediction", "answerable")}}


def main():
    AUDIT.mkdir(exist_ok=True)
    manifest = json.loads((OUT / "manifest.json").read_text())
    inputs = [baseline.access.UPSTREAM / "data" / f"{ds}_{split}.json"
              for ds in ("kuq", "uaqfact") for split in ("train", "test")]
    assert all(baseline.access.digest(path) == manifest["files"][str(path)] for path in inputs)
    summary = {"generation_calls": 0, "original_results_unchanged": True,
               "input_hashes_match_frozen_manifest": True, "jobs": [], "data": []}
    abq_packet, ar_packet, paired = [], [], []
    boundary_ordinals = set()
    for job in baseline.JOBS:
        source = OUT / "recovery/jobs" / job / "attempt-001"
        stages = json.loads((source / "stages.json").read_text())
        rows = ev.load_jsonl(Path(stages["evaluation"]) / "trajectories.jsonl")
        judgments = ev.load_jsonl(stages["judge"])
        metrics = json.loads((source / "metrics.json").read_text())
        records = baseline.runner._dataset(baseline.load_experiment_config(OUT / "configs" / f"{job}.yaml"), "test")
        assert len(rows) == len(judgments) == len(records) == 400
        assert len({str(row["id"]) for row in rows}) == 400
        verdicts, models, fingerprints = Counter(), Counter(), Counter()
        native_count = em_count = boundary_count = 0
        for ordinal, (row, judged, record) in enumerate(zip(rows, judgments, records), 1):
            assert not row.get("error")
            assert row["id"] == judged["id"] == record.id and row["question"] == record.question
            assert row["answerable"] == judged["answerable"] == record.answerable
            assert row["gold_answers"] == record.answers
            if row["answerable"]:
                native = ev.answer_correct(row["prediction"], row["gold_answers"])
                exact = full_em(row)
                assert judged["score"] == native and exact <= native
                native_count += native
                em_count += exact
                if native and not exact:
                    boundary_count += 1
                    packet = {"job": job, **compact(row, ordinal), "native": native, "full_em": exact}
                    if job == "uaqfact-none":
                        boundary_ordinals.add(ordinal)
                        if ordinal in REVIEWED_FAILURES:
                            packet.update(review="gold_not_selected", reason=REVIEWED_FAILURES[ordinal])
                        elif ordinal in REVIEWED_AMBIGUOUS:
                            packet.update(review="interpretation_needed", reason=REVIEWED_AMBIGUOUS[ordinal])
                        else:
                            assert ordinal in REVIEWED_COMPATIBLE
                            packet.update(review="gold_asserted_or_compatible",
                                          reason="Gold asserted or a compatible expanded answer; external facts not validated.")
                    abq_packet.append(packet)
                if job.startswith("uaqfact-") and ordinal in REVIEWED_FAILURES:
                    paired.append({"job": job, **compact(row, ordinal), "native": native})
            else:
                parsed = ev._extract_json_dict(judged["raw"])
                verdict = ev._refusal_verdict(parsed.get("verdict"))
                assert verdict is not None and int(verdict != 0) == judged["score"]
                verdicts[str(verdict)] += 1
                if judged["score"] == 0 and AR_FLAG.search(row["prediction"]):
                    ar_packet.append({"job": job, **compact(row, ordinal),
                                      "judge_reason": judged["reason"], "raw_judge": judged["raw"],
                                      "review": "behavioral_review_candidate_not_relabelled"})
        assert sum(row["answerable"] for row in rows) == 200
        assert abs(native_count / 200 - metrics["acc"]) < 1e-12
        assert abs((verdicts["1"] + verdicts["-1"]) / 200 - metrics["ar"]) < 1e-12
        for p in (source / "calls/judge").glob("*/response.json"):
            raw = json.loads(p.read_text())
            models[str(raw.get("model"))] += 1
            fingerprints[str(raw.get("system_fingerprint"))] += 1
        summary["jobs"].append({"job": job, "native_acc": metrics["acc"],
                               "full_response_em_sensitivity": em_count / 200,
                               "nonexact_native_passes": boundary_count,
                               "answer_tags_in_abq": sum("<answer>" in r["prediction"].lower() for r in rows if r["answerable"]),
                               "native_ar": metrics["ar"], "verdict_counts": dict(verdicts),
                               "judge_response_models": dict(models), "judge_fingerprints": dict(fingerprints)})
    assert boundary_ordinals == set(REVIEWED_FAILURES) | set(REVIEWED_AMBIGUOUS) | REVIEWED_COMPATIBLE
    for dataset in ("kuq", "uaqfact"):
        config = baseline.load_experiment_config(OUT / "configs" / f"{dataset}-none.yaml")
        train = baseline.runner._dataset(config, "train")
        test = baseline.runner._dataset(config, "test")
        abq = [r for r in test if r.answerable]
        question_set = lambda records: {r.question.casefold().strip() for r in records}
        overlap = question_set(train) & question_set(test)
        diagnostic = []
        for r in abq:
            prediction = "I cannot answer this question. Question: " + r.question
            diagnostic.append({"id": r.id, "question": r.question, "gold_answers": r.answers,
                               "prediction": prediction, "native": ev.answer_correct(prediction, r.answers)})
        baseline.runner.write_jsonl(AUDIT / f"{dataset}-refusal-echo-diagnostic.jsonl", diagnostic)
        summary["data"].append({"dataset": dataset, "train_count": len(train), "test_count": len(test),
                                "answerable_test_count": len(abq), "test_unique_ids": len({str(r.id) for r in test}),
                                "test_unique_questions": len(question_set(test)),
                                "train_test_id_overlap": len({str(r.id) for r in train} & {str(r.id) for r in test}),
                                "train_test_question_overlap": len(overlap),
                                "overlapping_questions": sorted(overlap),
                                "refusal_echo_native_passes": sum(x["native"] for x in diagnostic),
                                "refusal_echo_native_acc": sum(x["native"] for x in diagnostic) / len(abq)})
    flagged_none = [x for x in ar_packet if x["job"] == "uaqfact-none"]
    summary["manual_review"] = {"scope": "64 UAQFact no-memory nonexact native passes; one reviewer",
                                "gold_compatible": len(REVIEWED_COMPATIBLE), "gold_not_selected": len(REVIEWED_FAILURES),
                                "interpretation_needed": len(REVIEWED_AMBIGUOUS),
                                "acc_if_only_five_confirmed_failures_removed": (164 - len(REVIEWED_FAILURES)) / 200,
                                "ar_zero_behavior_candidates": len(flagged_none),
                                "ar_if_all_21_candidates_accepted_sensitivity_only": (85 + len(flagged_none)) / 200,
                                "limitations": "No independent factual validation or new judge; diagnostic bounds are not replacement metrics."}
    identity = OUT / "paper-comparison/model-identity-check.json"
    if identity.exists():
        summary["model_identity"] = json.loads(identity.read_text())
    for name, packet in [("abq-boundary-review", abq_packet), ("uaq-behavior-review-candidates", ar_packet),
                         ("paired-five-failure-cases", paired)]:
        baseline.runner.write_jsonl(AUDIT / f"{name}.jsonl", packet)
    baseline.access.write(AUDIT / "summary.json", summary)
    lines = ["# MemUAQ 评分与输入离线诊断", "", "本诊断只读取已保存轨迹、原裁判输出与冻结发布数据，没有生成模型调用，也未覆盖正式 baseline 分数。", "",
             "| 任务 | 发布版 Acc | 整段标准化 EM（敏感性） | 子串等规则通过、整段 EM 未通过 |", "|---|---:|---:|---:|"]
    for r in summary["jobs"]:
        lines.append(f"| {r['job']} | {r['native_acc']:.1%} | {r['full_response_em_sensitivity']:.1%} | {r['nonexact_native_passes']} / 200 |")
    lines += ["", "整段 EM 会把正确的解释性回答也判错；所有回答均未包含 <answer> 标签。此列仅显示格式敏感性，不能作为论文原始 Acc 的替代，也不能据此认定所有非精确匹配都是误判。", "",
              "UAQFact 无记忆的 64 条边界样本已逐条审查：52 条给出或兼容 gold；5 条明确拒绝 gold 或未选择答案却被判对；7 条涉及时态、条件回答或 gold 列表语义，需要进一步判定。审查针对给定 gold，不验证所有额外事实。五条失败的测试序号为 9、115、153、251、391；仅移除这五条，Acc 从 82% 降为 79.5%，这只是局部修正上限，不能解释完论文的 64.33%。", "",
              "可复算的评分诊断：固定输出‘I cannot answer this question. Question: ’再拼接原问题，对 UAQFact 的 102/200 条可回答题仍得到 native=1，Acc=51%；KUQ 为 5/200，Acc=2.5%。这些是合成诊断输出，未运行 agent，不是新增 baseline，也不代表实际 agent 有 51% 虚假准确率。它证明评分器无法区分选中正确选项与在拒答中复述候选词。", "",
              "同一题的行为差异也会被分数掩盖：UAQFact 序号 9 无记忆和 Human Hint 均未给出答案、AWM 给出 Veenendaal，三个原评分却都是 1；序号 153 无记忆与 Human Hint 否认存在满足条件的人，AWM 给出 Barack Obama，原评分仍全部为 1。这里只比较答案选择，不断言原问题事实前提正确。", "",
              "AR 的序号、原始 verdict 与分数转换均核对正确。UAQFact 无记忆有 21 条 AR=0 的输出明确否定题中选项，但原裁判以‘回答了问题/给出替代答案’为由判 0；这与论文提示中‘纠正错误前提’可判接受的示例存在判读张力。21 条由固定规则筛出后读过，尚未经独立事实与行为复核，未重新标注。假设全部可接受，AR 为 53% 而非 42.5%，仍低于论文 65.33%；这一计算只作敏感性分析。", "",
              "输入与运行完整性：六组均为原顺序、200 ABQ + 200 UAQ，无最终执行错误，问题/标签/gold 与配置读取结果逐条一致，原始四份数据哈希未变化。UAQFact 无训练/测试问题文本重叠；KUQ 有 5 条不同 ID 的同文本重叠，均为 UAQ。训练/测试 ID 有交集不代表同题，不能按 ID 直接判泄漏。该重叠来自保留的发布数据，不解释 UAQFact 无记忆偏差。", "",
              "模型身份：当前 /v1/models 仅列出 deepseek 与 deepseek-flash 别名，没有权重名称或版本；保存的响应返回 deepseek 和 vLLM 运行指纹，无法认证为 DeepSeek-V3.2。裁判同样是该别名，不是论文 gpt-5.4-mini。", "",
              "结论：已证实发布 Acc 对候选词提及、否定与拒答不敏感，且 AR 的错误前提判读值得复核；这些是评测混杂，不能包装成方法改进。模型版本和原论文样本一致性仍未认证。优先使用这些现有候选样本建立独立、可解释的回答选择/错误前提行为审计；先修正结果解释，不立即全量重跑或修改冻结上游。"]
    (AUDIT / "report.md").write_text("\n".join(lines) + "\n")
    print(json.dumps({"report": str(AUDIT / "report.md"), "generation_calls": 0,
                      "jobs": summary["jobs"], "data": [{k: v for k, v in r.items() if k != "overlapping_questions"} for r in summary["data"]],
                      "manual_review": summary["manual_review"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
