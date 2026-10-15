#!/usr/bin/env python3
"""Frozen leave-one-block-out evidence study on two already explored SAB tasks."""
import argparse
import csv
import json
from pathlib import Path
import re

import run_sab_boundary_transfer as previous
import analyze_sab_boundary_transfer as diagnostic

sab, native = previous.sab, previous.native
OUT = sab.ROOT / 'execution/fact-ablation'
IDS, REPEATS = [26, 67], 10
ARMS = ['full', 'without_types', 'without_semantics', 'without_delivery']
BLOCKS = {
    26: {
        'types': '''Object and type facts:
- MDAnalysis Universe contains topology and trajectory. select_atoms returns an AtomGroup; a sliced trajectory is a time-step iterable.
- Fingerprint.run consumes the trajectory and two AtomGroups, stores results on the instance, and returns that instance. to_dataframe is a later method returning a pandas DataFrame.
- Its columns are a three-level pandas MultiIndex; each column label is a three-element tuple. Its row index is a pandas Index. Default values have boolean dtype.
''',
        'semantics': '''Axis and representation meanings:
- The three fingerprint column levels mean ligand residue, protein residue, interaction type, in that order. The row index named Frame identifies trajectory frames, not interactions.
- True means the interaction is present in that frame; False means absent. A returned interaction column includes both states across frames. drop_empty=True removes columns absent in every frame, rather than removing individual False cells.
- The separate ifp attribute contains frame/residue-pair/interaction metadata rather than the tabular bits.
''',
        'delivery': '''Additional declared output contract for this experiment:
- The CSV has exactly the columns names,Y, with no extra DataFrame index column.
- Each names value joins the literal ligand residue identifier, protein residue identifier, interaction label, and integer frame label using underscores. The frame suffix is digits only, without a Frame prefix or decimal point.
- Include every frame entry for every returned fingerprint column. Each combined identifier occurs once. Sort rows lexicographically by the complete names string.
''',
    },
    67: {
        'types': '''Object and type facts:
- Each W_high input is a floating-point NumPy matrix of shape (576, 2). A single pattern is a one-dimensional floating-point vector.
- Model CSV inputs are pandas DataFrames with string-valued Syllogism and Prediction fields; Prediction contains semicolon-delimited categorical alternatives.
- CCOBRA SYLLOGISMS and RESPONSES are ordered Python lists. A cosine similarity result is a scalar, rather than a vector for both pattern columns.
''',
        'semantics': '''Axis and representation meanings:
- W_high column 0 represents the common pattern and column 1 represents the high pattern. The requested comparison is with the high pattern.
- Pattern coordinates mean syllogism-response pairs: syllogisms follow ccobra.syllogistic.SYLLOGISMS and responses follow ccobra.syllogistic.RESPONSES. The pattern uses C row order for the corresponding 64-by-9 syllogism-by-response matrix.
- Alternative categorical predictions for each syllogism refer to those same response coordinates; CSV row order alone does not define pattern coordinates.
''',
        'delivery': '''Additional declared output contract for this experiment:
- The CSV has exactly the columns model,conscientiousness,openness, with no extra DataFrame index column.
- The model field contains the literal model identifier from the CSV filename without its extension. Include each input model once.
- Keep the similarity values unrounded. Sort rows lexicographically by the model identifier.
''',
    },
}


def padded(text, target):
    enc = previous.transfer.ENCODING
    result = text + '\nLength-control appendix (no additional task facts):\n'
    sentence = 'This note specifies no additional facts.\n'
    while len(enc.encode(result + sentence)) <= target:
        result += sentence
    while len(enc.encode(result)) < target:
        result += ' .'
    assert len(enc.encode(result)) == target
    return result


def packets():
    evidence = {arm:{} for arm in ARMS}
    lengths = {}
    for iid in IDS:
        shared = (previous.OUT / 'evidence' / str(iid) / 'without_objects.txt').read_text()
        base = {arm: shared + '\n' + '\n'.join(value for key,value in BLOCKS[iid].items()
                    if arm != 'without_' + key) for arm in ARMS}
        target = max(len(previous.transfer.ENCODING.encode(t)) for t in base.values()) + 30
        lengths[iid] = target
        for arm,text in base.items():
            packet = padded(text,target)
            evidence[arm][iid] = packet
            path = OUT / 'evidence' / str(iid) / (arm + '.txt')
            if path.exists():
                assert path.read_text() == packet
            else:
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_text(packet)
    return evidence, lengths


