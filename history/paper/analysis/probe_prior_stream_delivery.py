"""One synthetic-data free-program check of scientific-length SSE delivery."""

import json
from pathlib import Path
import time

import numpy as np

import prior_stream_transport as transport
import run_prior_eeg_agent_calibration as core


OUT = core.eeg.REPO / 'paper/analysis/results/prior_stream_delivery_probe_raw'
PROTOCOL = core.eeg.REPO / 'docs/prior-stream-delivery-protocol.md'


def main():
    assert not OUT.exists(), 'No duplicate stream probe requests.'
    OUT.mkdir()
    for name in ['assets', 'programs', 'predictions']:
        (OUT / name).mkdir()
    rng = np.random.default_rng(611105)
    data = {name: rng.normal(size=shape) for name, shape in {
        'train_source': (384, 4, 17, 100), 'train_target': (384, 4, 17, 100),
        'validation_source': (128, 4, 17, 100), 'validation_target': (128, 4, 17, 100),
        'calibration_source': (24, 80, 17, 100), 'calibration_target': (24, 80, 17, 100)}.items()}
    query = rng.normal(size=(24, 80, 17, 100))
    for r, subset in core.subsets(query).items():
        data['query_' + r] = subset
    asset = OUT / 'assets' / 'synthetic_agent.npz'
    np.savez_compressed(asset, **data)
    system = core.SYSTEM + ' Import only numpy, scipy, sklearn, threadpoolctl, math or warnings. No os.'
    context = core.CONTEXT + ('\nImport only numpy, scipy, sklearn, threadpoolctl, math or warnings. '
        'No os or environment modification; the runner sets thread limits. '
        'This is a synthetic execution check, not real EEG or a scientific utility result. '
        'No optional source material. Return the full program.')
    payload = {'model': 'deepseek-flash', 'temperature': .6, 'max_tokens': 32768,
               'stream': True, 'stream_options': {'include_usage': True},
               'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': context}]}
    sources = [Path(__file__), Path(transport.__file__), Path(core.__file__), PROTOCOL]
    core.eeg.write_json(OUT / 'manifest.json', {'frozen_at': time.time(), 'payload': payload,
        'payload_sha256': core.llm.hash_payload(payload), 'asset_sha256': core.eeg.sha(asset),
        'source_hashes': {str(p.resolve()): core.eeg.sha(p) for p in sources}, 'synthetic_seed': 611105, 'max_calls': 1})
    core.eeg.write_json(OUT / 'started.json', {'started_at': time.time(), 'payload_sha256': core.llm.hash_payload(payload)})
    reply = transport.request(payload)
    core.eeg.write_json(OUT / 'response.json', reply)
    code = core.llm.extract(reply.get('text', '')) if reply.get('terminal_done') and reply.get('finish_reason') == 'stop' else None
    core.OUT = OUT
    if code:
        (OUT / 'programs' / 'synthetic.py').write_text(code)
    execution = core.evaluate(code, 'synthetic', 'synthetic')
    events = reply['stream_events']
    result = {'requests': 1, 'scientific_calls': 0, 'status': reply['status'],
        'finish_reason': reply['finish_reason'], 'terminal_done': reply['terminal_done'],
        'event_count': len(events), 'first_event_seconds': events[0]['at_seconds'] if events else None,
        'elapsed_seconds': reply['elapsed_seconds'], 'usage': reply['usage'] or None,
        'execution_valid': execution['execution_valid'], 'execution': execution,
        'sustained_over_120_seconds': bool(reply['terminal_done'] and reply['elapsed_seconds'] > 120),
        'response_sha256': core.eeg.sha(OUT / 'response.json'), 'manifest_sha256': core.eeg.sha(OUT / 'manifest.json'),
        'interpretation': 'Single synthetic execution/transport observation, not scientific quality or prior efficacy.'}
    core.eeg.write_json(OUT / 'analysis.json', result)
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    main()
