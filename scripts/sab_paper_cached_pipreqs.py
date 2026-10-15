#!/usr/bin/env python3
"""Run native pipreqs with a success-only cache for its PyPI JSON lookups."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sys

# Match the native console entry point's search path; a script mounted at /
# must not make pipreqs recursively scan the entire container filesystem.
sys.path[0] = str(Path(sys.executable).parent)
import requests
from pipreqs import pipreqs

CACHE = Path('/pip-cache/pipreqs-json')
native_get = requests.get
native_local_packages = pipreqs.get_locally_installed_packages


def cached_local_packages(encoding='utf-8'):
    """Reuse only paths in the read-only controller; scan /work natively."""
    original_path = sys.path
    packages = []
    try:
        for directory in original_path:
            sys.path = [directory]
            if not Path(directory).is_relative_to(Path(sys.prefix)):
                packages.extend(native_local_packages(encoding))
                continue
            CACHE.mkdir(parents=True, exist_ok=True)
            key = hashlib.sha256(json.dumps([os.environ['EGAB_PIPREQS_CACHE_NAMESPACE'],
                                            directory, encoding]).encode()).hexdigest()
            path = CACHE / ('local-' + key + '.json')
            with path.with_suffix('.lock').open('a') as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                if not path.exists():
                    values = native_local_packages(encoding)
                    temporary = path.with_suffix('.tmp-' + str(os.getpid()))
                    temporary.write_text(json.dumps(values))
                    temporary.replace(path)
                packages.extend(json.loads(path.read_text()))
    finally:
        sys.path = original_path
    return packages


def cached_get(url, **kwargs):
    if not (url.startswith('https://pypi.python.org/pypi/') and url.endswith('/json')):
        return native_get(url, **kwargs)
    CACHE.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(url.encode()).hexdigest()
    path = CACHE / (key + '.json')
    with (CACHE / (key + '.lock')).open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if path.exists():
            response = requests.Response()
            response.status_code = 200
            response.url = url
            response._content = path.read_bytes()
            return response
        response = native_get(url, **kwargs)
        if response.status_code == 200:
            # Store the exact native response, never errors or partial transfers.
            info = json.loads(response.content)['info']
            if info.get('name') and info.get('version'):
                temporary = path.with_suffix('.tmp-' + str(os.getpid()))
                temporary.write_bytes(response.content)
                temporary.replace(path)
        return response


if __name__ == '__main__':
    requests.get = cached_get
    pipreqs.get_locally_installed_packages = cached_local_packages
    sys.argv[0] = str(Path(sys.executable).parent / 'pipreqs')
    raise SystemExit(pipreqs.main())
