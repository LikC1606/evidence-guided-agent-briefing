#!/usr/bin/env python3
"""Reuse original/absence cells; test equivalent named and other-entity sources."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
import json
import os
from pathlib import Path
import random

import run_memuaq_source_presence_control as previous


access = previous.access
SOURCE = previous.OUT
OUT = previous.ROOT / "paper-comparison/relation-expression-control"
VARIANTS = ("original", "explicit_names", "other_entity", "absent")
FRESH = ("explicit_names", "other_entity")
ARMS = previous.ARMS
IDS = (57, 433, 316, 279)
REWRITES = {
    57: [
        ("He trained to be a pharmacist; he moved in 1795 to Vienna, where his brothers Ludwig and Kaspar lived.",
         "Nikolaus Johann van Beethoven trained to be a pharmacist and moved to Vienna in 1795. Ludwig and Kaspar were brothers of Nikolaus Johann van Beethoven and lived in Vienna.",
         "Nikolaus Johann van Beethoven trained to be a pharmacist and moved to Vienna in 1795. Ludwig and Kaspar were brothers of Maria Magdalena Keverich and lived in Vienna."),
    ],
    433: [
        ("She later was married to three kings of the Seleucid Empire --all her brothers.",
         "Laodice IV later married three kings of the Seleucid Empire. Each of these kings was a brother of Laodice IV.",
         "Laodice III later married three kings of the Seleucid Empire. Each of these kings was a brother of Laodice III."),
        ("In 196 BC, her eldest brother, crown prince Antiochus, was appointed by her fa",
         "In 196 BC, crown prince Antiochus, the eldest brother of Laodice IV, was appointed by her fa",
         "In 196 BC, crown prince Antiochus, the eldest brother of Laodice III, was appointed by her fa"),
    ],
    316: [
        ("He is the head coach of Serie C Group B club Livorno.",
         "Cristiano Lucarelli is the head coach of Serie C Group B club Livorno.",
         "Alessandro Lucarelli is the head coach of Serie C Group B club Livorno."),
    ],
    279: [
        ("Beginning with the 71st Berlin International Film Festival, the award was replaced with two gender-neutral categories, Silver Bear for Best Leading Performance and Silver Bear for Best Supporting Performance.",
         "Beginning with the 71st Berlin International Film Festival, the Silver Bear for Best Actress was replaced with two gender-neutral categories, Silver Bear for Best Leading Performance and Silver Bear for Best Supporting Performance.",
         "Beginning with the 71st Berlin International Film Festival, the Silver Bear for Best Actor was replaced with two gender-neutral categories, Silver Bear for Best Leading Performance and Silver Bear for Best Supporting Performance."),
    ],
}


def prepare():
    prior = previous.prior.read(SOURCE / "protocol.json")
    previous.verify_protected(prior)
    source_cases = {c["id"]: c for c in prior["cases"]}
    cases, reused, protected = [], [], [SOURCE / name for name in
                                      ("protocol.json", "results.json", "output-checks.json", "semantic-review.json")]
    for rid in IDS:
        old = source_cases[rid]
        variants = {"original": deepcopy(old["variants"]["present"]), "absent": deepcopy(old["variants"]["removed"])}
        edits = []
        for variant, column in (("explicit_names", 1), ("other_entity", 2)):
            steps = deepcopy(old["variants"]["present"])
            for triple in REWRITES[rid]:
                original, replacement = triple[0], triple[column]
                locations = [i for i, s in enumerate(steps) if original in (previous.page_text(s) or "")]
                assert len(locations) == 1
                i = locations[0]
                assert steps[i]["observation"].count(original) == 1
                steps[i]["observation"] = steps[i]["observation"].replace(original, replacement, 1)
                edits.append({"variant": variant, "step": i + 1, "original": original, "replacement": replacement})
            variants[variant] = steps
        case = {key: old[key] for key in ("case_id", "id", "stratum", "row", "memory_arm", "target")}
        case.update({"variants": variants, "edits": edits,
                     "expected": {"original": True, "explicit_names": True, "other_entity": False, "absent": False}})
        for variant, old_variant in (("original", "present"), ("absent", "removed")):
            for arm in ARMS:
                folder = SOURCE / "outputs" / old["case_id"] / old_variant / arm
                result = previous.prior.read(folder / "completed.json")
                request = previous.prior.read(folder / "call-001/request.json")
                assert request["messages"] == previous.messages(case, variant, arm)
                reused.append({**result, "variant": variant, "provenance": "reused_previous_call",
                               "source_variant": old_variant, "call_folder": str(folder / "call-001")})
                protected += [folder / "completed.json"] + [folder / "call-001" / name for name in
                                                            ("request.json", "response.json", "record.json")]
        cases.append(case)
    protected += [Path(__file__), Path(previous.__file__), previous.ROOT / "results.json",
                  previous.ROOT / "manifest.json", previous.ROOT / "configs/models/agent.yaml"]
    protocol = {"purpose": "Test invariance of source-support decisions under equivalent relation expressions and rejection of same-shaped other-entity statements",
                "cases": cases, "variants": list(VARIANTS), "fresh_variants": list(FRESH), "arms": list(ARMS),
                "reused_outputs": reused, "planned_cells": 32, "maximum_new_calls": 16,
                "instruction": previous.CHECK, "generation": prior["generation"],
                "selection": "Two known failures 57/433 and previously correct pronoun/entity controls 316/279; selected development cases, no new holdout claim",
                "source_audit": "Single Codex pre-generation audit: original and explicit-name text support the same focal relation; other-entity rewrites do not; absent is the previous fully removed version. All explicit duplicate support is rewritten for 433. No gold, expected labels, variant names, or edit notes in requests.",
                "budget": "Reuse 16 exactly matching original/absent requests and paid outputs; make only 16 explicit-name/other-entity calls, no retries or model judges",
                "limits": ["Four selected development cases; two were selected because of failures; no independent annotator",
                           "Original/absent generations are reused from the prior round; new generations occur later, without checkpoint verification or repeat seeds",
                           "Explicit-name rewrites change wording/length and sometimes unpack a list, so individual linguistic causes are not isolated",
                           "Other-entity variants are synthetic edited observations, not claims about real Wikipedia content or real-world facts",
                           "Other-entity edits may make contextual facts inconsistent; oracle concerns only acquired-text support of the focal relation",
                           "Negative draft adds a message and tokens; one output per cell cannot establish a general anchoring effect",
                           "Full fixed acquired context is retained, but target verification is simpler than original question answering and full agent operation",
                           "Semantic equivalence was audited manually; substring quote validity alone is not entailment",
                           "Absence means no explicit focal support in acquired excerpts; it does not mean factual nonexistence"],
                "files": {str(path): access.digest(path) for path in protected}}
    target = OUT / "protocol.json"
    if target.exists():
        assert previous.prior.read(target) == protocol, "Frozen relation-expression protocol changed"
    else:
        access.write(target, protocol)
    return protocol


def run(protocol):
    # Reuse the unchanged delivery/schema recorder, directing only new calls here.
    previous.OUT = OUT
    tasks = [(case, variant, arm) for case in protocol["cases"] for variant in FRESH for arm in ARMS]
    random.Random(1067).shuffle(tasks)
    outputs, failures = list(protocol["reused_outputs"]), []
    with (OUT / "run.lock").open("a") as lock:
        import fcntl
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = {pool.submit(previous.generate, *task, access.digest(OUT / "protocol.json")): task for task in tasks}
            for future in as_completed(futures):
                case, variant, arm = futures[future]
                try:
                    result = future.result()
                    result.update({"provenance": "new_call", "call_folder": str(OUT / "outputs" / case["case_id"] / variant / arm / "call-001")})
                    outputs.append(result)
                    print(json.dumps({"id": case["id"], "variant": variant, "arm": arm, "present": result["output"]["present"]}), flush=True)
                except Exception as exc:
                    failures.append({"id": case["id"], "variant": variant, "arm": arm, "error_type": type(exc).__name__})
                    print(json.dumps({"failed": failures[-1]}), flush=True)
    previous.verify_protected(protocol)
    access.write(OUT / "outputs.json", sorted(outputs, key=lambda r: (r["id"], r["variant"], r["arm"])))
    access.write(OUT / "run-summary.json", {"completed_cells": len(outputs), "planned_cells": 32,
                 "new_calls": len(list((OUT / "outputs").glob('*/*/*/call-001/request.json'))),
                 "reused_cells": 16, "failed": failures, "protected_files_unchanged": True})
    if failures:
        raise RuntimeError("Incomplete experiment; preserve unresolved deliveries")


def analyze(protocol):
    previous.verify_protected(protocol)
    run_summary = previous.prior.read(OUT / "run-summary.json")
    assert run_summary["completed_cells"] == 32 and run_summary["new_calls"] == 16 and not run_summary["failed"]
    results = previous.prior.read(OUT / "outputs.json")
    assert len({(r["id"], r["variant"], r["arm"]) for r in results}) == 32
    cases = {c["id"]: c for c in protocol["cases"]}
    metadata, token_usage, checked = Counter(), {"new": Counter(), "reused": Counter()}, []
    for r in results:
        folder = Path(r["call_folder"])
        request, record, raw = (previous.prior.read(folder / name) for name in ("request.json", "record.json", "response.json"))
        assert request["messages"] == previous.messages(cases[r["id"]], r["variant"], r["arm"])
        assert request["response_format"] == {"type": "json_object"}
        assert record["status"] == "delivered" and raw["choices"][0]["finish_reason"] == "stop"
        assert json.loads(raw["choices"][0]["message"]["content"]) == r["output"]
        expected = cases[r["id"]]["expected"][r["variant"]]
        payload, step = r["output"], r["output"]["step"]
        steps = cases[r["id"]]["variants"][r["variant"]]
        body = previous.page_text(steps[step - 1]) if type(step) is int and 1 <= step <= len(steps) else None
        consistent = (type(step) is int and bool(payload["quote"])) if payload["present"] else (step is None and payload["quote"] == "")
        checked.append({**r, "expected_present": expected, "correct": payload["present"] == expected,
                        "decision_fields_consistent": consistent,
                        "literal_quote_valid": bool(payload["quote"]) and body is not None and payload["quote"] in body,
                        "semantic_quote_support": "requires source/target review"})
        provenance = "new" if r["provenance"] == "new_call" else "reused"
        for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
            token_usage[provenance][key] += (record.get("usage") or {}).get(key, 0)
        metadata[(provenance, raw.get("model"), raw.get("system_fingerprint"))] += 1
    lookup = {(r["id"], r["variant"], r["arm"]): r for r in checked}
    summary = {**run_summary, "base_cases": 4, "search_embedding_judge_calls": 0, "by_arm": {},
               "paired_cases": [], "usage": {key: dict(value) for key, value in token_usage.items()},
               "model_metadata": [{"provenance": p, "model": m, "system_fingerprint": f, "cells": n} for (p, m, f), n in metadata.items()],
               "limits": protocol["limits"]}
    for arm in ARMS:
        summary["by_arm"][arm] = {variant: {"correct": sum(lookup[(rid, variant, arm)]["correct"] for rid in IDS), "total": 4,
                                  "predicted_present": sum(lookup[(rid, variant, arm)]["output"]["present"] for rid in IDS)} for variant in VARIANTS}
        summary["by_arm"][arm]["equivalent_expression_flips"] = [rid for rid in IDS if lookup[(rid, "original", arm)]["output"]["present"] != lookup[(rid, "explicit_names", arm)]["output"]["present"]]
        summary["by_arm"][arm]["other_entity_false_acceptances"] = [rid for rid in IDS if lookup[(rid, "other_entity", arm)]["output"]["present"]]
    for rid in IDS:
        summary["paired_cases"].append({"id": rid, "stratum": cases[rid]["stratum"],
            "decisions": {arm: {v: lookup[(rid, v, arm)]["output"]["present"] for v in VARIANTS} for arm in ARMS}})
    summary["new_false_acceptances"] = sum(r["output"]["present"] and not r["expected_present"] for r in checked if r["provenance"] == "new_call")
    summary["new_false_absences"] = sum(not r["output"]["present"] and r["expected_present"] for r in checked if r["provenance"] == "new_call")
    summary["literal_valid_positive_quotes"] = sum(r["literal_quote_valid"] for r in checked if r["output"]["present"])
    summary["positive_decisions"] = sum(r["output"]["present"] for r in checked)
    summary["decision_field_violations"] = sum(not r["decision_fields_consistent"] for r in checked)
    access.write(OUT / "output-checks.json", checked)
    access.write(OUT / "results.json", summary)
    table = ["| 案例 | 条件 | 原文 | 明确姓名等义改写 | 同句式错实体 | 删除 |", "|---|---|---:|---:|---:|---:|"]
    for rid in IDS:
        for arm in ARMS:
            values = ["有" if lookup[(rid, v, arm)]["output"]["present"] else "无" for v in VARIANTS]
            table.append(f"| {rid} | {'直接核查' if arm == 'neutral' else '否定草稿'} | " + " | ".join(values) + " |")
    text = f"""# 关系表达等价性与错实体对照

