"""Stream-enabled operational-record EEG cohort on a new subject pair."""

import hashlib
import json
from pathlib import Path

import prior_stream_transport as stream
import run_prior_eeg_operational_transfer as op


REPO = op.REPO
OUT = REPO / 'paper/analysis/results/prior_eeg_stream_transfer_raw'
PROTOCOL = REPO / 'docs/prior-eeg-stream-transfer-protocol.md'
SUBJECTS = {
    '09': {'file_id': '62f6bfe60beb5f05efb0a877', 'size': 1071469818,
           'sha256': '7c5a67083e5c5b73f2d2ede03d7e76f082f6d61ae4f74ec08783ce5841b0604b'},
    '10': {'file_id': '62f6bfe52331f10c51b0ec10', 'size': 1071595380,
           'sha256': '6cd7111bbd8d62d29b05abe0533fa6bca8f634ef85ce9c19ae8ab0a853681094'},
}


def source_hashes():
    paths = [Path(__file__).resolve(), PROTOCOL, Path(op.__file__), Path(stream.__file__),
             Path(op.core.__file__), Path(op.delivery.__file__), Path(op.core.llm.__file__),
             REPO / 'scripts/egab_llm_client.py', op.CHECK / 'analysis.json']
    return {str(p): op.core.eeg.sha(p) for p in paths}


def request(payload):
    return stream.request(payload)


def main():
    op.OUT = OUT
    op.PROTOCOL = PROTOCOL
    op.SUBJECTS = SUBJECTS
    op.DIRECTIONS = ('09_to_10', '10_to_09')
    op.source_hashes = source_hashes
    op.configure()
    op.core.llm.request = request
    op.core.PARAMS = {'model': 'deepseek-flash', 'temperature': .6, 'max_tokens': 32768,
                      'stream': True, 'stream_options': {'include_usage': True}}
    command = __import__('sys').argv[1]
    if command == 'acquire':
        op.acquire()
    elif command == 'prepare':
        acquisition = json.loads((OUT / 'acquisition_manifest.json').read_text())
        if acquisition['source_hashes'] != source_hashes():
            changed = [p for p, h in acquisition['source_hashes'].items() if op.core.eeg.sha(Path(p)) != h]
            assert changed == [str(Path(__file__).resolve())]
            assert not any((OUT / 'assets').iterdir())
            revision = OUT / 'acquisition_implementation_revision.json'
            assert not revision.exists()
            op.core.eeg.write_json(revision, {'recorded_at': __import__('time').time(),
                'source_hashes': source_hashes(), 'original_manifest_sha256': op.core.eeg.sha(OUT / 'acquisition_manifest.json'),
                'reason': 'Synchronize wrapper direction names with registered Sub09/Sub10 before any numerical extraction.'})
        op.prepare()
    elif command == 'references':
        op.references()
    elif command == 'run':
        op.run()
    elif command == 'analyze':
        op.analyze()
    else:
        raise ValueError(command)


if __name__ == '__main__':
    main()
