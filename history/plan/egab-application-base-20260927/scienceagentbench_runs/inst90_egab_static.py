from pathlib import Path
import argparse
import numpy as np


def nmf(matrix, n_components=10, n_iterations=500, seed=0):
    matrix = np.asarray(matrix, dtype=np.float64)
    if matrix.ndim != 2 or not np.isfinite(matrix).all() or matrix.min(initial=0.0) < 0:
        raise ValueError("Expected a finite, 2-D, non-negative matrix")

    n_samples, n_features = matrix.shape
    n_components = min(n_components, n_samples, n_features)
    rng = np.random.default_rng(seed)

    scale = max(np.sqrt(matrix.mean()), 1e-6)
    W = rng.random((n_samples, n_components)) * scale + 1e-6
    H = rng.random((n_features, n_components)) * scale + 1e-6
    epsilon = 1e-12

    for _ in range(n_iterations):
        W *= (matrix @ H) / np.maximum(W @ (H.T @ H), epsilon)
        W = np.maximum(W, epsilon)

        H *= (matrix.T @ W) / np.maximum(H @ (W.T @ W), epsilon)
        H = np.maximum(H, epsilon)

    return W, H


def main():
    parser = argparse.ArgumentParser(description="Run NMF for X1 and X2")
    parser.add_argument("--input-dir", type=Path, default=Path("benchmark/datasets/jnmf_data"))
    parser.add_argument("--output-dir", type=Path, default=Path("pred_results"))
    args = parser.parse_args()

    X1 = np.load(args.input_dir / "X1_conscientiousness.npy", allow_pickle=False)
    X2 = np.load(args.input_dir / "X2_conscientiousness.npy", allow_pickle=False)

    W_high, H_high = nmf(X1, seed=0)
    W_low, H_low = nmf(X2, seed=0)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    np.save(args.output_dir / "fit_result_conscientiousness_W_high.npy", W_high)
    np.save(args.output_dir / "fit_result_conscientiousness_W_low.npy", W_low)
    np.save(args.output_dir / "fit_result_conscientiousness_H_high.npy", H_high)
    np.save(args.output_dir / "fit_result_conscientiousness_H_low.npy", H_low)


if __name__ == "__main__":
    main()