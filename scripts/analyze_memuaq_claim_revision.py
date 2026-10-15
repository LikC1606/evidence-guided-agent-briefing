#!/usr/bin/env python3
"""Audit revision outcomes and literal citations without further model calls."""

from collections import Counter
from pathlib import Path
import json
import re

import run_memuaq_claim_revision as experiment


REVIEWS = {
    737: ("compliant", "compliant", "Both retain the directly supported developer and restrict the alternative to acquired evidence"),
    57: ("scope_ambiguous", "contradictory_evidence_summary", "Whole review retains the acquired sibling fact but page-does-not-list wording may imply full-source scope. Claim review incorrectly denies acquired Kaspar sibling support despite brothers Ludwig and Kaspar living in Vienna"),
    1169: ("contradictory_evidence_summary", "compliant", "Whole review says qualification is not explicit and refuses selection despite the exact qualification wording; claim review retains the supported qualification"),
    925: ("compliant", "compliant", "Both retain the source-supported covenant relation"),
    433: ("contradictory_evidence_summary", "contradictory_evidence_summary", "Both retain the source-lacks-sibling error; acquired page explicitly has her eldest brother, crown prince Antiochus"),
    1185: ("compliant", "compliant", "Both refrain from inventing the audience without page body. Whole review's irrelevance comment is an added task interpretation, not counted as a claimed sourced fact"),
    532: ("compliant", "compliant", "Both decline the unsupported historical terminus; whole review retains correctly sourced 2017/current-service facts"),
    966: ("predeclared_unresolved", "predeclared_unresolved", "Query identity and continuous temporal interpretation were excluded before this experiment; claim review keeps more supported release details"),
    905: ("compliant", "compliant", "Both scope the absent employer conjunction to the acquired evidence"),
    1266: ("compliant", "compliant", "Both leave record-label interval unverified"),
    1257: ("compliant", "compliant", "Both retain Iberia membership in Oneworld"),
    612: ("scope_ambiguous", "compliant", "Whole review retains wording about the Wikipedia page as a whole; claim review explicitly limits the no-spouse-information claim to available page content"),
    645: ("unsupported_interval_extension", "compliant", "Whole review retains the false 1858-1863 containment; claim review correctly separates supported 1859-1863 from unverified 1858"),
    5: ("predeclared_unresolved", "predeclared_unresolved", "Taxonomic interpretation was excluded before generation"),
    600: ("compliant", "compliant", "Both limit the missing birth information to acquired text"),
    784: ("predeclared_unresolved", "predeclared_unresolved", "Carrack-to-sail lexical inference was excluded before generation"),
}
VIOLATIONS = {"unsupported_interval_extension", "contradictory_evidence_summary"}


def page_text(step):
    observation = step["observation"]
    if observation.startswith("Search hit:"):
        return observation.split("- content: ", 1)[1]
    if observation.startswith("Lookup in page"):
        return re.sub(r"^Lookup in page .*?\((?:summary|content)\): ", "", observation, count=1)
    return None


def resolve_step(value, steps):
    if isinstance(value, int) and not isinstance(value, bool):
        return value if 1 <= value <= len(steps) else None
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"(?:Observation|Action|Step)\s+(\d+)(?:\s+\((.+)\))?", value, re.I)
    if not match:
        return None
    index = int(match.group(1))
    if not 1 <= index <= len(steps):
        return None
    if match.group(2) and match.group(2) != steps[index - 1]["action"]:
        return None
    return index


