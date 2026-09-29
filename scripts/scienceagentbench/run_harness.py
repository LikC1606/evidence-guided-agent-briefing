"""Run the official ScienceAgentBench harness with image builds routed through a proxy.

Only ``docker build`` gets host networking and proxy build args (the default
bridge network downloads pip wheels at ~20 kB/s on this host). Evaluation
containers are created by the unmodified harness on the default network, so
programs under test never reach the local proxy.

Usage (from the ScienceAgentBench checkout):
  python /path/to/run_harness.py --benchmark_path benchmark ... (harness args)
"""

from __future__ import annotations

import os
import runpy
import sys

import docker.api.client

PROXY = os.environ.get("EGAB_BUILD_PROXY", "http://127.0.0.1:18080")
_original_build = docker.api.client.APIClient.build


def _build(self, *args, **kwargs):
    kwargs.setdefault("network_mode", "host")
    buildargs = dict(kwargs.get("buildargs") or {})
    for name in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"):
        buildargs.setdefault(name, PROXY)
    kwargs["buildargs"] = buildargs
    return _original_build(self, *args, **kwargs)


if __name__ == "__main__":
    import fcntl
    from pathlib import Path

    # The harness names per-task images and containers by instance id only
    # (sab.eval.x86_64.<id>), so two concurrent runs on the same task build and
    # score each other's program. Hold one lock per checkout for the whole run.
    lock_path = Path(os.getcwd()) / "_egab_build" / "harness.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock = lock_path.open("w")
    fcntl.flock(lock, fcntl.LOCK_EX)
    docker.api.client.APIClient.build = _build
    sys.path.insert(0, os.getcwd())
    sys.argv[0] = "evaluation.harness.run_evaluation"
    runpy.run_module("evaluation.harness.run_evaluation", run_name="__main__")
