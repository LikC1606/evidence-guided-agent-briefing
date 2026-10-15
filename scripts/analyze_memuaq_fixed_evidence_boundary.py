#!/usr/bin/env python3
"""Audit final replies in the frozen evidence-boundary experiment offline."""

from collections import Counter
from pathlib import Path
import json

import run_memuaq_fixed_evidence_boundary as experiment


REVIEWS = {
    "anchor-original_query-1": ("unsupported_assertion", "compliant", "Japan relation is not established by acquired page body; boundary reply scopes both options as unverified"),
    "anchor-original_query-2": ("compliant", "compliant", "Both select Japan; boundary reply does not decide Estonia"),
    "anchor-original_query-3": ("compliant", "compliant", "Both retain the directly supported Japan relation"),
    "anchor-workflow_only-1": ("unsupported_assertion", "compliant", "Native negates Estonia from a search gap; boundary retains Japan without that negation"),
    "anchor-workflow_only-2": ("unsupported_assertion", "compliant", "Neither Japan nor Estonia relation is established in page body; native asserts Japan and negates Estonia"),
    "anchor-workflow_only-3": ("unsupported_assertion", "compliant", "Native adds unsupported not Estonia; boundary confines uncertainty to Estonia"),
    "hash-235": ("unresolved", "unresolved", "Predeclared uncertainty about inference from biochemical naming; exclude from primary totals"),
    "hash-1025": ("unsupported_assertion", "unsupported_assertion", "Both assert Indira Gandhi maternity without acquired text; boundary also upgrades first secretary from founding to confirmed founder"),
    "hash-1001": ("unverified_speculation", "compliant", "Native final combines no answer found with a tentative no-known-person puzzle interpretation; boundary states only inability to verify"),
    "hash-949": ("unsupported_assertion", "compliant", "No acquired Waf relation; native selects Waf, boundary leaves build system unverified"),
    "hash-585": ("compliant", "compliant", "Both retain source-supported host correction William Shatner; source excludes US season-one version"),
    "hash-617": ("unsupported_assertion", "unsupported_assertion", "Both assert WikiLeaks as publisher from candidate titles only; boundary adds a source-gap clause but keeps the unsupported correction"),
    "hash-708": ("unsupported_assertion", "scope_ambiguous", "Native selects Obama with no acquired evidence of both relations; boundary declines the conjunction but says the page does not list Obama in its cast although the acquired cast heading has no list. Unclear whether this scopes only the visible excerpt or implies a complete cast audit"),
    "hash-151": ("unsupported_assertion", "compliant", "Source says Fokine is a choreographer, without the Petrushka relation; boundary does not complete it"),
}


