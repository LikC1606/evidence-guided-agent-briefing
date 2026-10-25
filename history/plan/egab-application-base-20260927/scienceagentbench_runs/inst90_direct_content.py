#!/usr/bin/env python3
import argparse
from pathlib import Path

import numpy as np


def load_matrix(path):
    matrix = np.asarray(np.load(path, allow_pickle=False), dtype=np.float64)
    if matrix.ndim != 2 or not np.isfinite(matrix).all() or matrix.min(initial=0.0) < 0:
        raise ValueError(f"{path} must contain a finite 2-D non-negative matrix")
    return matrix


def joint_nmf(x_high, x_low, n_components, iterations=3000, tolerance=1e-7, seed=0):
    if x_high.shape[0] != x_low.shape[0]:
        raise ValueError("X1 and X2 must have the same number of rows")

    rng = np.random.default_rng(seed)
    scale = 1.0 + np.sqrt(x_high.mean() + x_low.mean())
    epsilon = np.finfo(np.float64).tiny

    w = rng.random((x_high.shape[0], n_components)) * scale
    h_high = rng.random((x_high.shape[1], n_components)) * scale
    h_low = rng.random((x_low.shape[1], n_components)) * scale
    previous_error = None

    for iteration in range(iterations):
        w *= (x_high @ h_high + x_low @ h_low) / np.maximum(
            w @ h_high.T @ h_high + w @ h_low.T @ h_low, epsilon
        )
        w = np.maximum(w, epsilon)

        gram = w.T @ w
        h_high *= (w.T @ x_high).T / np.maximum(h_high @ gram, epsilon)
        h_low *= (w.T @ x_low).T / np.maximum(h_low @ gram, epsilon)
        h_high = np.maximum(h_high, epsilon)
        h_low = np.maximum(h_low, epsilon)

        error = 0.5 * (
            np.linalg.norm(x_high - w @ h_high.T, "fro") ** 2
            + np.linalg.norm(x_low - w @ h_low.T, "fro") ** 2
        )
        if previous_error is not None and abs(previous_error - error) <= tolerance * max(1.0, previous_error):
            break
        previous_error = error

    return w, h_high, h_low


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-dir", type=Path, default=Path("benchmark/datasets/jnmf_data"))
    parser.add_argument("--output-dir", type=Path, default=Path("pred_results"))
    parser.add_argument("--components", type=int, default=5)
    parser.add_argument("--iterations", type=int, default=3000)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    x_high = load_matrix(args.input_dir / "X1_conscientiousness.npy")
    x_low = load_matrix(args.input_dir / "X2_conscientiousness.npy")
    w_high, h_high, h_low = joint_nmf(
        x_high, x_low, args.components, args.iterations, seed=args.seed
    )
    w_low = w_high

    args.output_dir.mkdir(parents=True, exist_ok=True)
    np.save(args.output_dir / "fit_result_conscientiousness_W_high.npy", w_high)
    np.save(args.output_dir / "fit_result_conscientiousness_W_low.npy", w_low)
    np.save(args.output_dir / "fit_result_conscientiousness_H_high.npy", h_high)
    np.save(args.output_dir / "fit_result_conscientiousness_H_low.npy", h_low)


if __name__ == "__main__":
    main()