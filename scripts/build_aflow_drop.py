#!/usr/bin/env python3
"""Build the AFlow DROP splits from the original `ucinlp/drop` release.

AFlow ships its benchmark data on Google Drive, which is not reachable from this host, so the
DROP splits are rebuilt from the published dataset itself. The schema is the one
`benchmarks/drop.py` reads:

    {"context": "<passage>\n\nQuestion: <question>", "ref_text": "<span1> | <span2>"}

Splits are taken positionally (validation = rows 0..N-1, test = rows N..N+M-1) so neither arm can
see a favourable selection.
"""
import argparse
import json
from pathlib import Path

import pandas as pd


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--parquet", default="/tmp/drop_val.parquet")
    ap.add_argument("--outdir", default="artifacts/external/AFlow/data/datasets")
    ap.add_argument("--valid-size", type=int, default=64)
    ap.add_argument("--test-size", type=int, default=128)
    args = ap.parse_args()

    df = pd.read_parquet(args.parquet)
    out = Path(args.outdir)
    out.mkdir(parents=True, exist_ok=True)

    rows = []
    for _, r in df.iterrows():
        spans = [str(s) for s in list(r["answers_spans"]["spans"]) if str(s).strip()]
        if not spans:
            continue
        rows.append({"context": f"{r['passage']}\n\nQuestion: {r['question']}",
                     "ref_text": " | ".join(spans)})

    need = args.valid_size + args.test_size
    if len(rows) < need:
        raise SystemExit(f"only {len(rows)} usable rows, need {need}")

    for name, part in (("validate", rows[:args.valid_size]),
                       ("test", rows[args.valid_size:need])):
        path = out / f"drop_{name}.jsonl"
        with path.open("w") as f:
            for row in part:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"{path}: {len(part)} rows")


if __name__ == "__main__":
    main()