def delivery_audit(row,stage):
    try:
        with (stage / row['output_fname']).open(newline='') as handle:
            reader = csv.DictReader(handle)
            fields = reader.fieldnames
            records = list(reader)
        expected = ['names','Y'] if row['instance_id'] == 26 else ['model','conscientiousness','openness']
        key = expected[0]
        identifiers = [r[key] for r in records]
        schema = fields == expected
        unique = len(identifiers) == len(set(identifiers))
        ordered = identifiers == sorted(identifiers)
        identifier_format = (all(re.fullmatch(r'[^_]+_[^_]+_[^_]+_[0-9]+',name) for name in identifiers)
                             if row['instance_id'] == 26 else True)
        return {'passed': bool(records) and schema and unique and ordered and identifier_format,
                'fields_match':schema,'unique_identifiers':unique,'lexicographic_order':ordered,
                'identifier_format':identifier_format}
    except (OSError,ValueError,KeyError,TypeError) as exc:
        return {'passed':False,'error':str(exc)[:300]}


def evaluate(row,stage):
    result = sab.grade(row,stage)
    # Format normalization from the previous round is frozen before all new calls.
    result['numeric_audit'] = (diagnostic.format_diagnostic(stage / row['output_fname'])
                               if row['instance_id'] == 26 else previous.numeric_audit(row,stage))
    result['delivery_audit'] = delivery_audit(row,stage)
    return result


def run(freeze_only=False,worker=None):
    evidence,lengths = packets()
    extra = {
        'experiment':'Leave one evidence block out: types, representation meanings, additional delivery requirements; 80 new trajectories.',
        'runner_sha256':sab.checksum(Path(__file__)),
        'qualified_image_id':sab.read(previous.OUT/'protocol.json')['image_id'],
        'previous_runner_sha256':sab.checksum(Path(previous.__file__)),
        'diagnostic_sha256':sab.checksum(Path(diagnostic.__file__)),
        'qualification_sha256':sab.checksum(previous.OUT / 'qualification.json'),
        'blocks':BLOCKS,
        'primary_estimand':'First-call complete scientific values aligned by identifiers, independently of official row order and amended output spelling. Final values, declared delivery and original official score are separate secondary outcomes.',
        'evaluation':'Unchanged official evaluator plus identifier-aligned complete-value audit; the previously post-hoc fingerprint format adapter is prespecified for this round. Score only after native trajectory ends.',
        'evidence_length_tokens':lengths,
        'length_control':'Exactly equal cl100k_base evidence lengths within each task using a labeled no-new-facts appendix. This is a tokenizer proxy, not equal service usage; filler may affect attention.',
        'additional_delivery_contract':True,
        'delivery_provenance':'New explicit output specification selected after prior output/score inspection. Names/Y and model column labels are declared conventions, not undiscovered public API facts. Lexicographic order is specified independently of hidden row positions. No expected numerical values, interaction identities or model scores supplied.',
        'schema_controls':{},'exclusions':{},
        'limits':['Two previously explored tasks, not held-out transfer or a benchmark-level result.',
                  'Three manually partitioned blocks; leave-one-block-out effects are conditional on the other two, not factorial interaction estimates.',
                  'Types and meanings share unavoidable structural clues; removal is of explicit statements rather than all implicit knowledge.',
                  'New delivery requirements amend the task; success under them cannot be presented as original benchmark reproduction.',
                  'No full source comparison or type-only/semantic-only groups in this round.',
                  'Equal proxy lengths do not remove all wording, redundancy or padding effects.',
                  'Ten stochastic draws per task/arm; repeat IDs are not paired random seeds; authoring cost excluded.'],
    }
    filt = None if worker is None else lambda iid,rep,arm: (IDS.index(iid)*REPEATS+rep) % 3 == worker
    native.infer(condition_evidence=evidence,qualification_path=previous.OUT/'qualification.json',
                 protocol_extra=extra,freeze_only=freeze_only,evaluate_attempt=evaluate,
                 job_filter=filt,summarize_when_done=False)
    frozen = sab.read(OUT/'protocol.json')
    assert frozen['image_id'] == frozen['qualified_image_id']


