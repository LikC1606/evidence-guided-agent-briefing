#!/usr/bin/env python3
"""Shared constants for the prospective MoleculeNet state-prior block."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from rdkit import Chem
from rdkit.Chem.Scaffolds import MurckoScaffold


FACTOR_ID = "P_global_physicochemical_burden"
LITERATURE_PROBABILITY_TRUE = 10 / 14
RDKIT_VERSION = "2025.03.6"
SPLIT_CONTRACT = "egab-mol-v1"
REFERENCE_SPLIT_CONTRACT = "egab-mol-ref-v1"
ARMS = ("UNIFORM_PRIOR", "LITERATURE_PRIOR")
STRATUM_QUOTAS = {
    "shared_true": 3,
    "literature_only_true": 2,
    "shared_false": 1,
}


@dataclass(frozen=True)
class MoleculeTask:
    name: str
    task_id: str
    filename: str
    smiles_column: str
    target_column: str
    source_sha256: str
    source_url: str
    source_rows: int
    valid_rows: int
    scaffold_count: int
    split_counts: dict[str, int]
    split_class_counts: dict[str, tuple[int, int]]


TASKS = {
    "bace": MoleculeTask(
        name="bace",
        task_id="anon-molecular-endpoint-a-v1",
        filename="bace.csv",
        smiles_column="mol",
        target_column="Class",
        source_sha256="f3fb9ce90bada3e2bd6148b0df13f8f8145a357bf87df0dd5b391ede974fc737",
        source_url=(
            "https://deepchemdata.s3-us-west-1.amazonaws.com/datasets/bace.csv"
        ),
        source_rows=1513,
        valid_rows=1513,
        scaffold_count=675,
        split_counts={"train": 934, "public": 314, "hidden": 265},
        split_class_counts={
            "train": (484, 450),
            "public": (191, 123),
            "hidden": (147, 118),
        },
    ),
    "bbbp": MoleculeTask(
        name="bbbp",
        task_id="anon-molecular-endpoint-b-v1",
        filename="BBBP.csv",
        smiles_column="smiles",
        target_column="p_np",
        source_sha256="d07a38487aeac5cee5508413e468043ef3097451d2a112701c2d60be9ec6b662",
        source_url=(
            "https://deepchemdata.s3-us-west-1.amazonaws.com/datasets/BBBP.csv"
        ),
        source_rows=2050,
        valid_rows=2039,
        scaffold_count=1119,
        split_counts={"train": 1151, "public": 488, "hidden": 400},
        split_class_counts={
            "train": (288, 863),
            "public": (116, 372),
            "hidden": (75, 325),
        },
    ),
}
TASKS_BY_ID = {task.task_id: task for task in TASKS.values()}


def scaffold_key(molecule: Chem.Mol) -> str:
    scaffold = MurckoScaffold.MurckoScaffoldSmiles(mol=molecule, includeChirality=False)
    if scaffold:
        return scaffold
    return f"ACYCLIC:{Chem.MolToSmiles(molecule)}"


def hash_fraction(text: str) -> float:
    value = int.from_bytes(hashlib.sha256(text.encode("utf-8")).digest()[:8], "big")
    return value / 2**64


def target_split(task_name: str, scaffold: str) -> str:
    draw = hash_fraction(f"{SPLIT_CONTRACT}|{task_name}|{scaffold}")
    if draw < 0.6:
        return "train"
    if draw < 0.8:
        return "public"
    return "hidden"


def reference_is_test(scaffold: str) -> bool:
    return hash_fraction(f"{REFERENCE_SPLIT_CONTRACT}|{scaffold}") >= 0.75


def stratum_probabilities(literature_probability: float) -> dict[str, float]:
    if not 0.5 < literature_probability < 1.0:
        raise ValueError("literature probability must be strictly between 0.5 and 1")
    return {
        "shared_true": 0.5,
        "literature_only_true": literature_probability - 0.5,
        "shared_false": 1.0 - literature_probability,
    }


def predictive_stratum(draw: float, literature_probability: float) -> str:
    if draw < 0.5:
        return "shared_true"
    if draw < literature_probability:
        return "literature_only_true"
    return "shared_false"
