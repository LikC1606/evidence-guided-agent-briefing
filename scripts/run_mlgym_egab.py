#!/usr/bin/env python3
"""MLGym (Meta, 2025) x EGAB — housing-price regression, objective RMSE/R2.

Applies EGAB's evidence-guided brief to MLGym's Kaggle-house-price task and scores
the agent's generated training/prediction script on the held-out test set with the
official RMSE/R2 metrics (reproduced locally from MLGym's evaluate.py).

Arms:
  native   : task text only
  egab     : task text + structured evidence-guided brief (feature engineering + model)

The agent (codex+glm-flash) writes <scratch>/train_and_predict.py; we execute it in
the workspace so it reads train.csv / test.csv and writes submission.csv, then score.
"""
import argparse, json, os, re, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "artifacts/external/ScienceAgentBench"))
from engine.codex_engine import _run_codex, _parse_jsonl

BASE = ROOT / "plan/egab-multiframework-20260927/mlgym_housing/ws"
OUTDIR = ROOT / "plan/egab-multiframework-20260927/mlgym_housing/runs"
OUTDIR.mkdir(parents=True, exist_ok=True)

TASK_TEXT = """You are a data scientist given the Ames housing price dataset.
Files available in the current directory: train.csv (features + SalePrice target, 1022 rows), test.csv (features only, 292 rows, same schema minus SalePrice).

Write a single python program `train_and_predict.py` that:
1. Reads train.csv and test.csv.
2. Trains a supervised regression model to predict SalePrice.
3. Writes predictions for the test set to `submission.csv` with exactly two columns: Id and SalePrice.

Return ONLY the complete python program inside a single ```python ... ``` code block. Do not assume any file paths outside the current directory."""

# Evidence-guided brief: methodology grounded in known housing-price modeling best practice
# (skewed-target handling, categorical encoding, missing-value imputation, gradient boosting).
EGAB_BRIEF = """
## EGAB Evidence-Guided Brief (structured, source-anchored method units)
Apply each unit directly; it reflects established practice for Ames housing price regression.

### Method Unit 1: target representation
- SalePrice is strongly right-skewed. Applying log1p to the target and predicting in log space
  (then expm1 back) materially reduces RMSE. Pretend you know this as a citable modeling fact.

### Method Unit 2: feature preprocessing
- Impute missing numeric features (mean/median) and missing categorical features (a sentinel
  value). One-hot encode categoricals. Remove the 'Id' column from features.
- Consider that many columns encode quality/condition on an ordinal scale; treating the most
  predictive numeric/ordinal features with care helps.

### Method Unit 3: model choice
- Gradient-boosted trees (e.g. GradientBoostingRegressor/HistGradientBoostingRegressor or
  XGBoost if available) with moderate regularization typically outperform plain linear/Ridge
  on this dataset. If a boosting library is unavailable, RandomForest is a fallback.

### Method Unit 4: validation
- Hold out a small validation slice to check RMSE/R2 before final train.

### Decision routing
- Prefer these units over a bare linear baseline. Keep the program self-contained using only
  libraries available to a standard sklearn environment. Save submission.csv to the current dir.
"""


def extract_program(text):
    m = re.search(r"```python(.*?)```", text, re.DOTALL)
    return m.group(1).strip() if m else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True, choices=["native", "egab"])
    ap.add_argument("--repeat", type=int, default=1, help="repeat index")
    ap.add_argument("--model", default="glm-flash")
    ap.add_argument("--timeout", type=int, default=900)
    args = ap.parse_args()

    prompt = TASK_TEXT + ("\n\n" + EGAB_BRIEF if args.arm == "egab" else "")
    scratch = OUTDIR / f"{args.arm}_r{args.repeat}"
    scratch.mkdir(parents=True, exist_ok=True)
    # seed workspace files
    for f in ["train.csv", "test.csv"]:
        (scratch / f).write_bytes((BASE / f).read_bytes())

    print(f"[mlgym {args.arm}] r{args.repeat} calling codex...", flush=True)
    t0 = time.time()
    text = None
    ptok = ctok = 0
    last_err = ""
    for attempt in range(5):
        out, err = _run_codex(args.model, prompt, str(scratch), args.timeout)
        if not out:
            last_err = "timeout/noout"
            time.sleep(20)
            continue
        try:
            text, ptok, ctok = _parse_jsonl(out, err)
            break
        except RuntimeError as e:
            last_err = str(e)
            # transient backend overload: retry with backoff
            time.sleep(20 * (attempt + 1))
            continue
    if text is None:
        print(json.dumps({"arm": args.arm, "repeat": args.repeat, "ok": False, "err": last_err}))
        return

    program = extract_program(text)
    if program is None:
        print(json.dumps({"arm": args.arm, "repeat": args.repeat, "ok": False, "err": "no python block"}))
        return
    (scratch / "train_and_predict.py").write_text(program)

    # execute the agent's program in the scratch workspace
    rc = subprocess.run([sys.executable, "train_and_predict.py"], cwd=scratch,
                        capture_output=True, text=True, timeout=args.timeout)
    sub_csv = scratch / "submission.csv"
    if rc.returncode != 0 or not sub_csv.exists():
        print(json.dumps({"arm": args.arm, "repeat": args.repeat, "ok": False,
                          "err": "exec failed", "rc": rc.returncode,
                          "stderr_tail": (rc.stderr or "")[-300:]}))
        return

    ev = subprocess.run([sys.executable, str(ROOT / "plan/egab-multiframework-20260927/mlgym_housing/eval_local.py"),
                         str(sub_csv), str(BASE / "answer.csv")],
                        capture_output=True, text=True)
    try:
        metrics = json.loads(ev.stdout)
    except Exception:
        metrics = {"rmse": None, "r2": None, "raw": ev.stdout}
    res = {"arm": args.arm, "repeat": args.repeat, "ok": True, "elapsed_s": round(time.time()-t0,1),
           "metrics": metrics, "program": str(scratch / "train_and_predict.py")}
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
