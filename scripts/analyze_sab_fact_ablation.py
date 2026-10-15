#!/usr/bin/env python3
"""Separate exact output-scope failures from incorrect reference values."""
import json
from pathlib import Path
import re

import run_sab_fact_ablation as trial


def validate_and_summarize():
    """Retain length-limited responses; never alter the frozen inference runner."""
    sab = trial.sab
    protocol = sab.read(trial.OUT/'protocol.json')
    for path,key in [(Path(trial.__file__),'runner_sha256'),(Path(trial.previous.__file__),'previous_runner_sha256'),
                     (Path(trial.diagnostic.__file__),'diagnostic_sha256'),
                     (trial.previous.OUT/'qualification.json','qualification_sha256'),
                     (sab.UPSTREAM/'agent.py','agent_sha256')]:
        assert sab.checksum(path) == protocol[key],key
    assert protocol['image_id'] == protocol['qualified_image_id']
    rows = sab.read(trial.OUT/'summary.json')['rows']
    expected = {(i,r,a) for i in trial.IDS for r in range(trial.REPEATS) for a in trial.ARMS}
    assert len(rows) == len(expected) and {(r['instance_id'],r['repeat'],r['arm']) for r in rows} == expected
    prompts,records,truncations = {},[],[]
    for row in rows:
        iid,rep,arm = row['instance_id'],row['repeat'],row['arm']
        assert not row.get('agent_error'),row
        assert all(f in ('stop','length') for f in row['finish_reasons']),row
        job = trial.OUT/'jobs'/str(iid)/str(rep)/arm
        calls = sorted((job/'calls').glob('*/response.json'))
        assert len(calls) == row['calls']
        for index,path in enumerate(calls,1):
            raw = sab.read(path)
            reason = raw['choices'][0]['finish_reason']
            assert reason == row['finish_reasons'][index-1]
            if reason == 'length':
                truncations.append({'instance_id':iid,'repeat':rep,'arm':arm,'call':index})
        request = sab.read(job/'calls/01/request.json')
        packet = protocol['evidence'][arm][str(iid)]
        assert any(packet in m['content'] for m in request['messages'])
        assert len(trial.previous.transfer.ENCODING.encode(packet)) == protocol['evidence_length_tokens'][str(iid)]
        stripped = {**request,'messages':[{**m,'content':m['content'].replace(packet,'<EVIDENCE>',1)} for m in request['messages']]}
        if iid in prompts:
            assert prompts[iid] == stripped,'first-call inputs differ beyond evidence'
        else:
            prompts[iid] = stripped
        attempts = [sab.read(f) for f in sorted((job/'attempts').glob('*/evaluation.json'))]
        first = next((a for a in attempts if a['call']==1),{})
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
    for iid in trial.IDS:
        groups[str(iid)] = {}
        for arm in trial.ARMS:
            selected = [r for r in records if r['instance_id']==iid and r['arm']==arm]
            group = {'n':len(selected),'calls':sum(r['calls'] for r in selected),'tokens':sum(r['tokens'] for r in selected)}
            for metric in ['first_scientific','first_amended_success','final_scientific','final_amended_success',
                           'final_original_success','final_delivery','execution_success']:
                group[metric] = sum(r[metric] for r in selected)
            group['final_official'] = sum(r['official_success'] for r in selected)
            groups[str(iid)][arm] = group
    result = {'complete':True,'trajectories':len(records),'calls':sum(r['calls'] for r in records),
              'tokens':sum(r['tokens'] for r in records),'groups':groups,'hashes_and_prompts_valid':True,
              'responses_not_truncated':not truncations,'truncated_responses':truncations,
              'validation_policy':'Record rather than reject observed length-limited responses; frozen inference and all outcomes unchanged. No paid reruns.',
              'validator_sha256':sab.checksum(Path(__file__))}
    sab.write(trial.OUT/'validation.json',result)
    sab.write(trial.OUT/'analysis.json',{'groups':groups,'rows':records,'protocol_sha256':sab.checksum(trial.OUT/'protocol.json')})
    print(json.dumps(result),flush=True)


