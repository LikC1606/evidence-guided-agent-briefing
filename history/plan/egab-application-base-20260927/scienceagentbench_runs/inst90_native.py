from pathlib import Path
import numpy as np

DATA_DIR = Path("benchmark/datasets/jnmf_data")
OUTPUT_DIR = Path("pred_results")
N_COMPONENTS = 10
N_ITERATIONS = 500
SEED = 0


def nmf(matrix, n_components=N_COMPONENTS, n_iterations=N_ITERATIONS, seed=SEED):
    matrix = np.asarray(matrix, dtype=np.float64)
    if matrix.ndim != 2 or not np.isfinite(matrix).all() or matrix.min(initial=0.0) < 0:
        raise ValueError("Expected a finite, 2-D, non-negative matrix")

    n_samples, n_features = matrix.shape
    n_components = min(n_components, n_samples, n_features)
    rng = np.random.default_rng(seed)

    W = rng.random((n_samples, n_components)) + 1e-6
    H = rng.random((n_features, n_components)) + 1e-6
    epsilon = np.finfo(np.float64).tiny

    for _ in range(n_iterations):
        W *= (matrix @ H) / np.maximum(W @ (H.T @ H), epsilon)
        W = np.maximum(W, epsilon)
        H *= (matrix.T @ W) / np.maximum(H @ (W.T @ W), epsilon)
        H = np.maximum(H, epsilon)

    return W, H


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    X_high = np.load(DATA_DIR / "X1_conscientiousness.npy", allow_pickle=False)
    X_low = np.load(DATA_DIR / "X2_conscientiousness.npy", allow_pickle=False)
    W_high, H_high = nmf(X_high)
    W_low, H_low = nmf(X_low)

    np.save(OUTPUT_DIR / "fit_result_conscientiousness_W_high.npy", W_high)
    np.save(OUTPUT_DIR / "fit_result_conscientiousness_W_low.npy", W_low)
    np.save(OUTPUT_DIR / "fit_result_conscientiousness_H_high.npy", H_high)
    np.save(OUTPUT_DIR / "fit_result_conscientiousness_H_low.npy", H_low)


if __name__ == "__main__":
    main()