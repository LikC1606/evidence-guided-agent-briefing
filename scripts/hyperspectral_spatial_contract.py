#!/usr/bin/env python3
"""Shared constants for the prospective hyperspectral spatial-prior block."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass


FACTOR_ID = "P_local_spatial_context_increment"
LITERATURE_PROBABILITY_TRUE = 5 / 7
SPLIT_CONTRACT = "egab-hsi-spatial-v1"
TILE_SIZE = 8
ARMS = ("UNIFORM_PRIOR", "LITERATURE_PRIOR")
STRATUM_QUOTAS = {
    "shared_true": 3,
    "literature_only_true": 2,
    "shared_false": 1,
}


@dataclass(frozen=True)
class HyperspectralTask:
    name: str
    task_id: str
    cube_filename: str
    cube_key: str
    labels_filename: str
    labels_key: str
    cube_sha256: str
    labels_sha256: str
    source_url: str
    cube_shape: tuple[int, int, int]
    class_count: int
    labeled_pixels: int
    split_counts: dict[str, int]
    split_class_counts: dict[str, tuple[int, ...]]


TASKS = {
    "pavia": HyperspectralTask(
        name="pavia_university",
        task_id="anon-hyperspectral-scene-a-v1",
        cube_filename="PaviaU.mat",
        cube_key="paviaU",
        labels_filename="PaviaU_gt.mat",
        labels_key="paviaU_gt",
        cube_sha256="28447fa87f7a5797845e9a189c0da85e23b1d06a4ba7361e5ff44efbf834d2fb",
        labels_sha256="23f6a426928f9b32984adffe659e29f554f9fb6c93b5a107528d308d5087a829",
        source_url=(
            "https://github.com/gokriznastic/HybridSN/tree/"
            "8e9fd37cdcbff5f9717433cddb83f5215f9ec54e/data"
        ),
        cube_shape=(610, 340, 103),
        class_count=9,
        labeled_pixels=42_776,
        split_counts={"train": 25_183, "public": 8_796, "hidden": 8_797},
        split_class_counts={
            "train": (4141, 11223, 1245, 1658, 613, 2925, 672, 2146, 560),
            "public": (1241, 3491, 439, 658, 357, 1314, 307, 742, 247),
            "hidden": (1249, 3935, 415, 748, 375, 790, 351, 794, 140),
        },
    ),
    "salinas": HyperspectralTask(
        name="salinas",
        task_id="anon-hyperspectral-scene-b-v1",
        cube_filename="Salinas_corrected.mat",
        cube_key="salinas_corrected",
        labels_filename="Salinas_gt.mat",
        labels_key="salinas_gt",
        cube_sha256="5ec1c0d22f56d18ecd336f8e35735863c0f160682e04e0c18ef3f89a3334d87d",
        labels_sha256="ecfab4d31ef5553f097943235d8ea502038eb4a2067b2ad10b33e37c949955e2",
        source_url=(
            "https://github.com/gokriznastic/HybridSN/tree/"
            "8e9fd37cdcbff5f9717433cddb83f5215f9ec54e/data"
        ),
        cube_shape=(512, 217, 204),
        class_count=16,
        labeled_pixels=54_129,
        split_counts={"train": 33_077, "public": 10_855, "hidden": 10_197},
        split_class_counts={
            "train": (
                1248, 2587, 1188, 759, 1695, 2208, 1999, 6461,
                4074, 2179, 671, 1245, 610, 405, 4384, 1364,
            ),
            "public": (
                384, 377, 382, 324, 406, 832, 943, 2652,
                1155, 486, 238, 469, 130, 434, 1364, 279,
            ),
            "hidden": (
                377, 762, 406, 311, 577, 919, 637, 2158,
                974, 613, 159, 213, 176, 231, 1520, 164,
            ),
        },
    ),
}
TASKS_BY_ID = {task.task_id: task for task in TASKS.values()}


def hash_fraction(text: str) -> float:
    value = int.from_bytes(hashlib.sha256(text.encode("utf-8")).digest()[:8], "big")
    return value / 2**64


def target_split(task_name: str, axis_0: int, axis_1: int) -> str:
    tile_0 = int(axis_0) // TILE_SIZE
    tile_1 = int(axis_1) // TILE_SIZE
    draw = hash_fraction(
        f"{SPLIT_CONTRACT}|{task_name}|tile={TILE_SIZE}|{tile_0}|{tile_1}"
    )
    if draw < 0.6:
        return "train"
    if draw < 0.8:
        return "public"
    return "hidden"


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
