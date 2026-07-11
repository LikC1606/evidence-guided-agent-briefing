import gzip
import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.external_symbolic_sources import audit_source_pool, read_pmlb_candidate


EXPECTED_COMMIT = "7c1f4bdc00136dc2e55c87fa6b8ba6e8af6d1a68"
ROOT = Path(__file__).resolve().parents[1]


def write_dataset(root: Path, name: str, metadata: str, header: str, rows: list[str]) -> None:
    dataset_root = root / "datasets" / name
    dataset_root.mkdir(parents=True)
    (dataset_root / "metadata.yaml").write_text(metadata.strip() + "\n", encoding="utf-8")
    with gzip.open(dataset_root / f"{name}.tsv.gz", "wt", encoding="utf-8", newline="") as handle:
        handle.write(header + "\n")
        handle.write("\n".join(rows) + "\n")


@pytest.fixture
def pmlb_fixture(tmp_path: Path) -> Path:
    write_dataset(
        tmp_path,
        "feynman_I_11_19",
        """
dataset: feynman_I_11_19
description: |
  Formula and simulated variable ranges given below.

  A = x1*y1+x2*y2+x3*y3

  x1 in [1.0,5.0]
  x2 in [1.0,5.0]
  x3 in [1.0,5.0]
  y1 in [1.0,5.0]
  y2 in [1.0,5.0]
  y3 in [1.0,5.0]
source: Feynman Symbolic Regression Database https://space.mit.edu/home/tegmark/aifeynman.html
publication: AI Feynman, arXiv:1905.11481
task: regression
target:
  type: continuous
  description: A
features:
  - {name: x1, type: continuous}
  - {name: x2, type: continuous}
  - {name: x3, type: continuous}
  - {name: y1, type: continuous}
  - {name: y2, type: continuous}
  - {name: y3, type: continuous}
""",
        "x1\tx2\tx3\ty1\ty2\ty3\ttarget",
        ["1\t2\t3\t4\t5\t6\t32", "2\t3\t4\t5\t6\t7\t56"],
    )
    write_dataset(
        tmp_path,
        "strogatz_lv1",
        """
dataset: strogatz_lv1
description: |
  This is one state of a two-state dynamic model.

  x' = 3*x - 2*x*y - x**2
source: https://github.com/lacava/ode-strogatz
publication: La Cava et al. 2016, doi:10.1016/j.engappai.2016.07.004
task: regression
target:
  type: continuous
  description: rate of change of x
features:
  - {name: x, type: continuous}
  - {name: y, type: continuous}
""",
        "target\tx\ty",
        [
            "-4\t1\t3",
            "-1\t2\t1",
            "0\t3\t0",
            "1\t4\t-1",
            "2\t5\t-2",
            "3\t6\t-3",
        ],
    )
    write_dataset(
        tmp_path,
        "strogatz_vdp2",
        """
dataset: strogatz_vdp2
description: |
  y' = -0.1*x
source: https://github.com/lacava/ode-strogatz
publication: La Cava et al. 2016, doi:10.1016/j.engappai.2016.07.004
task: regression
target:
  type: continuous
  description: rate of change of y
features:
  - {name: x, type: continuous}
  - {name: y, type: continuous}
""",
        "target\tx\ty",
        ["-0.1\t1\t3", "-0.2\t2\t2", "-0.3\t3\t1"],
    )
    write_dataset(
        tmp_path,
        "feynman_I_30_5",
        """
dataset: feynman_I_30_5
description: |
  theta = arcsin(lambd/(n*d))

  lambd in [1.0,2.0]
  n in [1.0,2.0]
  d in [2.0,3.0]
source: Feynman Symbolic Regression Database https://space.mit.edu/home/tegmark/aifeynman.html
publication: AI Feynman, arXiv:1905.11481
task: regression
target:
  type: continuous
  description: theta
features:
  - {name: lambd, type: continuous}
  - {name: n, type: continuous}
  - {name: d, type: continuous}
""",
        "lambd\tn\td\ttarget",
        ["1\t1\t2\t0.5", "2\t2\t3\t0.3"],
    )
    write_dataset(
        tmp_path,
        "feynman_singular",
        """
dataset: feynman_singular
description: |
  y = 1/x

  x in [-1.0,1.0]
source: Feynman Symbolic Regression Database https://space.mit.edu/home/tegmark/aifeynman.html
publication: AI Feynman, arXiv:1905.11481
task: regression
target:
  type: continuous
  description: y
features:
  - {name: x, type: continuous}
""",
        "x\ttarget",
        ["-1\t-1", "1\t1"],
    )
    write_dataset(
        tmp_path,
        "feynman_abs",
        """
dataset: feynman_abs
description: |
  y = sqrt(x**2)

  x in [-2.0,2.0]
source: Feynman Symbolic Regression Database https://space.mit.edu/home/tegmark/aifeynman.html
publication: AI Feynman, arXiv:1905.11481
task: regression
target:
  type: continuous
  description: y
features:
  - {name: x, type: continuous}
""",
        "x\ttarget",
        ["-2\t2", "2\t2"],
    )
    return tmp_path


