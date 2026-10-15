#!/usr/bin/env python3
"""Reflexion (faithful) on HotPotQA - one of the two interactive datasets in Reflexion's paper.

Reflexion (Shinn et al., NeurIPS 2023, arXiv 2303.11366) evaluates on HotPotQA, ALFWorld, and
HumanEval/MBPP. For HotPotQA the paper retries the question after an *incorrect* answer and feeds
back a natural-language self-reflection; the binary correctness signal comes from the environment
(here: exact match against the gold answer), not from the agent.

  react           : one attempt, ReAct-style reasoning over the given paragraphs (Reflexion's base)
  reflexion       : up to `trials` attempts; a failed attempt is followed by a self-reflection
                    stored in a short memory and prepended to the next attempt
  reflexion_egab  : the same loop plus the EGAB diagnostic channel at the reflection step

The EGAB channel withholds the gold answer and the gold supporting set. It reports only the
oracle's *verdict* on the agent's own output: whether the answer matched, and how much of the
supporting evidence the agent cited is actually supporting (a scalar), plus the titles the agent
relied on that the oracle does not treat as supporting. That is the HotPotQA analogue of "the
failing inputs and your own returned values" in the code setting.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from egab_llm_client import chat  # noqa: E402
def _think_extra() -> dict:
    """Disable the model's thinking channel unless EGAB_THINK=1.

    With thinking on, glm-flash spends the entire completion budget on `reasoning` and returns an
    empty `content`; on the newest LeetCode Hard statements that happens at every size up to the
    32k cap, so every call fails. This mirrors the SciCode driver's flag.
    """
    on = str(os.environ.get("EGAB_THINK", "0")).strip().lower() not in ("", "0", "no", "false", "off")
    return {"chat_template_kwargs": {"enable_thinking": on}}


def _chat(messages, **kwargs):
    kwargs.setdefault("extra_body", _think_extra())
    return chat(messages, **kwargs)


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA = ROOT / "plan/egab-reflexion-20261013/data"

SYSTEM = (
    "You answer multi-hop questions using only the supplied paragraphs. Think step by step, then "
    "cite the paragraphs you used, then give the answer. Finish with exactly two lines:\n"
    "Supporting: <title 1>; <title 2>\n"
    "Answer: <the shortest possible answer - for comparison questions just `yes` or `no`; "
    "otherwise just the entity, date or number, with no sentence around it>"
)

REFLECT_SYSTEM = (
    "You are reflecting on a failed question so that the next attempt gets it right. Be specific "
    "about which reasoning step or which paragraph was mishandled. Three lines at most."
)


class Transient(Exception):
    """An LLM call failed after the client's own retries; the task must be re-run, not scored."""


class QuestionTask:
    def __init__(self, task_id: str, question: str, answer: str, titles: list[str],
                 sentences: list[list[str]], gold_titles: list[str], level: str):
        self.task_id = task_id
        self.question = question
        self.answer = answer
        self.titles = titles
        self.sentences = sentences
        self.gold_titles = gold_titles
        self.level = level

    def context(self) -> str:
        blocks = []
        for title, sents in zip(self.titles, self.sentences):
            blocks.append(f"### {title}\n" + " ".join(sents))
        return "\n\n".join(blocks)


# --------------------------------------------------------------------------------------
# data
# --------------------------------------------------------------------------------------

def load_hotpotqa(path: Path, limit: int = 0, seed: int = 20261013) -> list[QuestionTask]:
    import pyarrow.parquet as pq

    rows = pq.read_table(path).to_pylist()
    tasks = []
    for r in rows:
        ctx = r["context"]
        facts = r["supporting_facts"]
        tasks.append(QuestionTask(
            task_id=f"hotpot/{r['id']}", question=r["question"].strip(), answer=str(r["answer"]),
            titles=list(ctx["title"]), sentences=[list(s) for s in ctx["sentences"]],
            gold_titles=[t for t in dict.fromkeys(facts["title"])], level=r.get("level", "")))
    tasks.sort(key=lambda t: t.task_id)
    if limit and limit < len(tasks):
        tasks = sorted(random.Random(seed).sample(tasks, limit), key=lambda t: t.task_id)
    return tasks


# --------------------------------------------------------------------------------------
# scoring and parsing
# --------------------------------------------------------------------------------------

_ARTICLES = re.compile(r"\b(a|an|the)\b")
_PUNCT = re.compile(r"[^\w\s]")


def normalize(text: str) -> str:
    text = text.lower().strip()
    text = _PUNCT.sub(" ", text)
    text = _ARTICLES.sub(" ", text)
    return " ".join(text.split())


