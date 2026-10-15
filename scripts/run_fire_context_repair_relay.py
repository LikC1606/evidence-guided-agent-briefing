"""Restricted transport relay for the frozen context diagnostic on node 022."""
import argparse
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import signal
import socket

import run_fire_context_repair as experiment

READY = experiment.ROOT / 'relay.json'


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def forward(self):
        allowed = {socket.gethostbyname('nv-h100-022'), socket.gethostbyname('login01')}
        endpoint = self.path.removeprefix('http://47.114.62.223')
        valid = (self.command, endpoint) in {('GET', '/v1/models'), ('POST', '/v1/chat/completions')}
        if self.client_address[0] not in allowed or not valid:
            self.send_error(403)
            return
        length = int(self.headers.get('Content-Length', 0))
        if not 0 <= length <= 2000000:
            self.send_error(413)
            return
        payload = self.rfile.read(length) if length else None
        headers = {key: self.headers[key] for key in ('Authorization', 'Content-Type', 'Accept') if key in self.headers}
        connection = http.client.HTTPConnection('47.114.62.223', timeout=150)
        try:
            connection.request(self.command, endpoint, body=payload, headers=headers)
            response = connection.getresponse()
            body = response.read(2000001)
            if len(body) > 2000000:
                raise ValueError('Oversized provider response')
            self.send_response(response.status)
            self.send_header('Content-Type', response.getheader('Content-Type', 'application/json'))
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (OSError, ValueError, http.client.HTTPException):
            self.send_error(502)
        finally:
            connection.close()

    do_GET = do_POST = forward


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--serve', action='store_true')
    args = parser.parse_args()
    if args.serve:
        assert socket.gethostname().split('.')[0] == 'login01'
        server = ThreadingHTTPServer((socket.gethostbyname('login01'), 0), Handler)
        experiment.pilot.write(READY, {'url': f'http://{server.server_address[0]}:{server.server_address[1]}',
                                      'pid': os.getpid(), 'upstream': experiment.pilot.BASE})
        signal.alarm(7200)
        server.serve_forever()
        return
    manifest = experiment.prepare()
    relay = experiment.read(READY)
    runtime = {'manifest_sha256': experiment.pilot.sha(experiment.ROOT / 'manifest.json'),
               'transport_wrapper_sha256': experiment.pilot.sha(Path(__file__)),
               'proxy': relay['url'], 'upstream': experiment.pilot.BASE,
               'host': socket.gethostname(), 'slurm_job_id': os.environ.get('SLURM_JOB_ID'),
               'change': 'Route existing requests via login01; catch a saved output parse failure as invalid_output without regenerating. Model, request body and frozen prompts unchanged.'}
    experiment.pilot.write(experiment.ROOT / 'transport-runtime.json', runtime)
    original = experiment.gate.call
    def call(folder, text, proxy):
        try:
            return original(folder, text, relay['url'])
        except experiment.gate.ModelOutputFailure:
            response = experiment.read(folder / 'calls/001/response.json')
            return None, response.get('usage') or {}
    experiment.gate.call = call
    experiment.main()


if __name__ == '__main__':
    main()
