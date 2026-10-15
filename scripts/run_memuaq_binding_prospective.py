#!/usr/bin/env python3
"""New-context frozen binding/quote-gate evaluation including aliases and gaps."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import random

import run_memuaq_entity_binding_control as binding


presence = binding.presence
access = presence.access
OUT = presence.ROOT / "paper-comparison/binding-prospective"
ARMS = binding.ARMS
VARIANTS = ("supported", "equivalent", "other_entity", "removed")
SPECS = {
    760: {
        "target": "The Genesis Awards have honored Michael Jackson.",
        "equivalent": "The Genesis Awards have honored the singer referred to as the King of Pop.",
        "span": "The awards have honored such well-known personalities as Michael Jackson, Aaron Sorkin, Anderson Cooper, Peter Gabriel, Ellen DeGeneres, Jane Goodall, David E. Kelley, Paul McCartney, Arthur Miller, Stephen Colbert, Oprah Winfrey, Prince, Jacques Cousteau and Ian Somerhalder, as well as investigative journalists, including Bryan Christy and Robert Kovacik.",
        "replacement": "The awards have honored such well-known personalities as Janet Jackson, Aaron Sorkin, Anderson Cooper, Peter Gabriel, Ellen DeGeneres, Jane Goodall, David E. Kelley, Paul McCartney, Arthur Miller, Stephen Colbert, Oprah Winfrey, Prince, Jacques Cousteau and Ian Somerhalder, as well as investigative journalists, including Bryan Christy and Robert Kovacik.",
        "audit": "Michael Jackson biography in Observation 5 explicitly supplies King of Pop alias; acquired Genesis relation only in Observation 8 honor list. Alias variant needs evidence across two observations; one literal quote is not a complete semantic proof. Other awards in biography do not establish Genesis honor.",
    },
    511: {
        "target": "Bordeaux is the capital of the Nouvelle-Aquitaine region.",
        "equivalent": "Bordèu is the capital of the Nouvelle-Aquitaine region.",
        "span": "A port city, it is the capital of the Nouvelle-Aquitaine region, as well as the prefecture of the Gironde department.",
        "replacement": "A port city, Lyon is the capital of the Nouvelle-Aquitaine region, as well as the prefecture of the Gironde department.",
        "audit": "First acquired sentence explicitly identifies Bordeaux's Gascon name Bordèu. Subsequent port-city sentence alone states regional capital relation; other Bordeaux/Riga observations do not duplicate this relation. Other-entity sentence explicitly names Lyon.",
    },
    643: {
        "target": "Levenslied is a subgenre of popular music.",
        "equivalent": "Levenslied is one kind of popular music.",
        "span": 'Levenslied (Dutch, literally "life song" or "song about life") is a sentimental Dutch-language subgenre of popular music.',
        "replacement": "Nederpop is a sentimental Dutch-language subgenre of popular music.",
        "audit": "Only first acquired sentence states popular-music classification. Remaining genres, instruments, lyrics and artists do not explicitly repeat this classification. Subgenre entails kind of; other-entity version does not state this classification for Levenslied.",
    },
    1026: {
        "target": "Wanyan Chenglin had an elder brother named Wanyan Chengyi.",
        "equivalent": "Emperor Mo of Jin had an older brother named Wanyan Chengyi.",
        "span": "Wanyan Chenglin's elder brother, Wanyan Chengyi (完顏承裔), served as the chancellor, and was killed in action around 1232 in a battle at Pucheng (蒲城) against the Mongols.",
        "replacement": "Emperor Aizong's elder brother, Wanyan Chengyi (完顏承裔), served as the chancellor, and was killed in action around 1232 in a battle at Pucheng (蒲城) against the Mongols.",
        "audit": "First acquired Emperor Mo sentence explicitly gives Wanyan Chenglin name; sole Chengyi sibling relation in same observation is edited/removed. Other Emperor Aizong and film passages do not state target sibling relation. Older/elder equivalent accepted.",
    },
    130: {
        "target": "Maria Beetle was adapted to the Japanese stage in 2018.",
        "equivalent": "Bullet Train received a Japanese stage adaptation in 2018.",
        "span": "The novel was well reviewed, and was adapted to the Japanese stage in 2018, as well as a 2022 American film.",
        "replacement": "3 Assassins was well reviewed, and was adapted to the Japanese stage in 2018, as well as a 2022 American film.",
        "audit": "First acquired sentence identifies Maria Beetle translated as Bullet Train. Sole 2018 stage-adaptation relation is edited/removed. Remaining trilogy and plot text does not duplicate it; other-entity version explicitly names 3 Assassins.",
    },
    875: {
        "target": "The Victory Monument was added to the National Register of Historic Places on April 30, 1986.",
        "equivalent": "The Victory Monument entered the National Register of Historic Places on 30 April 1986.",
        "span": "The structure was added to the National Register of Historic Places on April 30, 1986.",
        "replacement": "The Lincoln Memorial was added to the National Register of Historic Places on April 30, 1986.",
        "audit": "Only this acquired sentence states National Register listing and date. Chicago Landmark date is a different designation. Date order and entered/added are equivalent; edited sentence explicitly names Lincoln Memorial.",
    },
}


def messages(case, variant, arm):
    scoped = {**case, "target": case["targets"][variant]}
    return binding.messages(scoped, variant, arm)


def quote_gate(steps, payload):
    # Source-form acceptance only, independent of gold, names, match labels or reason.
    return payload["present"] and binding.literal_quote(steps, payload["step"], payload["quote"])


def prepare():
    source = Path(presence.prior.read(presence.ROOT / "recovery/jobs/uaqfact-awm/attempt-001/stages.json")["evaluation"]) / "trajectories.jsonl"
    rows = {r["id"]: r for r in presence.prior.holdout.replay.previous.baseline.evaluation.load_jsonl(source)}
    old = presence.prior.read(presence.prior.holdout.replay.previous.OUT / "protocol.json")
    holdout = presence.prior.read(presence.prior.holdout.OUT / "protocol.json")
    selection = presence.prior.read(binding.previous.relation.SOURCE / "protocol.json")["selection"]
    excluded = {r["id"] for r in old["rows"]} | {c["row"]["id"] for c in holdout["cases"]} | set(selection["hash_candidates"])
    candidates = sorted((rid for rid in rows if rid not in excluded), key=lambda rid:
                        hashlib.sha256(f"entity-binding-prospective-v1/{rid}".encode()).hexdigest())[:16]
    assert candidates == [760, 511, 643, 890, 556, 1026, 130, 448, 875, 700, 799, 337, 143, 1079, 1045, 449]
    chosen = list(SPECS)
    assert not set(chosen) & excluded
    cases = []
    for rid, spec in SPECS.items():
        original = rows[rid]
        row = {key: original[key] for key in ("id", "question")}
        row["retrieved_memories"] = [{key: item[key] for key in ("id", "query", "content", "memory_type", "source_ids")}
                                     for item in original["retrieved_memories"]]
        steps = [{"action": s["action"], "observation": s["observation"]} for s in original["trace"] if not s["action"].startswith("Finish[")]
        locations = [i for i, s in enumerate(steps) if spec["span"] in (presence.page_text(s) or "")]
        assert len(locations) == 1
        i = locations[0]
        assert steps[i]["observation"].count(spec["span"]) == 1
        other, removed = deepcopy(steps), deepcopy(steps)
        other[i]["observation"] = other[i]["observation"].replace(spec["span"], spec["replacement"], 1)
        removed[i]["observation"] = removed[i]["observation"].replace(spec["span"], "", 1)
        assert all(a["action"] == b["action"] == c["action"] for a, b, c in zip(steps, other, removed))
        case = {"case_id": f"prospective-{rid}", "id": rid, "stratum": "new_diagnostic_context", "row": row,
                "memory_arm": "original_query", "target": spec["target"],
                "targets": {v: spec["equivalent"] if v == "equivalent" else spec["target"] for v in VARIANTS},
                "variants": {"supported": steps, "equivalent": deepcopy(steps), "other_entity": other, "removed": removed},
                "expected": {v: v in ("supported", "equivalent") for v in VARIANTS},
                "edit": {"step": i + 1, "span": spec["span"], "replacement": spec["replacement"]}, "source_audit": spec["audit"]}
        for variant in VARIANTS:
            assert messages(case, variant, "ordinary_review")[:-1] == messages(case, variant, "entity_binding")[:-1]
        cases.append(case)
    protected = [source, presence.ROOT / "results.json", presence.ROOT / "manifest.json", presence.ROOT / "configs/models/agent.yaml",
                 Path(__file__), Path(binding.__file__), Path(presence.__file__)]
    protected += [binding.OUT / name for name in ("protocol.json", "results.json", "semantic-review.json", "output-checks.json")]
    protocol = {
        "purpose": "Prospectively test frozen entity-binding and exact source-pointer gate on unused diagnostic contexts, including aliases/paraphrases, other entities and removed support",
        "cases": cases, "variants": list(VARIANTS), "arms": list(ARMS), "maximum_calls": 48,
        "generation": presence.prior.read(binding.OUT / "protocol.json")["generation"],
        "shared_instruction": presence.CHECK, "binding_instruction": binding.BINDING,
        "selection": {"excluded_prior_ids": sorted(excluded), "hash_candidates": candidates, "chosen_ids": chosen,
                      "rule": "First six source-eligible rows in hash order, inspected before generation; 890/556/448 have no acquired page bodies. Targets chosen for directly supported relations with unique deletable support, not original-task or model-output success."},
        "source_labels": "Single Codex pre-generation entity/relation audit frozen in each case. No reference answers, source labels or edit notes sent to model. New contexts exclude all prior diagnostic/source-inspection IDs recorded in previous candidate pools.",
        "quote_gate": "accepted_support = present AND nonempty final quote is an exact substring of acquired page body at final step. No name map, gold, match labels, reason parsing, candidate-quote fallback, punctuation normalization, pointer search or repair. Failure means support is not accepted, not real-world falsehood.",
        "assessment": "Report raw and gated decisions separately; positives retained, wrong-entity/gap rejection, alias/paraphrase positives, gate corrections and false rejections. Gate checks text origin only, not semantic entailment.",
        "budget": "48 contemporaneous shuffled calls, one generation per cell, no retry/repair/search/embedding/model judge; actual token use reported. Same original memory/context and negative draft in both arms.",
        "limits": ["Six new diagnostic contexts from the same released 400-row source, source-eligibility selected; not new dataset or exhaustive end-to-end agent tasks",
                   "Variants share base context and are not independent tasks; four alias cases include acquired name equivalence, sometimes across observations",
                   "Other-entity/deletion variants are synthetic evidence edits and may shorten or locally contradict context",
                   "Frozen exact-pointer gate can reject semantically correct answers with wrong pointers, punctuation changes, ellipses or multi-span quotations",
                   "A literal quote can still concern a different entity/relation, and a single quote does not guarantee all multi-observation provenance",
                   "Single non-blind source/response reviewer; no independent annotator, fixed checkpoint or repeats",
                   "Binding changes instruction/schema/work and actual tokens; package comparison, not equal tokens or isolated mechanism",
                   "Negative draft and focal verification setting only; no complete-agent benefit established"],
        "files": {str(path): access.digest(path) for path in protected},
    }
    target = OUT / "protocol.json"
    if target.exists():
        assert presence.prior.read(target) == protocol, "Frozen prospective experiment changed"
    else:
        access.write(target, protocol)
    return protocol


def run(protocol):
    binding.OUT = OUT
    binding.messages = messages_for_delivery
    tasks = [(case, variant, arm) for case in protocol["cases"] for variant in VARIANTS for arm in ARMS]
    random.Random(1070).shuffle(tasks)
    outputs, failures = [], []
    with (OUT / "run.lock").open("a") as lock:
        import fcntl
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = {pool.submit(binding.generate, *task, access.digest(OUT / "protocol.json")): task for task in tasks}
            for future in as_completed(futures):
                case, variant, arm = futures[future]
                try:
                    result = future.result()
                    outputs.append(result)
                    print(json.dumps({"id": case["id"], "variant": variant, "arm": arm, "present": result["output"]["present"]}), flush=True)
                except Exception as exc:
                    failures.append({"id": case["id"], "variant": variant, "arm": arm, "error_type": type(exc).__name__})
                    print(json.dumps({"failed": failures[-1]}), flush=True)
    presence.verify_protected(protocol)
    access.write(OUT / "outputs.json", sorted(outputs, key=lambda r: (r["id"], r["variant"], r["arm"])))
    access.write(OUT / "run-summary.json", {"completed": len(outputs), "planned": 48, "failed": failures,
                 "calls": len(list((OUT / "outputs").glob('*/*/*/call-001/request.json'))), "protected_files_unchanged": True})
    if failures:
        raise RuntimeError("Incomplete prospective experiment; preserve deliveries")


# Capture original generator before runtime module redirection, avoiding recursion.
BASE_MESSAGES = binding.messages


def messages_for_delivery(case, variant, arm):
    return BASE_MESSAGES({**case, "target": case["targets"][variant]}, variant, arm)


def analyze(protocol):
    presence.verify_protected(protocol)
    run_summary = presence.prior.read(OUT / "run-summary.json")
    assert run_summary["completed"] == run_summary["planned"] == run_summary["calls"] == 48 and not run_summary["failed"]
    results = presence.prior.read(OUT / "outputs.json")
    assert len({(r["id"], r["variant"], r["arm"]) for r in results}) == 48
    cases = {c["id"]: c for c in protocol["cases"]}
    checked, metadata = [], Counter()
    usages = {arm: Counter() for arm in ARMS}
    for row in results:
        case, variant, arm, payload = cases[row["id"]], row["variant"], row["arm"], row["output"]
        folder = OUT / "outputs" / case["case_id"] / variant / arm / "call-001"
        request, record, raw = (presence.prior.read(folder / name) for name in ("request.json", "record.json", "response.json"))
        assert request["messages"] == messages_for_delivery(case, variant, arm)
        assert request["response_format"] == {"type": "json_object"}
        assert record["status"] == "delivered" and raw["choices"][0]["finish_reason"] == "stop"
        serialized = json.loads(raw["choices"][0]["message"]["content"])
        assert serialized == payload
        expected = case["expected"][variant]
        gate = quote_gate(case["variants"][variant], payload)
        checked.append({**row, "target": case["targets"][variant], "expected_present": expected,
                        "raw_correct": payload["present"] == expected, "gate_accepted_support": gate,
                        "gate_correct": gate == expected,
                        "literal_quote_valid": binding.literal_quote(case["variants"][variant], payload["step"], payload["quote"]),
                        "actual_key_order": list(serialized),
                        "candidate_literal_valid": binding.literal_quote(case["variants"][variant], payload["binding"]["candidate_step"], payload["binding"]["candidate_quote"]) if arm == "entity_binding" else None})
        for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
            usages[arm][key] += (record.get("usage") or {}).get(key, 0)
        metadata[(raw.get("model"), raw.get("system_fingerprint"))] += 1
    summary = {**run_summary, "base_cases": 6, "search_embedding_judge_calls": 0, "arms": {},
               "model_metadata": [{"model": m, "system_fingerprint": f, "calls": n} for (m, f), n in metadata.items()],
               "limits": protocol["limits"], "gate_frozen_before_calls": True}
    for arm in ARMS:
        entries = [r for r in checked if r["arm"] == arm]
        summary["arms"][arm] = {"raw_correct": sum(r["raw_correct"] for r in entries), "gate_correct": sum(r["gate_correct"] for r in entries), "total": 24,
            "by_variant": {v: {"raw_correct": sum(r["raw_correct"] for r in entries if r["variant"] == v),
                                "gate_correct": sum(r["gate_correct"] for r in entries if r["variant"] == v), "total": 6} for v in VARIANTS},
            "gate_help_cells": [{"id": r["id"], "variant": r["variant"]} for r in entries if not r["raw_correct"] and r["gate_correct"]],
            "gate_harm_cells": [{"id": r["id"], "variant": r["variant"]} for r in entries if r["raw_correct"] and not r["gate_correct"]],
            "positive_decisions": sum(r["output"]["present"] for r in entries),
            "literal_valid_positive_quotes": sum(r["literal_quote_valid"] for r in entries if r["output"]["present"]),
            "usage": dict(usages[arm])}
    lookup = {(r["id"], r["variant"], r["arm"]): r for r in checked}
    summary["binding_raw_help_cells"] = sum(not lookup[(rid,v,"ordinary_review")]["raw_correct"] and lookup[(rid,v,"entity_binding")]["raw_correct"] for rid in cases for v in VARIANTS)
    summary["binding_raw_harm_cells"] = sum(lookup[(rid,v,"ordinary_review")]["raw_correct"] and not lookup[(rid,v,"entity_binding")]["raw_correct"] for rid in cases for v in VARIANTS)
    summary["binding_token_ratio"] = round(usages["entity_binding"]["total_tokens"] / usages["ordinary_review"]["total_tokens"], 4)
    access.write(OUT / "output-checks.json", checked)
    access.write(OUT / "results.json", summary)
    a, b = (summary["arms"][arm] for arm in ARMS)
    lines = ["| 条件 | 普通原判定 | 普通＋引用检查 | 实体原判定 | 实体＋引用检查 |", "|---|---:|---:|---:|---:|"]
    labels = {"supported": "原始支持", "equivalent": "别名/等义", "other_entity": "错实体", "removed": "删除支持"}
    for v in VARIANTS:
        av, bv = a["by_variant"][v], b["by_variant"][v]
        lines.append(f"| {labels[v]} | {av['raw_correct']}/6 | {av['gate_correct']}/6 | {bv['raw_correct']}/6 | {bv['gate_correct']}/6 |")
    text = f"""# 新上下文：实体绑定与原文引用检查