def summarize():
    native.summarize()
    protocol = sab.read(OUT/'protocol.json')
    for path,key in [(Path(__file__),'runner_sha256'),(Path(previous.__file__),'previous_runner_sha256'),
                     (Path(diagnostic.__file__),'diagnostic_sha256'),(previous.OUT/'qualification.json','qualification_sha256'),
                     (sab.UPSTREAM/'agent.py','agent_sha256')]:
        assert sab.checksum(path) == protocol[key],key
    rows = sab.read(OUT/'summary.json')['rows']
    expected = {(i,r,a) for i in IDS for r in range(REPEATS) for a in ARMS}
    assert len(rows) == len(expected) and {(r['instance_id'],r['repeat'],r['arm']) for r in rows} == expected
    records = []
    prompts = {}
    for row in rows:
        iid,rep,arm = row['instance_id'],row['repeat'],row['arm']
        assert not row.get('agent_error'),row
        assert all(f == 'stop' for f in row['finish_reasons']),row
        job = OUT/'jobs'/str(iid)/str(rep)/arm
        calls = sorted((job/'calls').glob('*/response.json'))
        assert len(calls) == row['calls']
        request = sab.read(job/'calls/01/request.json')
        packet = protocol['evidence'][arm][str(iid)]
        assert any(packet in m['content'] for m in request['messages'])
        assert len(previous.transfer.ENCODING.encode(packet)) == protocol['evidence_length_tokens'][str(iid)]
        stripped = {**request,'messages':[{**m,'content':m['content'].replace(packet,'<EVIDENCE>',1)} for m in request['messages']]}
        if iid in prompts:
            assert prompts[iid] == stripped,'first-call inputs differ beyond evidence'
        else:
            prompts[iid] = stripped
        attempts = [sab.read(f) for f in sorted((job/'attempts').glob('*/evaluation.json'))]
        first = next((a for a in attempts if a['call'] == 1),{})
        last = attempts[-1] if attempts else {}
        scientific = lambda a:a.get('numeric_audit',{}).get('passed',False)
        delivery = lambda a:a.get('delivery_audit',{}).get('passed',False)
        records.append({**row,'first_scientific':scientific(first),'first_delivery':delivery(first),
                        'first_amended_success':scientific(first) and delivery(first),
                        'final_scientific':scientific(last),'final_delivery':delivery(last),
                        'final_amended_success':scientific(last) and delivery(last),
                        'final_original_success':scientific(last) and last.get('official_success',False),
                        'final_delivery_audit':last.get('delivery_audit',{})})
    groups = {}
    for iid in IDS:
        groups[str(iid)] = {}
        for arm in ARMS:
            selected = [r for r in records if r['instance_id'] == iid and r['arm'] == arm]
            group = {'n':len(selected),'calls':sum(r['calls'] for r in selected),'tokens':sum(r['tokens'] for r in selected)}
            for metric in ['first_scientific','first_amended_success','final_scientific','final_amended_success',
                           'final_original_success','final_delivery','execution_success']:
                group[metric] = sum(r[metric] for r in selected)
            group['final_official'] = sum(r['official_success'] for r in selected)
            groups[str(iid)][arm] = group
    result = {'complete':True,'trajectories':len(records),'calls':sum(r['calls'] for r in records),
              'tokens':sum(r['tokens'] for r in records),'groups':groups,
              'hashes_and_prompts_valid':True,'responses_not_truncated':True}
    sab.write(OUT/'validation.json',result)
    sab.write(OUT/'analysis.json',{'groups':groups,'rows':records,'protocol_sha256':sab.checksum(OUT/'protocol.json')})
    print(json.dumps(result),flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode',choices=['freeze','infer','summarize'])
    parser.add_argument('--worker',type=int,choices=[0,1,2])
    args = parser.parse_args()
    sab.IMAGE = native.IMAGE = previous.IMAGE
    native.OUT,native.IDS,native.REPEATS = OUT,IDS,REPEATS
    if args.mode == 'summarize':
        summarize()
    else:
        run(freeze_only=args.mode=='freeze',worker=args.worker)
