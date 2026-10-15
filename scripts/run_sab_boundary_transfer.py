#!/usr/bin/env python3
"""Two new SAB tasks: frozen, public-source-grounded object evidence transfer."""
import argparse
import ast
import csv
import json
import math
from pathlib import Path
import shutil
import time

import run_sab_interface_transfer as transfer

sab, native = transfer.sab, transfer.native
OUT = sab.ROOT / 'execution/boundary-transfer'
IDS, REPEATS = [26, 67], 10
IMAGE = 'localhost/egab-sab-transfer:20261013'
ARMS = ['source_closure', 'boundary_full', 'without_objects']
SELECTED = ['prolif.Fingerprint.__init__', 'prolif.Fingerprint.run', 'prolif.Fingerprint.to_dataframe']
IMPORTS = {
    26: 'Import/export evidence:\nimport MDAnalysis as mda\nimport prolif as plf\nimport pandas as pd\n',
    67: 'Import/export evidence:\nimport numpy as np\nimport pandas as pd\nimport ccobra\n'
        'ccobra.syllogistic exports SYLLOGISMS and RESPONSES.\n',
}
OBJECTS = {
    26: '''Input/output object evidence:
- A MDAnalysis Universe holds topology and trajectory; select_atoms returns an AtomGroup, not a residue-name string. A sliced trajectory is an iterable of time steps, not a coordinate array.
- Fingerprint.run consumes a trajectory iterable and ligand/protein AtomGroups. It stores frame results on the Fingerprint instance and returns that same instance; it does not return a DataFrame. to_dataframe requires a preceding run.
- The default to_dataframe result is a pandas DataFrame indexed by frame labels (index name Frame). Columns are a three-level MultiIndex in the order ligand residue, protein residue, interaction type. Each column label is a three-element tuple; frame labels are row labels, not column levels.
- The default fingerprint is boolean, and drop_empty=True omits interaction columns that are empty in all frames. The separate ifp attribute is a nested frame/residue-pair/interaction metadata mapping, not this DataFrame.
''',
    67: '''Input/output object evidence:
- The public JNMF analysis interprets W_high as a matrix with two pattern columns: column 0 is common and column 1 is the high pattern. Selecting the high column yields a one-dimensional pattern vector.
- The vector represents a 64-by-9 matrix flattened in C row order: syllogisms are rows in ccobra.syllogistic.SYLLOGISMS order; response categories are columns in ccobra.syllogistic.RESPONSES order. These are ordered lists, not sets. A flat element i*9+j refers to syllogism i and response j.
- Each model CSV is a table with Syllogism and Prediction fields. Prediction is a semicolon-delimited string of alternative categorical responses, not a numeric score or a single category. Model response mass uses the same ordered syllogism/response coordinates as the pattern.
- The public analysis returns a DataFrame whose row index identifies cognitive models and whose columns identify personality traits. Similarities are floating-point values; preserve model identifiers when exporting.
''',
}
COMMON67 = ('Public operation semantics, identical in every condition: each model distributes equal mass over '
            'its listed alternative responses for a syllogism. Similarity is the cosine of the model vector and '
            'the pattern vector: dot product divided by the product of their L2 norms.\n')


def table(path):
    with path.open(newline='') as handle:
        return list(csv.DictReader(handle))


