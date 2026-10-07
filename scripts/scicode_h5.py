#!/usr/bin/env python3
"""Reads SciCode's numeric test targets from the official ``test_data.h5``.

The upstream harness ships this loader inside the ``scicode`` package (which is
not on PyPI); this is a self-contained reimplementation of the same file layout:
``<step_id>/test<n>/<var>`` where a group holds either one dataset, several
datasets (returned as a tuple), or a nested group describing a dict / list /
scipy sparse matrix.
"""

from __future__ import annotations

import h5py
import numpy as np
import scipy.sparse


def _dataset_or_group(obj):
    if isinstance(obj, h5py.Dataset):
        value = obj[()]
        return value.decode("utf-8", errors="strict") if isinstance(value, bytes) else value
    return _group(obj)


def _sparse(group):
    data = group["data"][()]
    shape = tuple(int(x) for x in group["shape"][()])
    if "row" in group and "col" in group:
        return scipy.sparse.coo_matrix((data, (group["row"][()], group["col"][()])), shape=shape)
    if "blocksize" in group:
        return scipy.sparse.bsr_matrix(
            (data, group["indices"][()], group["indptr"][()]),
            shape=shape, blocksize=tuple(int(x) for x in group["blocksize"][()]))
    return scipy.sparse.csr_matrix((data, group["indices"][()], group["indptr"][()]), shape=shape)


def _list(group):
    keys = sorted(group.keys(), key=lambda k: int(k.replace("var", "")) if k.startswith("var") else k)
    return [_dataset_or_group(group[k]) for k in keys]


def _group(group):
    for key in group.keys():
        if key == "list":
            return _list(group[key])
        if key == "sparse_matrix":
            return _sparse(group[key])
        return {k: _dataset_or_group(group[k]) for k in group.keys()}
    return {}


def process_hdf5_to_tuple(step_id: str, test_num: int, h5py_file: str) -> list:
    """Return the ``test_num`` expected targets stored for ``step_id``."""
    out: list = []
    with h5py.File(h5py_file, "r") as handle:
        for test_id in range(test_num):
            path = f"{step_id}/test{test_id + 1}"
            if path not in handle:
                raise FileNotFoundError(f"{path} not found in {h5py_file}")
            group = handle[path]
            keys = list(group.keys())
            if len(keys) == 1:
                out.append(_dataset_or_group(group[keys[0]]))
            else:
                out.append(tuple(_dataset_or_group(group[k]) for k in keys))
    return out
