#!/usr/bin/env python3
"""Prospective source-condition and noise-adjusted EEG decision transfer."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import shutil
import struct
import time
import zlib

import numpy as np
from scipy.stats import spearmanr
from threadpoolctl import threadpool_limits

import run_prior_eeg_admission as source


OUT = source.REPO / 'paper/analysis/results/prior_eeg_condition_transfer_raw'
PROTOCOL = source.REPO / 'docs/prior-eeg-condition-transfer-protocol.md'
SUBJECTS = {
    '02': dict(file_id='62f6b6eb170d520c73c27e35', archive_size=1071516660,
               advertised_sha256='e1eba2d74009c6dd41becf53d84b8d47532103b41110a5855e7e286bcca6fe41'),
    '04': dict(file_id='62f6b70721d7ec0d04c71205', archive_size=1071421033,
               advertised_sha256='eec31590d21248d9cc8caf3b93f5711b2c24540f080eab4f83f152155f5a6eb5'),
}
KINDS = ('channel', 'full', 'centered_full')
POLICIES = ('raw_validation', 'unconditional_source', 'source_condition', 'adjusted_validation')
REGIMES = (4, 80)


def provenance_sources():
    return {str(p.relative_to(source.REPO)): source.sha(p)
            for p in (Path(__file__), PROTOCOL, Path(source.__file__))}


def zip_directory(subject):
    path = source.CACHE / f'sub{subject}-zip-tail.bin'
    tail = path.read_bytes()
    assert len(tail) == 65536
    eocd = tail.rfind(b'PK\x05\x06')
    end = struct.unpack_from('<4s4H2IH', tail, eocd)
    assert end[1:3] == (0, 0) and end[3] == end[4] == 3
    assert end[5] + end[6] == SUBJECTS[subject]['archive_size'] - 22 - end[7]
    pos = end[6] - (SUBJECTS[subject]['archive_size'] - len(tail))
    entries = {}
    for _ in range(end[4]):
        h = struct.unpack_from('<4s6H3I5H2I', tail, pos)
        assert h[0] == b'PK\x01\x02'
        name = tail[pos + 46:pos + 46 + h[10]].decode('ascii')
        entries[name] = dict(offset=h[-1], compressed_size=h[8], uncompressed_size=h[9],
                             method=h[4], crc32=h[7])
        pos += 46 + h[10] + h[11] + h[12]
    assert pos == eocd
    return entries, dict(file=path.name, sha256=source.sha(path), bytes=len(tail))


def decode(subject, part, entries, native):
    path = source.CACHE / f'sub{subject}-{part}-prefix.zip-part'
    blob = path.read_bytes()
    expected_size = (32 if part == 'training' else 64) * 1024 * 1024
    assert len(blob) == expected_size
    h = struct.unpack_from('<4s5H3I2H', blob)
    assert h[0] == b'PK\x03\x04' and h[1] == 20 and h[2] & 1 == 0 and h[3] == 8
    member = blob[30:30 + h[-2]].decode('ascii')
    assert member == f'sub-{subject}/preprocessed_eeg_{part}.npy'
    assert entries[member]['method'] == 8 and h[8] == entries[member]['uncompressed_size']
    raw = zlib.decompressobj(-15).decompress(blob[30 + h[-2] + h[-1]:])
    offset = native['raw_offset']
    assert hashlib.sha256(raw[:offset]).hexdigest() == native['prefix_header_sha256']
    assert struct.unpack_from('<I', raw, offset - 4)[0] == int(np.prod(native['native_shape'])) * 8
    count = 640 if part == 'training' else 48
    assert (len(raw) - offset) // native['row_bytes'] >= count
    shape = (count,) + tuple(native['native_shape'][1:])
    arr = np.frombuffer(raw, dtype='<f8', offset=offset, count=int(np.prod(shape))).reshape(shape).copy()
    assert np.isfinite(arr).all()
    if part == 'test':
        arr = arr[24:48].copy()
    return arr, dict(file=path.name, bytes=len(blob), sha256=source.sha(path),
        member=member, range_start=entries[member]['offset'], range_end=entries[member]['offset'] + len(blob) - 1,
        native_preamble=native, complete_rows=(len(raw) - offset) // native['row_bytes'],
        selected_indices=list(range(640)) if part == 'training' else list(range(24, 48)),
        member_crc_verified=False, full_archive_sha256_verified=False)


def prepare():
    assert not OUT.exists(), 'Do not replace a frozen experiment.'
    source_manifest = json.loads((source.OUT / 'manifest.json').read_text())
    diagnostic = json.loads((source.OUT / 'repetition_diagnostic.json').read_text())
    source_audit = json.loads((source.OUT / 'endpoint_audit.json').read_text())
    assert source_audit['passed']
    for name, expected in source_audit['result_hashes'].items():
        assert source.sha(source.OUT / name) == expected
    crossings = [r['template_crossing_repetition_count'] for r in diagnostic['curves']
                 if r['kind'] == 'centered_full']
    assert len(crossings) == 2 and all(x is not None for x in crossings)
    threshold = math.ceil(max(crossings))
    assert threshold == 11
    arrays, prefixes, archives = {}, {}, {}
    for sub, desc in SUBJECTS.items():
        entries, tail = zip_directory(sub)
        archives[sub] = dict(**desc, entries=entries, tail=tail)
        for part in ['training', 'test']:
            arrays[sub + '_' + part], prefixes[sub + '_' + part] = decode(
                sub, part, entries, source_manifest['prefix_provenance']['01_' + part])
    OUT.mkdir(parents=True)
    np.savez_compressed(OUT / 'arrays.npz', **arrays)
    snapshots = {}
    for name in ['manifest.json', 'analysis.json', 'repetition_diagnostic.json', 'endpoint_audit.json']:
        target = OUT / ('source_' + name)
        shutil.copyfile(source.OUT / name, target)
        snapshots[target.name] = source.sha(target)
    source.write_json(OUT / 'manifest.json', dict(frozen_at=time.time(), source_hashes=provenance_sources(),
        arrays_sha256=source.sha(OUT / 'arrays.npz'), source_snapshots=snapshots,
        source_threshold=threshold, source_crossings=crossings, source_candidate='centered_full__10000',
        subjects=archives, prefix_provenance=prefixes, training_indices=list(range(384)),
        validation_indices=list(range(384, 512)), low_repeat_holdout_indices=list(range(512, 640)),
        query_indices=list(range(24, 48)), source_query_indices=list(range(24)),
        alphas=source.ALPHAS, regimes=REGIMES, policies=POLICIES, planned_fits=18,
        upstream_whitening='Distributed MVNN uses both training and test partitions.', llm_requests=0))
    print(json.dumps(dict(prepared=True, fits=18, source_threshold=threshold, query_stimuli=24)), flush=True)


def stats(pred, y, scale, template):
    p, yy = pred.ravel(), y.ravel()
    corr = lambda a, b: None if a.std() < 1e-12 else float(np.corrcoef(a.ravel(), b.ravel())[0, 1])
    return dict(normalized_rmse=float(np.sqrt(np.mean((pred - y) ** 2)) / scale),
                rmse=float(np.sqrt(np.mean((pred - y) ** 2))), mae=float(np.mean(np.abs(pred - y))),
                pearson=corr(pred, y), residual_pearson=corr(pred - template, y - template),
                spearman=None if p.std() < 1e-12 else float(spearmanr(p, yy).statistic))


def analyze():
    assert not (OUT / 'selection.json').exists(), 'No rerun after decisions are frozen.'
    manifest = json.loads((OUT / 'manifest.json').read_text())
    assert manifest['source_hashes'] == provenance_sources()
    assert manifest['arrays_sha256'] == source.sha(OUT / 'arrays.npz')
    data = np.load(OUT / 'arrays.npz', allow_pickle=False)
    decisions, predictions, validations, templates = {}, {}, [], {}
    for src, dst in [('02', '04'), ('04', '02')]:
        direction = src + '_to_' + dst
        src_train = data[src + '_training']
        dst_train = data[dst + '_training']
        xx, yy = src_train.mean(1).reshape(640, -1), dst_train.mean(1).reshape(640, -1)
        mx, sx = float(xx[:384].mean()), float(xx[:384].std())
        my, sy = float(yy[:384].mean()), float(yy[:384].std())
        x, y = (xx - mx) / sx, (yy - my) / sy
        template = yy[:384].mean(0)
        templates[direction] = template
        source_query = data[src + '_test']
        subset_indices = np.argsort(np.random.default_rng(611084).random((24, 80)), axis=1)[:, :4]
        candidates = [('template', None)] + [(k, alpha) for k in KINDS for alpha in source.ALPHAS]
        candidate_scores = {}
        for kind, alpha in candidates:
            name = 'template' if kind == 'template' else kind + '__' + str(int(alpha))
            if kind == 'template':
                val = np.broadcast_to(template, yy[384:512].shape).copy()
                mapped_var = 0.
                high_mean = np.broadcast_to(template, (24, 1700)).copy()
                high_var = np.zeros_like(high_mean)
                fixed_four = high_mean.copy()
                low = np.broadcast_to(template, yy[512:640].shape).copy()
            else:
                fn = source.fit_mapper(kind, x[:384], y[:384], alpha)
                val_trials = fn((src_train[384:512].reshape(-1, 1700) - mx) / sx) * sy + my
                val_trials = val_trials.reshape(128, 4, 1700)
                val = val_trials.mean(1)
                mapped_var = float(np.mean(val_trials.var(axis=1, ddof=1)) / sy ** 2)
                # Preserve sufficient statistics of every linear query prediction.
                high_trials = fn((source_query.reshape(-1, 1700) - mx) / sx) * sy + my
                high_trials = high_trials.reshape(24, 80, 1700)
                high_mean = high_trials.mean(1)
                high_var = high_trials.var(axis=1, ddof=1)
                fixed_four = high_trials[np.arange(24)[:, None], subset_indices].mean(1)
                low = fn(x[512:640]) * sy + my
            mse = float(np.mean((val - yy[384:512]) ** 2) / sy ** 2)
            candidate_scores[name] = dict(validation_normalized_mse=mse,
                normalized_mapped_source_trial_variance=mapped_var,
                adjusted_normalized_mse={str(r): mse + (1/r - 1/4) * mapped_var for r in REGIMES})
            validations.append(dict(direction=direction, candidate=name, kind=kind, alpha=alpha,
                                     **candidate_scores[name]))
            for q, p in [('validation', val), ('high_mean', high_mean), ('high_variance', high_var),
                         ('fixed_four', fixed_four), ('low_holdout', low)]:
                predictions[direction + '::' + name + '::' + q] = p
            if name == manifest['source_candidate']:
                perm = np.random.default_rng(611085).permutation(24)
                predictions[direction + '::source_query_permuted::high_mean'] = high_mean[perm]
                predictions[direction + '::source_query_permuted::high_variance'] = high_var[perm]
        order = list(candidate_scores)
        raw = min(order, key=lambda name: (candidate_scores[name]['validation_normalized_mse'], order.index(name)))
        target_var = float(np.mean(dst_train[384:512].reshape(128, 4, 1700).var(axis=1, ddof=1)) / sy ** 2)
        choice = {}
        for r in REGIMES:
            adjusted = min(order, key=lambda name: (candidate_scores[name]['adjusted_normalized_mse'][str(r)], order.index(name)))
            choice[str(r)] = dict(raw_validation=raw, unconditional_source=manifest['source_candidate'],
                source_condition=manifest['source_candidate'] if r >= manifest['source_threshold'] else 'template',
                adjusted_validation=adjusted)
        decisions[direction] = dict(policy_choices=choice, candidate_scores=candidate_scores,
            target_train_scale=sy, normalized_target_trial_variance=target_var,
            common_target_noise_shift_to_80=(1/80 - 1/4) * target_var)
    np.savez_compressed(OUT / 'predictions.npz', **predictions)
    source.write_json(OUT / 'selection.json', dict(frozen_at=time.time(), manifest_sha256=source.sha(OUT / 'manifest.json'),
        decisions=decisions, validations=validations, predictions_sha256=source.sha(OUT / 'predictions.npz')))
    # Scoring opens query-target values only after predictions and policy choices.
    endpoints, contrasts = [], []
    for src, dst in [('02', '04'), ('04', '02')]:
        direction = src + '_to_' + dst
        truth = data[dst + '_test'].mean(1).reshape(24, 1700)
        sy = decisions[direction]['target_train_scale']
        template = templates[direction]
        order = list(decisions[direction]['candidate_scores']) + ['source_query_permuted']
        regime_scores = {}
        for candidate in order:
            mean_pred = predictions[direction + '::' + candidate + '::high_mean']
            variance = predictions[direction + '::' + candidate + '::high_variance']
            base_mse = np.mean((mean_pred - truth) ** 2, axis=1) / sy ** 2
            per_var = variance.mean(1) / sy ** 2
            for r in REGIMES:
                errors = base_mse + (1/r - 1/80) * per_var
                row = dict(direction=direction, candidate=candidate, repetitions=r,
                    root_expected_normalized_mse=float(np.sqrt(errors.mean())),
                    per_stimulus_expected_normalized_mse=errors.tolist(),
                    mean_single_trial_prediction_variance=float(per_var.mean()))
                if r == 80:
                    row['ordinary_prediction_metrics'] = stats(mean_pred, truth, sy, template)
                endpoints.append(row)
                regime_scores[candidate, r] = row
            if candidate != 'source_query_permuted':
                fixed = predictions[direction + '::' + candidate + '::fixed_four']
                endpoints.append(dict(direction=direction, candidate=candidate, repetitions='fixed_four_subset',
                                      **stats(fixed, truth, sy, template)))
                low_truth = data[dst + '_training'][512:640].mean(1).reshape(128, 1700)
                low = predictions[direction + '::' + candidate + '::low_holdout']
                endpoints.append(dict(direction=direction, candidate=candidate, repetitions='low_repeat_holdout',
                                      **stats(low, low_truth, sy, template)))
        for r in REGIMES:
            chosen = decisions[direction]['policy_choices'][str(r)]
            for policy, candidate in chosen.items():
                endpoints.append(dict(direction=direction, policy=policy, candidate=candidate, repetitions=r,
                    **{k: v for k, v in regime_scores[candidate, r].items()
                       if k not in ['direction', 'candidate', 'repetitions']}))
            a = np.array(regime_scores[chosen['source_condition'], r]['per_stimulus_expected_normalized_mse'])
            for control in ['raw_validation', 'unconditional_source', 'adjusted_validation']:
                b = np.array(regime_scores[chosen[control], r]['per_stimulus_expected_normalized_mse'])
                idx = np.random.default_rng(611086).integers(0, len(a), (2000, len(a)))
                bs = np.sqrt(a[idx].mean(1)) - np.sqrt(b[idx].mean(1))
                contrasts.append(dict(direction=direction, repetitions=r, policy='source_condition', control=control,
                    difference=float(np.sqrt(a.mean()) - np.sqrt(b.mean())),
                    bootstrap_95_interval=np.quantile(bs, [.025, .975]).tolist()))
        for candidate in [manifest['source_candidate']]:
            mean_pred = predictions[direction + '::' + candidate + '::high_mean']
            per_var = predictions[direction + '::' + candidate + '::high_variance'].mean() / sy ** 2
            baseline_mse = regime_scores['template', 80]['root_expected_normalized_mse'] ** 2
            mapper_mse = regime_scores[candidate, 80]['root_expected_normalized_mse'] ** 2
            crossing = None if mapper_mse >= baseline_mse else float(1 / ((baseline_mse - mapper_mse) / per_var + 1/80))
            decisions[direction]['retrospective_target_crossing'] = crossing
    source.write_json(OUT / 'analysis.json', dict(completed_at=time.time(), selection_sha256=source.sha(OUT / 'selection.json'),
        manifest_sha256=source.sha(OUT / 'manifest.json'), decisions=decisions, endpoints=endpoints,
        contrasts=contrasts, executed_fits=18, llm_requests=0,
        boundary='One new subject pair and 24 new query stimuli; shared dataset, distributed cross-partition preprocessing.',
        interval_boundary='Conditional stimulus resampling; directions and regimes are not independent tasks.'))
    print(json.dumps(dict(completed=True, fits=18, endpoint_records=len(endpoints), llm_requests=0)), flush=True)
    for row in endpoints:
        if 'policy' in row:
            print(json.dumps({k: row[k] for k in ['direction', 'policy', 'candidate', 'repetitions', 'root_expected_normalized_mse']}), flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('command', choices=['prepare', 'analyze'])
    args = p.parse_args()
    with threadpool_limits(limits=1):
        prepare() if args.command == 'prepare' else analyze()
