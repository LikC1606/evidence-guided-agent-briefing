#!/usr/bin/env python3
"""Paired evaluation of the three APO/ProTeGi prompts on the same LIAR test sample.

`run_apo_liar.py` reports an accuracy per arm but does not keep per-example predictions, so the
three arms cannot be compared with a paired test from its output alone. This script re-runs the
three frozen prompts - the paper's initial prompt, the optimiser's final prompt with the plain
gradient, and the optimiser's final prompt with the EGAB channel - on exactly the same 200 test
examples, stores every prediction, and reports a paired McNemar test between them.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

_spec = importlib.util.spec_from_file_location("apo", ROOT / "scripts/run_apo_liar.py")
apo = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(apo)
from analyze_reflexion_faithful import mcnemar  # noqa: E402


def optimiser_prompt(path: Path) -> str:
    state = json.loads(path.read_text())
    return state["candidates"][0]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--data-dir", default=str(ROOT / "plan/egab-reflexion-20261013/data"))
    ap.add_argument("--model", default="glm-flash")
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--test-examples", type=int, default=200)
    ap.add_argument("--seed", type=int, default=20261013)
    ap.add_argument("--timeout", type=int, default=90, help="per-request timeout in seconds")
    ap.add_argument("--max-retries", type=int, default=6,
                    help="retry cycles per example before it is recorded as unresolved")
    ap.add_argument("--arms", nargs="*", default=[],
                    help="restrict the comparison to these optimiser arms")
    ap.add_argument("--workers", type=int,
                    default=max(1, int(__import__("os").environ.get("EGAB_LLM_SLOTS", "4"))),
                    help="number of concurrent prediction threads; each holds one LLM slot")
    args = ap.parse_args()

    base = ROOT / "plan/egab-reflexion-20261013/apo_liar"
    prompts = {"zeroshot": apo.INITIAL_PROMPT}
    for arm in ("protegi", "protegi_egab", "protegi_egab_v2"):
        if args.arms and arm not in args.arms:
            continue
        state = base / arm / f"apo_liar_{arm}.state.json"
        log = base / arm / f"apo_liar_{arm}.jsonl"
        if state.exists():  # mid-run the checkpoint holds the best prompt so far
            prompts[arm] = optimiser_prompt(state)
        elif log.exists():
            prompts[arm] = json.loads(log.read_text().splitlines()[0])["prompt"]
        else:
            print(f"[paired] no prompt yet for {arm}, skipping", flush=True)
    test = apo.load_split(Path(args.data_dir) / "liar_test.jsonl", args.test_examples, args.seed)

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    for arm, prompt in prompts.items():
        out = outdir / f"paired_{arm}.json"
        if out.exists():
            print(f"[paired/{arm}] cached", flush=True)
            continue
        started = time.time()
        done = 0
        partial = outdir / f"paired_{arm}.partial.json"
        lock = threading.Lock()

        def one(example: dict) -> int:
            nonlocal done
            for attempt in range(args.max_retries):
                try:
                    pred = apo.predict(prompt, example["text"], args.model, args.temperature,
                                       timeout=args.timeout, retries=2)
                    break
                except Exception as exc:  # noqa: BLE001
                    print(f"[paired/{arm}] transient {type(exc).__name__}: retrying", flush=True)
                    time.sleep(30)
            else:
                pred = -1
                print(f"[paired/{arm}] UNRESOLVED after {args.max_retries} tries: "
                      f"{example['text'][:60]!r}", flush=True)
            with lock:
                done += 1
                if done % 20 == 0:
                    partial.write_text(json.dumps({"arm": arm, "done": done}))
                    print(f"[paired/{arm}] {done}/{len(test)}", flush=True)
            return pred

        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            preds = list(pool.map(one, test))
        unresolved = sum(pred == -1 for pred in preds)
        accuracy = sum(p == e["label"] for p, e in zip(preds, test)) / len(test)
        out.write_text(json.dumps({"arm": arm, "prompt": prompt, "predictions": preds,
                                   "labels": [e["label"] for e in test],
                                   "accuracy": accuracy, "unresolved": unresolved,
                                   "elapsed_s": round(time.time() - started, 1)}))
        print(f"[paired/{arm}] accuracy {accuracy:.3f} ({len(test)} examples, "
              f"{unresolved} unresolved)", flush=True)

    results = {arm: json.loads((outdir / f"paired_{arm}.json").read_text()) for arm in prompts}
    print("\n| arm | accuracy |", flush=True)
    for arm, row in results.items():
        correct = sum(p == l for p, l in zip(row["predictions"], row["labels"]))
        print(f"| {arm} | {correct}/{len(row['labels'])} ({row['accuracy']*100:.1f}%) |", flush=True)
    names = list(prompts)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            fixed = sum(pa != l and pb == l for pa, pb, l in
                        zip(results[a]["predictions"], results[b]["predictions"],
                            results[a]["labels"]))
            broke = sum(pa == l and pb != l for pa, pb, l in
                        zip(results[a]["predictions"], results[b]["predictions"],
                            results[a]["labels"]))
            print(f"{a} -> {b}: fixed {fixed}, broke {broke}, "
                  f"p={mcnemar(fixed, broke):.4f}", flush=True)


if __name__ == "__main__":
    main()
