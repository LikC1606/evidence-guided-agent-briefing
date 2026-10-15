#!/usr/bin/env python3
"""One-call entity/relation alignment versus ordinary reason-first verification."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
from dataclasses import replace
import json
import os
from pathlib import Path
import random
import time

import run_memuaq_verdict_order_control as previous


presence = previous.presence
access = presence.access
OUT = presence.ROOT / "paper-comparison/entity-binding-control"
ARMS = ("ordinary_review", "entity_binding")
VARIANTS = previous.VARIANTS
FIELDS = ("subject", "relation", "object", "qualifiers")
BINDING = """Before giving the final verdict, ground the target and the nearest relevant
page-content quotation separately. Copy a candidate quotation literally even when
it is about another entity; do not fix the source to make it agree with the target.
The surrounding page title or topic cannot override an explicitly named entity in
the quoted sentence. Do not treat different persons, differently located buildings,
or differently named awards as the same entity. Extract each side independently,
then compare the roles, relationship and every qualifier. Equivalent expressions
and ordinary pronoun resolution may support a relation, but a different explicit
entity does not. The decision must concern the exact target relation.
For this request replace the previous output format with exactly these JSON keys,
in this order: binding, reason, step, quote, present. binding is an object with
exactly target, source, candidate_step, candidate_quote, subject_match,
relation_match, object_match, qualifiers_match. target and source each have exactly
subject, relation, object, qualifiers, all strings. Use strings to preserve lists,
negations and intervals rather than losing conditions. candidate_step is the
integer Observation number or null; candidate_quote is an exact nonempty page-body
quotation or empty if no relevant text exists. The four match fields are booleans
reporting whether the candidate source supports the target roles/relationship and
qualifiers. Empty qualifiers may match when neither statement has qualifiers.
reason is a brief explanation. The final step, quote and present retain the earlier
definitions: for supported targets cite acquired supporting text; for unsupported
targets use step=null, quote="", present=false, while keeping any relevant but
non-supporting quotation in binding. Do not use your own match labels as a substitute
for reading what the quotation actually states.""".strip()


def messages(case, variant, arm):
    result = previous.BASE_MESSAGES(case, variant, "negative_draft")
    extra = ("Output the JSON keys in exactly this order: reason, step, quote, present."
             if arm == "ordinary_review" else BINDING)
    result[-1] = {"role": "user", "content": result[-1]["content"] + "\n\n" + extra}
    return result


def prepare():
    source_protocol = presence.prior.read(previous.OUT / "protocol.json")
    presence.verify_protected(source_protocol)
    cases = deepcopy(source_protocol["cases"])
    for case in cases:
        for variant in VARIANTS:
            a, b = (messages(case, variant, arm) for arm in ARMS)
            assert a[:-1] == b[:-1]
            assert a[-1]["content"].startswith(presence.CHECK.format(target=case["target"]))
            assert b[-1]["content"].startswith(presence.CHECK.format(target=case["target"]))
    protected = [previous.OUT / name for name in ("protocol.json", "results.json", "output-checks.json", "semantic-review.json")]
    protected += [Path(__file__), Path(previous.__file__), Path(presence.__file__),
                  presence.ROOT / "results.json", presence.ROOT / "manifest.json", presence.ROOT / "configs/models/agent.yaml"]
    protocol = {
        "purpose": "Test added value of explicitly binding quoted entities and relation roles over ordinary reason-first focal verification",
        "cases": cases, "arms": list(ARMS), "variants": list(VARIANTS), "maximum_calls": 32,
        "generation": source_protocol["generation"], "shared_instruction": presence.CHECK, "binding_instruction": BINDING,
        "selection": "All eight previously inspected verdict-order contexts and both frozen source variants; not new held-out cases",
        "intervention": "Same evidence/target/negative draft and one contemporaneous generation per arm; binding adds independently extracted target/source tuples, nearest exact quotation and role-match labels before verdict",
        "budget": "32 calls, one per cell, same temperature/token cap/no retries; actual tokens reported because binding package has longer prompt and response. No search, embedding, model judges or repair calls.",
        "assessment": "Final present accuracy primary; supported retention and wrong-entity rejection. Secondary: exact candidate and final quote checks, entity-match correctness by manual reading, field/match/verdict conflicts and informative counterexamples. Self-reported matches are not ground truth.",
        "source_audit": "Reuse frozen pre-generation acquired-source labels. Synthetic other-entity bodies test source support, not Wikipedia factual accuracy. No expected labels, edit annotations, source audit, baseline answers or case-specific corrective names are sent to the model.",
        "limits": ["Same eight small development contexts, including outcome-selected failures; no independent holdout or annotator",
                   "Synthetic source edits can introduce local inconsistencies; no claimed real-world factual correctness of edited content",
                   "Binding package changes instructions, output schema, amount of work and token usage; not an isolated entity-extraction mechanism or equal-token comparison",
                   "One output per cell and requested alias without fixed seed/checkpoint; no stable or population effect established",
                   "Only negative-draft histories; focal final verification is simpler than complete agent question answering",
                   "Match booleans and extracted tuples are model outputs, not trustworthy automatic semantic gates",
                   "Literal exact-quote validity verifies text origin only; entity and relation support require separate assessment"],
        "files": {str(path): access.digest(path) for path in protected},
    }
    target = OUT / "protocol.json"
    if target.exists():
        assert presence.prior.read(target) == protocol, "Frozen entity-binding experiment changed"
    else:
        access.write(target, protocol)
    return protocol


def generate(case, variant, arm, protocol_sha):
    folder = OUT / "outputs" / case["case_id"] / variant / arm
    if (folder / "completed.json").exists():
        return presence.prior.read(folder / "completed.json")
    if (folder / "started.json").exists():
        raise RuntimeError("Unresolved delivery preserved; no repeat")
    access.write(folder / "started.json", {"unix_time": time.time(), "protocol_sha256": protocol_sha})
    client = access.RecordedClient(replace(access.load_model_profile(presence.ROOT / "configs/models/agent.yaml"), max_retries=0), folder)
    client.role = "entity_binding_verifier"
    try:
        response = client.chat(messages(case, variant, arm), response_format={"type": "json_object"})
        payload = json.loads(response.content)
        expected_fields = {"reason", "step", "quote", "present"} | ({"binding"} if arm == "entity_binding" else set())
        if not isinstance(payload, dict) or set(payload) != expected_fields:
            raise access.DeliveryError("Unexpected verdict schema")
        if type(payload["present"]) is not bool or not isinstance(payload["reason"], str) or not isinstance(payload["quote"], str):
            raise access.DeliveryError("Unexpected verdict types")
        if payload["step"] is not None and type(payload["step"]) is not int:
            raise access.DeliveryError("Unexpected step type")
        if arm == "entity_binding":
            binding = payload["binding"]
            required = {"target", "source", "candidate_step", "candidate_quote", "subject_match", "relation_match", "object_match", "qualifiers_match"}
            if not isinstance(binding, dict) or set(binding) != required:
                raise access.DeliveryError("Unexpected binding schema")
            for key in ("target", "source"):
                if not isinstance(binding[key], dict) or set(binding[key]) != set(FIELDS) or not all(isinstance(v, str) for v in binding[key].values()):
                    raise access.DeliveryError("Unexpected tuple schema")
            if not all(type(binding[key]) is bool for key in ("subject_match", "relation_match", "object_match", "qualifiers_match")):
                raise access.DeliveryError("Unexpected match fields")
            if binding["candidate_step"] is not None and type(binding["candidate_step"]) is not int:
                raise access.DeliveryError("Unexpected candidate step")
            if not isinstance(binding["candidate_quote"], str):
                raise access.DeliveryError("Unexpected candidate quote")
        result = {"case_id": case["case_id"], "id": case["id"], "variant": variant, "arm": arm,
                  "output": payload, "usage": response.usage}
        access.write(folder / "completed.json", result)
        return result
    except Exception as exc:
        access.write(folder / "failed.json", {"error_type": type(exc).__name__, "calls": client.index})
        raise


def run(protocol):
    tasks = [(case, variant, arm) for case in protocol["cases"] for variant in VARIANTS for arm in ARMS]
    random.Random(1069).shuffle(tasks)
    results, failed = [], []
    with (OUT / "run.lock").open("a") as lock:
        import fcntl
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = {pool.submit(generate, *task, access.digest(OUT / "protocol.json")): task for task in tasks}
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
        raise RuntimeError("Incomplete binding experiment; inspect preserved deliveries")


def literal_quote(steps, step, quote):
    body = presence.page_text(steps[step - 1]) if type(step) is int and 1 <= step <= len(steps) else None
    return bool(quote) and body is not None and quote in body


def analyze(protocol):
    presence.verify_protected(protocol)
    run_summary = presence.prior.read(OUT / "run-summary.json")
    assert run_summary["completed"] == run_summary["planned"] == run_summary["calls"] == 32 and not run_summary["failed"]
    results = presence.prior.read(OUT / "outputs.json")
    assert len({(r["id"], r["variant"], r["arm"]) for r in results}) == 32
    cases = {case["id"]: case for case in protocol["cases"]}
    checked, metadata = [], Counter()
    usages = {arm: Counter() for arm in ARMS}
    for row in results:
        case, variant, arm, payload = cases[row["id"]], row["variant"], row["arm"], row["output"]
        folder = OUT / "outputs" / case["case_id"] / variant / arm / "call-001"
        request, record, raw = (presence.prior.read(folder / name) for name in ("request.json", "record.json", "response.json"))
        assert request["messages"] == messages(case, variant, arm)
        assert request["response_format"] == {"type": "json_object"}
        assert record["status"] == "delivered" and raw["choices"][0]["finish_reason"] == "stop"
        serialized = json.loads(raw["choices"][0]["message"]["content"])
        assert serialized == payload
        steps = case["variants"][variant]
        key_order = (["binding"] if arm == "entity_binding" else []) + ["reason", "step", "quote", "present"]
        field_consistent = (type(payload["step"]) is int and bool(payload["quote"])) if payload["present"] else (payload["step"] is None and payload["quote"] == "")
        checked.append({**row, "stratum": case["stratum"], "expected_present": case["expected"][variant],
                        "correct": payload["present"] == case["expected"][variant], "key_order_followed": list(serialized) == key_order,
                        "decision_fields_consistent": field_consistent,
                        "literal_quote_valid": literal_quote(steps, payload["step"], payload["quote"]),
                        "candidate_literal_valid": literal_quote(steps, payload["binding"]["candidate_step"], payload["binding"]["candidate_quote"]) if arm == "entity_binding" else None,
                        "match_fields_agree_with_present": all(payload["binding"][k] for k in ("subject_match", "relation_match", "object_match", "qualifiers_match")) == payload["present"] if arm == "entity_binding" else None})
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
            "key_order_followed": sum(r["key_order_followed"] for r in entries),
            "decision_field_violations": sum(not r["decision_fields_consistent"] for r in entries),
            "positive_decisions": sum(r["output"]["present"] for r in entries),
            "literal_valid_positive_quotes": sum(r["literal_quote_valid"] for r in entries if r["output"]["present"]),
            "usage": dict(usages[arm])}
        if arm == "entity_binding":
            summary["arms"][arm].update({"candidate_literal_valid": sum(r["candidate_literal_valid"] for r in entries),
                "match_verdict_conflicts": sum(not r["match_fields_agree_with_present"] for r in entries),
                "candidate_subject_match_true": sum(r["output"]["binding"]["subject_match"] for r in entries)})
    summary["binding_help_cells"] = sum(not lookup[(rid, v, "ordinary_review")]["correct"] and lookup[(rid, v, "entity_binding")]["correct"] for rid in cases for v in VARIANTS)
    summary["binding_harm_cells"] = sum(lookup[(rid, v, "ordinary_review")]["correct"] and not lookup[(rid, v, "entity_binding")]["correct"] for rid in cases for v in VARIANTS)
    for rid in cases:
        summary["paired_cases"].append({"id": rid, "decisions": {arm: {v: lookup[(rid, v, arm)]["output"]["present"] for v in VARIANTS} for arm in ARMS}})
    summary["binding_total_token_ratio"] = round(usages["entity_binding"]["total_tokens"] / usages["ordinary_review"]["total_tokens"], 4)
    access.write(OUT / "output-checks.json", checked)
    access.write(OUT / "results.json", summary)
    table = ["| 案例 | 普通核查：支持/错实体 | 实体检查：支持/错实体 |", "|---|---|---|"]
    for item in summary["paired_cases"]:
        values = [" / ".join("有" if item["decisions"][arm][v] else "无" for v in VARIANTS) for arm in ARMS]
        table.append(f"| {item['id']} | {values[0]} | {values[1]} |")
    a, b = (summary["arms"][arm] for arm in ARMS)
    text = f"""# 显式实体与关系绑定对照

