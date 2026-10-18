#!/usr/bin/env python3
"""Fixed normal-mode DeepSeek cohort, with unchanged data and semantic runner."""
import copy
import json
from pathlib import Path
import sys
import time

import run_prior_real_science_screen as core

PARENT, SEMANTIC_PROTOCOL = core.OUT, core.PROTOCOL
OUT = core.HERE/'results/prior_real_science_deepseek_raw'
PROTOCOL = core.REPO/'docs/prior-real-science-deepseek-protocol.md'
CALIBRATION = core.HERE/'results/prior_real_science_delivery_raw'
FAILED_MODE = core.HERE/'results/prior_real_science_nonthinking_raw/canary_result.json'


def configure():
    core.OUT,core.ASSETS,core.PROTOCOL = OUT,OUT/'assets',PROTOCOL
    core.PARAMS = {'model':'deepseek-flash','temperature':.6,'max_tokens':8192}
    original = core.source_hashes
    def hashes():
        paths=[Path(__file__).resolve(),SEMANTIC_PROTOCOL,FAILED_MODE,
               CALIBRATION/'calibration_plan.json',CALIBRATION/'calibration_result.json',CALIBRATION/'calibration_runs.jsonl',
               PARENT/'initial_manifest.json',PARENT/'completion_audit.json']
        return {**original(),**{str(p):core.digest(p) for p in paths}}
    core.source_hashes = hashes


def prepare():
    OUT.mkdir(parents=True,exist_ok=True)
    assert not (OUT/'initial_manifest.json').exists()
    checks=core.records(CALIBRATION/'calibration_runs.jsonl')
    assert any(r['index']==1 and r['semantic_pass'] and r['reply']['finish_reason']=='stop' for r in checks)
    parent=json.loads((PARENT/'initial_manifest.json').read_text())
    for path,expected in parent['source_hashes'].items(): assert core.digest(path)==expected,path
    core.ASSETS.mkdir(exist_ok=True); (OUT/'predictions').mkdir(exist_ok=True)
    for name in ('matbench_log_kvrh.json.gz','agent_data.json','evaluator_labels.json'):
        destination=core.ASSETS/name
        destination.write_bytes((PARENT/'assets'/name).read_bytes())
        assert core.digest(destination)==core.digest(PARENT/'assets'/name)
    (OUT/'preflight.json').write_bytes((PARENT/'preflight.json').read_bytes())
    for name in ('reference_geometric.npy','reference_domain.npy'):
        (OUT/'predictions'/name).write_bytes((PARENT/'predictions'/name).read_bytes())
    manifest=copy.deepcopy(parent)
    manifest['cells']=[core.make_cell(c['cell_id'],c['arm'],c['draw'],c['payload']['messages']) for c in parent['cells']]
    manifest.update({'source_hashes':core.source_hashes(),'frozen_at':time.time(),'request_parameters':core.PARAMS,
        'reference_preflight_reused':True,'delivery_selection':'Normal-mode DeepSeek Flash; not a passed zero-reasoning gate.'})
    core.write_json(OUT/'initial_manifest.json',manifest)
    print(json.dumps({'prepared':True,'model':'deepseek-flash','scientific_calls_max':8}),flush=True)


if __name__=='__main__':
    configure()
    command=sys.argv[1]
    if command=='prepare': prepare()
    elif command=='run': core.run()
    elif command=='analyze': core.analyze()
    else: raise ValueError(command)
