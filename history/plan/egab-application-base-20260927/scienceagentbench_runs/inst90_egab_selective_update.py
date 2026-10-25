# EGAB update: no_change
import os
from pathlib import Path

import numpy as np

DATA_DIR = Path("benchmark/datasets/jnmf_data")
OUTPUT_DIR = Path("pred_results")
N_COMPONENTS = 10
N_ITERATIONS = 500
SEED = 0


def non_negative_factorization(matrix, n_components, random_state=SEED, n_iterations=N_ITERATIONS):
    matrix = np.asarray(matrix, dtype=np.float64)
    if np.any(matrix < 0):
        raise ValueError("NMF requires non-negative input matrices.")

    n_samples, n_features = matrix.shape
    n_components = min(n_components, n_samples, n_features)
    rng = np.random.default_rng(random_state)

    W = rng.random((n_samples, n_components)) + 1e-6
    H = rng.random((n_features, n_components)) + 1e-6

    for _ in range(n_iterations):
        W_numerator = matrix @ H
        W_denominator = W @ (H.T @ H) + 1e-12
        W *= W_numerator / W_denominator

        H_numerator = matrix.T @ W
        H_denominator = H @ (W.T @ W) + 1e-12
        H *= H_numerator.T / H_denominator

    return W, H


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    X_high = np.load(DATA_DIR / "X1_conscientiousness.npy")
    X_low = np.load(DATA_DIR / "X2_conscientiousness.npy")

    W_high, H_high = non_negative_factorization(X_high, N_COMPONENTS)
    W_low, H_low = non_negative_factorization(X_low, N_COMPONENTS)

    np.save(OUTPUT_DIR / "fit_result_conscientiousness_W_high.npy", W_high)
    np.save(OUTPUT_DIR / "fit_result_conscientiousness_W_low.npy", W_low)
    np.save(OUTPUT_DIR / "fit_result_conscientiousness_H_high.npy", H_high)
    np.save(OUTPUT_DIR / "fit_result_conscientiousness_H_low.npy", H_low)


if __name__ == "__main__":
    main()