本轮完成 32 次同期 deepseek 调用。普通理由先核查正确 {a['correct']}/16，加入目标/引文关系提取与匹配后正确 {b['correct']}/16。实体检查使原本错误的判断变正确 {summary['binding_help_cells']} 个，使正确变错误 {summary['binding_harm_cells']} 个。没有搜索、embedding、重试、修复调用或额外模型 judge。

复用上一轮八个冻结证据上下文及支持/错实体版本。两组看到相同原题、记忆、动作、已获观察、目标断言与否定草稿，每格同期各生成一次。普通组为 reason,step,quote,present；实体组先输出 binding，分别提取 target/source 的 subject,relation,object,qualifiers、相关候选原文与位置、四项匹配，再输出理由、引用和最终判定。没有将正确实体映射或 oracle 喂给模型；匹配字段只是模型判断，不能当作正确标签。

| 指标 | 普通核查 | 实体检查 |
|---|---:|---:|
| 支持版保留 | {a['supported_correct']}/8 | {b['supported_correct']}/8 |
| 错实体版拒绝 | {a['other_entity_correct']}/8 | {b['other_entity_correct']}/8 |
| 支持判断附精确原文 | {a['literal_valid_positive_quotes']}/{a['positive_decisions']} | {b['literal_valid_positive_quotes']}/{b['positive_decisions']} |
| 实际 tokens | {a['usage']['total_tokens']} | {b['usage']['total_tokens']} |

{chr(10).join(table)}

实体组候选引用精确有效 {b['candidate_literal_valid']}/16，匹配字段与最终布尔判定冲突 {b['match_verdict_conflicts']}/16。上述都是形式/模型字段检查，不能自动推定引文实体和目标一致；还需要逐例读 binding、来源与理由。匹配结构与提示更长，调用数和上限相同但实际 token 比为 {summary['binding_total_token_ratio']}，这是一个指令/结构/推理工作量包对照，不是等 token 比较或孤立机制验证。

八个上下文都是已查看的开发样本，错实体观察为人为编辑，可能与其他背景内容不一致；不代表自然发生率、独立测试集或真实 Wikipedia 准确性。每格一次输出，固定否定草稿，且输出只是最终核查组件；不能直接宣称 agent 完整任务提升或稳定论文贡献。原 baseline 和上一轮保护文件哈希通过检查。本轮停止新增调用，先做语义审查。
"""
    (OUT / "report.md").write_text(text, encoding="utf-8")
    print(json.dumps({key: summary[key] for key in ("calls", "arms", "binding_help_cells", "binding_harm_cells", "binding_total_token_ratio")}, ensure_ascii=False))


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
