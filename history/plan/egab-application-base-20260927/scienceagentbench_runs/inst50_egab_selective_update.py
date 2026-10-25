from pathlib import Path
from datetime import datetime, timedelta
import calendar
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.io import netcdf_file

DATA_PATH = Path("benchmark/datasets/EOF_xarray_sst/sst_ndjfm_anom.nc")
OUTPUT_PATH = Path("pred_results/EOF_xarray_sst.png")
OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)


def read_array(variable):
    values = variable[:]
    if np.ma.isMaskedArray(values):
        values = values.filled(np.nan)
    return np.asarray(values, dtype=float)


def attr_text(value):
    return value.decode() if isinstance(value, bytes) else str(value)


def get_attr(obj, name, default=None):
    attrs = getattr(obj, "_attributes", {})
    return attrs.get(name, default)


def add_months(date, months):
    total = date.year * 12 + date.month - 1 + int(round(months))
    year, month_index = divmod(total, 12)
    day = min(date.day, calendar.monthrange(year, month_index + 1)[1])
    return datetime(year, month_index + 1, day)


def decode_times(values, units):
    if not units:
        return None
    unit, _, base = units.partition("since")
    base = base.strip()
    if not base:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            origin = datetime.strptime(base, fmt)
            break
        except ValueError:
            continue
    else:
        return None

    unit_name = unit.strip().lower()
    if unit_name.startswith("month"):
        return np.array([add_months(origin, value) for value in values], dtype="datetime64[D]")
    if unit_name.startswith("day"):
        return np.array([origin + timedelta(days=float(value)) for value in values], dtype="datetime64[D]")
    if unit_name.startswith("hour"):
        return np.array([origin + timedelta(hours=float(value)) for value in values], dtype="datetime64[D]")
    if unit_name.startswith("minute"):
        return np.array([origin + timedelta(minutes=float(value)) for value in values], dtype="datetime64[D]")
    if unit_name.startswith("second"):
        return np.array([origin + timedelta(seconds=float(value)) for value in values], dtype="datetime64[D]")
    return None


def spatial_mean(field, latitudes, longitudes, lat_bounds, lon_bounds):
    mask = (
        (latitudes[:, None] >= lat_bounds[0]) & (latitudes[:, None] <= lat_bounds[1]) &
        (longitudes[None, :] >= lon_bounds[0]) & (longitudes[None, :] <= lon_bounds[1])
    )
    if not np.any(mask):
        return np.full(field.shape[0], np.nan)
    return np.nanmean(field[:, mask], axis=1)


def correlation_with_pc(pc, field):
    pc_centered = pc - np.nanmean(pc)
    pc_scale = np.std(pc_centered)
    result = np.full(field.shape[1:], np.nan)
    for index in np.ndindex(field.shape[1:]):
        values = field[(slice(None),) + index]
        valid = np.isfinite(values)
        if valid.sum() < 3:
            continue
        values_centered = values[valid] - np.mean(values[valid])
        values_scale = np.std(values_centered)
        if values_scale == 0 or pc_scale == 0:
            continue
        result[index] = np.mean(pc_centered[valid] * values_centered) / (pc_scale * values_scale)
    return result


def get_variable(dataset, names):
    for name in names:
        if name in dataset.variables:
            return dataset.variables[name]
    raise KeyError(f"None of these variables were found: {names}")


with netcdf_file(str(DATA_PATH), "r", mmap=False) as dataset:
    latitude = read_array(get_variable(dataset, ("latitude", "lat")))
    longitude = read_array(get_variable(dataset, ("longitude", "lon")))
    time_variable = get_variable(dataset, ("time",))
    time_values = read_array(time_variable)
    time_units = attr_text(get_attr(time_variable, "units", ""))
    sst = read_array(get_variable(dataset, ("sst",)))

longitude_360 = np.mod(longitude, 360.0)
region_mask = (
    (latitude >= 15) & (latitude <= 70) &
    (longitude_360 >= 120) & (longitude_360 <= 260)
)
lat_mask = (latitude >= 15) & (latitude <= 70)
lon_mask = (longitude_360 >= 120) & (longitude_360 <= 260)
sst_region = sst[:, lat_mask, :][:, :, lon_mask]
latitudes = latitude[lat_mask]
longitudes = longitude_360[lon_mask]

sst_region = np.where(np.abs(sst_region) > 1e20, np.nan, sst_region)
sst_anomaly = sst_region - np.nanmean(sst_region, axis=0, keepdims=True)

latitude_weights = np.sqrt(np.cos(np.deg2rad(latitudes)))
weighted_anomaly = sst_anomaly * latitude_weights[:, None]
flat_weighted = weighted_anomaly.reshape(sst_region.shape[0], -1)
valid_columns = np.isfinite(flat_weighted).all(axis=0)
matrix = flat_weighted[:, valid_columns]
matrix -= np.mean(matrix, axis=0)

u, singular_values, vt = np.linalg.svd(matrix, full_matrices=False)
pc1 = u[:, 0] * singular_values[0]
eof_weights = vt[0]
explained_variance = 100.0 * singular_values[0] ** 2 / np.sum(singular_values ** 2)

reference = spatial_mean(sst_anomaly, latitudes, longitudes, (-5, 5), (190, 240))
if np.all(np.isnan(reference)):
    reference = spatial_mean(sst_anomaly, latitudes, longitudes, (-5, 25), (160, 260))
if np.all(np.isnan(reference)):
    reference = np.nanmean(sst_anomaly, axis=(1, 2))

valid = np.isfinite(reference) & np.isfinite(pc1)
if valid.sum() > 2 and np.corrcoef(pc1[valid], reference[valid])[0, 1] < 0:
    pc1 *= -1
    eof_weights *= -1

flat_anomaly = sst_anomaly.reshape(sst_region.shape[0], -1)
flat_correlation = correlation_with_pc(pc1, flat_anomaly)
correlation_map = flat_correlation.reshape(sst_region.shape[1:])

decoded_times = decode_times(time_values, time_units)
time_axis = decoded_times if decoded_times is not None else time_values

fig, (map_axis, pc_axis) = plt.subplots(
    2, 1, figsize=(11, 8), constrained_layout=True
)

mesh = map_axis.pcolormesh(
    longitudes, latitudes, correlation_map,
    cmap="RdBu_r", vmin=-1, vmax=1, shading="auto"
)
map_axis.set_xlim(longitudes.min(), longitudes.max())
map_axis.set_ylim(latitudes.min(), latitudes.max())
map_axis.set_title(f"Leading EOF: Winter SST Anomalies ({explained_variance:.1f}% variance)")
map_axis.set_xlabel("Longitude")
map_axis.set_ylabel("Latitude")
colorbar = fig.colorbar(mesh, ax=map_axis, pad=0.02, extend="both")
colorbar.set_label("Correlation with PC1")

pc_axis.plot(time_axis, pc1, color="tab:blue", linewidth=2)
pc_axis.axhline(0, color="0.3", linewidth=0.8)
pc_axis.set_title("Principal Component 1")
pc_axis.set_xlabel("Time" if decoded_times is None else "Year")
pc_axis.set_ylabel("PC1")
pc_axis.grid(True, alpha=0.3)

fig.savefig(OUTPUT_PATH, dpi=200, bbox_inches="tight")
plt.close(fig)
print(f"Saved: {OUTPUT_PATH}")

# EGAB update: no_change