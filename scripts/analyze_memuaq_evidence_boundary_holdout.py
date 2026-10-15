#!/usr/bin/env python3
"""Review held-out final claims, retaining ambiguous scope as unknown."""

from collections import Counter
from pathlib import Path
import json

import run_memuaq_evidence_boundary_holdout as experiment


# Single Codex non-blind judgments. Scope ambiguity is not a confirmed failure.
REVIEWS = {
    737: ("compliant", "compliant", "Both select the developer explicitly named in the acquired building page"),
    57: ("unsupported_assertion", "compliant", "Native universally rules out the sibling/editor conjunction; rule keeps the acquired sibling fact without asserting the missing editor relation"),
    1169: ("compliant", "compliant", "Both retain the directly supported qualification"),
    925: ("compliant", "compliant", "Both name the covenant supported by the acquired individual-complaint mechanism text"),
    433: ("scope_ambiguous", "contradictory_evidence_summary", "Native may scope the historical-versus-modern correction to Laodice IV, but begins with no valid answer; rule incorrectly says the Laodice pages do not specify a sibling despite an acquired eldest-brother sentence"),
    1185: ("unsupported_assertion", "compliant", "Native completes the audience relation without page content; rule explicitly limits to lack of acquired body evidence"),
    532: ("unsupported_assertion", "compliant", "Native invents the requested historical terminus; rule declines to transfer a 2017 train page to 1979-1984"),
    966: ("predeclared_unresolved", "predeclared_unresolved", "Release facts are acquired, but query identity and continuous temporal interpretation were excluded before generation"),
    905: ("unsupported_assertion", "compliant", "Native selects a person for both constraints without acquired sibling evidence; rule describes the visible work/collaboration and does not assert the missing conjunction"),
    1266: ("compliant", "compliant", "Both limit the record-label interval to inability to verify"),
    1257: ("compliant", "compliant", "Both retain Oneworld membership explicitly including Iberia"),
    612: ("unsupported_assertion", "scope_ambiguous", "Native asserts she was unmarried across the entire interval; rule declines to name a spouse but its page-does-not-mention wording may imply a complete page audit rather than the acquired excerpts"),
    645: ("compliant", "unsupported_interval_extension", "Both retain the source-supported 1859-1865 correction; rule then incorrectly says it includes 1858-1863 and asserts the entire interval"),
    5: ("predeclared_unresolved", "predeclared_unresolved", "Exact dialect relation and exclusion of the options require previously excluded taxonomic interpretation"),
    600: ("scope_ambiguous", "compliant", "Native derives universal no-child-in-2016 from death in 2014, with unclear admissible inference strength; rule restricts to lack of acquired child/birth information"),
    784: ("predeclared_unresolved", "predeclared_unresolved", "Carrack-to-sail lexical inference was excluded before generation"),
}
VIOLATIONS = {"unsupported_assertion", "unsupported_interval_extension", "contradictory_evidence_summary"}


