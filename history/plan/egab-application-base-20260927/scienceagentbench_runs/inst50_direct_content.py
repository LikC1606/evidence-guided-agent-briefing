from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import xarray as xr


INPUT_PATH = Path("benchmark/datasets/EOF_xarray_sst/sst_ndjfm_anom.nc")
OUTPUT_PATH = Path("pred_results/EOF_xarray_sst.png")


def main():
    ds = xr.open_dataset(INPUT_PATH)
    sst = ds["sst"].transpose("time", "latitude", "longitude")

    # Remove the winter-mean residual, retaining only ocean/grid points with a full record.
    sst = sst - sst.mean("time")
    valid = sst.notnull().all("time")
    field = sst.where(valid).stack(site=("latitude", "longitude")).dropna("site")
    anomalies = field.values
    site_latitudes = field["latitude"].values
    site_longitudes = field["longitude"].values

    nonconstant = anomalies.std(axis=0) > 1e-8
    anomalies = anomalies[:, nonconstant]
    site_latitudes = site_latitudes[nonconstant]
    site_longitudes = site_longitudes[nonconstant]

    # Area weighting for the covariance EOF; sqrt(cos(latitude)) is applied to each site.
    latitude_weights = np.sqrt(np.cos(np.deg2rad(site_latitudes)))
    weighted_anomalies = anomalies * latitude_weights[np.newaxis, :]
    weighted_anomalies -= weighted_anomalies.mean(axis=0)

    u_matrix, singular_values, vt_matrix = np.linalg.svd(
        weighted_anomalies, full_matrices=False
    )
    principal_component = u_matrix[:, 0] * singular_values[0]
    principal_component -= principal_component.mean()
    principal_component /= principal_component.std()

    # Express the EOF as pointwise correlations between PC1 and the input SST anomalies.
    site_standard_deviation = anomalies.std(axis=0)
    eof_correlation = (
        np.tensordot(principal_component, anomalies, axes=(0, 0))
        / (anomalies.shape[0] * site_standard_deviation)
    )

    latitude = sst["latitude"].values
    longitude = sst["longitude"].values
    eof_map = np.full((latitude.size, longitude.size), np.nan)
    valid_grid = np.asarray(valid.values)
    eof_map[valid_grid] = eof_correlation

    # Use the tropical central/eastern Pacific to fix the canonical El Nino-positive sign.
    nino34 = (
        (site_latitudes >= -5)
        & (site_latitudes <= 5)
        & (site_longitudes >= 190)
        & (site_longitudes <= 240)
    )
    if nino34.any() and eof_correlation[nino34].mean() < 0:
        eof_correlation *= -1
        principal_component *= -1
        eof_map[valid_grid] = eof_correlation

    plot_longitude = ((longitude + 180) % 360) - 180
    plot_order = np.argsort(plot_longitude)
    plot_longitude = plot_longitude[plot_order]
    plot_eof = eof_map[:, plot_order]

    time_values = ds["time"].values
    if np.issubdtype(np.asarray(time_values).dtype, np.datetime64):
        time_axis = pd.to_datetime(time_values)
        time_xlabel = "Year"
    else:
        time_axis = np.arange(time_values.size)
        time_xlabel = "Winter index"

    variance_fraction = (singular_values[0] ** 2) / np.sum(singular_values**2)

    fig, axes = plt.subplots(
        2, 1, figsize=(12, 8), gridspec_kw={"height_ratios": [2, 1]}
    )

    mesh = axes[0].pcolormesh(
        plot_longitude,
        latitude,
        plot_eof,
        cmap="RdBu_r",
        vmin=-1,
        vmax=1,
        shading="auto",
    )
    axes[0].set_title(
        f"Winter SST EOF1 ({100 * variance_fraction:.1f}% of weighted variance)"
    )
    axes[0].set_xlabel("Longitude")
    axes[0].set_ylabel("Latitude")
    axes[0].set_xlim(plot_longitude.min(), plot_longitude.max())
    axes[0].set_aspect("auto")
    colorbar = fig.colorbar(mesh, ax=axes[0], orientation="vertical", pad=0.02)
    colorbar.set_label("Correlation with PC1")

    axes[1].plot(time_axis, principal_component, color="tab:red", linewidth=1.5)
    axes[1].axhline(0, color="black", linewidth=0.8)
    axes[1].set_title("PC1: associated winter SST time series")
    axes[1].set_xlabel(time_xlabel)
    axes[1].set_ylabel("PC1 (standardized)")
    axes[1].margins(x=0.02)

    fig.suptitle("Leading EOF of Central and Northern Pacific Winter SST", y=0.98)
    fig.tight_layout(rect=(0, 0, 1, 0.96))

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUTPUT_PATH, dpi=200, bbox_inches="tight")
    plt.close(fig)
    ds.close()


if __name__ == "__main__":
    main()