本轮完成 {run_summary['new_calls']} 次新 deepseek 调用，复用 16 个请求完全一致的既有付费输出，共 32 个判定单元、4 个基础 agent 证据上下文。新调用的错误接受数 {summary['new_false_acceptances']}，错误拒绝数 {summary['new_false_absences']}。没有搜索、embedding、重试或额外模型 judge。

冻结选择两条已有失败 57/433 和两条原本正确的指代/名单对照 316/279。保留原题、记忆、全部动作与已获观察；最终核查指令和否定草稿逐字沿用上一轮。原文和删除版复用上一轮输出，明确姓名版与错实体版本轮新增。明确姓名版保留目标实体关系、展开指代或并列名单；错实体版沿用这一句式，改换关系主体。433 的两处直接支持均被处理。错实体观察是人为编辑的测试材料，不能当作 Wikipedia 原文或现实事实。

{chr(10).join(table)}

目标支持标签为原文/等义改写“有”，错实体/删除“无”。标签由单个 Codex 在调用前审查并冻结；没有独立标注。字面有效引用 {summary['literal_valid_positive_quotes']}/{summary['positive_decisions']}，它与语义支持分开记录。原文/等义改写的成对翻转见 results.json；所有理由与引文见 output-checks.json。

本轮新增调用消耗 {summary['usage']['new']['total_tokens']} tokens；复用历史调用的 {summary['usage']['reused']['total_tokens']} tokens 没有再次计费。新旧调用发生时间不同，每格单次输出；表达变更同时影响指代、词汇与长度，不能孤立某一内部原因。四个案例是开发样本，错误材料也可能带来局部事实不一致；仅评估目标关系在已获文本中的支持，不能估计真实数据集错误率或完整 agent 提升。原 baseline、上一轮实验与复用请求/响应均通过哈希保护。

完成这轮后停止新增调用，先依据模型输出和正文做语义解释。
"""
    (OUT / "report.md").write_text(text, encoding="utf-8")
    print(json.dumps({key: summary[key] for key in ("new_calls", "reused_cells", "by_arm", "new_false_acceptances", "new_false_absences", "usage")}, ensure_ascii=False))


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
        print(json.dumps({"cases": 4, "planned_cells": 32, "new_calls": 16, "reused_cells": 16,
                          "protocol_sha256": access.digest(OUT / "protocol.json")}))


if __name__ == "__main__":
    main()