def exact_match(prediction: str, gold: str) -> bool:
    return bool(normalize(prediction)) and normalize(prediction) == normalize(gold)


_ANSWER = re.compile(r"^\s*Answer\s*:\s*(.+?)\s*$", re.I | re.M)
_SUPPORT = re.compile(r"^\s*Supporting\s*:\s*(.+?)\s*$", re.I | re.M)


def parse_reply(text: str) -> tuple[str, list[str]]:
    answers = _ANSWER.findall(text)
    answer = answers[-1].strip() if answers else text.strip().splitlines()[-1].strip()
    answer = answer.strip(" .").strip()
    supports = _SUPPORT.findall(text)
    cited = []
    for block in supports[-1:] if supports else []:
        cited = [t.strip() for t in re.split(r"[;|,]", block) if t.strip()]
    return answer, cited


def egab_evidence(task: QuestionTask, answer: str, cited: list[str], n_titles: int) -> str:
    """Oracle verdict on the agent's own output; never the gold answer or the gold title set."""
    gold = {normalize(t) for t in task.gold_titles}
    hits = [t for t in cited if normalize(t) in gold]
    misses = [t for t in cited if normalize(t) not in gold]
    lines = [
        "EGAB diagnostic feedback. A hidden oracle graded your answer against its own reference "
        "answer, and it did not match. The reference answer and the reference evidence set are "
        "NOT shown - only the verdict on your own output.",
        f"- you cited {len(cited)} paragraphs; {len(hits)} of them are paragraphs the oracle "
        f"treats as supporting, {len(misses)} are not",
    ]
    for title in misses[:3]:
        lines.append(f"- `{title}` is not an oracle-supporting paragraph")
    if not cited:
        lines.append("- your reply did not name any supporting paragraph at all")
    lines.append(f"- the question's paragraphs are available in full in the task text "
                 f"({n_titles} of them)")
    return "\n".join(lines)


VERIFIER_SYSTEM = (
    "You are an independent reader. You answer a question from supplied paragraphs using only "
    "those paragraphs. Think step by step, then finish with exactly two lines:\n"
    "Supporting: <title 1>; <title 2>\n"
    "Answer: <the shortest possible answer - for comparison questions just `yes` or `no`; "
    "otherwise just the entity, date or number, with no sentence around it>"
)


def second_opinion(task: QuestionTask, model: str, temperature: float) -> dict:
    """An independent verifier answers the same question from the same paragraphs.

    This is what the reflection loop cannot generate for itself: it is a reading of the identical
    evidence by a reader that has not seen the agent's answer, so its disagreement is new
    information rather than a restatement of the agent's own trace. No gold value is involved.
    """
    reply = _chat([{"role": "system", "content": VERIFIER_SYSTEM},
                  {"role": "user", "content": f"## Paragraphs\n\n{task.context()}\n\n"
                                              f"## Question\n\n{task.question}"}],
                 model=model, max_tokens=1024, temperature=min(temperature, 0.3))
    answer, cited = parse_reply(reply["text"])
    return {"answer": answer, "cited": cited}


def verifier_evidence(task: QuestionTask, agent_answer: str, opinion: dict) -> str:
    agrees = exact_match(opinion["answer"], agent_answer)
    lines = ["", "EGAB independent re-read. A second reader - a different model, which never saw "
             "your answer - was given the same paragraphs and the same question and answered it "
             "itself. Its answer and the paragraphs it relied on are new evidence, not a summary "
             "of your own trace:"]
    if agrees:
        lines.append(f"- the second reader agrees with your answer (`{opinion['answer']}`), so the "
                     "disagreement is with the oracle and probably lies in the reading of the "
                     "paragraphs")
    else:
        lines.append(f"- the second reader concluded a different answer: `{opinion['answer']}` "
                     f"(you said `{agent_answer}`)")
    if opinion["cited"]:
        gold = {normalize(t) for t in task.gold_titles}
        lines.append("- it based that on: " + ", ".join(
            f"`{t}`" + ("" if normalize(t) in gold else " (which the oracle does not treat as "
                                                        "supporting)") for t in opinion["cited"][:4]))
    return "\n".join(lines)


# --------------------------------------------------------------------------------------
# the loop
# --------------------------------------------------------------------------------------

def build_prompt(task: QuestionTask, memory: str) -> str:
    parts = [f"## Paragraphs\n\n{task.context()}",
             f"## Question\n\n{task.question}"]
    if memory:
        parts.append("## Notes from earlier failed attempts\n" + memory)
    parts.append("Reason step by step, then finish with the `Supporting:` and `Answer:` lines.")
    return "\n\n".join(parts)