def numeric_audit(row, stage):
    iid = row['instance_id']
    gold_name = {26: 'ligand_fingerprint_gold.csv', 67: 'CogSci_pattern_high_sim_data_gold.csv'}[iid]
    try:
        gold = table(sab.BENCHMARK / 'eval_programs/gold_results' / gold_name)
        pred = table(stage / row['output_fname'])
        if iid == 26:
            def bits(rows):
                result = {}
                for item in rows:
                    key = item['names']
                    value = item['Y'].strip().lower()
                    if key in result or value not in ('true', 'false', '1', '0', '1.0', '0.0'):
                        raise ValueError('duplicate names or nonbinary value')
                    result[key] = value in ('true', '1', '1.0')
                return result
            g, p = bits(gold), bits(pred)
            matches = sum(k in p and p[k] == v for k, v in g.items())
            return {'passed': bool(g) and g == p, 'finite_matches': matches, 'entries': len(g),
                    'pred_entries': len(p), 'row_order_matches': [r['names'] for r in pred] == [r['names'] for r in gold],
                    'audit': 'Exact binary values aligned by unique interaction/frame names; no order normalization of official score.'}
        traits = ['conscientiousness', 'openness']
        def scores(rows):
            result = {}
            for item in rows:
                keys = [k for k in item if k not in traits]
                if len(keys) != 1:
                    raise ValueError('expected exactly one model identifier field')
                model = item[keys[0]]
                if model in result:
                    raise ValueError('duplicate model identifier')
                result[model] = [float(item[k]) for k in traits]
            return result
        g, p = scores(gold), scores(pred)
        finite = all(math.isfinite(v) for values in p.values() for v in values)
        matches = sum(k in p and math.isfinite(p[k][j]) and math.isfinite(v)
                      and math.isclose(p[k][j], v, rel_tol=1e-6, abs_tol=1e-6)
                      for k, vals in g.items() for j, v in enumerate(vals))
        return {'passed': bool(g) and set(g) == set(p) and finite and matches == len(g)*2,
                'finite_matches': matches, 'entries': len(g)*2, 'pred_models': len(p),
                'model_keys_match': set(g) == set(p), 'all_pred_finite': finite,
                'audit': 'Unrounded cosine values aligned by model identifier; abs/rel tolerance 1e-6.'}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {'passed': False, 'error': str(exc)[:400]}


def evaluate(row, stage):
    result = sab.grade(row, stage)
    result['numeric_audit'] = numeric_audit(row, stage)
    return result


def collect():
    job = OUT / 'public-verification'
    sab.setup(job)
    code = '''import inspect, json, textwrap
from pathlib import Path
import numpy as np, MDAnalysis as mda, prolif as plf, ccobra
from prolif.utils import to_dataframe
from prolif.residue import ResidueId

def entry(obj):
    return {'signature': str(inspect.signature(obj)), 'doc': inspect.getdoc(obj) or '',
            'source': textwrap.dedent(inspect.getsource(obj))}
selected = {'prolif.Fingerprint.__init__': plf.Fingerprint.__init__,
            'prolif.Fingerprint.run': plf.Fingerprint.run,
            'prolif.Fingerprint.to_dataframe': plf.Fingerprint.to_dataframe,
            'prolif.utils.to_dataframe': to_dataframe,
            'prolif.Molecule.from_mda': plf.Molecule.from_mda,
            'prolif.Fingerprint.generate': plf.Fingerprint.generate}
corpus = {k: entry(v) for k,v in selected.items()}
corpus['MDAnalysis.Universe'] = {'signature': str(inspect.signature(mda.Universe)),
                              'doc': 'Universe contains topology and trajectory. select_atoms returns an AtomGroup.'}
fp = plf.Fingerprint()
pair = (ResidueId('LIG',1,'A'), ResidueId('ALA',2,'A'))
fp.ifp = {0: {pair: {'Hydrophobic': ({},)}}, 1: {}}
df = fp.to_dataframe()
assert df.index.name == 'Frame' and list(df.index) == [0,1]
assert list(df.columns.names) == ['ligand','protein','interaction'] and df.columns.nlevels == 3
assert len(df.columns) == 1 and df.iloc[0,0] and not df.iloc[1,0]
assert all(str(x) == 'bool' for x in df.dtypes)
syllogisms, responses = ccobra.syllogistic.SYLLOGISMS, ccobra.syllogistic.RESPONSES
assert len(syllogisms) == 64 and len(responses) == 9
synthetic = np.arange(64*9*2).reshape(64*9,2)
assert synthetic[:,1].reshape(64,9)[3,4] == synthetic[3*9+4,1]
Path('public-corpus.json').write_text(json.dumps(corpus,indent=2))
Path('constants.json').write_text(json.dumps({'SYLLOGISMS':syllogisms,'RESPONSES':responses},indent=2))
Path('probes.json').write_text(json.dumps({'synthetic_only':True,'fingerprint':{
    'index_name':df.index.name,'column_names':list(df.columns.names),'dtype':'bool','empty_columns_dropped':True},
    'jnmf':{'syllogisms':len(syllogisms),'responses':len(responses),'flat_axis_probe_passed':True},
    'versions':{'prolif':plf.__version__,'MDAnalysis':mda.__version__,'numpy':np.__version__}},indent=2))
print('Synthetic object probes passed')
'''
    (job / 'verify.py').write_text(code)
    row = next(r for r in sab.read(sab.ROOT / 'primary/sab-verified-all.json') if r['instance_id'] == 67)
    proc = sab.execute(row, job, ['python', 'verify.py'])
    (job / 'stderr.txt').write_bytes(proc.stderr)
    assert proc.returncode == 0, proc.stderr.decode(errors='replace')[-1700:]
    print(proc.stdout.decode()[:300], flush=True)


