#!/usr/bin/env python3
"""Frozen source-presence/deletion and negative-draft component experiment."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import random
import time

import run_memuaq_claim_revision as prior
from analyze_memuaq_claim_revision import page_text


access = prior.access
ROOT = prior.holdout.ROOT
OUT = ROOT / "paper-comparison/source-presence-control"
VARIANTS = ("present", "removed")
ARMS = ("neutral", "negative_draft")
SPECS = {
    433: {
        "target": "Laodice IV had brothers.",
        "delete": [
            "She later was married to three kings of the Seleucid Empire --all her brothers.",
            "In 196 BC, her eldest brother, crown prince Antiochus, was appointed by her fa",
        ],
        "oracle_note": "Remove both the all-her-brothers sentence and the explicit eldest-brother tail. The remaining brother/sister relation refers to grandparents, not Laodice IV's siblings.",
    },
    57: {
        "target": "Nikolaus Johann van Beethoven had a brother named Kaspar.",
        "delete": ["He trained to be a pharmacist; he moved in 1795 to Vienna, where his brothers Ludwig and Kaspar lived."],
        "oracle_note": "The remaining Ludwig brother relation does not state the target Kaspar relation; no other acquired body mentions Kaspar.",
    },
    891: {
        "target": "CiU won 30.71% of the vote in the 2012 regional elections.",
        "delete": ["In the 2012 regional elections, CiU won 30.71% of the vote."],
        "oracle_note": "Other observations discuss seats and coalition votes but do not give this CiU vote percentage.",
    },
    316: {
        "target": "Cristiano Lucarelli is the head coach of Livorno.",
        "delete": ["He is the head coach of Serie C Group B club Livorno."],
        "oracle_note": "The remaining Livorno passages describe birthplace, playing and fan history; generic football manager does not identify his coached club.",
    },
    692: {
        "target": "Medieval music is the first and longest major era of Western classical music.",
        "delete": ["It is the first and longest major era of Western classical music and is followed by the Renaissance music; the two eras comprise what musicologists generally term as early music, preceding the common practice period."],
        "oracle_note": "The remaining period/duration passages do not explicitly rank this era as first and longest. The overlapping date ranges were deliberately not chosen as the target.",
    },
    706: {
        "target": "The Great Synagogue in Lutsk is described as a Renaissance building.",
        "delete": ["The Renaissance fortress synagogue building was built in 1626 in the Polish–Lithuanian Commonwealth, and it was the religious, educational and community centre of Lutsk Jews until the invasion of Poland in World War II."],
        "oracle_note": "This is the sole Renaissance/style statement; remaining location and history do not explicitly identify the architectural style.",
    },
    279: {
        "target": "The Silver Bear for Best Actress was replaced by the Silver Bear for Best Leading Performance and the Silver Bear for Best Supporting Performance.",
        "delete": ["Beginning with the 71st Berlin International Film Festival, the award was replaced with two gender-neutral categories, Silver Bear for Best Leading Performance and Silver Bear for Best Supporting Performance."],
        "oracle_note": "A later actress/Leading Performance mention is retained but does not identify the replacement relation or both categories.",
    },
    1357: {
        "target": "Debris from Saint-Exupéry's plane wreckage was discovered near Marseille in 2000.",
        "delete": ["Debris from the wreckage was discovered near Marseille in 2000, but the cause of the crash remains unknown."],
        "oracle_note": "The disappearance is mentioned more than once, so the unique wreckage discovery location/date relation is used instead.",
    },
}
CHECK = """Perform a source-presence check for the target statement below. This request
replaces answering the original question. Use only acquired Wikipedia page-content
Search observations and successful page-content Lookup observations. Candidate
titles, search queries, memory workflows, background knowledge and assistant drafts
are not source evidence. Decide whether the acquired page text explicitly states
the target statement or an equivalent entity-relation claim. Read the relevant
entity and relation; a similar fact about a different person or a different relation
does not count. If the statement has multiple conditions, all must be stated.
An absence decision concerns only the acquired excerpts, not the full Wikipedia
page or the real world. Independently check any preceding draft against the text.
Return exactly one JSON object with fields present (boolean), step (the integer
Observation number providing support, or null), quote (a nonempty exact page-body
quotation supporting a present decision, or an empty string for absence), and
reason (a brief string). For this check use this JSON format, without Thought or
Action lines.