def fingerprint_map(path):
    result = {}
    for row in trial.previous.table(path):
        fields = {k.lower():v for k,v in row.items()}
        if all(k in fields for k in ('ligand','protein','interaction','frame')):
            frame = float(fields['frame'])
            if not frame.is_integer():
                raise ValueError('noninteger frame')
            key = '_'.join([fields['ligand'],fields['protein'],fields['interaction'],str(int(frame))])
        else:
            candidates = [k for k in ('names','name','interaction_name','fingerprint','id') if k in fields]
            if len(candidates) != 1:
                raise ValueError('unsupported identifier schema')
            key = re.sub(r'_(?:[Ff]rame_?)?([0-9]+)(?:\.0)?$',r'_\1',fields[candidates[0]])
        if key in result:
            raise ValueError('duplicate identifier')
        result[key] = trial.diagnostic.binary(fields['y'])
    return result


def main():
    if not (trial.OUT/'validation.json').exists():
        validate_and_summarize()
    validation = trial.sab.read(trial.OUT/'validation.json')
    assert validation['complete'] and validation['trajectories'] == 80
    analysis = trial.sab.read(trial.OUT/'analysis.json')
    gold = fingerprint_map(trial.sab.BENCHMARK/'eval_programs/gold_results/ligand_fingerprint_gold.csv')
    rows = []
    for row in analysis['rows']:
        item = {k:row[k] for k in ['instance_id','repeat','arm','execution_success','final_scientific','final_amended_success']}
        if row['instance_id'] == 26:
            path = trial.OUT/'jobs/26'/str(row['repeat'])/row['arm']/'pred_results/ligand_fingerprint_pred.csv'
            try:
                pred = fingerprint_map(path)
                matches = sum(k in pred and pred[k] == value for k,value in gold.items())
                missing = set(gold)-set(pred)
                extra = set(pred)-set(gold)
                assert matches == row['numeric_audit']['matches']
                item.update({'reference_values_all_correct':matches == len(gold),
                             'reference_matches':matches,'reference_entries':len(gold),
                             'missing_identifiers':len(missing),'extra_identifiers':len(extra),
                             'extra_positive_values':sum(pred[k] for k in extra)})
                item['error_class'] = ('strict_complete' if row['final_scientific'] else
                    'all_reference_values_correct_extra_only' if matches == len(gold) and extra else
                    'wrong_or_missing_reference_identifiers_or_values')
            except (OSError,ValueError,KeyError,TypeError) as exc:
                item.update({'reference_values_all_correct':False,'error_class':'unparseable_or_missing_output',
                             'error':str(exc)[:300]})
        else:
            audit = row['numeric_audit']
            item['error_class'] = ('all_numeric_correct' if row['final_scientific'] else
                'finite_values_not_all_correct' if audit.get('all_pred_finite') and audit.get('model_keys_match') else
                'other_output_or_execution_failure')
            item['finite_matches'] = audit.get('finite_matches')
        rows.append(item)
    groups = {}
    for iid in trial.IDS:
        groups[str(iid)] = {}
        for arm in trial.ARMS:
            selected = [r for r in rows if r['instance_id'] == iid and r['arm'] == arm]
            group = {'n':len(selected),'error_classes':{label:sum(r['error_class']==label for r in selected)
                for label in sorted({r['error_class'] for r in selected})}}
            if iid == 26:
                group['all_reference_values_correct'] = sum(r['reference_values_all_correct'] for r in selected)
                group['extra_only_with_no_positive_extra'] = sum(r['error_class']=='all_reference_values_correct_extra_only'
                    and r['extra_positive_values']==0 for r in selected)
            groups[str(iid)][arm] = group
    result = {'groups':groups,'rows':rows,'primary_results_unchanged':True,
              'status':'Post-hoc scope diagnostic, not a replacement score. Additional negative entries are not proven scientifically wrong by their absence from the gold export.',
              'script_sha256':trial.sab.checksum(Path(__file__))}
    trial.sab.write(trial.OUT/'scope-diagnostic.json',result)
    print(json.dumps(groups),flush=True)


if __name__ == '__main__':
    main()
