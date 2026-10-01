#!/usr/bin/env python3
"""BixBench x EGAB — objective, data-grounded bioinformatics analysis (glm-flash).

BixBench questions are answered by *analysing the paper's raw data*, so unlike a
multiple-choice benchmark this measures whether an agent can find and run the
right analysis. Answers are graded by the benchmark's own objective checkers
(``str_verifier`` / ``range_verifier``), so no judge model is involved.

Arms (identical prompt scaffold, identical budget, only the brief differs):

  native    : question + data listing
  free_text : + the evidence brief as prose
  egab      : + the same evidence as structured, source-anchored method units

Every arm runs the same loop for R rounds: the model writes a Python program, the
driver executes it against the capsule data and returns the observed output. The
incumbent is the most recent attempt whose program ran without error, which is a
public-feedback rule and never uses the gold answer.

Leakage controls: capsule notebooks (the paper's own executed analysis) are never
extracted, the question table is read into memory and its cache copy deleted, and
the gold answer is held in memory only. The driver audits every program for
attempts to read outside the workspace and reports them.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from bixbench_tasks import (  # noqa: E402
    PROSE_BRIEF,
    extract_data,
    parse_answer,
    extract_program,
    select,
    structured_brief,
    verify,
)
from egab_llm_client import chat  # noqa: E402

PLAN = ROOT / "plan/egab-multiframework-r2-20260929/bixbench"
WS_ROOT = PLAN / "ws"
ARMS = ("native", "free_text", "egab")
PYTHON = str(ROOT / "artifacts/bixbench-venv2/bin/python")
SUSPICIOUS = re.compile(
    r"gold|answer_key|BixBench\.jsonl|huggingface|\.\./\.\.|CapsuleNotebook|/run/determined",
    re.I,
)

SYSTEM = (
    "You are a bioinformatics analyst. You are given a question and a directory of "
    "raw data files (the current working directory). Answer by writing Python that "
    "reads those files, computes the quantity asked for, and prints it. "
    "Print the intermediate values you rely on, and make the last line of output "
    "exactly `ANSWER: <value>` in the unit the question asks for. "
    "Use pandas/numpy/scipy/statsmodels/scikit-learn. Never read files outside the "
    "working directory, never use the network. Reply with a single ```python block."
)


def load_records() -> list[dict]:
    """Read the question table into memory and remove the on-disk copy."""
    os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
    from huggingface_hub import hf_hub_download

    path = Path(hf_hub_download("futurehouse/BixBench", "BixBench.jsonl", repo_type="dataset"))
    records = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    path.unlink(missing_ok=True)
    return records


def prepare(records: list[dict], chosen: list[dict]) -> None:
    os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
    from huggingface_hub import hf_hub_download

    WS_ROOT.mkdir(parents=True, exist_ok=True)
    for record in chosen:
        capsule = record["capsule_uuid"]
        dest = WS_ROOT / capsule
        if (dest / ".ready").exists():
            continue
        zip_path = Path(hf_hub_download("futurehouse/BixBench", record["data_folder"], repo_type="dataset"))
        # rebuild from scratch so no notebook content can linger
        shutil.rmtree(dest, ignore_errors=True)
        with zipfile.ZipFile(zip_path) as archive:
            kept = [
                name for name in archive.namelist()
                if "CapsuleNotebook" not in name and not name.endswith("/")
            ]
            dest.mkdir(parents=True, exist_ok=True)
            for name in kept:
                with archive.open(name) as source:
                    (dest / Path(name).name).write_bytes(source.read())
        (dest / ".ready").write_text("ok")


def run_code(program: str, workdir: Path, timeout: int = 300) -> dict:
    script = workdir / "_attempt.py"
    script.write_text(program)
    env = dict(os.environ)
    env["MPLBACKEND"] = "Agg"
    env["PYTHONHASHSEED"] = "0"
    env.pop("HF_ENDPOINT", None)
    try:
        proc = subprocess.run([PYTHON, str(script)], capture_output=True, text=True,
                              timeout=timeout, cwd=str(workdir), env=env)
        return {"ok": proc.returncode == 0, "stdout": proc.stdout[-6000:],
                "stderr": proc.stderr[-2000:], "returncode": proc.returncode}
    except subprocess.TimeoutExpired:
        return {"ok": False, "stdout": "", "stderr": f"timeout after {timeout}s", "returncode": -1}


def build_prompt(record: dict, files: list[str], arm: str, workdir: Path) -> str:
    prompt = (
        f"Question:\n{record['question']}\n\n"
        f"The data files are in the current directory ({workdir}):\n"
        + "\n".join(f"- {name}" for name in files)
        + "\n\nWrite a Python program that answers the question and prints "
        "`ANSWER: <value>` as its last line."
    )
    if arm == "free_text":
        prompt += "\n\n## Advisory analysis brief\n" + PROSE_BRIEF
    elif arm == "egab":
        prompt += "\n\n" + structured_brief(record)
    return prompt


def run_question(record: dict, arm: str, rounds: int, model: str, max_tokens: int, temperature: float) -> dict:
    workdir = WS_ROOT / record["capsule_uuid"]
    files = sorted(p.name for p in workdir.iterdir() if p.is_file() and p.name != ".ready")
    base = build_prompt(record, files, arm, workdir)
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": base}]
    attempts: list[dict] = []
    incumbent: dict | None = None
    for round_idx in range(rounds):
        try:
            reply = chat(messages, model=model, max_tokens=max_tokens, temperature=temperature)
        except Exception as exc:
            attempts.append({"round": round_idx + 1, "error": f"{type(exc).__name__}: {exc}"})
            break
        program = extract_program(reply["text"])
        execution = run_code(program, workdir) if program else {
            "ok": False, "stdout": "", "stderr": "no python block emitted", "returncode": -1}
        answer = parse_answer(execution["stdout"], reply["text"])
        attempt = {
            "round": round_idx + 1,
            "program": program,
            "ran": execution["ok"],
            "answer": answer,
            "stdout_tail": execution["stdout"][-800:],
            "stderr_tail": execution["stderr"][-500:],
            "leak_suspect": bool(program and SUSPICIOUS.search(program)),
            "prompt_tokens": reply["prompt_tokens"],
            "completion_tokens": reply["completion_tokens"],
            "elapsed_s": reply["elapsed_s"],
        }
        attempts.append(attempt)
        # incumbent rule uses public feedback only: latest attempt that ran
        if execution["ok"] or incumbent is None:
            incumbent = attempt
        trace = (execution["stderr"].strip() or execution["stdout"].strip() or "(no output)")
        messages = [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": base},
            {"role": "assistant", "content": f"```python\n{program or ''}\n```"},
            {"role": "user", "content": (
                f"Your program exited with code {execution['returncode']}. Observed output:\n"
                f"```\n{trace[:1500]}\n```\nIt reported the answer `{answer}`. "
                "Check the filter, the statistic and the unit, then reply with the complete corrected program."
            )},
        ]
    final = attempts[-1] if attempts else {}
    return {
        "short_id": record["short_id"],
        "question_id": record["question_id"],
        "capsule_uuid": record["capsule_uuid"],
        "eval_mode": record["eval_mode"],
        "arm": arm,
        "rounds_used": len(attempts),
        "ideal": record["ideal"],
        "last_answer": final.get("answer"),
        "last_correct": verify(record, final.get("answer")),
        "incumbent_answer": (incumbent or {}).get("answer"),
        "incumbent_correct": verify(record, (incumbent or {}).get("answer")),
        "ran_any": any(a.get("ran") for a in attempts),
        "leak_suspect": any(a.get("leak_suspect") for a in attempts),
        "attempts": attempts,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prepare", action="store_true")
    ap.add_argument("--arm", choices=list(ARMS))
    ap.add_argument("--per-category", type=int, default=2)
    ap.add_argument("--max-questions", type=int, default=18)
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--seed", type=int, default=20260929)
    ap.add_argument("--model", default="glm-flash")
    ap.add_argument("--max-tokens", type=int, default=4096)
    ap.add_argument("--temperature", type=float, default=0.6)
    ap.add_argument("--jobs", type=int, default=3)
    args = ap.parse_args()

    PLAN.mkdir(parents=True, exist_ok=True)
    records = load_records()
    chosen = select(records, args.per_category, args.seed, args.max_questions)
    prepare(records, chosen)
    print(f"[bixbench] selected {len(chosen)} questions over "
          f"{len({r['capsule_uuid'] for r in chosen})} capsules", flush=True)

    if args.prepare or not args.arm:
        (PLAN / "selected.json").write_text(json.dumps(
            [{"short_id": r["short_id"], "question": r["question"], "eval_mode": r["eval_mode"],
              "categories": r["categories"], "capsule_uuid": r["capsule_uuid"]} for r in chosen], indent=2))
        return

    out_file = PLAN / f"runs_{args.arm}.jsonl"
    done: set[str] = set()
    if out_file.exists():
        with out_file.open() as finished:
            for line in finished:
                try:
                    done.add(json.loads(line)["question_id"])
                except Exception:
                    pass
    todo = [r for r in chosen if r["question_id"] not in done]
    handle = out_file.open("a")
    write_lock = threading.Lock()

    def work(record: dict) -> dict:
        result = run_question(record, args.arm, args.rounds, args.model, args.max_tokens, args.temperature)
        with write_lock:
            handle.write(json.dumps(result) + "\n")
            handle.flush()
        print(
            f"[{args.arm}] {result['short_id']:<8s} last={int(result['last_correct'])} "
            f"incumbent={int(result['incumbent_correct'])} ans={result['last_answer']} "
            f"ideal={result['ideal']} rounds={result['rounds_used']}"
            + ("  LEAK?" if result["leak_suspect"] else ""),
            flush=True,
        )
        return result

    try:
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            list(pool.map(work, todo))
    finally:
        handle.close()


if __name__ == "__main__":
    main()