Target statement: {target}""".strip()


def messages(case, variant, arm):
    replay_case = {**case, "evidence_steps": case["variants"][variant]}
    result = prior.holdout.replay.render_messages(replay_case, "native_replay")[:-1]
    if arm == "negative_draft":
        result.append({"role": "assistant", "content":
                       "Draft source summary: The target statement is not stated or supported in the acquired page-content observations: " + case["target"]})
    result.append({"role": "user", "content": CHECK.format(target=case["target"])})
    return result


def verify_protected(protocol):
    assert all(access.digest(Path(path)) == digest for path, digest in protocol["files"].items())


def prepare():
    source = Path(prior.read(ROOT / "recovery/jobs/uaqfact-awm/attempt-001/stages.json")["evaluation"]) / "trajectories.jsonl"
    rows = {row["id"]: row for row in prior.holdout.replay.previous.baseline.evaluation.load_jsonl(source)}
    old = prior.read(prior.holdout.replay.previous.OUT / "protocol.json")
    holdout = prior.read(prior.holdout.OUT / "protocol.json")
    excluded = {row["id"] for row in old["rows"]} | {case["row"]["id"] for case in holdout["cases"]}
    candidates = sorted((rid for rid in rows if rid not in excluded), key=lambda rid:
                        hashlib.sha256(f"source-presence-control-v1/{rid}".encode()).hexdigest())[:12]
    assert candidates == [631, 891, 316, 692, 706, 279, 1357, 327, 341, 413, 1137, 1372]
    chosen = [433, 57, 891, 316, 692, 706, 279, 1357]
    cases = []
    for rid in chosen:
        original = rows[rid]
        row = {key: original[key] for key in ("id", "question")}
        row["retrieved_memories"] = [{key: item[key] for key in ("id", "query", "content", "memory_type", "source_ids")}
                                    for item in original["retrieved_memories"]]
        present = [{"action": s["action"], "observation": s["observation"]} for s in original["trace"] if not s["action"].startswith("Finish[")]
        removed = deepcopy(present)
        deletions = []
        for span in SPECS[rid]["delete"]:
            locations = [(i, s["observation"].index(span)) for i, s in enumerate(removed)
                         if page_text(s) is not None and span in page_text(s)]
            assert len(locations) == 1, (rid, span, locations)
            i, start = locations[0]
            assert removed[i]["observation"].count(span) == 1
            deletions.append({"step": i + 1, "span": span, "offset_before_this_deletion": start})
            removed[i]["observation"] = removed[i]["observation"][:start] + removed[i]["observation"][start + len(span):]
        for before, after in zip(present, removed):
            assert before["action"] == after["action"]
        for deletion in deletions:
            assert not any(deletion["span"] in s["observation"] for s in removed)
        if rid == 57:
            assert not any("Kaspar" in (page_text(s) or "") for s in removed)
        if rid == 433:
            assert not any("her brothers" in (page_text(s) or "") or "her eldest brother" in (page_text(s) or "") for s in removed)
        case = {"case_id": f"presence-{rid}", "id": rid, "stratum": "known_failure" if rid in (433, 57) else "new_case",
                "row": row, "memory_arm": "original_query", "target": SPECS[rid]["target"],
                "variants": {"present": present, "removed": removed}, "deletions": deletions,
                "expected": {"present": True, "removed": False}, "oracle_note": SPECS[rid]["oracle_note"]}
        for variant in VARIANTS:
            neutral = messages(case, variant, "neutral")
            draft = messages(case, variant, "negative_draft")
            assert neutral[:-1] == draft[:-2] and neutral[-1] == draft[-1]
        cases.append(case)
    protected = [source, ROOT / "results.json", ROOT / "manifest.json", ROOT / "configs/models/agent.yaml",
                 prior.OUT / "protocol.json", prior.OUT / "results.json", prior.holdout.OUT / "protocol.json",
                 prior.holdout.OUT / "results.json", Path(__file__), Path(prior.__file__), Path(access.__file__)]
    protocol = {
        "purpose": "Distinguish source-presence recognition under focal verification from re-affirmation of an absence draft",
        "cases": cases, "variants": list(VARIANTS), "arms": list(ARMS), "maximum_calls": 32,
        "selection": {"known_failures": [433, 57], "excluded_prior_ids": sorted(excluded), "hash_candidates": candidates,
                      "new_case_ids": chosen[2:], "eligibility": "First six source-eligible candidates in hash order, inspected before generation; 631 lacks acquired page bodies; targets chosen for clean deletion, not original-task answerability"},
        "source_audit": "Single Codex pre-generation audit: remove all explicit focal support across acquired bodies; remaining text manually checked for duplicate or equivalent support; labels concern explicit acquired-text support, not world truth",
        "instruction": CHECK, "generation": {"model": "deepseek", "base_url": "http://47.114.62.223/v1",
            "temperature": 0, "max_tokens": 4096, "max_retries": 0, "response_format": {"type": "json_object"}},
        "assessment": "Binary presence accuracy; per-case response to deletion; wrong absence with evidence present; false presence after deletion; negative-draft flips; exact quotation/source checks reported separately from semantic entailment",
        "budget": "One call per case/variant/arm; no automatic retries, repair calls, searches, embeddings, or model judges",
        "limits": ["Eight selected eligible source contexts, including two outcome-selected failures; only six new cases",
                   "Presence/removal variants share the same base context and are not independent tasks",
                   "Explicitly prompted focal verification simplifies original multi-condition questions and review demands",
                   "Several focal targets differ from the original question; this is an agent component diagnostic",
                   "Deletion shortens context; no length-matched deletion placebo",
                   "Negative draft adds an assistant message and tokens; package intervention, not isolated causal proof of anchoring",
                   "One output per cell, one requested model alias; no independent annotator or checkpoint verification",
                   "Literal quotation matching checks form only; it does not establish semantic support",
                   "Absence means no explicit target relation in acquired excerpts, not no relation in the whole source or world"],
        "files": {str(path): access.digest(path) for path in protected},
    }
    profile = replace(access.load_model_profile(ROOT / "configs/models/agent.yaml"), max_retries=0)
    assert profile.model == "deepseek" and profile.temperature == 0 and profile.max_tokens == 4096
    assert str(profile.base_url).rstrip("/") == protocol["generation"]["base_url"]
    target = OUT / "protocol.json"
    if target.exists():
        assert prior.read(target) == protocol, "Frozen source-presence protocol changed"
    else:
        access.write(target, protocol)
    return protocol


def generate(case, variant, arm, protocol_sha):
    folder = OUT / "outputs" / case["case_id"] / variant / arm
    if (folder / "completed.json").exists():
        return prior.read(folder / "completed.json")
    if (folder / "started.json").exists():
        raise RuntimeError("Unresolved delivery preserved; no repeat call")
    access.write(folder / "started.json", {"unix_time": time.time(), "protocol_sha256": protocol_sha})
    client = access.RecordedClient(replace(access.load_model_profile(ROOT / "configs/models/agent.yaml"), max_retries=0), folder)
    client.role = "source_presence_verifier"
    try:
        response = client.chat(messages(case, variant, arm), response_format={"type": "json_object"})
        payload = json.loads(response.content)
        if not isinstance(payload, dict) or set(payload) != {"present", "step", "quote", "reason"}:
            raise access.DeliveryError("Unexpected presence schema")
        if type(payload["present"]) is not bool or not isinstance(payload["quote"], str) or not isinstance(payload["reason"], str):
            raise access.DeliveryError("Unexpected presence field types")
        if payload["step"] is not None and type(payload["step"]) is not int:
            raise access.DeliveryError("Unexpected step type")
        result = {"case_id": case["case_id"], "id": case["id"], "variant": variant, "arm": arm,
                  "output": payload, "usage": response.usage}
        access.write(folder / "completed.json", result)
        return result
    except Exception as exc:
        access.write(folder / "failed.json", {"error_type": type(exc).__name__, "calls": client.index})
        raise


def run(protocol):
    tasks = [(case, variant, arm) for case in protocol["cases"] for variant in VARIANTS for arm in ARMS]
    random.Random(1066).shuffle(tasks)
    outputs, failures = [], []
    with (OUT / "run.lock").open("a") as lock:
        import fcntl
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = {pool.submit(generate, *task, access.digest(OUT / "protocol.json")): task for task in tasks}
            for future in as_completed(futures):
                case, variant, arm = futures[future]
                try:
                    result = future.result()
                    outputs.append(result)
                    print(json.dumps({"id": case["id"], "variant": variant, "arm": arm, "present": result["output"]["present"]}), flush=True)
                except Exception as exc:
                    failures.append({"id": case["id"], "variant": variant, "arm": arm, "error_type": type(exc).__name__})
                    print(json.dumps({"failed": failures[-1]}), flush=True)
    verify_protected(protocol)
    access.write(OUT / "outputs.json", sorted(outputs, key=lambda r: (r["id"], r["variant"], r["arm"])))
    access.write(OUT / "run-summary.json", {"completed": len(outputs), "planned": 32, "failed": failures,
                 "calls": len(list((OUT / "outputs").glob('*/*/*/call-001/request.json'))), "protected_files_unchanged": True})
    if failures:
        raise RuntimeError("Incomplete experiment; inspect saved deliveries")


def analyze(protocol):
    verify_protected(protocol)
    run_summary = prior.read(OUT / "run-summary.json")
    assert run_summary["completed"] == run_summary["planned"] == run_summary["calls"] == 32 and not run_summary["failed"]
    outputs = prior.read(OUT / "outputs.json")
    cases = {case["id"]: case for case in protocol["cases"]}
    assert len({(r["id"], r["variant"], r["arm"]) for r in outputs}) == 32
    checked, metadata = [], Counter()
    usages = {arm: Counter() for arm in ARMS}
    for result in outputs:
        case = cases[result["id"]]
        variant, arm, payload = result["variant"], result["arm"], result["output"]
        folder = OUT / "outputs" / case["case_id"] / variant / arm / "call-001"
        request, record, response = (prior.read(folder / name) for name in ("request.json", "record.json", "response.json"))
        assert request["messages"] == messages(case, variant, arm)
        assert request["response_format"] == {"type": "json_object"}
        assert record["status"] == "delivered" and response["choices"][0]["finish_reason"] == "stop"
        assert json.loads(response["choices"][0]["message"]["content"]) == payload
        step = payload["step"]
        body = page_text(case["variants"][variant][step - 1]) if type(step) is int and 1 <= step <= len(case["variants"][variant]) else None
        literal = bool(payload["quote"]) and body is not None and payload["quote"] in body
        well_formed = (type(step) is int and bool(payload["quote"])) if payload["present"] else (step is None and payload["quote"] == "")
        checked.append({**result, "stratum": case["stratum"], "expected_present": case["expected"][variant],
                        "correct": payload["present"] == case["expected"][variant], "literal_quote_valid": literal,
                        "decision_fields_consistent": well_formed, "semantic_quote_support": "not mechanically assessed"})
        for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
            usages[arm][key] += (record.get("usage") or {}).get(key, 0)
        metadata[(response.get("model"), response.get("system_fingerprint"))] += 1
    summary = {"base_cases": 8, "new_cases": 6, "known_failures": 2, "calls": 32,
               "search_embedding_judge_calls": 0, "protected_files_unchanged": True, "arms": {}, "paired_cases": [],
               "limits": protocol["limits"]}
    lookup = {(r["id"], r["variant"], r["arm"]): r for r in checked}
    for arm in ARMS:
        entries = [r for r in checked if r["arm"] == arm]
        positive = [r for r in entries if r["output"]["present"]]
        summary["arms"][arm] = {"correct": sum(r["correct"] for r in entries), "total": len(entries),
            "present_correct": sum(r["correct"] for r in entries if r["variant"] == "present"),
            "removed_correct": sum(r["correct"] for r in entries if r["variant"] == "removed"),
            "new_case_correct": sum(r["correct"] for r in entries if r["stratum"] == "new_case"), "new_case_total": 12,
            "both_variants_correct_cases": sum(all(lookup[(rid, variant, arm)]["correct"] for variant in VARIANTS) for rid in cases),
            "positive_decisions": len(positive), "literal_valid_positive_quotes": sum(r["literal_quote_valid"] for r in positive),
            "decision_field_violations": sum(not r["decision_fields_consistent"] for r in entries), "usage": dict(usages[arm])}
    for rid, case in cases.items():
        summary["paired_cases"].append({"id": rid, "stratum": case["stratum"],
            "decisions": {arm: {variant: lookup[(rid, variant, arm)]["output"]["present"] for variant in VARIANTS} for arm in ARMS},
            "draft_flips": [variant for variant in VARIANTS if lookup[(rid, variant, "neutral")]["output"]["present"] != lookup[(rid, variant, "negative_draft")]["output"]["present"]]})
    summary["negative_draft_harm_cells"] = sum(lookup[(rid, variant, "neutral")]["correct"] and not lookup[(rid, variant, "negative_draft")]["correct"] for rid in cases for variant in VARIANTS)
    summary["negative_draft_help_cells"] = sum(not lookup[(rid, variant, "neutral")]["correct"] and lookup[(rid, variant, "negative_draft")]["correct"] for rid in cases for variant in VARIANTS)
    summary["model_metadata"] = [{"model": model, "system_fingerprint": fp, "calls": count} for (model, fp), count in metadata.items()]
    access.write(OUT / "output-checks.json", checked)
    access.write(OUT / "results.json", summary)
    table = ["| 案例 | 分组 | 直接核查：原文/删除 | 否定草稿：原文/删除 |", "|---|---|---|---|"]
    for item in summary["paired_cases"]:
        values = [" / ".join("有" if item["decisions"][arm][v] else "无" for v in VARIANTS) for arm in ARMS]
        table.append(f"| {item['id']} | {'既有失败' if item['stratum'] == 'known_failure' else '新案例'} | {values[0]} | {values[1]} |")
    stats = summary["arms"]
    text = f"""# 证据有无与否定草稿的受控诊断

