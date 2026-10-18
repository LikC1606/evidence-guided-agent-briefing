"""Close a service-stopped campaign, retaining raw failures and unrun slots."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import signal
from statistics import mean
import time

import numpy as np

import run_prior_sensor_facts_construction as campaign
import run_prior_sensor_agent as original


def close(pid):
    manifest = campaign.verify()
    assert not (campaign.OUT / "analysis.json").exists()
    assert not (campaign.OUT / "service_closure.json").exists()
    command = Path(f"/proc/{pid}/cmdline").read_bytes().decode().replace("\0", " ")
    assert "launch_prior_sensor_facts_construction.py run" in command
    records = original.rows(campaign.OUT / "runs.jsonl")
    last = [r for r in records if r["model"] == "deepseek-flash"][-5:]
    assert len(last) == 5 and all(r["reply"]["status"] in ("http_error", "transport_unknown") for r in last)
    assert any(r["reply"].get("error", {}).get("http_status") == 503 for r in last)
    evidence = [{"cell_id": r["cell_id"], "status": r["reply"]["status"],
                 "error": r["reply"]["error"]} for r in last]
    os.kill(pid, signal.SIGTERM)
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        path = Path(f"/proc/{pid}/status")
        if not path.exists() or "State:\tZ" in path.read_text():
            break
        time.sleep(.1)
    else:
        raise RuntimeError("Campaign still running; closure not written")
    records = original.rows(campaign.OUT / "runs.jsonl")
    starts = original.rows(campaign.OUT / "started.jsonl")
    done = {r["cell_id"] for r in records}
    begun = {r["cell_id"] for r in starts}
    assert len(done) == len(records) and len(begun) == len(starts) and done <= begun
    closure = dict(closed_at=time.time(), reason="Five consecutive DeepSeek disconnect/502/503 outcomes; protocol permits recorded service stop",
        stopped_pid=pid, stop_signal="SIGTERM", manifest_sha256=campaign.sha(campaign.OUT / "manifest.json"),
        runs_sha256=campaign.sha(campaign.OUT / "runs.jsonl"), started_sha256=campaign.sha(campaign.OUT / "started.jsonl"),
        closure_script_sha256=campaign.sha(Path(__file__)), planned_calls=len(manifest["cells"]),
        started_calls=len(starts), saved_terminal_records=len(records),
        interrupted_unknown=sorted(begun - done), unrun=sorted({c["cell_id"] for c in manifest["cells"]} - begun),
        evidence=evidence, query_scoring_before_stop=False,
        boundary="Local requests closed. Remote completion and usage of interrupted requests are unknown. No retries or replacements.")
    campaign.write(campaign.OUT / "service_closure.json", closure)
    print(json.dumps({k: closure[k] for k in ("planned_calls", "started_calls", "saved_terminal_records", "interrupted_unknown")}))


def analyze():
    manifest = campaign.verify()
    closure = campaign.read(campaign.OUT / "service_closure.json")
    assert not (campaign.OUT / "analysis.json").exists(), "Never replace scored analysis"
    for file, key in (("manifest.json", "manifest_sha256"), ("runs.jsonl", "runs_sha256"), ("started.jsonl", "started_sha256")):
        assert campaign.sha(campaign.OUT / file) == closure[key]
    seal = campaign.read(campaign.OUT / "truth_seal.json")
    assert seal["manifest_sha256"] == closure["manifest_sha256"]
    for name, expected in seal["source_hashes"].items():
        assert campaign.sha(campaign.ROOT / name) == expected
    assert closure["closure_script_sha256"] == campaign.sha(Path(__file__))
    records = {r["cell_id"]: r for r in original.rows(campaign.OUT / "runs.jsonl")}
    har_truth = np.load(campaign.har.OUT / "holdout/truth.npz", allow_pickle=False)
    motion_truth = np.load(campaign.motion.OUT / "assets.npz", allow_pickle=False)
    truth = {"har": (har_truth["test_y"], har_truth["test_subject"]),
             "motion": (motion_truth["query_y"], motion_truth["query_subject"])}
    outputs = []
    for cell in manifest["cells"]:
        row = {k: cell[k] for k in ("cell_id", "dataset", "model", "regime", "draw", "arm", "parent_id")}
        record = records.get(cell["cell_id"])
        if record is None:
            status = "interrupted_unknown" if cell["cell_id"] in closure["interrupted_unknown"] else "not_started"
            assert status == "interrupted_unknown" or cell["cell_id"] in closure["unrun"]
            row.update(execution_valid=False, transport_status=status, finish_reason=None, usage={},
                       error="Service stop; remote outcome unknown" if status == "interrupted_unknown" else "Unrun after service stop")
        else:
            ev = record["evaluation"]
            row.update(execution_valid=ev["execution_valid"], transport_status=record["reply"]["status"],
                finish_reason=record["reply"]["finish_reason"], usage=record["reply"]["usage"], error=ev.get("error"))
            if ev["execution_valid"]:
                path = campaign.OUT / ev["query_prediction_path"]
                assert campaign.sha(path) == ev["query_prediction_sha256"]
                y, subject = truth[row["dataset"]]
                predicted = np.load(path, allow_pickle=False)
                row["query"] = campaign.har.score(y, predicted)
                row["query"]["participants"] = {str(int(s)): campaign.har.score(y[subject == s], predicted[subject == s])["macro_f1"] for s in sorted(set(subject))}
                row["validation"], row["feature_count"] = ev["validation"], ev["feature_count"]
                row["public_rotation_relative_difference"] = ev["public_rotation_relative_difference"]
        outputs.append(row)
    lookup = {r["cell_id"]: r for r in outputs}
    contrasts, quadruples, summaries = [], [], []
    for dataset in campaign.DATASETS:
        draws = 2 if dataset == "har" else 3
        for model in campaign.MODELS:
            for regime in ("native", "rotated"):
                for draw in range(draws):
                    block = {a: lookup[f"{dataset}:{model}:{regime}:{draw}:{a}"] for a in campaign.ARMS}
                    for contrast in campaign.CONTRASTS:
                        a, b = [block[arm] for arm in contrast.split("-")]
                        complete = a["execution_valid"] and b["execution_valid"]
                        contrasts.append(dict(dataset=dataset, model=model, regime=regime, draw=draw,
                            contrast=contrast, complete=complete,
                            macro_f1_delta=a["query"]["macro_f1"] - b["query"]["macro_f1"] if complete else None))
                    q = dict(dataset=dataset, model=model, regime=regime, draw=draw,
                        complete=all(r["execution_valid"] for r in block.values()),
                        fact_main=None, construction_main=None, interaction=None)
                    if q["complete"]:
                        g, f, o, fo = [block[a]["query"]["macro_f1"] for a in campaign.ARMS]
                        q.update(fact_main=((f - g) + (fo - o)) / 2,
                            construction_main=((o - g) + (fo - f)) / 2, interaction=fo - f - o + g)
                    quadruples.append(q)
                selected = [r for r in contrasts if (r["dataset"], r["model"], r["regime"]) == (dataset, model, regime)]
                complete_q = [r for r in quadruples if (r["dataset"], r["model"], r["regime"]) == (dataset, model, regime) and r["complete"]]
                pairs = {}
                for name in campaign.CONTRASTS:
                    deltas = [r["macro_f1_delta"] for r in selected if r["contrast"] == name and r["complete"]]
                    pairs[name] = dict(complete=len(deltas), mean_delta=mean(deltas) if deltas else None)
                summaries.append(dict(dataset=dataset, model=model, regime=regime, planned=draws,
                    pairs=pairs, complete_quadruples=len(complete_q),
                    factorial={name: mean(r[name] for r in complete_q) if complete_q else None
                               for name in ("fact_main", "construction_main", "interaction")}))
    result = dict(analyzed_at=time.time(), calls=closure["started_calls"], planned_calls=80,
        saved_terminal_records=closure["saved_terminal_records"], interrupted_unknown=len(closure["interrupted_unknown"]),
        unrun=len(closure["unrun"]), valid_programs=sum(r["execution_valid"] for r in outputs),
        manifest_sha256=campaign.sha(campaign.OUT / "manifest.json"), runs_sha256=campaign.sha(campaign.OUT / "runs.jsonl"),
        service_closure_sha256=campaign.sha(campaign.OUT / "service_closure.json"),
        outputs=outputs, contrasts=contrasts, quadruples=quadruples, summaries=summaries,
        interpretation="Service-stopped exploratory exact-text factorial; reused queries, incomplete coverage, no remote outcome imputation")
    campaign.write(campaign.OUT / "analysis.json", result)
    print(json.dumps({k: result[k] for k in ("calls", "planned_calls", "valid_programs", "saved_terminal_records", "interrupted_unknown", "unrun")}))
    print(json.dumps({"status_counts": dict(Counter(r["transport_status"] for r in outputs)), "summaries": summaries}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("close", "analyze"))
    parser.add_argument("--pid", type=int)
    args = parser.parse_args()
    close(args.pid) if args.action == "close" else analyze()
