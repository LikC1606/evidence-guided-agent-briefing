#!/usr/bin/env python3
"""Method #4 of the published-baseline sweep: AFlow (MCTS over code-represented workflows).

AFlow (Zhang et al., "AFlow: Automating Agentic Workflow Generation", arXiv 2410.10762,
`FoundationAgents/AFlow`) optimizes a *workflow graph* by Monte-Carlo tree search. A binary
"modification" of the current graph is proposed by a meta-LLM given

    (a) an experience summary (which past modifications failed / succeeded and their scores),
    (b) the graph + prompt of a sampled parent round,
    (c) a log: for a few sampled *failures*, the question, the right answer and the model's final
        output,

and the candidate is kept or discarded by re-executing the graph on the held-out validation split.

Arms:

  aflow       the published loop, verbatim (`artifacts/external/AFlow`, `Optimizer.optimize("Graph")`).
  aflow_egab  the same loop with the EGAB channel on (`EGAB_CHANNEL=1`): every failure record in
              the log additionally carries `intermediate_outputs` - the values the workflow's own
              nodes actually produced on the way to the wrong answer. Derived from the evaluation
              the loop already runs, so both arms execute the identical number of rollouts and
              differ only in what the optimizer may read.

Budget: the paper searches far longer and uses GPT-4o / GPT-4o-mini. This driver uses the same code
and the same loop with a documented, reduced budget, identical in both arms.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AFLOW = ROOT / "artifacts/external/AFlow"


def seed_workspace(package: str, dataset: str) -> None:
    """Give this arm its own copy of the published template + round 1."""
    src = AFLOW / "workspace" / dataset / "workflows"
    dst = AFLOW / package / dataset / "workflows"
    if (dst / "round_1" / "graph.py").exists():
        return
    (dst).mkdir(parents=True, exist_ok=True)
    for name in ("template", "round_1"):
        shutil.copytree(src / name, dst / name, dirs_exist_ok=True)
    for name in ("round_1",):
        (dst / name / "__init__.py").write_text("")
    (dst.parent / "__init__.py").write_text("")
    (dst / "results.json").write_text("[]")
    print(f"[aflow] seeded {dst}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True, choices=["aflow", "aflow_egab"])
    ap.add_argument("--dataset", default="GSM8K")
    ap.add_argument("--package", default="", help="workspace package name (default: derived from arm)")
    ap.add_argument("--rounds", type=int, default=6)
    ap.add_argument("--sample", type=int, default=4)
    ap.add_argument("--validation-rounds", type=int, default=1)
    ap.add_argument("--concurrency", type=int, default=6)
    ap.add_argument("--model", default=os.environ.get("EGAB_MODEL", "glm-flash"))
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--eval-round", type=int, default=0,
                    help="skip the search and only score this workflow round on the test split")
    ap.add_argument("--probe", action="store_true",
                    help="just score round 1 on validation and test, then exit")
    args = ap.parse_args()

    package = args.package or f"aflow_ws_{args.arm}"
    os.environ["AFLOW_WS_PACKAGE"] = package
    os.environ["AFLOW_CONCURRENCY"] = str(args.concurrency)
    os.environ["EGAB_CHANNEL"] = "1" if args.arm == "aflow_egab" else "0"

    key = os.environ.get("OPENAI_API_KEY")
    base_url = os.environ.get("OPENAI_BASE_URL", "https://hpc-api.westlake.edu.cn/v1")
    if not key:
        raise SystemExit("OPENAI_API_KEY is not set")

    outdir = Path(args.outdir).resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    os.chdir(AFLOW)
    sys.path.insert(0, str(AFLOW))

    from scripts.async_llm import LLMsConfig
    from scripts.optimizer import Optimizer
    seed_workspace(package, args.dataset)

    models = LLMsConfig({args.model: {"api_type": "openai", "base_url": base_url,
                                      "api_key": key, "temperature": 0}})
    cfg = models.get(args.model)

    from scripts.optimizer_utils.evaluation_utils import EvaluationUtils
    eval_utils = EvaluationUtils(str(AFLOW / package / args.dataset))

    import random
    random.seed(args.seed)
    import numpy as np
    np.random.seed(args.seed)

    configs = {
        "DROP": ("qa", ["Custom", "AnswerGenerate", "ScEnsemble"]),
        "HotpotQA": ("qa", ["Custom", "AnswerGenerate", "ScEnsemble"]),
        "MATH": ("math", ["Custom", "ScEnsemble", "Programmer"]),
        "GSM8K": ("math", ["Custom", "ScEnsemble", "Programmer"]),
    }
    qtype, operators = configs[args.dataset]

    optimizer = Optimizer(
        dataset=args.dataset, question_type=qtype, opt_llm_config=cfg, exec_llm_config=cfg,
        check_convergence=False, operators=operators, optimized_path=package, sample=args.sample,
        initial_round=1, max_rounds=args.rounds, validation_rounds=args.validation_rounds)

    started = time.time()
    print(f"[aflow] arm={args.arm} egab={os.environ['EGAB_CHANNEL']} pkg={package} "
          f"model={args.model} rounds={args.rounds} concurrency={args.concurrency}", flush=True)

    if args.eval_round:
        eval_dir = outdir / f"test_round_{args.eval_round}"
        eval_dir.mkdir(parents=True, exist_ok=True)
        optimizer.graph = optimizer.graph_utils.load_graph(
            args.eval_round, f"{package}/{args.dataset}/workflows")
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        test, _, _ = loop.run_until_complete(
            eval_utils.evaluate_graph_test(optimizer, str(eval_dir), is_test=True))
        results = json.loads((AFLOW / package / args.dataset / "workflows" / "results.json").read_text())
        per_round = {}
        for r in results:
            per_round.setdefault(r["round"], []).append(r["score"])
        summary = {"arm": args.arm, "dataset": args.dataset, "model": args.model,
                   "rounds": args.rounds, "concurrency": args.concurrency,
                   "validation_round_means": {str(k): sum(v) / len(v) for k, v in per_round.items()},
                   "evaluated_round": args.eval_round,
                   "test_score_of_round": test}
        (outdir / f"{args.arm}_eval_summary.json").write_text(json.dumps(summary, indent=2))
        print(f"[aflow/eval] {args.dataset} round {args.eval_round} test {test:.4f}", flush=True)
        return

    if args.probe:
        probe_dir = outdir / "probe"
        probe_dir.mkdir(parents=True, exist_ok=True)
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        optimizer.graph = optimizer.graph_utils.load_graph(1, f"{package}/{args.dataset}/workflows")
        val = loop.run_until_complete(
            eval_utils.evaluate_graph(optimizer, str(probe_dir), 1, [], initial=True))
        optimizer.graph = optimizer.graph_utils.load_graph(1, f"{package}/{args.dataset}/workflows")
        test, _, _ = loop.run_until_complete(
            eval_utils.evaluate_graph_test(optimizer, str(probe_dir), is_test=True))
        print(f"[aflow/probe] round_1 validation={val:.4f} test={test:.4f}", flush=True)
        (outdir / "probe_summary.json").write_text(json.dumps(
            {"arm": args.arm, "dataset": args.dataset, "round1_validation": val,
             "round1_test": test}, indent=2))
        return

    optimizer.optimize("Graph")

    # ---- pick the best validation round and score it on the untouched test split ----------------
    wf = AFLOW / package / args.dataset / "workflows"
    results = json.loads((wf / "results.json").read_text())
    per_round = {}
    for r in results:
        per_round.setdefault(r["round"], []).append(r["score"])
    round_mean = {r: sum(v) / len(v) for r, v in per_round.items()}
    best_round = max(round_mean, key=lambda r: round_mean[r])
    print(f"[aflow] validation means: {round_mean} -> best round {best_round}", flush=True)

    optimizer.graph = optimizer.graph_utils.load_graph(best_round, f"{package}/{args.dataset}/workflows")
    test_dir = outdir / f"test_round_{best_round}"
    test_dir.mkdir(parents=True, exist_ok=True)
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    test_score, avg_cost, total_cost = loop.run_until_complete(
        eval_utils.evaluate_graph_test(optimizer, str(test_dir), is_test=True))

    summary = {
        "arm": args.arm, "dataset": args.dataset, "model": args.model, "rounds": args.rounds,
        "sample": args.sample, "validation_rounds": args.validation_rounds,
        "concurrency": args.concurrency, "seed": args.seed,
        "elapsed_s": round(time.time() - started, 1),
        "validation_round_means": {str(k): v for k, v in round_mean.items()},
        "best_round": best_round,
        "validation_score_of_best": round_mean[best_round],
        "test_score_of_best": test_score,
    }
    (outdir / f"{args.arm}_summary.json").write_text(json.dumps(summary, indent=2))
    print(f"[aflow/{args.arm}] validation {round_mean[best_round]:.4f} -> test {test_score:.4f} "
          f"({summary['elapsed_s']}s)", flush=True)


if __name__ == "__main__":
    main()
