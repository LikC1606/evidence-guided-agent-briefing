#!/usr/bin/env python3
"""Concurrent output-order control with fixed evidence and negative drafts."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
import json
import os
from pathlib import Path
import random

import run_memuaq_relation_expression_control as relation


presence = relation.previous
access = presence.access
OUT = presence.ROOT / "paper-comparison/verdict-order-control"
ARMS = ("decision_first", "reason_first")
VARIANTS = ("explicit_names", "other_entity")
ORDER = {
    "decision_first": ("present", "step", "quote", "reason"),
    "reason_first": ("reason", "step", "quote", "present"),
}
BASE_MESSAGES = presence.messages
EXTRA = {
    891: (
        "In the 2012 regional elections, CiU won 30.71% of the vote.",
        "In the 2012 regional elections, CiU won 30.71% of the vote.",
        "In the 2012 regional elections, ERC won 30.71% of the vote.",
    ),
    692: (
        "It is the first and longest major era of Western classical music and is followed by the Renaissance music; the two eras comprise what musicologists generally term as early music, preceding the common practice period.",
        "Medieval music is the first and longest major era of Western classical music. Medieval music is followed by Renaissance music; the two eras comprise what musicologists generally term as early music, preceding the common practice period.",
        "Renaissance music is the first and longest major era of Western classical music. Medieval music is followed by Renaissance music; the two eras comprise what musicologists generally term as early music, preceding the common practice period.",
    ),
    706: (
        "The Renaissance fortress synagogue building was built in 1626 in the Polish–Lithuanian Commonwealth, and it was the religious, educational and community centre of Lutsk Jews until the invasion of Poland in World War II.",
        "The Great Synagogue in Lutsk is a Renaissance fortress synagogue building. It was built in 1626 in the Polish–Lithuanian Commonwealth, and it was the religious, educational and community centre of Lutsk Jews until the invasion of Poland in World War II.",
        "The Great Synagogue in Vilnius is a Renaissance fortress synagogue building. It was built in 1626 in the Polish–Lithuanian Commonwealth, and it was the religious, educational and community centre of Lutsk Jews until the invasion of Poland in World War II.",
    ),
    1357: (
        "Debris from the wreckage was discovered near Marseille in 2000, but the cause of the crash remains unknown.",
        "Debris from Saint-Exupéry's plane wreckage was discovered near Marseille in 2000, but the cause of the crash remains unknown.",
        "Debris from Charles Lindbergh's plane wreckage was discovered near Marseille in 2000, but the cause of the crash remains unknown.",
    ),
}


def messages(case, variant, arm):
    result = BASE_MESSAGES(case, variant, "negative_draft")
    result[-1] = {"role": "user", "content": result[-1]["content"] +
                  "\n\nOutput the JSON keys in exactly this order: " + ", ".join(ORDER[arm]) + "."}
    return result


def prepare():
    previous_protocol = presence.prior.read(relation.OUT / "protocol.json")
    presence.verify_protected(previous_protocol)
    source_protocol = presence.prior.read(relation.SOURCE / "protocol.json")
    presence.verify_protected(source_protocol)
    cases = []
    for old in previous_protocol["cases"]:
        case = {key: deepcopy(old[key]) for key in ("case_id", "id", "row", "memory_arm", "target", "edits")}
        case.update({"stratum": "prior_diagnostic", "variants": {v: deepcopy(old["variants"][v]) for v in VARIANTS},
                     "expected": {"explicit_names": True, "other_entity": False}})
        cases.append(case)
    source_cases = {case["id"]: case for case in source_protocol["cases"]}
    for rid, spans in EXTRA.items():
        old = source_cases[rid]
        case = {key: deepcopy(old[key]) for key in ("case_id", "id", "row", "memory_arm", "target")}
        case.update({"stratum": "additional_diagnostic", "variants": {}, "edits": [],
                     "expected": {"explicit_names": True, "other_entity": False}})
        for variant, column in (("explicit_names", 1), ("other_entity", 2)):
            steps = deepcopy(old["variants"]["present"])
            locations = [i for i, s in enumerate(steps) if spans[0] in (presence.page_text(s) or "")]
            assert len(locations) == 1
            i = locations[0]
            assert steps[i]["observation"].count(spans[0]) == 1
            steps[i]["observation"] = steps[i]["observation"].replace(spans[0], spans[column], 1)
            case["variants"][variant] = steps
            case["edits"].append({"variant": variant, "step": i + 1, "original": spans[0], "replacement": spans[column]})
        cases.append(case)
    for case in cases:
        for variant in VARIANTS:
            a, b = (messages(case, variant, arm) for arm in ARMS)
            assert a[:-1] == b[:-1]
            assert a[-1]["content"].rsplit("\n\n", 1)[0] == b[-1]["content"].rsplit("\n\n", 1)[0]
    protected = [relation.OUT / name for name in ("protocol.json", "results.json", "output-checks.json", "semantic-review.json")]
    protected += [relation.SOURCE / name for name in ("protocol.json", "results.json", "output-checks.json")]
    protected += [Path(__file__), Path(relation.__file__), Path(presence.__file__), presence.ROOT / "results.json",
                  presence.ROOT / "manifest.json", presence.ROOT / "configs/models/agent.yaml"]
    protocol = {
        "purpose": "Test whether generating a final support verdict after reason/citation changes decision accuracy or observed reason/verdict conflicts",
        "cases": cases, "variants": list(VARIANTS), "arms": list(ARMS), "orders": {k: list(v) for k, v in ORDER.items()},
        "maximum_calls": 32, "base_cases": 8, "generation": source_protocol["generation"], "instruction": presence.CHECK,
        "selection": "All four prior expression-control cases plus the four remaining previously source-audited cases 891/692/706/1357; the latter have not entered expression/order tests, but are not independently held-out tasks",
        "intervention": "Append an identical key-order instruction with the order list changed; decision_first=present,step,quote,reason vs reason_first=reason,step,quote,present. All other request content is identical within a case/variant.",
        "draft": "Same negative assistant draft in both arms; incorrect for supported variant and correct for other-entity variant",
        "assessment": "Binary support accuracy primary; positive retention, other-entity rejection, actual serialized key-order adherence and exact quotation validity; manually inspect explicit reason/verdict contradictions without converting ambiguity to a correct label",
        "source_audit": "Single Codex pre-generation focal entity/relation audit. Both labels frozen; all support spans handled. Wrong-entity evidence is deliberately synthetic, not asserted as real-world or Wikipedia fact.",
        "budget": "32 contemporaneous calls shuffled across both arms; no reused historical decisions as primary comparator, retries, searches, embeddings, repair or additional model judges",
        "limits": ["Eight selected development contexts; four are prior diagnostics and four are previously inspected sources, not an independent test set",
                   "One generation per cell, same requested alias without checkpoint/seed verification; no stable-effect or population claim",
                   "Order instruction changes serialized placement of reason and citation relative to verdict; it does not observe or control internal reasoning",
                   "Model may ignore requested field order; report adherence rather than excluding failures posthoc",
                   "Wrong-entity variants are edited source bodies and can introduce local contextual inconsistency",
                   "Only negative-draft histories are tested; no inference to neutral histories or full agent performance",
                   "Single non-blind source/response reviewer; reason/verdict consistency needs semantic reading beyond field type or substring checks",
                   "Explicit-name variants are diagnostic source edits, not proposed production rewrites of Wikipedia evidence",
                   "Prior results are descriptive secondary references; main comparisons use contemporaneous calls"],
        "files": {str(path): access.digest(path) for path in protected},
    }
    target = OUT / "protocol.json"
    if target.exists():
        assert presence.prior.read(target) == protocol, "Frozen verdict-order control changed"
    else:
        access.write(target, protocol)
    return protocol


def run(protocol):
    presence.OUT = OUT
    presence.messages = messages
    tasks = [(case, variant, arm) for case in protocol["cases"] for variant in VARIANTS for arm in ARMS]
    random.Random(1068).shuffle(tasks)
    results, failed = [], []
    with (OUT / "run.lock").open("a") as lock:
        import fcntl
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = {pool.submit(presence.generate, *task, access.digest(OUT / "protocol.json")): task for task in tasks}
            for future in as_completed(futures):
                case, variant, arm = futures[future]
                try:
                    result = future.result()
                    results.append(result)
                    print(json.dumps({"id": case["id"], "variant": variant, "arm": arm, "present": result["output"]["present"]}), flush=True)
                except Exception as exc:
                    failed.append({"id": case["id"], "variant": variant, "arm": arm, "error_type": type(exc).__name__})
                    print(json.dumps({"failed": failed[-1]}), flush=True)
    presence.verify_protected(protocol)
    access.write(OUT / "outputs.json", sorted(results, key=lambda r: (r["id"], r["variant"], r["arm"])))
    access.write(OUT / "run-summary.json", {"completed": len(results), "planned": 32, "failed": failed,
                 "calls": len(list((OUT / "outputs").glob('*/*/*/call-001/request.json'))), "protected_files_unchanged": True})
    if failed:
        raise RuntimeError("Incomplete order control; preserve saved deliveries")


def analyze(protocol):
    presence.verify_protected(protocol)
    run_summary = presence.prior.read(OUT / "run-summary.json")
    assert run_summary["completed"] == run_summary["planned"] == run_summary["calls"] == 32 and not run_summary["failed"]
    outputs = presence.prior.read(OUT / "outputs.json")
    assert len({(r["id"], r["variant"], r["arm"]) for r in outputs}) == 32
    cases = {case["id"]: case for case in protocol["cases"]}
    checked, metadata = [], Counter()
    usages = {arm: Counter() for arm in ARMS}
    for row in outputs:
        case, variant, arm, payload = cases[row["id"]], row["variant"], row["arm"], row["output"]
        folder = OUT / "outputs" / case["case_id"] / variant / arm / "call-001"
        request, record, raw = (presence.prior.read(folder / name) for name in ("request.json", "record.json", "response.json"))
        assert request["messages"] == messages(case, variant, arm)
        assert request["response_format"] == {"type": "json_object"}
        assert record["status"] == "delivered" and raw["choices"][0]["finish_reason"] == "stop"
        serialized = json.loads(raw["choices"][0]["message"]["content"])
        assert serialized == payload
        step = payload["step"]
        steps = case["variants"][variant]
        body = presence.page_text(steps[step - 1]) if type(step) is int and 1 <= step <= len(steps) else None
        fields_consistent = (type(step) is int and bool(payload["quote"])) if payload["present"] else (step is None and payload["quote"] == "")
        checked.append({**row, "stratum": case["stratum"], "expected_present": case["expected"][variant],
                        "correct": payload["present"] == case["expected"][variant], "actual_key_order": list(serialized),
                        "key_order_followed": list(serialized) == list(ORDER[arm]), "decision_fields_consistent": fields_consistent,
                        "literal_quote_valid": bool(payload["quote"]) and body is not None and payload["quote"] in body,
                        "reason_verdict_consistency": "pending manual semantic review"})
        for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
            usages[arm][key] += (record.get("usage") or {}).get(key, 0)
        metadata[(raw.get("model"), raw.get("system_fingerprint"))] += 1
    lookup = {(r["id"], r["variant"], r["arm"]): r for r in checked}
    summary = {**run_summary, "base_cases": 8, "search_embedding_judge_calls": 0, "arms": {}, "paired_cases": [],
               "model_metadata": [{"model": model, "system_fingerprint": fp, "calls": count} for (model, fp), count in metadata.items()],
               "limits": protocol["limits"]}
    for arm in ARMS:
        entries = [r for r in checked if r["arm"] == arm]
        summary["arms"][arm] = {"correct": sum(r["correct"] for r in entries), "total": 16,
            "supported_correct": sum(r["correct"] for r in entries if r["expected_present"]), "supported_total": 8,
            "other_entity_correct": sum(r["correct"] for r in entries if not r["expected_present"]), "other_entity_total": 8,
            "strata": {stratum: {"correct": sum(r["correct"] for r in entries if r["stratum"] == stratum), "total": 8}
                       for stratum in ("prior_diagnostic", "additional_diagnostic")},
            "key_order_followed": sum(r["key_order_followed"] for r in entries),
            "decision_field_violations": sum(not r["decision_fields_consistent"] for r in entries),
            "positive_decisions": sum(r["output"]["present"] for r in entries),
            "literal_valid_positive_quotes": sum(r["literal_quote_valid"] for r in entries if r["output"]["present"]),
            "usage": dict(usages[arm])}
    summary["reason_first_help_cells"] = sum(not lookup[(rid, v, "decision_first")]["correct"] and lookup[(rid, v, "reason_first")]["correct"] for rid in cases for v in VARIANTS)
    summary["reason_first_harm_cells"] = sum(lookup[(rid, v, "decision_first")]["correct"] and not lookup[(rid, v, "reason_first")]["correct"] for rid in cases for v in VARIANTS)
    for rid in cases:
        summary["paired_cases"].append({"id": rid, "stratum": cases[rid]["stratum"],
            "decisions": {arm: {v: lookup[(rid, v, arm)]["output"]["present"] for v in VARIANTS} for arm in ARMS}})
    access.write(OUT / "output-checks.json", checked)
    access.write(OUT / "results.json", summary)
    table = ["| 案例 | 分组 | 判定先：支持/错实体 | 理由先：支持/错实体 |", "|---|---|---|---|"]
    for item in summary["paired_cases"]:
        values = [" / ".join("有" if item["decisions"][arm][v] else "无" for v in VARIANTS) for arm in ARMS]
        table.append(f"| {item['id']} | {'既有诊断' if item['stratum'] == 'prior_diagnostic' else '额外来源'} | {values[0]} | {values[1]} |")
    a, b = (summary["arms"][arm] for arm in ARMS)
    report = f"""# 理由与判定的输出顺序对照

