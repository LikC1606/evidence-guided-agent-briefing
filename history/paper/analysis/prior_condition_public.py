"""Target-visible operations; contains no hidden inputs or reference answers."""
import numpy as np


def inspect_target(data):
    if "A" in data:
        a = np.asarray(data["A"], dtype=float)
        return {"rank": int(np.linalg.matrix_rank(a)), "columns": a.shape[1],
                "condition_number": float(np.linalg.cond(a))}
    if "unit_ids" in data:
        ids = data["unit_ids"]
        return {"rows": len(ids), "independent_units": len(set(ids)),
                "max_records_per_unit": max(ids.count(u) for u in set(ids))}
    return {"exchangeable_order": data["exchangeable_order"],
            "times": list(data["times"])}


def normal_equations(data):
    a, b = np.asarray(data["A"], dtype=float), np.asarray(data["b"], dtype=float)
    return np.linalg.solve(a.T @ a, a.T @ b).tolist()


def svd_least_squares(data):
    return np.linalg.lstsq(np.asarray(data["A"], dtype=float),
                           np.asarray(data["b"], dtype=float), rcond=1e-12)[0].tolist()


def _mean_se(data, unit_ids):
    y = np.asarray(data["values"], dtype=float)
    center = float(y.mean())
    units = sorted(set(unit_ids))
    totals = [sum(y[i] - center for i, u in enumerate(unit_ids) if u == unit)
              for unit in units]
    g, n = len(units), len(y)
    se = np.sqrt(g / (g - 1) * np.dot(totals, totals) / n**2)
    return {"mean": center, "se": float(se)}


def row_mean_uncertainty(data):
    return _mean_se(data, list(range(len(data["values"]))))


def unit_mean_uncertainty(data):
    return _mean_se(data, data["unit_ids"])


def _slope_se(data, unit_ids):
    x = np.column_stack([np.ones(len(data["x"])), data["x"]])
    y = np.asarray(data["values"], dtype=float)
    beta = np.linalg.lstsq(x, y, rcond=1e-12)[0]
    scores = x * (y - x @ beta)[:, None]
    units = sorted(set(unit_ids))
    sums = np.asarray([scores[np.asarray(unit_ids) == u].sum(axis=0) for u in units])
    g, n, p = len(units), len(y), x.shape[1]
    bread = np.linalg.inv(x.T @ x)
    cov = g / (g - 1) * (n - 1) / (n - p) * bread @ (sums.T @ sums) @ bread
    return {"slope": float(beta[1]), "se": float(np.sqrt(cov[1, 1]))}


def row_slope_uncertainty(data):
    return _slope_se(data, list(range(len(data["values"]))))


def unit_slope_uncertainty(data):
    return _slope_se(data, data["unit_ids"])


def _validation(data, train, valid):
    x, y = np.asarray(data["features"], dtype=float), np.asarray(data["labels"], dtype=float)
    distance = ((x[valid, None, :] - x[None, train, :]) ** 2).sum(axis=2)
    predictions = y[np.asarray(train)[distance.argmin(axis=1)]]
    return {"train_idx": list(train), "validation_idx": list(valid),
            "validation_mse": float(np.mean((y[valid] - predictions) ** 2))}


def row_validation(data):
    valid = list(range(1, len(data["labels"]), 4))
    return _validation(data, [i for i in range(len(data["labels"])) if i not in valid], valid)


def unit_validation(data):
    held = sorted(set(data["unit_ids"]))[1::4]
    valid = [i for i, u in enumerate(data["unit_ids"]) if u in held]
    return _validation(data, [i for i in range(len(data["labels"])) if i not in valid], valid)


def forward_validation(data):
    ordered = sorted(range(len(data["labels"])), key=lambda i: (data["times"][i], i))
    cutoff = len(ordered) * 3 // 4
    return _validation(data, ordered[:cutoff], ordered[cutoff:])
