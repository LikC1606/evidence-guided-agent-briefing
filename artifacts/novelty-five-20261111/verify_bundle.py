"""Verify the frozen exploratory screen with the standard library, offline."""
import hashlib
import json
from pathlib import Path
import zipfile

def main():
    root = Path(__file__).resolve().parent
    manifest = json.loads((root/'evidence-manifest.json').read_text())
    with zipfile.ZipFile(root/'evidence.zip') as z:
        assert set(z.namelist()) == set(manifest['files']), 'archive member set changed'
        for name, expected in manifest['files'].items():
            raw = z.read(name)
            assert len(raw) == expected['bytes']
            assert hashlib.sha256(raw).hexdigest() == expected['sha256'], name
        def read(name):
            return json.loads(z.read(name))
        batches = [
            ('n1-progress','requests.json','raw-model.json'),
            ('n1-progress','requests-followup.json','raw-model-followup.json'),
            ('n3-applicability','requests.json','raw-model.json'),
            ('n3-applicability','requests-chat.json','raw-model-chat.json'),
            ('n4-action-patch','requests.json','raw-model.json'),
        ]
        calls = prompt_tokens = generated_tokens = 0
        for lane, request, response in batches:
            requests_raw = z.read(lane+'/'+request)
            jobs, output = json.loads(requests_raw), read(lane+'/'+response)
            assert output['requests_sha256'] == hashlib.sha256(requests_raw).hexdigest()
            assert len(output['results']) == len(jobs)
            assert len({j['id'] for j in jobs}) == len(jobs)
            assert output['model'] == 'Qwen/Qwen2.5-7B-Instruct'
            assert output['revision'] == 'a09a35458c702b33eeacc393d103063234e8bc28'
            for job, result in zip(jobs,output['results']):
                assert result['request'] == job and result['id'] == job['id']
                calls += 1
                prompt_tokens += result['prompt_tokens']
                generated_tokens += result['generated_tokens']

        n1 = read('n1-progress/raw-model.json')['results']
        close = {r['id'].split('--')[0]:r['text'] for r in n1 if r['id'].endswith('--close_text')}
        original_asks = sum(r['text'].startswith('ask_egab:') for r in n1 if r['id'].endswith('--original'))
        follow = read('n1-progress/raw-model-followup.json')['results']
        same_actions = sum(r['text'] == close[r['id'].split('--')[0]]
                           for r in follow if r['id'].endswith('--action_only'))
        native1 = read('n1-progress/raw/native-execution.json')['rows']
        executed = sum(r['environment_step_executed'] for r in native1 if r['arm']=='close_text')
        assert original_asks == same_actions == executed == 6

        n2 = read('n2-causal-risk/native-result.json')
        assert n2['checkpoint_pairs'] == n2['identical_checkpoint_pairs'] == 6
        assert n2['resets'] == 12 and n2['model_calls'] == 0

        cases = read('n3-applicability/raw/model-cases.json')
        model_accuracy = {}
        for name in ['raw-model.json','raw-model-chat.json']:
            responses = read('n3-applicability/'+name)['results']
            expected = {f'n3-{i:02d}-{stage}':case[stage]
                        for i,case in enumerate(cases) for stage in ['before','after']}
            model_accuracy[name] = {
                stage:sum(r['text'].strip().upper() == expected[r['id']]
                          for r in responses if r['id'].endswith('-'+stage))
                for stage in ['before','after']}
        assert model_accuracy['raw-model.json'] == {'before':11,'after':4}
        assert model_accuracy['raw-model-chat.json'] == {'before':10,'after':11}
        n3 = read('n3-applicability/raw/native-result.json')
        assert n3['before_reject'] == n3['after_apply'] == n3['tasks'] == 4

        rows = read('n4-action-patch/raw/native-comparison.json')['results']
        n4_terminal = {}
        n4_repeat_change = {}
        for arm in sorted({r['arm'] for r in rows}):
            terminal = [r for r in rows if r['arm']==arm and r['kind']=='terminal_success_action']
            repeated = [r for r in rows if r['arm']==arm and r['kind']=='repeat_without_new_observation']
            n4_terminal[arm] = {'n':len(terminal),'won':sum(r['won'] for r in terminal)}
            n4_repeat_change[arm] = {'n':len(repeated),'changed':sum(r['observation_changed'] for r in repeated)}
        if not all(r['n']==6 for r in n4_terminal.values()):
            # Preserve exact frozen group names rather than infer controls from rewards.
            kinds = sorted({r['kind'] for r in rows})
            raise AssertionError(f'unexpected N4 group names: {kinds}')
        assert n4_terminal['free_critic']['won'] == 6
        assert n4_terminal['raw_evidence_patch']['won'] == 4
        assert n4_terminal['evidence_patch']['won'] == 6

        n5 = read('n5-revocation/result.json')
        native5 = read('n5-revocation/raw/native-result.json')
        assert len(native5['records']) == native5['resets'] == 6
        assert all(r['before_changed_claim_true'] and r['after_changed_claim_false']
                   and r['unaffected_fixture_visible_before_and_after'] for r in native5['records'])
        assert all(r['same_as_current_state_tracker'] for r in n5['per_case'])
        result = {'scope':'Offline independent receipt traversal; no new model or environment trials',
                  'archive_members_verified':len(manifest['files']),
                  'actual_model_calls':calls, 'prompt_tokens':prompt_tokens,
                  'generated_tokens':generated_tokens,
                  'n1_original_asks':original_asks, 'n1_closure_native_actions':executed,
                  'n1_action_only_matches_closure':same_actions,
                  'n2_matching_checkpoint_pairs':n2['identical_checkpoint_pairs'],
                  'n3_model_accuracy':model_accuracy,
                  'n4_terminal_outcomes':n4_terminal, 'n4_repeat_observation_changes':n4_repeat_change,
                  'n5_verified_transitions':len(native5['records']),
                  'n5_dependency_matches_simple_state_tracker':True}
        assert calls == 102 and prompt_tokens == 104624 and generated_tokens == 1735
        print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__ == '__main__':
    main()