def test_read_pmlb_candidate_pins_metadata_and_data_hashes(pmlb_fixture: Path) -> None:
    row = read_pmlb_candidate(pmlb_fixture, "feynman_I_11_19", EXPECTED_COMMIT)

    assert row["source"]["metadata_url"].endswith(
        f"/blob/{EXPECTED_COMMIT}/datasets/feynman_I_11_19/metadata.yaml"
    )
    assert len(row["source"]["metadata_sha256"]) == 64
    assert row["equation"]["original"] == "A = x1*y1+x2*y2+x3*y3"
    assert row["equation"]["canonical"] == "x0*x3 + x1*x4 + x2*x5"
    assert row["sampling"]["domain_source"] == "declared_metadata_ranges"


def test_strogatz_without_declared_ranges_uses_deterministic_robust_domain(pmlb_fixture: Path) -> None:
    row = read_pmlb_candidate(pmlb_fixture, "strogatz_lv1", EXPECTED_COMMIT)

    assert row["sampling"]["domain_source"] == "committed_data_quantile_0.005_0.995"
    assert row["sampling"]["train_domain_fraction"] == 0.6
    assert row["sampling"]["validation_domain_fraction"] == 0.8
    assert row["sampling"]["domains"]["hidden"]["x0"][0] == pytest.approx(1.025)
    assert row["sampling"]["domains"]["hidden"]["x1"][1] == pytest.approx(2.95)


def test_source_variable_renaming_is_token_safe(pmlb_fixture: Path) -> None:
    row = read_pmlb_candidate(pmlb_fixture, "feynman_I_11_19", EXPECTED_COMMIT)

    assert [item["canonical_name"] for item in row["variables"]] == [f"x{i}" for i in range(6)]
    assert row["hashes"]["expression_sha256"]
    assert row["hashes"]["behavior_sha256"]


def test_unused_source_feature_is_removed_before_canonicalization(pmlb_fixture: Path) -> None:
    row = read_pmlb_candidate(pmlb_fixture, "strogatz_vdp2", EXPECTED_COMMIT)

    assert row["variables"] == [{"source_name": "x", "canonical_name": "x0"}]
    assert row["equation"]["canonical"] == "-0.1*x0"
    assert any("Dropped unused source features: y" in note for note in row["equation"]["normalization_notes"])


def test_sympy_abs_is_serialized_in_safe_expression_syntax(pmlb_fixture: Path) -> None:
    row = read_pmlb_candidate(pmlb_fixture, "feynman_abs", EXPECTED_COMMIT)

    assert row["equation"]["canonical"] == "abs(x0)"
    assert row["hashes"]["behavior_sha256"]


def test_unsupported_inverse_trig_is_excluded(pmlb_fixture: Path) -> None:
    result = audit_source_pool(pmlb_fixture, EXPECTED_COMMIT, verify_checkout=False)
    excluded = {row["dataset_name"]: row["reason"] for row in result["excluded"]}

    assert excluded["feynman_I_30_5"] == "unsupported_function:asin"
    assert excluded["feynman_I_11_19"] == "too_many_variables:6"
    assert excluded["feynman_singular"] == "nonfinite_probe"
    assert [row["source"]["dataset_name"] for row in result["candidates"]] == [
        "feynman_abs",
        "strogatz_lv1",
        "strogatz_vdp2",
    ]


def test_audit_output_is_json_serializable(pmlb_fixture: Path) -> None:
    report = audit_source_pool(pmlb_fixture, EXPECTED_COMMIT, verify_checkout=False)

    serialized = json.dumps(report, sort_keys=True)
    assert '"status": "ok"' in serialized
    assert report["considered_counts"] == {"feynman": 4, "strogatz": 2}


def test_direct_cli_help_executes() -> None:
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "external_symbolic_sources.py"), "--help"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert "--pmlb-root" in result.stdout
