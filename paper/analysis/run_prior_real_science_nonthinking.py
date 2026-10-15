#!/usr/bin/env python3
"""A separate common-mode cohort, preserving the completed default screen."""
import copy
import json
from pathlib import Path
import sys
import time

import run_prior_real_science_screen as core

PARENT = core.OUT
OUT = core.HERE/'results/prior_real_science_nonthinking_raw'
PROTOCOL = core.REPO/'docs/prior-real-science-nonthinking-protocol.md'


def canary():
    assert not (OUT/'canary_started.json').exists()
    OUT.mkdir(parents=True, exist_ok=True)
    payload = {'model':'glm-flash','temperature':.6,'max_tokens':512,
        'thinking':{'type':'disabled'}, 'messages':[{'role':'user','content':
        'Return only bare Python code defining square(x) to return x*x. No explanation.'}]}
    core.write_json(OUT/'canary_started.json', {'payload':payload,'payload_sha256':core.hash_payload(payload),'started_at':time.time()})
    reply = core.request(payload)
    code = core.extract(reply.get('text',''))
    semantic_pass = False
    if code:
        # Compile and execute only the small arithmetic function in an isolated process.
        import subprocess, tempfile
        with tempfile.TemporaryDirectory(prefix='egab-mode-canary-') as directory:
            path = Path(directory)/'candidate.py'
            path.write_text(code+'\nassert square(-3)==9 and square(4)==16\n')
            try:
                proc = subprocess.run([sys.executable,str(path)],cwd=directory,
                    env={'PATH':'/usr/bin:/bin'},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=5)
                semantic_pass = proc.returncode==0
            except subprocess.TimeoutExpired:
                pass
    choice = ((reply.get('body') or {}).get('choices') or [{}])[0]
    message = choice.get('message') or {}
    reasoning = message.get('reasoning_content') or message.get('reasoning') or ''
    reasoning_tokens = (reply.get('usage',{}).get('completion_tokens_details') or {}).get('reasoning_tokens')
    passed = (reply.get('status')=='response' and reply.get('finish_reason')=='stop'
              and semantic_pass and reasoning_tokens==0 and not reasoning)
    result = {'payload_sha256':core.hash_payload(payload),'reply':reply,'code':code,
              'semantic_pass':semantic_pass,'reported_reasoning_tokens':reasoning_tokens,'gate_pass':passed}
    core.write_json(OUT/'canary_result.json',result)
    print(json.dumps({k:result[k] for k in ('semantic_pass','reported_reasoning_tokens','gate_pass')}))


def configure():
    core.OUT, core.ASSETS, core.PROTOCOL = OUT, OUT/'assets', PROTOCOL
    core.PARAMS = {**core.PARAMS,'thinking':{'type':'disabled'}}
    original = core.source_hashes
    def hashes():
        return {**original(),str(Path(__file__).resolve()):core.digest(Path(__file__)),
                str(OUT/'canary_result.json'):core.digest(OUT/'canary_result.json'),
                str(PARENT/'initial_manifest.json'):core.digest(PARENT/'initial_manifest.json'),
                str(PARENT/'completion_audit.json'):core.digest(PARENT/'completion_audit.json')}
    core.source_hashes = hashes


def prepare():
    assert not (OUT/'initial_manifest.json').exists()
    assert json.loads((OUT/'canary_result.json').read_text())['gate_pass']
    parent = json.loads((PARENT/'initial_manifest.json').read_text())
    for path,expected in parent['source_hashes'].items():
        assert core.digest(path)==expected, path
    core.ASSETS.mkdir(exist_ok=True)
    (OUT/'predictions').mkdir(exist_ok=True)
    for name in ('matbench_log_kvrh.json.gz','agent_data.json','evaluator_labels.json'):
        destination=core.ASSETS/name
        destination.write_bytes((PARENT/'assets'/name).read_bytes())
        assert core.digest(destination)==core.digest(PARENT/'assets'/name)
    (OUT/'preflight.json').write_bytes((PARENT/'preflight.json').read_bytes())
    for name in ('reference_geometric.npy','reference_domain.npy'):
        (OUT/'predictions'/name).write_bytes((PARENT/'predictions'/name).read_bytes())
    manifest=copy.deepcopy(parent)
    manifest['cells']=[core.make_cell(c['cell_id'],c['arm'],c['draw'],c['payload']['messages']) for c in parent['cells']]
    manifest.update({'source_hashes':core.source_hashes(),'frozen_at':time.time(),
        'parent_manifest_sha256':core.digest(PARENT/'initial_manifest.json'),'thinking':{'type':'disabled'},
        'canary_sha256':core.digest(OUT/'canary_result.json'),'reference_preflight_reused':True})
    core.write_json(OUT/'initial_manifest.json',manifest)
    print(json.dumps({'prepared':True,'scientific_calls_max':8,'canary_calls':1,'reference_preflight_reused':True}))


if __name__=='__main__':
    command=sys.argv[1]
    if command=='canary':
        canary()
    else:
        configure()
        if command=='prepare': prepare()
        elif command=='run': core.run()
        elif command=='analyze': core.analyze()
        else: raise ValueError(command)
