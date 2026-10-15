"""Transport-only recovery of the frozen question-targeting experiment."""
import os
from pathlib import Path
import sys
import time
from urllib.request import build_opener, ProxyHandler

import run_fire_question_targeting as exp


def main():
    exp.prepare()  # Frozen experiment code and inputs must still match.
    if '--relay' in sys.argv:
        # Direct HTTPS works with the system interpreter trust store; preserve
        # the upstream URL, key, query and request body.
        exp.build_opener = lambda *args: build_opener(ProxyHandler({}))
        return exp.main()
    import requests
    original = exp.search

    def search(folder, query, url, manifest):
        for attempt in range(3):
            try:
                return original(folder, query, url, manifest)
            except requests.RequestException as exc:
                status = exc.response.status_code if exc.response is not None else None
                exp.pilot.write(folder / 'transport_attempts' / f'{time.time_ns()}.json',
                                {'type': type(exc).__name__, 'status': status, 'attempt': attempt + 1})
                if status not in (None, 408, 429, 500, 502, 503, 504) or attempt == 2:
                    raise
                time.sleep(2 ** attempt)
    exp.search = search
    exp.pilot.write(exp.ROOT / 'recovery-runtime.json', {
        'recovery_script_sha256': exp.pilot.sha(Path(__file__)),
        'manifest_sha256': exp.pilot.sha(exp.ROOT / 'manifest.json'),
        'slurm_job_id': os.environ.get('SLURM_JOB_ID'),
        'change': 'Direct Serper relay egress and at most three transport attempts with identical queries; no model rerolls or experiment edits.'})
    exp.main()


if __name__ == '__main__':
    main()
