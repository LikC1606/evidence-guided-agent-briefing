#!/usr/bin/env python3
"""Independent bounded semantic probes for original DS-1000 contracts."""
import copy
import json
from pathlib import Path
import statistics
import sys

import numpy as np
import pandas as pd
from scipy import sparse

SPECS = {
    310: {
        'name': 'c_order_minimum_index',
        'api': 'numpy.ravel', 'alternate_api': None,
        'intro': 'Return a contiguous flattened array.',
        'fact': "order : {'C','F', 'A', 'K'}, optional",
        'fact_end': '\n\nReturns',
        'task_quote': 'Note that I want to get the raveled index of it, in C order.',
        'correct': 'result = int(np.argmin(a))',
        'incorrect': "result = int(np.argmin(a.ravel(order='F')))",
        'output_names': ['result'],
    },
    487: {
        'name': 'row_minmax_scaling',
        'api': 'sklearn.preprocessing.MinMaxScaler', 'alternate_api': None,
        'intro': 'Transform features by scaling each feature to a given range.',
        'fact': 'The transformation is given by::', 'fact_end': '\n\nThis transformation',
        'task_quote': 'How can I scale the array arr in the manner that I require (min-max scaling along each row?)',
        'correct': 'result = MinMaxScaler().fit_transform(arr.T).T',
        'incorrect': 'result = MinMaxScaler().fit_transform(arr)',
        'output_names': ['result'],
    },
    167: {
        'name': 'group_sample_standard_deviation',
        'api': 'pandas.core.groupby.generic.SeriesGroupBy.std', 'alternate_api': None,
        'intro': 'Compute standard deviation of groups, excluding missing values.',
        'fact': 'ddof : int, default 1', 'fact_end': '\n\nengine :',
        'task_quote': '1  16.0   6.082763\n2  23.0   1.000000\n3  40.0  13.228757',
        'correct': "groups = df.groupby('b')['a']\nresult = pd.DataFrame({'mean': groups.mean(), 'std': groups.std(ddof=1)})",
        'incorrect': "groups = df.groupby('b')['a']\nresult = pd.DataFrame({'mean': groups.mean(), 'std': groups.std(ddof=0)})",
        'output_names': ['result'],
    },
    21: {
        'name': 'inverse_binary_category',
        'api': 'pandas.DataFrame.idxmax', 'alternate_api': 'pandas.DataFrame.idxmin',
        'intro': 'NA/null values are excluded.',
        'fact': 'Return index of first occurrence of maximum over requested axis.', 'fact_end': '\n\nNA/null',
        'alternate_fact': 'Return index of first occurrence of minimum over requested axis.',
        'alternate_end': '\n\nNA/null',
        'task_quote': 'where 0 denotes the value exists, 1 denotes it doesn\'t',
        'correct': "df['category'] = df.idxmin(axis=1)",
        'incorrect': "df['category'] = df.idxmax(axis=1)",
        'output_names': ['df'],
    },
    733: {
        'name': 'vertical_csr_stack',
        'api': 'scipy.sparse.vstack', 'alternate_api': None,
        'intro': 'Stack sparse arrays vertically (row wise).',
        'fact': 'format : str, optional', 'fact_end': '\ndtype :',
        'task_quote': 'How can I achieve the matrix concatenation and still get the same type of matrix, i.e. a csr_matrix?',
        'correct': "Feature = sparse.vstack([c1, c2], format='csr')",
        'incorrect': "Feature = sparse.vstack([c1.tocoo(), c2.tocoo()], format='coo')",
        'output_names': ['Feature'],
    },
    815: {
        'name': 'non_strict_row_minima',
        'api': 'scipy.signal.argrelmin', 'alternate_api': 'scipy.signal.argrelextrema',
        'intro': 'Calculate the relative minima of `data`.',
        'fact': 'This function uses `argrelextrema` with np.less as comparator.',
        'fact_end': '\nIn case of 1-D',
        'alternate_fact': 'comparator : callable', 'alternate_end': '\naxis :',
        'task_quote': 'less or equal to the neighbouring n',
        'correct': "indices = signal.argrelextrema(arr, np.less_equal, axis=1, order=n)\nresult = np.column_stack(indices).tolist()",
        'incorrect': "indices = signal.argrelmin(arr, axis=1, order=n)\nresult = np.column_stack(indices).tolist()",
        'output_names': ['result'],
    },
}


