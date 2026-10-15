#!/usr/bin/env python3
"""The comparison helpers that SciCode's hidden tests import.

19 sub-steps of the SciCode test split begin their test cases with
``from scicode.compare.cmp import cmp_tuple_or_list`` (or ``are_dicts_close``).
The upstream ``scicode`` package is not on PyPI, so a harness that does not
provide it fails those tests with ``ModuleNotFoundError`` no matter what the
candidate wrote - an unsatisfiable check rather than a wrong answer.

This is a self-contained reimplementation of the upstream helpers
(``scicode.compare.cmp`` in scicode-bench/SciCode): element-wise comparison of a
tuple/list of values where dicts are compared key-wise, sparse matrices densely,
bools exactly and everything else with ``np.allclose``. Semantics are kept
identical so the reproduced pass/fail matches the official harness.
"""

from __future__ import annotations

import numpy as np
import scipy.sparse
import sympy

SPARSE = (scipy.sparse.csr_matrix, scipy.sparse.csc_matrix,
          scipy.sparse.bsr_matrix, scipy.sparse.coo_matrix)


def _stringify_symbols(mapping: dict) -> dict:
    out = {}
    for key, value in mapping.items():
        out[str(key) if isinstance(key, sympy.Symbol) else key] = (
            str(value) if isinstance(value, sympy.Symbol) else value)
    return out


def are_dicts_close(dict1: dict, dict2: dict, atol: float = 1e-8, rtol: float = 1e-5) -> bool:
    dict1, dict2 = _stringify_symbols(dict1), _stringify_symbols(dict2)
    if dict1.keys() != dict2.keys():
        return False
    for key in dict1:
        value1, value2 = dict1[key], dict2[key]
        if isinstance(value1, (sympy.Symbol, str)):
            if not value1 == value2:
                return False
        elif isinstance(value1, SPARSE):
            if not np.allclose(value1.toarray(), value2.toarray(), atol=atol, rtol=rtol):
                return False
        else:
            try:
                if not np.allclose(value1, value2, atol=atol, rtol=rtol):
                    return False
            except ValueError:
                if not value1 == value2:
                    return False
    return True


def cmp_tuple_or_list(var1, var2) -> bool:
    if len(var1) != len(var2):
        return False
    for v1, v2 in zip(var1, var2):
        if isinstance(v1, dict):
            if not are_dicts_close(v1, v2):
                return False
        elif isinstance(v1, (scipy.sparse.csr_matrix, scipy.sparse.csc_matrix)):
            if not np.allclose(v1.toarray(), v2.toarray()):
                return False
        elif isinstance(v1, bool):
            if not v1 == v2:
                return False
        else:
            try:
                if not np.allclose(v1, v2):
                    return False
            except ValueError:
                if not v1 == v2:
                    return False
    return True