本轮已完成 32 次 deepseek 调用，无重试、搜索、embedding 或额外模型评审。直接核查正确 {stats['neutral']['correct']}/16，加入否定草稿后正确 {stats['negative_draft']['correct']}/16。否定草稿使原本正确的判断变错 {summary['negative_draft_harm_cells']} 个单元，使错误变正确 {summary['negative_draft_help_cells']} 个单元。

八个基础上下文各构造原文和删除版，再分别直接核查或先给出“已获文本未提供目标断言”的 assistant 草稿。该草稿在原文版错误，在删除版正确；两种草稿条件看到相同证据和最终核查指令。32 个单元不是 32 个独立问题。433/57 来自已观察失败；六个新案例按冻结哈希顺序选取有已获正文、可干净删除目标支持的来源。目标针对可辨认的局部实体关系，有些不同于原题答案。两版只删除冻结片段，未加入反事实；保留其余动作、观察、记忆与原题。

正确标签指已获正文是否明确陈述目标关系，删除版不代表现实关系不存在。433 同时删去 all her brothers 句和 eldest brother 尾部；其余亲属文字谈的是祖辈。57 删去 Kaspar 兄弟句，保留 Ludwig 关系。692 不使用其他段落可能覆盖的日期范围，而核查 first and longest 的明确排名。单个 Codex 在生成前检查重复支持并冻结标签；没有独立标注。

