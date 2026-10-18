#!/usr/bin/env python3
"""Post-hoc provenance and three-input feature probes; no fitting or API calls."""
import ast
import hashlib
import json
import os
from pathlib import Path
import sys
import warnings

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO.parent / '.cache/egab-prior-science-deps'))
OUT = HERE / 'results/prior_real_science_deepseek_raw'


def read(name):
    return json.loads((OUT / name).read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def execute_nodes(nodes, namespace):
    tree = ast.fix_missing_locations(ast.Module(body=nodes, type_ignores=[]))
    exec(compile(tree, '<frozen-feature-probe>', 'exec'), namespace)


def candidate_tree(name):
    module = ast.parse((OUT / 'programs' / name).read_text())
    function = next(n for n in module.body if isinstance(n, ast.FunctionDef)
                    and n.name == 'fit_predict')
    return module, function


def main():
    import numpy as np
    from pymatgen.core import Structure
    from matminer.featurizers.composition import ElementProperty
    from matminer.featurizers.structure import DensityFeatures

    warnings.filterwarnings('ignore', category=UserWarning)
    initial = read('initial_manifest.json')
    revision = read('revision_manifest.json')
    rows = {r['cell_id']: r for r in
            (json.loads(line) for line in (OUT / 'runs.jsonl').read_text().splitlines())}
    starts = [json.loads(line) for line in (OUT / 'started.jsonl').read_text().splitlines()]
    provenance = []
    for draw in (0, 1):
        parent = rows[f'initial:N:{draw}']
        feedback = {k: parent['execution'][k] for k in ('execution_valid', 'error', 'public')
                    if k in parent['execution']}
        cells = [c for c in revision['cells'] if c['draw'] == draw]
        assert sorted(c['arm'] for c in cells) == ['B', 'M', 'N']
        matched = []
        for cell in cells:
            expected = (initial['context'] + '\n\nCurrent candidate:\n'
                        + (parent['code'] or '(No complete initial program.)')
                        + '\n\nPublic execution/validation feedback:\n' + json.dumps(feedback)
                        + '\n\nOptional material:\n' + initial['materials'][cell['arm']]
                        + '\n\nReview and return the full revised program. Preserve useful behavior; any legal feature representation is accepted.')
            assert cell['payload']['messages'][1]['content'] == expected
            matched.append(cell['cell_id'])
        assert all(c['payload']['messages'][0] == cells[0]['payload']['messages'][0]
                   for c in cells)
        assert all({k: v for k, v in c['payload'].items() if k != 'messages'} ==
                   {k: v for k, v in cells[0]['payload'].items() if k != 'messages'}
                   for c in cells)
        provenance.append({'draw': draw, 'cells': matched,
                           'exact_shared_candidate_and_feedback': True,
                           'only_user_content_difference_is_optional_material': True,
                           'public_feedback': feedback})
    frozen_before = revision['frozen_at'] < min(s['started_at'] for s in starts
                                               if s['cell_id'].startswith('revision:'))
    assert frozen_before

    data = read('assets/agent_data.json')
    assert set(data) == {'train_structures', 'train_y', 'query_structures'}
    structures = [Structure.from_dict(s) for s in data['train_structures'][:3]]

    # Extract only the constructor and safe-featurization helper from the saved B1.
    module, function = candidate_tree('revision_B_1.py')
    ns = {'np': np, 'ElementProperty': ElementProperty}
    execute_nodes(function.body[:3], ns)
    ep = ns['ep']
    raw_errors = []
    for structure in structures:
        try:
            ep.featurize(structure.composition)
            raw_errors.append(None)
        except Exception as exc:
            raw_errors.append({'type': type(exc).__name__, 'message': str(exc)[:400]})
    safe = ns['safe_featurize']([s.composition for s in structures])
    b_probe = {'program': 'programs/revision_B_1.py', 'training_positions': [0, 1, 2],
               'features_argument': ep.features, 'feature_labels': ep.feature_labels(),
               'raw_errors': raw_errors, 'fallback_shape': list(safe.shape),
               'fallback_nonzero_count': int(np.count_nonzero(safe)),
               'recorded_total_rf_features': rows['revision:B:1']['execution']['fit_calls'][0]['features']}
    assert all(raw_errors) and safe.shape == (3, 15) and not np.count_nonzero(safe)

    # Extract the exact saved M0 structural helper, then expose its caught exception.
    _, function = candidate_tree('revision_M_0.py')
    helper = next(n for n in function.body if isinstance(n, ast.FunctionDef)
                  and n.name == 'struct_extra')
    ns = {'np': np}
    execute_nodes([helper], ns)
    neighbor_try = next(n for n in helper.body if isinstance(n, ast.Try))
    neighbors = []
    for position, structure in enumerate(structures):
        caught = None
        try:
            execute_nodes(neighbor_try.body, {'np': np, 's': structure})
        except Exception as exc:
            caught = {'type': type(exc).__name__, 'message': str(exc)[:400]}
        vector = ns['struct_extra'](structure)
        assert caught is not None and vector[-3:] == [0.0, 0.0, 0.0]
        neighbors.append({'training_position': position, 'raw_error': caught,
                          'saved_helper_neighbor_features': vector[-3:]})

    ep_default, density_default = ElementProperty.from_preset('magpie'), DensityFeatures()
    hashes = {name: digest(OUT / name) for name in [
        'initial_manifest.json', 'revision_manifest.json', 'runs.jsonl', 'analysis.json',
        'assets/agent_data.json', 'programs/revision_B_1.py', 'programs/revision_M_0.py',
        'programs/initial_N_0.py']}
    result = {
        'stage': 'post_hoc_three_training_input_probe',
        'model_calls': 0, 'forest_fits': 0, 'primary_scores_changed': False,
        'input_sha256': hashes, 'audit_script_sha256': digest(Path(__file__)),
        'shared_state_checks': provenance, 'revisions_frozen_before_first_revision_start': frozen_before,
        'input_keys': sorted(data), 'probe_labels_used': False,
        'material_characters': {k: len(v) for k, v in initial['materials'].items()},
        'background_composition_probe': b_probe,
        'method_draw_0_neighbor_probe': neighbors,
        'featurizer_parallelism_probe': {
            'environment': {k: os.environ.get(k) for k in [
                'OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS',
                'NUMEXPR_NUM_THREADS', 'LOKY_MAX_CPU_COUNT']},
            'magpie_default_n_jobs': ep_default.n_jobs,
            'density_default_n_jobs': density_default.n_jobs,
            'programs_without_set_n_jobs': ['programs/initial_N_0.py', 'programs/revision_M_0.py'],
            'original_child_process_counts_observed': False,
            'interpretation': 'Default process parallelism is not constrained by the recorded thread environment; single-core compliance and equal compute were not established.'},
        'scope': 'Exact saved feature helpers on three training structures. No query-label access, model fitting, prediction replacement, rescore, or isolated causal component test.'}
    (OUT / 'provenance_and_feature_audit.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    print(json.dumps({'shared_states': len(provenance), 'b_fallback_shape': list(safe.shape),
                      'b_fallback_nonzeros': int(np.count_nonzero(safe)),
                      'b_first_error': raw_errors[0], 'm_neighbor_first_error': neighbors[0]['raw_error'],
                      'default_n_jobs': ep_default.n_jobs, 'model_calls': 0, 'forest_fits': 0}))


if __name__ == '__main__':
    main()