def qualify():
    records = []
    rows = sab.read(sab.ROOT / 'primary/sab-verified-all.json')
    for iid in IDS:
        row = next(r for r in rows if r['instance_id'] == iid)
        job = OUT / 'reference' / str(iid)
        sab.setup(job)
        if (job / 'result.json').exists():
            records.append(sab.read(job / 'result.json'))
            continue
        source = sab.BENCHMARK / 'gold_programs' / row['gold_program_name']
        shutil.copyfile(source, job / 'reference.py')
        started = time.monotonic()
        proc = sab.execute(row, job, ['python', 'reference.py'])
        (job / 'stdout.txt').write_bytes(proc.stdout)
        (job / 'stderr.txt').write_bytes(proc.stderr)
        record = {'instance_id': iid, 'reference_exit': proc.returncode, 'reference_sha256': sab.checksum(source),
                  'evaluator_sha256': sab.checksum(sab.BENCHMARK / 'eval_programs' / row['eval_script_name'])}
        if proc.returncode == 0:
            record.update(evaluate(row, job))
        else:
            record.update({'official_success': False, 'error': proc.stderr.decode(errors='replace')[-1500:]})
        record['elapsed_seconds'] = time.monotonic() - started
        sab.write(job / 'result.json', record)
        records.append(record)
        print(json.dumps(record), flush=True)
    sab.write(OUT / 'qualification.json', {'runtime': IMAGE, 'results': records})
    assert all(r['official_success'] and r['numeric_audit']['passed'] for r in records), 'reference not qualified'


def implementation(item):
    source = item['source']
    node = ast.parse(source).body[0]
    if node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant):
        node.body = node.body[1:]
    return ast.unparse(node)


