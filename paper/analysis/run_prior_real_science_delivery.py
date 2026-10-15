#!/usr/bin/env python3
"""Bounded delivery calibration followed by a fixed real-task cohort."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

import run_prior_real_science_screen as core

PARENT = core.OUT
SEMANTIC_PROTOCOL = core.PROTOCOL
OUT = core.HERE/'results/prior_real_science_delivery_raw'
PROTOCOL = core.REPO/'docs/prior-real-science-delivery-protocol.md'
FAILED_MODE = core.HERE/'results/prior_real_science_nonthinking_raw/canary_result.json'
OPTIONS = [('glm-flash', {'thinking':{'type':'disabled'},'enable_thinking':False,
                        'chat_template_kwargs':{'enable_thinking':False}}), ('deepseek-flash', {})]
CANARY_MESSAGE = 'Return only bare Python code defining square(x) to return x*x. No explanation.'


def short_request(payload):
    sys.path.insert(0,str(core.REPO/'scripts'))
    from egab_llm_client import _api_key, _slot
    began=time.monotonic()
    try:
        with _slot():
            request=urllib.request.Request(core.BASE_URL+'/chat/completions',data=json.dumps(payload).encode(),
                headers={'Authorization':'Bearer '+_api_key(),'Content-Type':'application/json'})
            with urllib.request.urlopen(request,timeout=60) as response:
                raw=response.read(2000001)
            if len(raw)>2000000:
                return {'status':'oversize_unknown','elapsed_s':time.monotonic()-began}
            body=json.loads(raw)
        choice=(body.get('choices') or [{}])[0]
        return {'status':'response','body':body,'text':(choice.get('message') or {}).get('content') or '',
                'finish_reason':choice.get('finish_reason'),'usage':body.get('usage') or {},'elapsed_s':time.monotonic()-began}
    except urllib.error.HTTPError as exc:
        return {'status':'http_error','http_status':exc.code,'error':exc.read(1000).decode(errors='replace'),
                'elapsed_s':time.monotonic()-began}
    except Exception as exc:
        return {'status':'transport_unknown','error_type':type(exc).__name__,'elapsed_s':time.monotonic()-began}


def calibrate():
    OUT.mkdir(parents=True,exist_ok=True)
    assert not (OUT/'calibration_started.jsonl').exists()
    core.write_json(OUT/'calibration_plan.json',{'options':OPTIONS,'protocol_sha256':core.digest(PROTOCOL),
        'runner_sha256':core.digest(Path(__file__)),'message':CANARY_MESSAGE,'max_calls':2})
    selected=None
    for index,(model,extra) in enumerate(OPTIONS):
        payload={'model':model,'temperature':.6,'max_tokens':512,**extra,
                 'messages':[{'role':'user','content':CANARY_MESSAGE}]}
        core.append(OUT/'calibration_started.jsonl',{'index':index,'payload':payload,
            'payload_sha256':core.hash_payload(payload),'started_at':time.time()})
        reply=short_request(payload)
        code=core.extract(reply.get('text',''))
        semantic_pass=False
        if code:
            with tempfile.TemporaryDirectory(prefix='egab-delivery-canary-') as folder:
                path=Path(folder)/'candidate.py'
                path.write_text(code+'\nassert square(-3)==9 and square(4)==16\n')
                try:
                    proc=subprocess.run([sys.executable,str(path)],cwd=folder,env={'PATH':os.defpath},
                        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=5)
                    semantic_pass=proc.returncode==0
                except subprocess.TimeoutExpired:
                    pass
        choice=((reply.get('body') or {}).get('choices') or [{}])[0]
        message=choice.get('message') or {}
        reasoning=message.get('reasoning_content') or message.get('reasoning') or ''
        tokens=(reply.get('usage',{}).get('completion_tokens_details') or {}).get('reasoning_tokens')
        passed=(reply.get('status')=='response' and reply.get('finish_reason')=='stop'
                and semantic_pass and not reasoning and tokens in (None,0))
        row={'index':index,'payload_sha256':core.hash_payload(payload),'reply':reply,'semantic_pass':semantic_pass,
             'reported_reasoning_tokens':tokens,'reasoning_chars':len(reasoning),'gate_pass':passed}
        core.append(OUT/'calibration_runs.jsonl',row)
        print(json.dumps({k:row[k] for k in ('index','semantic_pass','reported_reasoning_tokens','reasoning_chars','gate_pass')}),flush=True)
        if passed:
            selected={'model':model,'extra_parameters':extra}; break
    core.write_json(OUT/'calibration_result.json',{'selected':selected,'calls':len(core.records(OUT/'calibration_runs.jsonl'))})


def configure():
    core.OUT,core.ASSETS,core.PROTOCOL=OUT,OUT/'assets',PROTOCOL
    selected=json.loads((OUT/'calibration_result.json').read_text())['selected']
    assert selected is not None,'Registered delivery calibration failed.'
    core.PARAMS={**core.PARAMS,'model':selected['model'],**selected['extra_parameters']}
    original=core.source_hashes
    def hashes():
        return {**original(),str(Path(__file__).resolve()):core.digest(Path(__file__)),
            str(SEMANTIC_PROTOCOL):core.digest(SEMANTIC_PROTOCOL),str(FAILED_MODE):core.digest(FAILED_MODE),
            str(OUT/'calibration_plan.json'):core.digest(OUT/'calibration_plan.json'),
            str(OUT/'calibration_result.json'):core.digest(OUT/'calibration_result.json'),
            str(OUT/'calibration_runs.jsonl'):core.digest(OUT/'calibration_runs.jsonl'),
            str(PARENT/'initial_manifest.json'):core.digest(PARENT/'initial_manifest.json'),
            str(PARENT/'completion_audit.json'):core.digest(PARENT/'completion_audit.json')}
    core.source_hashes=hashes


def prepare():
    assert not (OUT/'initial_manifest.json').exists()
    parent=json.loads((PARENT/'initial_manifest.json').read_text())
    for path,expected in parent['source_hashes'].items(): assert core.digest(path)==expected,path
    core.ASSETS.mkdir(exist_ok=True); (OUT/'predictions').mkdir(exist_ok=True)
    for name in ('matbench_log_kvrh.json.gz','agent_data.json','evaluator_labels.json'):
        dst=core.ASSETS/name; dst.write_bytes((PARENT/'assets'/name).read_bytes())
        assert core.digest(dst)==core.digest(PARENT/'assets'/name)
    (OUT/'preflight.json').write_bytes((PARENT/'preflight.json').read_bytes())
    for name in ('reference_geometric.npy','reference_domain.npy'):
        (OUT/'predictions'/name).write_bytes((PARENT/'predictions'/name).read_bytes())
    manifest=copy.deepcopy(parent)
    manifest['cells']=[core.make_cell(c['cell_id'],c['arm'],c['draw'],c['payload']['messages']) for c in parent['cells']]
    manifest.update({'source_hashes':core.source_hashes(),'frozen_at':time.time(),
        'request_parameters':core.PARAMS,'reference_preflight_reused':True,
        'delivery_selection':json.loads((OUT/'calibration_result.json').read_text())['selected']})
    core.write_json(OUT/'initial_manifest.json',manifest)
    print(json.dumps({'prepared':True,'selected':manifest['delivery_selection'],'scientific_calls_max':8}))


if __name__=='__main__':
    command=sys.argv[1]
    if command=='calibrate': calibrate()
    else:
        configure()
        if command=='prepare': prepare()
        elif command=='run': core.run()
        elif command=='analyze': core.analyze()
        else: raise ValueError(command)