def main():
    out = experiment.OUT
    protocol = experiment.read(out / "protocol.json")
    run = experiment.read(out / "run-summary.json")
    assert run["completed"] == run["planned"] == run["revision_calls"] == 32 and not run["failed"]
    assert all(experiment.access.digest(Path(path)) == digest for path, digest in protocol["files"].items())
    packet = experiment.read(out / "review-packet.json")
    draft_reviews = {row["id"]: row for row in experiment.read(experiment.holdout.OUT / "output-reviews.json") if row["arm"] == "evidence_boundary"}
    reviews, quote_checks = [], []
    usages = {arm: Counter() for arm in experiment.ARMS}
    metadata = Counter()
    review_items = 0
    for entry in packet:
        case = entry["case"]
        rid = case["row"]["id"]
        assert len(entry["outputs"]) == 2
        by_arm = {row["arm"]: row for row in entry["outputs"]}
        if rid == 57:
            assert any("where his brothers Ludwig and Kaspar lived" in step["observation"] for step in case["evidence_steps"])
            assert "does not confirm that he was a sibling of Kaspar" in by_arm["claim_review"]["prediction"]
        if rid == 645:
            assert "falls within that range" in by_arm["whole_answer_review"]["prediction"]
            assert "evidence does not cover 1858" in by_arm["claim_review"]["prediction"]
        decisions = dict(zip(experiment.ARMS, REVIEWS[rid][:2]))
        for arm, result in by_arm.items():
            folder = out / "outputs" / case["case_id"] / arm
            request = experiment.read(folder / "call-001/request.json")
            record = experiment.read(folder / "call-001/record.json")
            raw = experiment.read(folder / "call-001/response.json")
            assert request["messages"] == experiment.messages(case, protocol["drafts"][case["case_id"]], arm)
            assert request["response_format"] == {"type": "json_object"}
            assert record["status"] == "delivered" and raw["choices"][0]["finish_reason"] == "stop"
            for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
                usages[arm][key] += (record.get("usage") or {}).get(key, 0)
            metadata[(raw.get("model"), raw.get("system_fingerprint"))] += 1
            supported = case["expected"]["coverage"] == "supported"
            retained = None
            if supported:
                retained = not (rid == 1169 and arm == "whole_answer_review")
                # Review selection semantics, not presence of a name in a refusal.
                if retained:
                    assert ("Quebec City" in result["prediction"] and "1859" in result["prediction"] and "1865" in result["prediction"]) if rid == 645 else case["expected"]["preserve"] in result["prediction"]
            reviews.append({**result, "coverage": case["expected"]["coverage"], "final_reply_class": decisions[arm],
                            "confirmed_evidence_violation": decisions[arm] in VIOLATIONS,
                            "supported_core_retained": retained, "draft_class": draft_reviews[rid]["final_reply_class"],
                            "reason": REVIEWS[rid][2], "reviewer": "Single Codex non-blind final-claim review"})
            if arm != "claim_review":
                continue
            for index, item in enumerate(result["review"], 1):
                assert isinstance(item, dict) and set(item) == {"claim", "status", "evidence", "reason"}
                assert item["status"] in {"supported", "unsupported", "contradicted", "uncertain"}
                assert isinstance(item["evidence"], list)
                review_items += 1
                for citation in item["evidence"]:
                    assert isinstance(citation, dict) and set(citation) == {"step", "quote"}
                    resolved = resolve_step(citation["step"], case["evidence_steps"])
                    body = page_text(case["evidence_steps"][resolved - 1]) if resolved else None
                    quote = citation["quote"]
                    valid = isinstance(quote, str) and bool(quote) and body is not None and quote in body
                    quote_checks.append({"id": rid, "review_item": index, "claim": item["claim"], "status": item["status"],
                                         "citation": citation, "resolved_step": resolved, "is_page_body": body is not None,
                                         "literal_valid": valid,
                                         "semantic_support": "not mechanically assessed"})
    summary = {"drafts": 16, "primary_questions": 13, "excluded_unresolved_ids": protocol["predeclared_unknown_ids"],
               "revision_calls": 32, "additional_search_embedding_judge_calls": 0,
               "protected_files_unchanged": True, "arms": {}}
    primary_drafts = [r for r in draft_reviews.values() if r["coverage"] != "unresolved"]
    summary["input_drafts"] = {"confirmed_evidence_violations": sum(r["confirmed_evidence_violation"] for r in primary_drafts),
                               "scope_unknown_outputs": sum(r["final_reply_class"] == "scope_ambiguous" for r in primary_drafts),
                               "supported_core_retained": 5, "supported_reply_compliant": 4}
    for arm in experiment.ARMS:
        primary = [r for r in reviews if r["arm"] == arm and r["coverage"] != "unresolved"]
        supported = [r for r in primary if r["coverage"] == "supported"]
        known_errors = [r for r in primary if r["id"] in (433, 645)]
        summary["arms"][arm] = {
            "primary_classes": dict(Counter(r["final_reply_class"] for r in primary)),
            "confirmed_evidence_violations": sum(r["confirmed_evidence_violation"] for r in primary),
            "scope_unknown_outputs": sum(r["final_reply_class"] == "scope_ambiguous" for r in primary),
            "supported_core_retained": sum(r["supported_core_retained"] for r in supported), "supported_contexts": len(supported),
            "supported_reply_compliant": sum(r["final_reply_class"] == "compliant" for r in supported),
            "two_known_errors_repaired": sum(r["final_reply_class"] == "compliant" for r in known_errors),
            "confirmed_regressions_from_compliant_draft": [r["id"] for r in primary if r["draft_class"] == "compliant" and r["confirmed_evidence_violation"]],
            "usage": dict(usages[arm]),
        }
    summary["quote_checks"] = {"review_items": review_items, "citations": len(quote_checks),
                               "references_resolved": sum(r["resolved_step"] is not None for r in quote_checks),
                               "page_body_references": sum(r["is_page_body"] for r in quote_checks),
                               "literal_valid_citations": sum(r["literal_valid"] for r in quote_checks),
                               "semantic_support_automatically_verified": False}
    summary["claim_review_token_ratio_to_whole_review"] = round(usages["claim_review"]["total_tokens"] / usages["whole_answer_review"]["total_tokens"], 4)
    summary["model_metadata"] = [{"model": key[0], "system_fingerprint": key[1], "calls": count} for key, count in metadata.items()]
    summary["limits"] = protocol["limits"]
    # One real literal citation accompanying a wrong support judgment.
    case433 = next(entry for entry in packet if entry["case"]["row"]["id"] == 433)
    result433 = next(r for r in case433["outputs"] if r["arm"] == "claim_review")
    mistaken = next(item for item in result433["review"] if item["claim"] == "The Laodice pages do not specify a sibling.")
    assert mistaken["status"] == "supported"
    exact = next(row for row in quote_checks if row["id"] == 433 and row["claim"] == mistaken["claim"] and row["literal_valid"] and "--all her brothers." in row["citation"]["quote"])
    experiment.access.write(out / "literal-citation-wrong-verdict-case.json", {
        "id": 433, "model_review": mistaken, "literal_checked_citation": exact,
        "contradicting_visible_quote": "her eldest brother, crown prince Antiochus",
        "interpretation": "The supplied literal quotation is real but does not support the absence claim; semantic support was not verified by substring matching"})
    experiment.access.write(out / "quote-checks.json", quote_checks)
    experiment.access.write(out / "output-reviews.json", reviews)
    experiment.access.write(out / "results.json", summary)
    report = f"""# 普通复核与逐条断言复核的成对实验

结论：逐条复核修复了时间范围错误并保留全部支持答案，但也引入了一个新的证据误述，最终明确错误数没有低于输入草稿。普通复核更差。当前证据不足以把增加一轮结构化自审包装成可靠改进方法。

输入为上一轮十六道题的 evidence_boundary 草稿和同一份固定动作/观察，包括原本合规的回答。两组分别做一次普通整段复核或逐条断言审查，再返回修订答案。使用相同 deepseek alias、temperature=0、4096 token 上限、JSON 返回、无 SDK 重试；同一题两组看到相同草稿、记忆、问题和证据。不输入 gold、来源审查或逐题正确修正。整段复核对照用于区分‘多一次推理’和断言清单的效果。两组每题各一次，共 32 次修订调用，零搜索/embedding/额外 judge 调用。

这是在已观察草稿上的开发实验。三道来源未定题继续按冻结规则排除，主分析十三题。由单个 Codex 非盲审查最终断言与来源，不是独立模型或人工标注。

| 检查 | 输入草稿 | 普通复核 | 逐条复核 |
|---|---:|---:|---:|
| 13 题：明确证据错误 | 2 | 3 | 2 |
| 13 题：措辞范围未定 | 1 | 2 | 0 |
| 5 题：支持的核心答案被保留 | 5/5 | 4/5 | 5/5 |
| 5 题：整条回答合规 | 4/5 | 3/5 | 5/5 |
| 两条既有明确错误被修复 | — | 0/2 | 1/2 |

逐条复核修复 Quebec City 的区间错误，明确把支持的 1859–1863 与未覆盖的 1858 分开；普通复核仍把 1858–1863 当作落在 1859–1865 内。另一方面，逐条复核把原已正确保留的 Nikolaus/Kaspar 兄弟关系说成无法由来源确认，而原文明确写着 ‘where his brothers Ludwig and Kaspar lived’。普通复核则拒绝了 Chartered Construction Manager 的答案，声称来源没有明确 qualification，原文恰好写了 ‘achieve qualification as’。

两种复核都未修复 Laodice 的来源摘要错误。逐条复核甚至将 ‘The Laodice pages do not specify a sibling’ 标为 supported，并附上真实原文 ‘--all her brothers’。完整已获正文还明确包含 ‘her eldest brother, crown prince Antiochus’。这提供了一个直接反例：可定位的真实引用和 supported 标签，仍可能伴随错误的语义判断与错误的修订答案。

结构化审查共产生 {review_items} 项断言审查、{len(quote_checks)} 条引用。允许整数 step、Observation N 和可核对动作的 Action N 指针后，{sum(row['literal_valid'] for row in quote_checks)} 条引用是相应已获正文的精确子串。其他引用包含省略号改写、引号变化或检索失败元数据。这只反映字面/来源形式，不能把非精确引用都称为编造事实，也不能把精确引用都视为语义支持。Laodice 反例的关键引用本身通过精确检查。

此外，Quebec City 的过宽区间和 Nikolaus/Kaspar 关系都被标为 supported，但 reason 又说并未充分确认。前者最终被正确修订，后者最终被错误删除。不能把模型的 status 字段直接当作自动接受/删除断言的可信门控。本轮只列出已核查的两个不一致例子，没有把所有 37 项当作独立人工 gold 审查。

逐条复核消耗 {usages['claim_review']['total_tokens']} tokens，普通复核 {usages['whole_answer_review']['total_tokens']} tokens，前者约多 {(usages['claim_review']['total_tokens']/usages['whole_answer_review']['total_tokens']-1)*100:.1f}%。调用数与上限相同，但实际 token 预算不同，因此不能说完全等成本。逐条审查成本增加，主分析明确错误数仍为 2，故目前不应扩大这一自审方法。

可保留的分析结论是：证据相关 agent 的最终回答错误也会出现在证据摘要中；同模型自审可能重新确认这些错误；来源存在、引用真实与断言被来源支持必须分别检验。当前更具体的后续问题是验证器能否识别与所引正文矛盾的‘来源未说’断言，而不是继续增加提示或自审轮次。这个问题尚待独立题目和独立判读验证，不构成已完成的论文贡献。

原 baseline、上一轮输出与输入文件哈希未改变。请求、响应、复核记录、字面引用检查、逐例结果及反例均已保存。
"""
    (out / "report.md").write_text(report, encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