def packets():
    corpus = sab.read(OUT / 'public-verification/public-corpus.json')
    constants = sab.read(OUT / 'public-verification/constants.json')
    public = (OUT / 'public-verification/model_radar.py').read_text()
    node = next(n for n in ast.parse(public).body if isinstance(n, ast.FunctionDef) and n.name == 'similarity_matching')
    similarity_source = ast.get_source_segment(public, node)
    evidence = {arm: {} for arm in ARMS}
    for iid in IDS:
        heading = 'Public interface evidence for the frozen ProLIF 2.0.3 / MDAnalysis 2.7.0 / CCOBRA 1.5.0 runtime.\n'
        if iid == 26:
            signatures = 'Callable signatures:\n' + '\n'.join(k + corpus[k]['signature'] for k in SELECTED) + '\n'
            shared = heading + signatures + '\n' + IMPORTS[iid]
            source = shared + '\nPublic docs and implementations:\n'
            for k, item in corpus.items():
                source += k + item['signature'] + '\n' + item['doc'] + '\n'
                if 'source' in item:
                    source += '```python\n' + implementation(item) + '\n```\n'
        else:
            signatures = ('Public analysis signature: similarity_matching(properties, models)\n'
                          'Public ordered constants: ccobra.syllogistic.SYLLOGISMS; ccobra.syllogistic.RESPONSES\n')
            shared = heading + signatures + '\n' + IMPORTS[iid] + '\n' + COMMON67
            source = (shared + '\nPublic analysis implementation from brand-d/cogsci-jnmf, model_radar.py:\n```python\n'
                      + similarity_source + '\n```\nPublic CCOBRA ordered constants:\n' + json.dumps(constants) + '\n')
        evidence['source_closure'][iid] = source
        evidence['boundary_full'][iid] = shared + '\n' + OBJECTS[iid]
        evidence['without_objects'][iid] = shared
        assert evidence['boundary_full'][iid].replace('\n' + OBJECTS[iid], '', 1) == evidence['without_objects'][iid]
        for arm in ARMS:
            text = evidence[arm][iid]
            assert len(transfer.ENCODING.encode(text)) <= 14000
            path = OUT / 'evidence' / str(iid) / (arm + '.txt')
            if path.exists():
                assert path.read_text() == text
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
    return evidence


def run(freeze_only=False, worker=None):
    evidence = packets()
    extra = {
        'experiment': 'Two new tasks, three evidence conditions, sixty new trajectories',
        'runner_sha256': sab.checksum(Path(__file__)),
        'public_corpus_sha256': sab.checksum(OUT / 'public-verification/public-corpus.json'),
        'public_analysis_sha256': sab.checksum(OUT / 'public-verification/model_radar.py'),
        'constants_sha256': sab.checksum(OUT / 'public-verification/constants.json'),
        'probes_sha256': sab.checksum(OUT / 'public-verification/probes.json'),
        'qualification_sha256': sab.checksum(OUT / 'qualification.json'),
        'runtime_definition_sha256': sab.checksum(OUT / 'Runtime.Dockerfile'),
        'schema_controls': {},
        'exclusions': {'21': 'Previously explored; prompt says percentage but reference stores fraction. Excluded before target calls.'},
        'primary_estimand': 'First-call jointly official and finite/full-entry correctness; final correctness, repairs and tokens secondary.',
        'evidence_tokens': {a: {i: len(transfer.ENCODING.encode(t)) for i,t in group.items()} for a,group in evidence.items()},
        'evidence_tokenizer': 'cl100k_base, length proxy only',
        'selected_interfaces': {26: SELECTED, 67: ['public similarity_matching', 'CCOBRA ordered constants']},
        'manually_authored': True,
        'evaluation': 'Official unchanged scoring after the entire native trajectory, plus full binary/unrounded numeric audits aligned by identifiers. No scorer or reference visible to the generating agent.',
        'source_baseline': 'Selected public docs/implementations and direct data conversion helpers; JNMF public analysis function and canonical constants. Not a whole-repository or adaptive retrieval baseline.',
        'ablations': {'without_objects': 'Exactly remove the explicit object/field/axis block; retain imports, signatures and shared operation semantics.'},
        'limits': ['Both tasks newly run by this evidence harness; small purposive sample, not benchmark-wide effectiveness.',
                   'Manual source-grounded contracts, not an automatic compiler; authoring cost excluded.',
                   'JNMF extends earlier API contracts to domain representation conventions; does not isolate Python type information alone.',
                   'Cosine metric and equal response mass shared across all JNMF arms, grounded in the public analysis source.',
                   'Task 26 official score is order-sensitive although task prompt does not prescribe row order; report key-aligned audit separately.',
                   'Task 67 official score rounds cosine values to integers; never infer scientific correctness from that score alone.',
                   'Different evidence lengths under a common ceiling; repeat numbers are not shared model random seeds.'],
        'inference_accounting': 'Actual service usage only; public source selection, runtime setup and synthetic verification excluded.',
    }
    filt = None if worker is None else lambda iid,rep,arm: (IDS.index(iid)*REPEATS + rep) % 3 == worker
    native.infer(condition_evidence=evidence, qualification_path=OUT / 'qualification.json', protocol_extra=extra,
                 freeze_only=freeze_only, evaluate_attempt=evaluate, job_filter=filt, summarize_when_done=False)