def fixtures(pid):
    if pid == 310:
        return [{'a': np.array(a)} for a in (
            [[4, 1, 9], [8, -3, 2]], [[3, -1], [0, 2], [5, -1]],
            [[7, 8, 9, -5], [0, 2, 1, 3]], [[8], [-2], [5]],
            [[[5, 6], [1, 0]], [[-2, 4], [3, -1]]])]
    if pid == 487:
        return [{'arr': np.array(a, dtype=float)} for a in (
            [[1, 2, 3], [10, 30, 20]], [[-4, 8, 2, 5], [100, 103, 102, 101], [3, -3, 0, 1]],
            [[0, 2], [8, 12], [-9, -1]], [[1000, 1000.5, 1001], [-1e-4, 0, 2e-4]])]
    if pid == 167:
        return [{'df': pd.DataFrame({'a': values, 'b': labels})} for values, labels in (
            ([12, 13, 23, 22, 23, 24, 30, 35, 55], [1, 1, 1, 2, 2, 2, 3, 3, 3]),
            ([1, 5, 10, 11, 14, 18, 20], [3, 3, 1, 1, 1, 2, 2]),
            ([-3, 7, 7, 7, 2, 4, 9, 12], [0, 0, 0, 0, 4, 4, 4, 4]),
            ([.1, .2, .4, 100, 102], [8, 8, 8, 2, 2]))]
    if pid == 21:
        items = []
        for columns, positions in ((['A', 'B', 'C'], [0, 2, 1, 0]),
                                  (['z', 'a', 'm', 'n'], [3, 1, 0, 2, 3]),
                                  (['last', 'first'], [1, 0, 1]),
                                  (['p', 'q', 'r', 's', 't'], [2, 4, 3, 1, 0])):
            data = [[int(i != j) for j in range(len(columns))] for i in positions]
            items.append({'df': pd.DataFrame(data, columns=columns, index=[10 + 3*i for i in range(len(data))])})
        return items
    if pid == 733:
        return [{'c1': sparse.csr_matrix(a), 'c2': sparse.csr_matrix(b)} for a, b in (
            ([[0, 1, 0], [2, 0, 3]], [[4, 0, 0]]),
            ([[0, 0], [0, 0]], [[1, 2], [0, 5], [-1, 0]]),
            ([[1, 0, 4, 0]], [[0, 0, 0, 0], [2, 3, 0, 1]]),
            ([[0], [5], [-2]], [[3], [0]]))]
    return [{'arr': np.array(a, dtype=float), 'n': n} for a, n in (
        ([[-2, -2, -2, -3, -3, -3], [3, 0, 0, 1, 2, 4]], 2),
        ([[4, 2, 2, 3, 1, 1, 4], [0, 3, 2, 4, 3, 2, 0]], 1),
        ([[1, 1, 1, 1], [5, 4, 3, 2]], 3),
        ([[4, 3, 2, 3, 4], [0, 1, 2, 1, 0], [2, 2, 3, 2, 2]], 2))]