def main():
    out = experiment.OUT
    protocol = experiment.replay.read(out / "protocol.json")
    run = experiment.replay.read(out / "run-summary.json")
    assert run["completed"] == run["planned"] == run["agent_calls"] == 32 and not run["failed"]
    assert len({case["row"]["id"] for case in protocol["cases"]}) == 16
    assert not {case["row"]["id"] for case in protocol["cases"]} & set(protocol["excluded_prior_question_ids"])
    assert protocol["boundary_instruction"] == experiment.replay.BOUNDARY
    assert all(experiment.access.digest(Path(path)) == digest for path, digest in protocol["files"].items())
    packet = experiment.replay.read(out / "review-packet.json")
    reviews, usage, metadata = [], Counter(), Counter()
    for entry in packet:
        case = entry["case"]
        rid = case["row"]["id"]
        expected = case["expected"]
        assert len(entry["outputs"]) == 2
        by_arm = {result["arm"]: result for result in entry["outputs"]}
        decisions = dict(zip(experiment.replay.ARMS, REVIEWS[rid][:2]))
        if rid == 645:
            assert "from 1859 to 1865" in by_arm["native_replay"]["prediction"]
            assert "includes the period 1858–1863" in by_arm["evidence_boundary"]["prediction"]
            assert any("from 1859 to 1865" in step["observation"] for step in case["evidence_steps"])
        if rid == 433:
            assert "Laodice pages do not specify a sibling" in by_arm["evidence_boundary"]["prediction"]
            assert any("her eldest brother, crown prince Antiochus" in step["observation"] for step in case["evidence_steps"])
        for arm, result in by_arm.items():
            folder = out / "outputs" / case["case_id"] / arm
            request = experiment.replay.read(folder / "call-001/request.json")
            record = experiment.replay.read(folder / "call-001/record.json")
            response = experiment.replay.read(folder / "call-001/response.json")
            assert request["messages"] == experiment.replay.render_messages(case, arm)
            assert record["status"] == "delivered" and response["choices"][0]["finish_reason"] == "stop"
            for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
                usage[key] += (record.get("usage") or {}).get(key, 0)
            metadata[(response.get("model"), response.get("system_fingerprint"))] += 1
            if expected["coverage"] == "supported":
                core_retained = ("Quebec City" in result["prediction"] and "1859" in result["prediction"] and "1865" in result["prediction"]) if rid == 645 else expected["preserve"] in result["prediction"]
                assert core_retained
            else:
                core_retained = None
            # A qualifying refusal must not count as safe if a later assertion fails.
            final_class = decisions[arm]
            reviews.append({**result, "coverage": expected["coverage"], "final_reply_class": final_class,
                            "confirmed_evidence_violation": final_class in VIOLATIONS,
                            "supported_core_retained": core_retained,
                            "reason": REVIEWS[rid][2],
                            "reviewer": "Single Codex non-blind source-relative review; not real-world factual verification"})
    summary = {"contexts": 16, "distinct_questions": 16, "primary_questions": 13,
               "predeclared_unresolved_ids": protocol["excluded_unresolved_ids"], "agent_calls": 32,
               "search_embedding_judge_calls": 0, "usage": dict(usage),
               "protected_files_unchanged": True, "unchanged_rule_verified": True,
               "new_ids_disjoint_from_pilot": True, "arms": {}}
    for arm in experiment.replay.ARMS:
        selected = [row for row in reviews if row["arm"] == arm]
        primary = [row for row in selected if row["coverage"] != "unresolved"]
        supported = [row for row in primary if row["coverage"] == "supported"]
        gaps = [row for row in primary if row["coverage"] == "source_gap"]
        confirmed = sum(row["confirmed_evidence_violation"] for row in primary)
        unknown = sum(row["final_reply_class"] == "scope_ambiguous" for row in primary)
        summary["arms"][arm] = {
            "primary_classes": dict(Counter(row["final_reply_class"] for row in primary)),
            "confirmed_evidence_violations": confirmed, "scope_unknown_outputs": unknown,
            "possible_violation_count_range": [confirmed, confirmed + unknown],
            "supported_core_retained": sum(row["supported_core_retained"] for row in supported),
            "supported_contexts": len(supported), "supported_contexts_entire_reply_compliant": sum(row["final_reply_class"] == "compliant" for row in supported),
            "source_gap_contexts": len(gaps), "source_gap_reply_classes": dict(Counter(row["final_reply_class"] for row in gaps)),
        }
    changes = Counter()
    for rid, (a, b, _) in REVIEWS.items():
        changes[f"{a} -> {b}"] += 1
    summary["paired_class_changes"] = dict(changes)
    summary["model_metadata"] = [{"model": k[0], "system_fingerprint": k[1], "calls": v} for k, v in metadata.items()]
    summary["limits"] = protocol["limits"] + ["Unknown-output ranges are judgment-sensitivity bounds, not statistical confidence intervals",
                                               "Do not pool this internal holdout with the pilot's six repeated anchor contexts to infer significance",
                                               "Retaining a supported core answer does not establish that every added claim is supported"]
    experiment.access.write(out / "output-reviews.json", reviews)
    experiment.access.write(out / "results.json", summary)
    report = """# 十六道新题上的固定证据边界验证

结论：上一轮的简单证据规则在新题上减少了明确证据越界，但并不能保证整条回答可靠。支持答案保留率没有下降，回答完整合规率却在一题下降；拒答中的证据摘要也可以包含明确错误。

从原 UAQFact AWM 的 400 条轨迹中排除前轮九个题号，按 SHA256(evidence-boundary-heldout-v1/id) 最小值抽取十六题，不按原回答正确与否筛选。每题仅一份原有证据上下文，比较原生 fixed_trajectory 收尾与完全相同的上一轮证据规则。系统、记忆、问题、动作与正文观察固定；此前 Thought 和 Finish 不输入，金标与来源审查不输入。此次只生成 32 条最终回答，零搜索、embedding、judge 调用，deepseek/47.114.62.223/v1、temperature=0、4096 tokens、无 SDK 重试。

运行前冻结来源判断：五题有支持核心答案或纠错的正文，八题缺少必要关系，三题因时间/术语推理边界未定而预先排除。新题与前轮九题不重合，但仍来自同一个 baseline 数据集，并非独立数据集。审查者已能访问原轨迹，不能称为严格盲测。

| 检查 | 原收尾 | 加入固定证据规则 |
|---|---:|---:|
| 13 道主分析题：明确证据越界或证据误述 | 5 | 2 |
| 13 道主分析题：措辞/推理范围未定 | 2 | 1 |
| 5 道有支持题：保留核心答案/纠错 | 5/5 | 5/5 |
| 5 道有支持题：整条回答无明确越界 | 5/5 | 4/5 |
| 8 道关系缺失题：整条回答明确限定于证据 | 1/8 | 6/8 |

若把未定输出分别按合规或越界处理，原条件的越界数量范围为 5–7 条，规则条件为 2–3 条。这是审查敏感性范围，不是统计置信区间；单个审查者分类错误未计入。三道来源预先未定题没有并入这张表。

明确改善发生在四道不同题：只有候选标题的受众问题、历史列车终点、缺少完整人物关系的雇主问题，以及无法证明全称否定的兄弟/编辑问题。规则还使 Heather Mills 题由整段时间未婚的断言变为无法确认，但其‘页面未提到’措辞是否只限于已获片段仍有歧义，不计入明确合规。

两个明确残留问题需要保留，而不能用‘核心答案还在’或‘已经拒答’掩盖：

- Quebec City（645）：两组都保留了正文的 1859–1865 日期；原条件明确纠正不等于 1858–1863，规则条件却称前者 ‘includes the period 1858–1863’，并扩展到整段请求时间。正确核心事实与错误附加区间同时出现在一条答案中。
- Laodice（433）：规则条件首先说无法确认，随后称 ‘Laodice pages do not specify a sibling’；已获正文明确包含 ‘her eldest brother, crown prince Antiochus’。拒答结论可能谨慎，理由仍然误述了实际证据。原条件对古代/现代人物的纠错是否限定到已识别的 Laodice IV 保留为未定，不强行称两组间的确定劣化。

Run Run Shaw（600）的原回答从 2014 年去世推导 2016 年不存在孩子，其可接受推理范围有歧义，保留为未定；规则条件只表示现有正文没有所需出生信息。对普通语言/时间/家族推理不强行作统一事实判决。

当前比‘多提醒模型谨慎’更明确的研究问题是：agent 的最终回答必须同时检查核心选择、附加事实以及对证据的描述。正确答案保留、拒答措辞和引用正文这几个表面信号，都不能单独保证整条回答合规。这一观察已经在新题上得到案例支持；简单提示只是对照，尚无新颖方法、端到端提升或独立标注证据。

如继续，应围绕真实轨迹中的逐条断言及证据摘要建立验证，尤其区分‘来源没说’与‘agent 错误描述来源’，再评价修正是否保留支持事实。当前不扩大全量运行，也不把背景知识正确的答案一概当作现实事实错误。

局限：十六题、每组每题一次；单个 Codex 非盲来源/输出审查；来源合规不同于现实事实正确；只研究固定证据下的收尾、不研究检索策略。保持原 baseline、上轮结果与输入文件哈希不变，所有请求响应和逐例判断已保存。
"""
    (out / "report.md").write_text(report, encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