def summarize_and_validate():
    native.summarize()
    protocol = sab.read(OUT / 'protocol.json')
    checks = [(Path(__file__), 'runner_sha256'), (sab.UPSTREAM / 'agent.py', 'agent_sha256'),
              (OUT / 'public-verification/public-corpus.json', 'public_corpus_sha256'),
              (OUT / 'public-verification/model_radar.py', 'public_analysis_sha256'),
              (OUT / 'public-verification/constants.json', 'constants_sha256'),
              (OUT / 'public-verification/probes.json', 'probes_sha256'),
              (OUT / 'qualification.json', 'qualification_sha256'),
              (OUT / 'Runtime.Dockerfile', 'runtime_definition_sha256')]
    for path, key in checks:
        assert sab.checksum(path) == protocol[key], key
    rows = sab.read(OUT / 'summary.json')['rows']
    expected = {(i,r,a) for i in IDS for r in range(REPEATS) for a in ARMS}
    assert {(r['instance_id'],r['repeat'],r['arm']) for r in rows} == expected
    for r in rows:
        assert not r.get('agent_error'), r
        assert all(x == 'stop' for x in r['finish_reasons']), r
        job = OUT / 'jobs' / str(r['instance_id']) / str(r['repeat']) / r['arm']
        calls = list((job / 'calls').glob('*/response.json'))
        assert len(calls) == r['calls']
        first = sab.read(job / 'calls/01/request.json')
        prompt = '\n'.join(m['content'] for m in first['messages'])
        assert protocol['evidence'][r['arm']][str(r['instance_id'])] in prompt
    grouped = {}
    for iid in IDS:
        grouped[str(iid)] = {}
        for arm in ARMS:
            selected = [r for r in rows if r['instance_id'] == iid and r['arm'] == arm]
            first_attempts = []
            for r in selected:
                path = OUT / 'jobs' / str(iid) / str(r['repeat']) / arm / 'attempts/01/evaluation.json'
                first_attempts.append(sab.read(path) if path.exists() else {})
            grouped[str(iid)][arm] = {'n': len(selected), 'first_call_joint': sum(r['correct_within_1_call'] for r in selected),
                'first_call_numeric': sum(a.get('numeric_audit',{}).get('passed',False) for a in first_attempts),
                'first_call_official': sum(a.get('official_success',False) for a in first_attempts),
                'final_joint': sum(r['official_success'] and r['numeric_audit']['passed'] for r in selected),
                'final_official': sum(r['official_success'] for r in selected),
                'final_numeric': sum(r['numeric_audit']['passed'] for r in selected),
                'executable': sum(r['execution_success'] for r in selected),
                'calls': sum(r['calls'] for r in selected), 'tokens': sum(r['tokens'] for r in selected)}
    result = {'complete': True, 'trajectories': len(rows), 'calls': sum(r['calls'] for r in rows),
              'tokens': sum(r['tokens'] for r in rows), 'groups': grouped, 'hashes_and_records_valid': True}
    sab.write(OUT / 'validation.json', result)
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['prepare','freeze','infer','summarize'])
    parser.add_argument('--worker', type=int, choices=[0,1,2])
    args = parser.parse_args()
    sab.IMAGE = native.IMAGE = IMAGE
    native.OUT, native.IDS, native.REPEATS = OUT, IDS, REPEATS
    if args.mode == 'prepare':
        collect(); qualify()
    elif args.mode == 'freeze':
        run(freeze_only=True)
    elif args.mode == 'infer':
        run(worker=args.worker)
    else:
        summarize_and_validate()
