#!/usr/bin/env python3
"""Method #3 of the published-baseline sweep: ADAS (Meta Agent Search) on its own benchmarks.

ADAS (Hu et al., "Automated Design of Agentic Systems", ICLR 2025, arXiv 2408.08435,
`ShengranHu/ADAS`) is a *search over agent source code*: a meta agent reads an archive of the
agent programs it has already tried (name, thought, code, and a scalar fitness string), proposes
the next one, reflects twice on it, and the candidate is scored by executing it on held-out
validation examples. Nothing in that loop is a retry of a failed example, and nothing in the
archive says *which* examples a design failed or what it produced on the way.

Arms:

  adas        the published loop, verbatim (`artifacts/external/ADAS/<domain>/search.py`)
  adas_egab   the same loop with the EGAB channel on (`EGAB_CHANNEL=1`): every evaluated solution
              carries an `evidence` field - the held-out validation failures, the answer the agent
              gave, and the intermediate outputs of each inner step - which flows into the archive
              prompt and the two reflexion prompts automatically.

The channel costs no extra model calls; the evidence is derived from the evaluation the loop
already runs. Both arms therefore spend an identical number of rollouts and differ only in what
the proposer is allowed to read.

Budget: the paper searches for 30 generations with valid_size=128. This driver uses the same code
and the same loop with a documented, reduced budget (defaults below), identical in both arms.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
ADAS = ROOT / "artifacts/external/ADAS"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True, choices=["adas", "adas_egab"])
    ap.add_argument("--domain", default="gpqa", choices=["mgsm", "gpqa"])
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--valid-size", type=int, default=16)
    ap.add_argument("--test-size", type=int, default=64)
    ap.add_argument("--generations", type=int, default=5)
    ap.add_argument("--debug-max", type=int, default=2)
    ap.add_argument("--workers", type=int, default=int(os.environ.get("EGAB_LLM_SLOTS", "4")))
    ap.add_argument("--shuffle-seed", type=int, default=0)
    ap.add_argument("--model", default=os.environ.get("EGAB_MODEL", "glm-flash"))
    args = ap.parse_args()

    os.environ["EGAB_MODEL"] = args.model
    os.environ["EGAB_CHANNEL"] = "1" if args.arm == "adas_egab" else "0"
    if not os.environ.get("OPENAI_API_KEY"):
        raise SystemExit("OPENAI_API_KEY is not set")

    outdir = Path(args.outdir).resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    os.chdir(ADAS)                       # `dataset/...` is resolved relative to the repo root
    sys.path.insert(0, str(ADAS / f"_{args.domain}"))
    import search as adas                # noqa: E402  (needs the cwd and sys.path above)

    run_args = SimpleNamespace(
        valid_size=args.valid_size, test_size=args.test_size, shuffle_seed=args.shuffle_seed,
        n_repreat=1, multiprocessing=True, max_workers=args.workers, debug=True,
        save_dir=str(outdir), expr_name=args.arm, n_generation=args.generations,
        debug_max=args.debug_max, model=args.model)
    if args.domain == "gpqa":
        run_args.data_filename = "dataset/gpqa_diamond.csv"
    print(f"[adas] arm={args.arm} egab={os.environ['EGAB_CHANNEL']} model={args.model} "
          f"valid={args.valid_size} test={args.test_size} generations={args.generations} "
          f"workers={args.workers}", flush=True)

    started = time.time()
    adas.SEARCHING_MODE = True
    adas.search(run_args)
    adas.SEARCHING_MODE = False
    adas.evaluate(run_args)

    eval_archive = json.loads(
        (outdir / f"{args.arm}_run_archive_evaluate.json").read_text())
    best = max((s.get("test_fitness", "") for s in eval_archive), key=lambda f: _median(f),
               default="")
    summary = {"arm": args.arm, "generations": args.generations, "valid_size": args.valid_size,
               "test_size": args.test_size, "model": args.model,
               "elapsed_s": round(time.time() - started, 1),
               "n_solutions": len(eval_archive),
               "best_test_fitness": best,
               "archive": [{"name": s.get("name"), "generation": s.get("generation"),
                            "fitness": s.get("fitness"), "test_fitness": s.get("test_fitness")}
                           for s in eval_archive]}
    (outdir / f"{args.arm}_summary.json").write_text(json.dumps(summary, indent=2))
    print(f"[adas/{args.arm}] best test fitness: {best}  ({summary['elapsed_s']}s)", flush=True)


def _median(fitness: str) -> float:
    try:
        return float(fitness.rsplit("Median: ", 1)[1].rstrip("%"))
    except Exception:  # noqa: BLE001
        return -1.0


if __name__ == "__main__":
    main()
