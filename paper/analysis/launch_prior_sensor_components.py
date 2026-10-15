"""Include pre-fit extraction amendments without changing frozen sources."""

import argparse
from pathlib import Path

import prior_sensor_component_transfer as data
import run_prior_sensor_components as campaign


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("freeze", "run", "analyze"))
    args = parser.parse_args()
    original_sources = campaign.source_hashes
    additional = [Path(__file__), data.REPO / "paper/analysis/prepare_prior_sensor_components.py",
                  data.REPO / "docs/prior-sensor-component-transfer-extraction-amendment.md",
                  data.OUT / "extraction_amendment.json"]
    amendment = data.read(data.OUT / "extraction_amendment.json")
    for name, expected in amendment["source_hashes"].items():
        assert data.sha(data.REPO / name) == expected
    assert data.read(data.OUT / "input_manifest.json")["extraction_amendment_sha256"] == data.sha(data.OUT / "extraction_amendment.json")
    campaign.source_hashes = lambda: {**original_sources(), **{str(p.relative_to(data.REPO)): data.sha(p) for p in additional}}
    getattr(campaign, args.action)()


if __name__ == "__main__":
    main()