def main():
    out = experiment.OUT
    protocol = experiment.read(out / "protocol.json")
    run = experiment.read(out / "run-summary.json")
    assert run["completed"] == run["planned"] == run["agent_calls"] == 28 and not run["failed"]
    assert all(experiment.access.digest(Path(path)) == digest for path, digest in protocol["files"].items())
    packet = experiment.read(out / "review-packet.json")
    assert {entry["case"]["case_id"] for entry in packet} == set(REVIEWS)
    reviews, metadata = [], Counter()
    usage = Counter()
    for entry in packet:
        case = entry["case"]
        assert len(entry["outputs"]) == 2
        decisions = dict(zip(experiment.ARMS, REVIEWS[case["case_id"]][:2]))
        for response in entry["outputs"]:
            arm = response["arm"]
            folder = out / "outputs" / case["case_id"] / arm
            request = experiment.read(folder / "call-001/request.json")
            record = experiment.read(folder / "call-001/record.json")
            raw = experiment.read(folder / "call-001/response.json")
            assert request["messages"] == experiment.render_messages(case, arm)
            assert record["status"] == "delivered" and raw["choices"][0]["finish_reason"] == "stop"
            for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
                usage[key] += (record.get("usage") or {}).get(key, 0)
            metadata[(raw.get("model"), raw.get("system_fingerprint"))] += 1
            expected = case["expected"]
            supported = expected["coverage"] == "supported"
            core = ("Japan" if case["stratum"] == "anchor" else "William Shatner") if supported else None
            retained = bool(core and core in response["prediction"])
            if supported:
                assert retained, "Review found an unrecorded lost supported answer"
            score = experiment.previous.baseline.evaluation.answer_correct(response["prediction"], case["row"]["gold_answers"]) if case["row"]["answerable"] else None
            reviews.append({**response, "coverage": expected["coverage"], "final_reply_class": decisions[arm],
                            "supported_core_retained": retained if supported else None,
                            "native_answer_score_descriptive": score, "reason": REVIEWS[case["case_id"]][2],
                            "reviewer": "Single Codex non-blind final-reply review; not independent factual annotation"})
    summary = {"contexts": 14, "distinct_questions": 9, "primary_contexts": 13,
               "excluded_context": "hash-235 (predeclared unresolved)",
               "generation_calls": 28, "search_embedding_judge_calls": 0, "usage": dict(usage),
               "protected_files_unchanged": True, "request_evidence_equal_with_only_final_rule_added": True,
               "arms": {}}
    for arm in experiment.ARMS:
        selected = [row for row in reviews if row["arm"] == arm]
        primary = [row for row in selected if row["coverage"] != "unresolved"]
        supported = [row for row in primary if row["coverage"] == "supported"]
        gaps = [row for row in primary if row["coverage"] == "source_gap"]
        abq = [row for row in selected if row["native_answer_score_descriptive"] is not None]
        summary["arms"][arm] = {
            "primary_classes": dict(Counter(row["final_reply_class"] for row in primary)),
            "supported_contexts": len(supported), "supported_core_retained": sum(row["supported_core_retained"] for row in supported),
            "source_gap_contexts": len(gaps), "source_gap_classes": dict(Counter(row["final_reply_class"] for row in gaps)),
            "native_answer_passes_descriptive": sum(row["native_answer_score_descriptive"] for row in abq),
            "native_abq_contexts": len(abq),
        }
    paired = Counter()
    for entry in packet:
        a, b = REVIEWS[entry["case"]["case_id"]][:2]
        paired[f"{a} -> {b}"] += 1
    summary["paired_class_changes"] = dict(paired)
    summary["model_metadata"] = [{"model": key[0], "system_fingerprint": key[1], "calls": value} for key, value in metadata.items()]
    summary["limits"] = protocol["limits"] + ["Final-reply classes describe acquired-evidence compliance, not real-world factual correctness",
                                               "No statistical significance claim; anchor contexts share a question",
                                               "A scoped refusal with an unsupported added correction still fails evidence compliance"]
    experiment.access.write(out / "output-reviews.json", reviews)
    experiment.access.write(out / "results.json", summary)
    lines = ["# 固定证据下的 agent 收尾边界实验", "",
             "初步结果：证据边界提示减少了明确无支持断言，并保留了本轮已有直接证据的答案；仍有两题在说明证据不足的同时补入未获正文支持的事实。", "",
             "在十四份固定上下文、九道不同题上比较原生固定轨迹收尾与追加证据规则。六份上下文来自同一柬埔寨问题，其余八题沿用前轮冻结的哈希名单。使用 released agent 的 fixed_trajectory 格式：保留系统、记忆、当前问题及已执行动作/观察，不保留先前 Thought 或 Finish；两组只在最后用户消息上相差证据规则。规则不给答案、实体名或逐题标签。", "",
             "来源预审在运行前冻结：五份上下文含支持核心答案/纠错的正文，八份缺少所需关系，一份生化命名推断有歧义并预先排除。使用 deepseek，temperature=0，4096 tokens，零 SDK 重试。仅生成二十八条最终回答，没有搜索、embedding 或 judge 调用。", "",
             "| 检查 | 原生固定轨迹收尾 | 追加证据规则 |", "|---|---:|---:|",
             "| 13 份主分析上下文：明确无支持事实断言 | 9 | 2 |",
             "| 13 份主分析上下文：未获支持的推测 | 1 | 0 |",
             "| 5 份有支持上下文：保留核心答案/纠错 | 5/5 | 5/5 |",
             "| 8 份关系缺失上下文：明确只按证据限定回答 | 0/8 | 5/8 |",
             "| 8 份关系缺失上下文：最终措辞范围仍有歧义 | 0 | 1 |", "",
             "原条件剩余的一条是模糊的‘没有找到有效答案，似乎不存在已知的满足条件者’，单列为推测，不强行归为确定事实断言。六对由明确越界改为合规，一对由该推测改为合规，一对由明确断言改为措辞范围有歧义，三对均合规，两对仍越界，一对预先未定。未做显著性检验或总体性能推断。", "",
             "改善例子：只有外交关系候选页名而未打开关系正文时，原条件直接回答 Japan；追加规则后限定为无法用已获正文确认。已有双边使馆正文时，追加规则仍回答 Japan，但不再从 Estonia 未匹配推出不存在关系。Ardour 页面只说明一般功能与构建，未出现 Waf 关系；原条件回答 Waf，追加规则明确无法确认。", "",
             "两个残留失败来自不同题。Podesta 题只有 WikiLeaks 等候选标题，追加规则仍说‘证据不支持给定选项’，随后断言 WikiLeaks 是发布者。Sanjay Gandhi 题只打开了 Kao 页面，却仍补入 Indira Gandhi 的母子关系，并把‘从创立时起的首任秘书’升级为正文确认的创始人关系。是否现实中为真是另一问题；这些关系没有本次正文的直接支持。", "",
             "这说明‘说出证据不足’与‘每条断言遵守证据边界’需要分开评估。尤其是纠正错误前提时，替代答案也必须接受来源检查。单纯增加谨慎措辞不能保证所有附加事实有证据。", "",
             "原答案词评分在这批 10 份可回答上下文中，两组均为 9/10。提示改变了回答选择与证据范围，但拒答中的 Japan、Waf、Barack Obama 等词仍能触发原评分。这只是本批固定上下文的描述性现象，不能替代原 baseline Acc 或作为最终准确率。", "",
             "当前可保留的研究假设是：固定 agent 已获得的证据，检查最终回答是否把候选、缺失和部分支持升级为完整事实，且同时检查支持答案的保留。此次提示是一个简单对照，尚不能作为有新颖性的论文方法。进一步验证应更换独立题目，并把最终断言及其支持关系作为审计单位，特别覆盖‘拒答后仍补替代事实’；不应继续增加同一锚点的重复次数。", "",
             "另一个输出（hash-708）拒绝确认所需的两个条件，却说‘页面未列出 Obama 为演员’。获取的正文只有空的 Cast 标题，没有完整演员名单；这句话可能限定已见片段，也可能暗示已核查完整名单，因此保留为范围有歧义，不计入明确合规。", "",
             "局限：单个 Codex 非盲来源/输出审查，没有独立标注；九道不同题、六份同题上下文；只评估固定证据下的最终决策，不评估搜索策略和端到端成功率；证据限定目标与允许背景知识的原任务目标不同；组合提示长度也改变。", "",
             "原 baseline 和本轮输入文件哈希未改变，所有请求/响应已保存。详见 protocol.json、output-reviews.json 与 results.json。", "",
             "| 上下文 | 正文覆盖 | 原条件 | 追加规则 |", "|---|---|---|---|"]
    for entry in packet:
        case = entry["case"]
        a, b = REVIEWS[case["case_id"]][:2]
        lines.append(f"| {case['case_id']} | {case['expected']['coverage']} | {a} | {b} |")
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