def expected(pid, data):
    if pid == 310:
        a = data['a']
        pairs = [(index, a[index]) for index in np.ndindex(a.shape)]
        best = min(range(len(pairs)), key=lambda i: pairs[i][1])
        return best
    if pid == 487:
        rows = []
        for row in data['arr'].tolist():
            lower, upper = min(row), max(row)
            rows.append([(value - lower)/(upper-lower) for value in row])
        return np.array(rows)
    if pid == 167:
        buckets = {}
        for value, label in zip(data['df']['a'].tolist(), data['df']['b'].tolist()):
            buckets.setdefault(label, []).append(value)
        labels = sorted(buckets)
        return pd.DataFrame({'mean': [statistics.mean(buckets[g]) for g in labels],
                             'std': [statistics.stdev(buckets[g]) for g in labels]},
                            index=pd.Index(labels, name='b'))
    if pid == 21:
        out = data['df'].copy()
        out['category'] = [next(name for name, value in zip(out.columns, row) if value == 0)
                           for row in out.to_numpy().tolist()]
        return out
    if pid == 733:
        return np.array(data['c1'].toarray().tolist() + data['c2'].toarray().tolist())
    arr, order = data['arr'], data['n']
    answer = []
    for i in range(arr.shape[0]):
        for j in range(arr.shape[1]):
            value = arr[i, j]
            neighbors = [arr[i, min(max(j + offset, 0), arr.shape[1]-1)]
                         for offset in range(-order, order+1) if offset]
            if all(value <= other for other in neighbors):
                answer.append([i, j])
    return answer


def compare(pid, value, ref):
    if pid == 310:
        return np.ndim(value) == 0 and float(value).is_integer() and int(value) == ref
    if pid == 487:
        value = np.asarray(value)
        return value.shape == ref.shape and bool(np.allclose(value, ref, rtol=1e-10, atol=1e-12))
    if pid == 167:
        if not isinstance(value, pd.DataFrame) or set(value.columns) != {'mean', 'std'} or not value.index.equals(ref.index):
            return False
        return bool(np.allclose(value[['mean', 'std']].to_numpy(dtype=float), ref[['mean', 'std']].to_numpy(dtype=float), rtol=1e-10, atol=1e-12))
    if pid == 21:
        if not isinstance(value, pd.DataFrame) or not value.index.equals(ref.index) or list(value.columns) != list(ref.columns):
            return False
        return all(value[name].tolist() == ref[name].tolist() for name in ref.columns)
    if pid == 733:
        return isinstance(value, sparse.csr_matrix) and value.shape == ref.shape and bool(np.array_equal(value.toarray(), ref))
    value = np.asarray(value)
    ref = np.asarray(ref)
    if ref.size == 0:
        return value.size == 0
    return value.shape == ref.shape and bool(np.array_equal(value, ref))


def namespace():
    from scipy import signal
    from sklearn.preprocessing import MinMaxScaler
    return {'np': np, 'pd': pd, 'sparse': sparse, 'signal': signal, 'MinMaxScaler': MinMaxScaler}


def score(pid, code):
    if not code:
        return {'all_passed': False, 'passed': 0, 'total': len(fixtures(pid)), 'errors': ['missing budget-valid continuation']}
    results = []
    for i, data in enumerate(fixtures(pid)):
        ref = expected(pid, data)
        env = namespace()
        env.update(copy.deepcopy(data))
        try:
            exec(compile(code, '<continuation>', 'exec'), env)
            target = SPECS[pid]['output_names'][0]
            correct = compare(pid, env[target], ref)
            results.append({'probe': i, 'pass': bool(correct), 'error': '' if correct else 'semantic mismatch'})
        except Exception as exc:
            results.append({'probe': i, 'pass': False, 'error': type(exc).__name__ + ': ' + str(exc)[:600]})
    return {'all_passed': all(r['pass'] for r in results), 'passed': sum(r['pass'] for r in results),
            'total': len(results), 'probes': results}


if __name__ == '__main__':
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (20, 20))
    resource.setrlimit(resource.RLIMIT_AS, (4*1024**3, 4*1024**3))
    payload = json.loads(Path(sys.argv[1]).read_text())
    result = score(int(payload['problem_id']), payload.get('code'))
    Path(sys.argv[2]).write_text(json.dumps(result))
