"""Seal query truth separately before calls, preserving the original freeze."""

import argparse
from pathlib import Path
import time

import run_prior_sensor_facts_construction as campaign


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("seal", "run", "analyze"))
    args = parser.parse_args()
    campaign.verify()
    seal_path = campaign.OUT / "truth_seal.json"
    if args.action == "seal":
        assert not seal_path.exists() and not (campaign.OUT / "started.jsonl").exists()
        truth_path = campaign.har.OUT / "holdout/truth.npz"
        campaign.write(seal_path, {
            "sealed_at": time.time(), "manifest_sha256": campaign.sha(campaign.OUT / "manifest.json"),
            "source_hashes": {str(p.relative_to(campaign.ROOT)): campaign.sha(p)
                              for p in (Path(__file__), truth_path)},
            "reason": "HAR truth hash sealed before new calls; original manifest preserved",
            "model_calls_before_seal": 0,
        })
        print({"stage": "truth_sealed", "model_calls": 0}, flush=True)
        return
    original_verify = campaign.verify
    def verify():
        manifest = original_verify()
        seal = campaign.read(seal_path)
        assert seal["manifest_sha256"] == campaign.sha(campaign.OUT / "manifest.json")
        for name, expected in seal["source_hashes"].items():
            assert campaign.sha(campaign.ROOT / name) == expected
        return manifest
    campaign.verify = verify
    getattr(campaign, args.action)()


if __name__ == "__main__":
    main()