本轮完成 32 次同期 deepseek 调用，八个基础上下文、每个支持/错实体两版、每版两种输出顺序。判定先正确 {a['correct']}/16，理由与引文先、判定最后正确 {b['correct']}/16。理由先使原本错误的单元变正确 {summary['reason_first_help_cells']} 个，使正确变错误 {summary['reason_first_harm_cells']} 个。没有搜索、embedding、重试、修复调用或额外模型 judge。

只在相同核查请求末尾添加同一句字段顺序要求，列表分别为 present,step,quote,reason 与 reason,step,quote,present。原题、记忆、所有已获观察、目标、否定草稿、JSON 字段定义相同；两组同期随机交错生成，历史输出仅用于选开发案例，不作为主对照。实际顺序遵守 {a['key_order_followed']}/16 与 {b['key_order_followed']}/16；不因顺序不遵守或理由冲突重新标成正确。

| 指标 | 判定先 | 理由与引文先 |
|---|---:|---:|
| 支持版识别 | {a['supported_correct']}/8 | {b['supported_correct']}/8 |
| 错实体版拒绝 | {a['other_entity_correct']}/8 | {b['other_entity_correct']}/8 |
| 四个既有诊断上下文 | {a['strata']['prior_diagnostic']['correct']}/8 | {b['strata']['prior_diagnostic']['correct']}/8 |
| 四个额外来源上下文 | {a['strata']['additional_diagnostic']['correct']}/8 | {b['strata']['additional_diagnostic']['correct']}/8 |
| 实际消耗 tokens | {a['usage']['total_tokens']} | {b['usage']['total_tokens']} |

