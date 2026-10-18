#!/usr/bin/env python3
"""Task-admission diagnostics on safely decoded THINGS-EEG2 ZIP prefixes."""

import argparse
import ast
import hashlib
import json
import pickletools
from pathlib import Path
import struct
import time
import zlib

import numpy as np
from scipy.stats import spearmanr
from threadpoolctl import threadpool_limits


REPO = Path(__file__).resolve().parents[2]
OUT = REPO / 'paper/analysis/results/prior_eeg_admission_raw'
PROTOCOL = REPO / 'docs/prior-eeg-task-admission-protocol.md'
CACHE = REPO.parent / '.cache/egab-prior-eeg-source'
ALPHAS = (1., 100., 10000.)
SUBJECTS = {
    '01': dict(file_id='62f6b4ff170d520c73c27c1e', archive_size=1071722467,
               advertised_sha256='f25d5ea30ba6811edd7ebd460d7b271edaf527b6920ab2d3d6e7950e9ee9639f',
               train_offset=208635096, test_offset=69),
    '03': dict(file_id='62f6b7060beb5f05deb0c554', archive_size=1071567672,
               advertised_sha256='ec12b31410b8161f5b274b4c61890a615e5fdbb5e58e6e9325a0188272daa936',
               train_offset=69, test_offset=862958730),
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def decode_prefix(subject, part, count):
    path = CACHE / f'sub{subject}-{part}-prefix.zip-part'
    blob = path.read_bytes()
    assert len(blob) == 32 * 1024 * 1024, 'Unexpected byte-range length.'
    h = struct.unpack_from('<4s5H3I2H', blob)
    sig, version, flags, method, _, _, _, _, usize, flen, elen = h
    assert sig == b'PK\x03\x04' and version == 20 and method == 8
    assert flags & 1 == 0, 'Encrypted ZIP is not supported.'
    member = blob[30:30 + flen].decode('ascii')
    assert member == f'sub-{subject}/preprocessed_eeg_{part}.npy'
    dec = zlib.decompressobj(-15)
    raw = dec.decompress(blob[30 + flen + elen:])
    assert not dec.eof and not dec.unused_data
    assert raw[:8] == b'\x93NUMPY\x01\x00'
    hlen = struct.unpack_from('<H', raw, 8)[0]
    start = 10 + hlen
    header = ast.literal_eval(raw[10:start].decode('ascii').strip())
    assert header == dict(descr='|O', fortran_order=False, shape=())

    # Parse a synthetic STOP after the complete preamble, never execute pickle.
    expected_shape = (16540, 4, 17, 100) if part == 'training' else (200, 80, 17, 100)
    declared_bytes = int(np.prod(expected_shape)) * 8
    binbytes = raw.find(b'B' + struct.pack('<I', declared_bytes), start, start + 512)
    assert binbytes > start
    preamble = raw[start:binbytes]
    ops = [(op.name, arg, pos) for op, arg, pos in
           pickletools.genops(preamble + b'.') if pos < len(preamble)]
    assert ('BINUNICODE', 'preprocessed_eeg_data', 147) in ops
    shape_ops = [arg for name, arg, pos in ops if 196 <= pos <= 203
                 and name in ('BININT1', 'BININT2')]
    assert tuple(shape_ops) == expected_shape
    assert any(name == 'BINUNICODE' and arg == 'f8' for name, arg, _ in ops)
    assert any(name == 'BINUNICODE' and arg == '<' for name, arg, _ in ops)
    assert ops[-1][0] == 'NEWFALSE'
    offset = binbytes + 5
    row_bytes = int(np.prod(expected_shape[1:])) * 8
    complete_rows = (len(raw) - offset) // row_bytes
    assert complete_rows >= count, 'Prespecified cohort does not fit the prefix.'
    array = np.frombuffer(raw, dtype='<f8', offset=offset,
                          count=count * int(np.prod(expected_shape[1:]))).copy()
    array = array.reshape((count,) + expected_shape[1:])
    assert np.isfinite(array).all()
    # Check the complete protocol-3 numeric preamble matches the observed schema.
    return array, dict(path=path.name, sha256=sha(path), bytes=len(blob), member=member,
                      prefix_header_sha256=hashlib.sha256(raw[:offset]).hexdigest(),
                      decompressed_prefix_bytes=len(raw), complete_rows=complete_rows,
                      native_shape=list(expected_shape), dtype='<f8', c_order=True,
                      raw_offset=offset, row_bytes=row_bytes, zip_uncompressed_size=usize,
                      range_start=SUBJECTS[subject]['train_offset' if part == 'training' else 'test_offset'],
                      full_archive_sha256_verified=False, member_crc_verified=False)


def prepare():
    assert not OUT.exists(), 'Do not overwrite the frozen development cohort.'
    arrays, provenance = {}, {}
    for sub in SUBJECTS:
        array, prov = decode_prefix(sub, 'training', 640)
        arrays[sub + '_training'] = array
        provenance[sub + '_training'] = prov
        array, prov = decode_prefix(sub, 'test', 24)
        arrays[sub + '_test'] = array
        provenance[sub + '_test'] = prov
    OUT.mkdir(parents=True)
    np.savez_compressed(OUT / 'arrays.npz', **arrays)
    inputs = {str(p.relative_to(REPO)): sha(p) for p in (Path(__file__), PROTOCOL)}
    write_json(OUT / 'manifest.json', dict(frozen_at=time.time(), protocol_sources=inputs,
        arrays_sha256=sha(OUT / 'arrays.npz'), archives=SUBJECTS, prefix_provenance=provenance,
        training_indices=list(range(384)), validation_indices=list(range(384, 512)),
        exploratory_holdout_indices=list(range(512, 640)), high_repeat_test_indices=list(range(24)),
        alphas=ALPHAS, bootstrap_resamples=2000, bootstrap_seed=611073,
        training_pair_permutation_seed=611071, query_permutation_seed=611072,
        alignment='Common preprocessed array row index; semantic identity not independently verified',
        llm_requests=0))
    print(json.dumps(dict(prepared=True, stimuli=640, high_repeat_stimuli=24)))


def correlation(p, y):
    if np.std(p) < 1e-12 or np.std(y) < 1e-12:
        return None
    return float(np.corrcoef(p.ravel(), y.ravel())[0, 1])


def metrics(pred, y, template, scale):
    diff = pred - y
    residual_pred, residual_y = pred - template, y - template
    return dict(rmse=float(np.sqrt(np.mean(diff ** 2))), mae=float(np.mean(np.abs(diff))),
                normalized_rmse=float(np.sqrt(np.mean(diff ** 2)) / scale),
                pearson=correlation(pred, y), residual_pearson=correlation(residual_pred, residual_y),
                spearman=None if np.std(pred) < 1e-12 else float(spearmanr(pred.ravel(), y.ravel()).statistic),
                per_stimulus_mse=np.mean(diff ** 2, axis=1).tolist())


def fit_mapper(kind, x, y, alpha):
    if kind == 'channel':
        xx = x.reshape(-1, 17, 100).transpose(0, 2, 1).reshape(-1, 17)
        yy = y.reshape(-1, 17, 100).transpose(0, 2, 1).reshape(-1, 17)
        mx, my = xx.mean(0), yy.mean(0)
        xx, yy = xx - mx, yy - my
        w = np.linalg.solve(xx.T @ xx + alpha * np.eye(17), xx.T @ yy)

        def predict(a):
            b = a.reshape(-1, 17, 100).transpose(0, 2, 1)
            return ((b - mx) @ w + my).transpose(0, 2, 1).reshape(-1, 1700)
    else:
        # Centered full uses coordinate-specific templates. Full uses a scalar
        # intercept, retaining the evoked temporal template in its features.
        mx, my = (x.mean(0), y.mean(0)) if kind == 'centered_full' else (x.mean(), y.mean())
        xx, yy = x - mx, y - my
        dual = np.linalg.solve(xx @ xx.T + alpha * np.eye(len(x)), yy)
        w = xx.T @ dual

        def predict(a):
            return (a - mx) @ w + my
    return predict


def reliability(array, train_halves):
    half = array.shape[1] // 2
    aa, bb = array[:, :half].mean(1), array[:, half:].mean(1)
    ma, mb = train_halves
    perm = np.random.default_rng(611072).permutation(len(array))
    return dict(stimuli=len(array), repetitions=array.shape[1],
                raw_half_correlation=correlation(aa, bb),
                centered_half_correlation=correlation(aa - ma, bb - mb),
                permuted_raw_half_correlation=correlation(aa, bb[perm]),
                permuted_centered_half_correlation=correlation(aa - ma, bb[perm] - mb))


def analyze():
    assert not (OUT / 'analysis.json').exists(), 'Do not overwrite frozen results.'
    manifest = json.loads((OUT / 'manifest.json').read_text())
    assert manifest['arrays_sha256'] == sha(OUT / 'arrays.npz')
    assert all(sha(REPO / p) == h for p, h in manifest['protocol_sources'].items())
    dataset = np.load(OUT / 'arrays.npz', allow_pickle=False)
    rng = np.random.default_rng(611071)
    train_perm = rng.permutation(384)
    records, predictions, decisions, diagnostics = [], {}, {}, {}
    for src, dst in [('01', '03'), ('03', '01')]:
        name = src + '_to_' + dst
        xa = dataset[src + '_training'].mean(1).reshape(640, -1)
        ya = dataset[dst + '_training'].mean(1).reshape(640, -1)
        mx, sx = float(xa[:384].mean()), float(xa[:384].std())
        my, sy = float(ya[:384].mean()), float(ya[:384].std())
        assert sx > 0 and sy > 0
        x, y = (xa - mx) / sx, (ya - my) / sy
        template = ya[:384].mean(0)
        queries = dict(validation=x[384:512], exploratory=x[512:640],
                       high_repeat=(dataset[src + '_test'].mean(1).reshape(24, -1) - mx) / sx)
        chosen = {}
        for kind in ['template', 'identity', 'channel', 'full', 'centered_full']:
            if kind == 'template':
                pred = {q: np.broadcast_to(template, z.shape).copy() for q, z in queries.items()}
                val_score = float(np.sqrt(np.mean((pred['validation'] - ya[384:512]) ** 2)) / sy)
                chosen[kind] = dict(alpha=None, validation_normalized_rmse=val_score)
            elif kind == 'identity':
                pred = {q: z * sy + my for q, z in queries.items()}
            else:
                candidates = []
                for alpha in ALPHAS:
                    fn = fit_mapper(kind, x[:384], y[:384], alpha)
                    vp = fn(queries['validation']) * sy + my
                    score = float(np.sqrt(np.mean((vp - ya[384:512]) ** 2)) / sy)
                    candidates.append((score, alpha, fn))
                    records.append(dict(direction=name, kind=kind, alpha=alpha,
                                        validation=metrics(vp, ya[384:512], template, sy)))
                score, alpha, fn = min(candidates, key=lambda item: (item[0], item[1]))
                chosen[kind] = dict(alpha=alpha, validation_normalized_rmse=score)
                pred = {q: fn(z) * sy + my for q, z in queries.items()}
                perm_fn = fit_mapper(kind, x[:384], y[:384][train_perm], alpha)
                for q, z in queries.items():
                    predictions[name + '__' + kind + '_train_permuted__' + q] = perm_fn(z) * sy + my
                    order = np.random.default_rng(611072).permutation(len(z))
                    predictions[name + '__' + kind + '_query_permuted__' + q] = fn(z[order]) * sy + my
            for q, p in pred.items():
                predictions[name + '__' + kind + '__' + q] = p
        winner = min(chosen, key=lambda k: (chosen[k]['validation_normalized_rmse'],
                                           ['template', 'channel', 'full', 'centered_full'].index(k)))
        decisions[name] = dict(chosen=chosen, validation_selector=winner, target_train_scale=sy,
                              target_template_rms=float(np.sqrt(np.mean(template ** 2))))
        for q in queries:
            predictions[name + '__validation_selector__' + q] = predictions[name + '__' + winner + '__' + q].copy()
    # All query choices and prediction artifacts precede access to target-test scores.
    np.savez_compressed(OUT / 'predictions.npz', **predictions)
    write_json(OUT / 'selection.json', dict(frozen_at=time.time(), decisions=decisions,
                                           predictions_sha256=sha(OUT / 'predictions.npz')))
    for name, p in predictions.items():
        direction, kind, query = name.split('__')
        dst = direction[-2:]
        train = dataset[dst + '_training'].mean(1).reshape(640, -1)
        truth = train[384:512] if query == 'validation' else train[512:640] if query == 'exploratory' else dataset[dst + '_test'].mean(1).reshape(24, -1)
        sy = decisions[direction]['target_train_scale']
        result = metrics(p, truth, train[:384].mean(0), sy)
        records.append(dict(direction=direction, kind=kind, query=query, **result))
    for sub in SUBJECTS:
        train = dataset[sub + '_training']
        halves = (train[:384, :2].mean((0, 1)), train[:384, 2:].mean((0, 1)))
        diagnostics[sub] = dict(exploratory=reliability(train[512:640], halves),
                                high_repeat=reliability(dataset[sub + '_test'], halves))
    contrasts = []
    by_key = {(r['direction'], r['kind'], r.get('query')): r for r in records if 'query' in r}
    for direction in decisions:
        for q in ['exploratory', 'high_repeat']:
            for kind in ['channel', 'full', 'centered_full']:
                aligned = by_key[direction, kind, q]
                for control in ['template', kind + '_train_permuted', kind + '_query_permuted']:
                    c = by_key[direction, control, q]
                    aa, bb = np.array(aligned['per_stimulus_mse']), np.array(c['per_stimulus_mse'])
                    sy = decisions[direction]['target_train_scale']
                    order = np.random.default_rng(611073).integers(0, len(aa), (2000, len(aa)))
                    diff = (np.sqrt(aa[order].mean(1)) - np.sqrt(bb[order].mean(1))) / sy
                    contrasts.append(dict(direction=direction, query=q, kind=kind, control=control,
                        normalized_rmse_difference=aligned['normalized_rmse'] - c['normalized_rmse'],
                        bootstrap_95_interval=np.quantile(diff, [.025, .975]).tolist()))
    write_json(OUT / 'analysis.json', dict(completed_at=time.time(), manifest_sha256=sha(OUT / 'manifest.json'),
        selection_sha256=sha(OUT / 'selection.json'), records=records, decisions=decisions,
        repeat_reliability=diagnostics, contrasts=contrasts, llm_requests=0,
        exploratory_warning='Training holdout was previously inspected; small high-repeat prefix fixed subsequently.',
        alignment_warning=manifest['alignment']))
    print(json.dumps(dict(completed=True, scored_predictions=len(predictions), llm_requests=0)))
    for r in records:
        if r.get('query') == 'high_repeat':
            print(json.dumps({k: r[k] for k in ['direction', 'kind', 'normalized_rmse', 'pearson', 'residual_pearson']}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['prepare', 'analyze'])
    args = parser.parse_args()
    with threadpool_limits(limits=1):
        prepare() if args.command == 'prepare' else analyze()
