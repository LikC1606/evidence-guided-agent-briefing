#!/usr/bin/env python3
"""Re-score saved ScienceAgentBench EGAB programs at the mechanism level.

Refined knowledge-usage check: for each guidance point, extract its most distinctive
key term(s) (library/model/featurizer identifiers) and test presence in the program.
This is a mechanism indicator (did the agent surface the injected knowledge), NOT a
benchmark score — the full ScienceAgentBench eval needs the gated datasets + GPT-4o judge.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "artifacts/external/ScienceAgentBench"))
OUT = ROOT / "plan/egab-application-base-20260927/scienceagentbench_runs"

ANNOT_PARQUET = (
    "/run/determined/workdir/.cache/huggingface/hub/datasets--osunlp--ScienceAgentBench/"
    "snapshots/9c6e96c9e74572e979b0930ee735041cef528cb7/data/verified-00000-of-00001.parquet"
)

# Distinctive guidance tokens that count as "knowledge surfaced in code."
# These capture the library/model/featurizer identities the domain_knowledge names.
KEY_TERMS = {
    "MultitaskClassifier", "deepchem", "ECFP", "CircularFingerprint", "ecfp",
    "scVI", "scanpy", "AnnData", "RDKit", "rdkit", "MolFromSmiles", "xarray",
    "GeoDataFrame", "geopandas", "StatsModels", "statsmodels", "sklearn", "biopsykit",
    "xarray", "eofs", "NetCDF4", "netCDF4", "JNMF", "JointNMF", "NMF", "EOF",
}


def load_domain_knowledge(instance_id):
    import pandas as pd
    df = pd.read_parquet(ANNOT_PARQUET)
    rec = df[df["instance_id"].astype(int) == int(instance_id)].iloc[0]
    return rec["domain_knowledge"] or ""


def split_points(text):
    points = []
    for seg in re.split(r"\n(?=\d+\.\s*\*)", text.strip()):
        seg = seg.strip().lstrip("0123456789.").lstrip("*").strip()
        if seg:
            points.append(seg)
    return points


def surface_terms(program):
    return set(program) if False else set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", program))


def score_program(inst_id, arm, program):
    dk = load_domain_knowledge(inst_id)
    points = split_points(dk)
    prog_terms = surface_terms(program)
    scored = []
    surfaced = 0
    for i, p in enumerate(points, 1):
        hit = sorted(KEY_TERMS.intersection(set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", p))).intersection(prog_terms))
        if hit:
            surfaced += 1
        scored.append({"point": i, "surfaced_terms": hit})

    # Secondary signal: did the program implement the named method from scratch?
    # Some agents implement the method (e.g. JNMF) with their own function and no
    # library token, so the lexical KEY_TERMS check under-reports. Detect this.
    def_sigs = re.findall(r"def\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(", program)
    implemented = any(
        re.search(r"nmf|factor|multitask|classifier|fingerprint|eof|pca", d, re.I)
        for d in def_sigs
    )
    return {
        "instance_id": inst_id,
        "arm": arm,
        "n_points": len(points),
        "surfaced_points": surfaced,
        "surfaced_ratio": surfaced / max(len(points), 1),
        "method_implemented_from_scratch": implemented,
        "detail": scored,
    }


def main():
    results = []
    # Glob all saved program files; derive arm/id from filename (robust to
    # report files being overwritten when the same arm spans multiple instances).
    for pfile in sorted(OUT.glob("inst*_*.py")):
        stem = pfile.stem  # e.g. inst1_direct_content
        parts = stem.split("_")
        inst_id = int(parts[0][len("inst"):])
        arm = "_".join(parts[1:])
        prog = pfile.read_text()
        s = score_program(inst_id, arm, prog)
        s["program"] = True
        results.append(s)

    summary = {}
    for r in results:
        summary.setdefault(r["arm"], []).append(r)
    for arm, rows in sorted(summary.items()):
        for r in rows:
            print(f"[{arm}] inst{r['instance_id']} surface={r['surfaced_points']}/{r['n_points']} scratch_impl={r['method_implemented_from_scratch']}")

    (OUT / "mechanism_score.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