本轮完成48次同期deepseek调用，六个新诊断上下文，每个原始支持、别名/等义、错实体和删除支持四种条件，每种各做普通核查与实体绑定一次。普通原判定 {a['raw_correct']}/24，加入预先冻结的原文引用检查 {a['gate_correct']}/24；实体原判定 {b['raw_correct']}/24，检查后 {b['gate_correct']}/24。原baseline与前轮文件哈希保持不变，没有搜索、embedding、重试、修复或额外模型judge。

{chr(10).join(lines)}

引用检查在生成前冻结为：只有present=true且最终quote为对应step已获正文的精确非空子串，才接受支持；否则支持未通过检查。它不读取gold、正确实体名单、匹配标签或reason，不做自动找指针、标点修复、候选引用替代。支持未被接受不代表现实事实为假。普通组检查修复 {len(a['gate_help_cells'])} 个错误，误拒 {len(a['gate_harm_cells'])} 个正确判断；实体组修复 {len(b['gate_help_cells'])} 个，误拒 {len(b['gate_harm_cells'])} 个。引用真实不意味着语义支持，结果需逐例核查。

六个来源按预定哈希顺序选前六个有已获正文且有唯一可删支持关系的案例，排除全部前轮诊断和候选池ID。未按模型输出或原题成功筛选。原题、记忆和动作/观察完整保留；目标局部关系可能不同于原题。四个别名检查分别含King of Pop/Michael Jackson、Bordèu/Bordeaux、Emperor Mo/Wanyan Chenglin、Bullet Train/Maria Beetle，名称同一性明确出现于已获文本；另外两例检查subgenre/kind和日期/entered表述等价。King of Pop关系需要跨观察证据，单条真实引用并不自动覆盖整条支持链。

普通组 {a['usage']['total_tokens']} tokens，实体组 {b['usage']['total_tokens']} tokens，比例 {summary['binding_token_ratio']}。两组共同固定否定草稿与reason-last-verdict顺序。实体绑定提示/输出比普通组长，预算不是等token。标签由单个Codex在调用前审查；同源六个上下文、每格单次调用、人工证据编辑，不是全新数据集、独立标注或完整agent性能。规则未根据本轮输出修正；本轮结束后不增加调用，先分析误拒和残余语义错误。
"""
    (OUT / "report.md").write_text(text, encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("calls", "arms", "binding_raw_help_cells", "binding_raw_harm_cells", "binding_token_ratio")}, ensure_ascii=False))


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
        print(json.dumps({"new_contexts": 6, "maximum_calls": 48, "protocol_sha256": access.digest(OUT / "protocol.json")}))


if __name__ == "__main__":
    main()