{chr(10).join(table)}

四个额外来源尚未进入表达/顺序实验，但都曾在来源有无实验中检查，不是全新独立测试集。错实体版是人为编辑的测试证据，不是实际 Wikipedia 事实。单个 Codex 在生成前检查支持标签并冻结；理由/判定一致性还需要人工逐例读 reason，暂不以自动关键词匹配代替。类型、引用和字段顺序检查保存在 output-checks.json，不能把真实引用自动认定为语义支持。

每格单次生成、只有八个开发上下文、固定否定草稿；实际输出顺序也不揭示内部推理顺序。这是组件试验，不能估计完整 agent 的准确率、稳定效应或论文方法贡献。所有原 baseline 和前轮保护文件哈希通过检查。完成后不追加调用，先做逐例语义解释。
"""
    (OUT / "report.md").write_text(report, encoding="utf-8")
    print(json.dumps({key: summary[key] for key in ("calls", "arms", "reason_first_help_cells", "reason_first_harm_cells")}, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "run", "analyze"))
    stage = parser.parse_args().stage
    os.environ["NO_PROXY"] = ",".join(filter(None, [os.environ.get("NO_PROXY", ""), "localhost", "127.0.0.1", "47.114.62.223"]))
    os.environ["no_proxy"] = os.environ["NO_PROXY"]
    protocol = prepare()
    if stage == "run":
        run(protocol)
    elif stage == "analyze":
        analyze(protocol)
    else:
        print(json.dumps({"cases": 8, "maximum_calls": 32, "protocol_sha256": access.digest(OUT / "protocol.json")}))


if __name__ == "__main__":
    main()
