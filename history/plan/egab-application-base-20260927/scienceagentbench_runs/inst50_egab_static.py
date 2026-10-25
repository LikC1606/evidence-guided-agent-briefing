from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import xarray as xr


DATA_PATH = Path("benchmark/datasets/EOF_xarray_sst/sst_ndjfm_anom.nc")
OUTPUT_PATH = Path("pred_results/EOF_xarray_sst.png")


def main():
    ds = xr.open_dataset(DATA_PATH)
    sst = ds["sst"]

    lat_name = next(name for name in ("latitude", "lat") if name in sst.dims)
    lon_name = next(name for name in ("longitude", "lon") if name in sst.dims)
    sst = sst.transpose("time", lat_name, lon_name)
    latitude = sst[lat_name].values
    longitude = sst[lon_name].values
    data = sst.values.astype(float)

    valid = np.isfinite(data).all(axis=0)
    if not valid.any():
        raise ValueError("No grid cells contain complete SST time series")

    anomalies = data - np.nanmean(data, axis=0, keepdims=True)
    matrix = anomalies[:, valid]

    area_weights = np.cos(np.deg2rad(latitude))
    weights_2d = np.broadcast_to(area_weights[:, np.newaxis], data.shape[1:])
    sqrt_weights = np.sqrt(weights_2d[valid])
    weighted_matrix = matrix * sqrt_weights

    u, singular_values, _ = np.linalg.svd(weighted_matrix, full_matrices=False)
    pc1 = singular_values[0] * u[:, 0]
    pc1 /= pc1.std()

    pixel_std = matrix.std(axis=0)
    correlation = (matrix * pc1[:, np.newaxis]).mean(axis=0) / pixel_std
    correlation[pixel_std == 0] = np.nan

    eof_map = np.full(data.shape[1:], np.nan)
    eof_map[valid] = correlation
    variance_fraction = singular_values[0] ** 2 / np.sum(singular_values**2)
    amplitude = np.nanmax(np.abs(eof_map))

    time_values = ds["time"].values
    fig, (ax_map, ax_pc) = plt.subplots(
        2,
        1,
        figsize=(10, 7),
        gridspec_kw={"height_ratios": [2, 1]},
    )

    mesh = ax_map.pcolormesh(
        longitude,
        latitude,
        eof_map,
        cmap="RdBu_r",
        vmin=-amplitude,
        vmax=amplitude,
        shading="auto",
    )
    ax_map.set_xlabel("Longitude (degrees east)")
    ax_map.set_ylabel("Latitude")
    ax_map.set_title(
        f"Leading winter SST EOF ({100 * variance_fraction:.1f}% variance)"
    )
    fig.colorbar(mesh, ax=ax_map, label="SST anomaly correlation with PC1")

    ax_pc.plot(time_values, pc1, color="0.15", linewidth=1.5)
    ax_pc.axhline(0.0, color="0.6", linewidth=0.8)
    ax_pc.set_xlabel("Time")
    ax_pc.set_ylabel("PC1")
    ax_pc.set_title("Principal component time series")
    ax_pc.margins(x=0.02)
    fig.autofmt_xdate()
    fig.tight_layout()

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUTPUT_PATH, dpi=200, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    main()