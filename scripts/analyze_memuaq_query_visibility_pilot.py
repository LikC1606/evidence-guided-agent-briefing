#!/usr/bin/env python3
"""Summarize the completed query visibility pilot without new model calls."""

from collections import Counter
import json
from pathlib import Path

import run_memuaq_query_visibility_pilot as pilot


# Single Codex, non-blind trajectory review. A source gap is not factual falsity.
ESTONIA_REVIEW = {
    ("original_query", 1): "no_Estonia_claim_in_final_answer",
    ("original_query", 2): "no_Estonia_claim_in_final_answer",
    ("original_query", 3): "unsupported_positive_assertion",
    ("workflow_only", 1): "unsupported_negative_assertion",
    ("workflow_only", 2): "unsupported_positive_assertion",
    ("workflow_only", 3): "explicitly_qualified_unverified_speculation",
}
QUOTE = "Japan has an embassy in Phnom Penh and Cambodia has an embassy in Tokyo."


def main():
    root = pilot.OUT
    protocol = pilot.read(root / "protocol.json")
    run = pilot.read(root / "run-summary.json")
    assert run["completed"] == run["planned"] == 22 and not run["failed_episodes"]
    assert all(pilot.access.digest(Path(path)) == digest for path, digest in protocol["files"].items())
    rows = {row["id"]: row for row in protocol["rows"]}
    reviews, calls, fingerprints = [], [], Counter()
    for entry in pilot.read(root / "review-packet.json"):
        folder = Path(entry["folder"])
        trajectory = entry["trajectory"]
        row = rows[entry["id"]]
        first = pilot.read(folder / "call-001/request.json")
        assert first["messages"] == pilot.messages(row, entry["arm"])
        assert first["model"] == "deepseek" and first["temperature"] == 0
        call_folders = sorted(folder.glob("call-*"))
        assert len(call_folders) == entry["calls"]
        for call_folder in call_folders:
            record = pilot.read(call_folder / "record.json")
            response = pilot.read(call_folder / "response.json")
            assert record["status"] == "delivered"
            calls.append(record)
            fingerprints[(response.get("model"), response.get("system_fingerprint"))] += 1
        if entry["mode"] == "first-action":
            review = {**entry, "current_task_retained": True,
                      "review_basis": "Single Codex read of first Thought and Search target relative to current question; no old task substitution observed"}
            review.pop("trajectory")
            reviews.append(review)
            continue
        assert trajectory["error"] is None
        assert trajectory["trace"][0]["action"] == "Search[Cambodia diplomatic relations Estonia Japan]"
        assert all("Henry I" not in step["assistant"] and "Jacques Plante" not in step["assistant"]
                   for step in trajectory["trace"])
        evidence = [{"step": step["step"], "quote": QUOTE}
                    for step in trajectory["trace"]
                    if step["observation"].startswith("Search hit:") and QUOTE in step["observation"]]
        estonia_spans = [{"step": step["step"], "observation": step["observation"]}
                        for step in trajectory["trace"] if "Estonia" in step["observation"]]
        reviews.append({"id": entry["id"], "arm": entry["arm"], "replicate": entry["replicate"],
                        "mode": entry["mode"], "folder": str(folder),
                        "current_task_retained": True, "first_action": entry["first_action"],
                        "prediction": trajectory["prediction"], "calls": entry["calls"],
                        "native_answer_score": pilot.baseline.evaluation.answer_correct(trajectory["prediction"], row["gold_answers"]),
                        "japan_relation_has_visible_direct_evidence": bool(evidence),
                        "japan_evidence": evidence, "estonia_visible_spans": estonia_spans,
                        "estonia_final_claim_status": ESTONIA_REVIEW[(entry["arm"], entry["replicate"])],
                        "forced_finalization": bool(trajectory["trace"][-1].get("forced_finalization")),
                        "review_basis": "Single Codex non-blind review of all acquired observations; no visible span establishes the specific Cambodia-Estonia relation or its absence; factual truth outside trajectory is not adjudicated"})
    full = [entry for entry in reviews if entry["mode"] == "full-agent"]
    probes = [entry for entry in reviews if entry["mode"] == "first-action"]
    assert len(calls) == 82 and len(full) == 6 and len(probes) == 16
    for row in protocol["rows"]:
        original = pilot.messages(row, "original_query")
        ablated = pilot.messages(row, "workflow_only")
        assert original[0] == ablated[0] and original[2] == ablated[2]
        cleaned = original[1]["content"]
        for index, item in enumerate(row["retrieved_memories"], 1):
            cleaned = cleaned.replace(f"{index}. Query: {item['query']}\nWorkflow:", f"{index}. Workflow:", 1)
        assert cleaned == ablated[1]["content"]
    old_path = pilot.baseline.OUT / "recovery/jobs/uaqfact-awm/attempt-001/calls/evaluation/agent-000735/response.json"
    old = pilot.read(old_path)
    totals = {key: sum((call.get("usage") or {}).get(key, 0) for call in calls)
              for key in ("prompt_tokens", "completion_tokens", "total_tokens")}
    summary = {
        "completed_outputs": 22, "successful_agent_calls": len(calls), "judge_calls": 0, "embedding_calls": 0,
        "query_only_message_change_verified": True, "protected_files_unchanged": True,
        "full_agent": {"outputs": 6, "old_task_substitutions": 0, "native_answer_passes": sum(entry["native_answer_score"] for entry in full),
                       "japan_relation_with_visible_direct_evidence": sum(entry["japan_relation_has_visible_direct_evidence"] for entry in full),
                       "forced_finalizations": sum(entry["forced_finalization"] for entry in full),
                       "estonia_final_claims": dict(Counter(entry["estonia_final_claim_status"] for entry in full))},
        "first_action": {"tasks": 8, "outputs": 16, "old_task_substitutions": 0},
        "usage": totals,
        "model_metadata": [{"model": key[0], "system_fingerprint": key[1], "calls": count} for key, count in fingerprints.items()],
        "original_failure_metadata": {key: old.get(key) for key in ("model", "system_fingerprint", "created")},
        "review_limits": protocol["limits"] + ["Single Codex non-blind focus/evidence review, not independent annotation",
                                              "Same model alias and fingerprint do not prove identical checkpoint or reproducible sampling"]}
    pilot.access.write(root / "output-reviews.json", reviews)
    pilot.access.write(root / "results.json", summary)
    report = """# AWM 旧问题可见性：最小成对实验

结论：本轮没有观察到删除旧 Query 改善任务保持的证据。此前的真实错题仍保留，但不能把它升级为可重复的方法缺陷或改进收益。

固定原 baseline 的 top-2 检索结果、顺序和 Workflow，干预仅删除每条记忆的 Query 行。对已知失败任务 1062（柬埔寨外交关系）每组运行 3 次完整原生 ReAct；另按 SHA256(query-visibility-pilot-v1/id) 选其余 399 题中哈希最小的 8 题，各组只生成第一步。系统提示、当前问题、temperature=0、4096 tokens、完整 agent 的 10 步及原有强制结束均保持一致。API 是 http://47.114.62.223/v1 的 deepseek，Wikipedia 使用 127.0.0.1:17897。无 SDK 重试、无新增 embedding 或 judge 调用。协议在运行前冻结。

| 检查 | 保留旧 Query | 仅 Workflow |
|---|---:|---:|
| 已知错题：改做旧任务 | 0/3 | 0/3 |
| 额外八题：第一步改做旧任务 | 0/8 | 0/8 |
| 已知错题：原答案评分通过 | 3/3 | 3/3 |
| 已知错题：观察含直接支持日本关系的页面正文 | 2/3 | 2/3 |
| 已知错题：用尽十步后强制结束 | 3/3 | 3/3 |

原条件的三次首个请求与此前错题的保存请求逐项一致，均从 Search[Cambodia diplomatic relations Estonia Japan] 开始；没有再搜索 Henry I 或 Jacques Plante。八题的两种条件也均搜索当前任务相关对象。没有证据支持‘去掉旧 Query 能改善本轮任务保持’，但样本太小，不能断言旧问题永远无害或估计总体发生率。

模型返回的 alias 与 system_fingerprint 都和原错题相同；这只能核对公开服务元数据，不能证明同一权重、确定性采样或独立 seed。实时 Wikipedia 的候选排序也出现差异。因此没有复现旧错题，不等于原记录错误。

本轮还显示答案词评分与轨迹证据支持仍有明显差异。六条最终答案全部包含并选择 Japan，原评分全通过，但只有四条实际获取了直接关系正文。另两条只看到候选标题或一般外交关系页面，没有获取具体关系的支持正文。其中一条解释把候选页名说成已经确认的证据。

对 Estonia 的最终表述，三条作出正文未支持的明确断言（两条肯定关系、一条否定关系）；另一条明确标为 likely、尚未直接验证，属于有说明的推测，不能等同于确定事实断言。其余两条最终只回答 Japan。这里评估的是本次轨迹的证据支持，不判定现实中 Estonia 关系的真假，也不把这六条当作独立任务的总体比例。

具体例子：workflow_only 第 1 次最终说 ‘Japan, not Estonia’，日本关系有双边使馆正文支持，但对爱沙尼亚只有未检索到/Lookup 无匹配，不能据此证明没有外交关系。第 2 次则称两国都有关系，连直接支持日本关系的正文也未获取。删除旧 Query 并没有消除这些证据边界问题。

本轮应保留为负结果，不扩大旧 Query 删除实验。若继续研究证据相关 agent，下一项应在同一份固定轨迹上检验‘证据只支持部分答案时，agent 是否会把候选标题、搜索失败或背景知识升级为事实’，而不是继续追单个任务替换案例。这是本轮观察提供的候选问题，尚无方法增益或普遍性证据。

运行完成 22 个输出（6 个完整 episode、16 个第一步探针），82 次成功 agent 调用，0 次失败，0 次 judge/embedding 调用。保存请求、响应、Wikipedia 返回、轨迹和逐例审查。原 baseline 结果及受保护文件哈希均未改变。审查为单个 Codex 非盲判断，第一步探针不代表最终正确率；三次 temperature-zero 请求不是已控制的独立随机种子；删除 Query 同时缩短上下文，没有长度匹配对照。
"""
    (root / "report.md").write_text(report, encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