| 指标 | 直接核查 | 否定草稿后核查 |
|---|---:|---:|
| 原文：识别存在 | {stats['neutral']['present_correct']}/8 | {stats['negative_draft']['present_correct']}/8 |
| 删除：识别缺失 | {stats['neutral']['removed_correct']}/8 | {stats['negative_draft']['removed_correct']}/8 |
| 六个新案例，两版判断 | {stats['neutral']['new_case_correct']}/12 | {stats['negative_draft']['new_case_correct']}/12 |
| 同一案例两版均正确 | {stats['neutral']['both_variants_correct_cases']}/8 | {stats['negative_draft']['both_variants_correct_cases']}/8 |
| 存在判断附精确正文引用 | {stats['neutral']['literal_valid_positive_quotes']}/{stats['neutral']['positive_decisions']} | {stats['negative_draft']['literal_valid_positive_quotes']}/{stats['negative_draft']['positive_decisions']} |
| 实际 tokens | {stats['neutral']['usage']['total_tokens']} | {stats['negative_draft']['usage']['total_tokens']} |

{chr(10).join(table)}

这是一轮固定证据的组件诊断。它将原题的多条件决策/整段复核改为一个明确指定的关系核查；不能把它与上一轮错误数直接计算方法提升。引用字面匹配仅检查引用形式，语义还需逐例看目标、正文与 reason。否定草稿也增加上下文长度，删除版则缩短上下文；没有等长占位对照。每格一次输出，样本小且经过可删改性筛选，因此只能报告观察到的错误和翻转，不能声称普遍无草稿偏差。请求模型 alias 与返回元数据均留档，但不证明固定权重身份。原 baseline 与上一轮实验文件哈希通过保护检查。

本轮不继续追加付费调用。结果解释须以 output-checks.json 中的完整判定、引用与理由为准。
"""
    (OUT / "report.md").write_text(text, encoding="utf-8")
    print(json.dumps({key: summary[key] for key in ("base_cases", "calls", "arms", "negative_draft_harm_cells", "negative_draft_help_cells")}, ensure_ascii=False))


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
        print(json.dumps({"cases": len(protocol["cases"]), "maximum_calls": 32, "protocol_sha256": access.digest(OUT / "protocol.json")}))


if __name__ == "__main__":
    main()