def run_task(task: QuestionTask, arm: str, trials: int, model: str, temperature: float,
             max_tokens: int, verifier_model: str = "") -> dict:
    memory = ""
    records: list[dict] = []
    for trial in range(trials):
        try:
            reply = _chat([{"role": "system", "content": SYSTEM},
                          {"role": "user", "content": build_prompt(task, memory)}],
                         model=model, max_tokens=max_tokens, temperature=temperature)
        except Exception as exc:  # noqa: BLE001
            raise Transient(f"{type(exc).__name__}: {exc}"[:300]) from exc
        answer, cited = parse_reply(reply["text"])
        solved = exact_match(answer, task.answer)
        records.append({"trial": trial + 1, "answer": answer, "cited": cited, "solved": solved,
                        "prompt_tokens": reply["prompt_tokens"],
                        "completion_tokens": reply["completion_tokens"]})
        if solved or arm == "react":
            break
        user = (f"The question was:\n\n{task.question}\n\nYour answer was: {answer}\n"
                f"You cited: {', '.join(cited) if cited else '(none)'}\n\n"
                "An oracle says this answer is wrong.")
        if arm == "reflexion_egab":
            user += "\n\n" + egab_evidence(task, answer, cited, len(task.titles))
        if arm == "reflexion_egab_v2":
            user += "\n\n" + egab_evidence(task, answer, cited, len(task.titles))
            try:
                opinion = second_opinion(task, verifier_model, temperature)
            except Exception as exc:  # noqa: BLE001
                raise Transient(f"verifier: {type(exc).__name__}: {exc}"[:200]) from exc
            records[-1]["verifier_answer"] = opinion["answer"]
            user += verifier_evidence(task, answer, opinion)
        user += "\n\nWrite the reflection."
        try:
            ref = _chat([{"role": "system", "content": REFLECT_SYSTEM},
                        {"role": "user", "content": user}],
                       model=model, max_tokens=min(max_tokens, 512), temperature=temperature)
        except Exception:  # noqa: BLE001
            raise Transient("reflection call failed") from None
        memory = ref["text"].strip()[:1200]
        records[-1]["reflection"] = memory
    solved = any(r.get("solved") for r in records)
    first = bool(records and records[0].get("solved"))
    return {"task_id": task.task_id, "arm": arm, "level": task.level,
            "n_trials": len(records), "solved": solved, "first_trial_solved": first,
            "records": records}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True,
                    choices=["react", "reflexion", "reflexion_egab", "reflexion_egab_v2"])
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--data-dir", default=str(DEFAULT_DATA))
    ap.add_argument("--trials", type=int, default=4)
    ap.add_argument("--limit", type=int, default=100)
    ap.add_argument("--model", default="glm-flash")
    ap.add_argument("--verifier-model", default="deepseek")
    ap.add_argument("--temperature", type=float, default=0.6)
    ap.add_argument("--max-tokens", type=int, default=1024)
    ap.add_argument("--seed", type=int, default=20261013)
    args = ap.parse_args()

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    out = outdir / f"runs_hotpotqa_{args.arm}.jsonl"
    done = set()
    if out.exists():
        for line in out.open():
            try:
                row = json.loads(line)
            except Exception:
                pass
            else:
                if not any(rec.get("error") for rec in row.get("records", [])):
                    done.add(row["task_id"])
    tasks = load_hotpotqa(Path(args.data_dir) / "hotpot_distractor_val.parquet",
                          args.limit, args.seed)
    print(f"[hotpotqa/{args.arm}] {len(tasks)} tasks, {len(done)} already done", flush=True)
    with out.open("a") as fh:
        for task in tasks:
            if task.task_id in done:
                continue
            started = time.time()
            try:
                rec = run_task(task, args.arm, args.trials, args.model, args.temperature,
                               args.max_tokens, args.verifier_model)
            except Transient as exc:
                print(f"[hotpotqa/{args.arm}] {task.task_id} deferred: {exc}", flush=True)
                continue
            rec["elapsed_s"] = round(time.time() - started, 1)
            fh.write(json.dumps(rec) + "\n")
            fh.flush()
            print(f"[hotpotqa/{args.arm}] {task.task_id} solved={rec['solved']} "
                  f"trials={rec['n_trials']} {rec['elapsed_s']}s", flush=True)


if __name__ == "__main__":
    main()
