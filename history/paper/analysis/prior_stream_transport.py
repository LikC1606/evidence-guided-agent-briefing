"""Single-attempt, bounded SSE transport with complete event/timing retention."""

import json
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request


REPO = Path(__file__).resolve().parents[2]
MAX_BYTES = 2 * 1024**2


def request(payload):
    sys.path.insert(0, str(REPO / 'scripts'))
    from egab_llm_client import _api_key, _slot
    began = time.monotonic()
    events, content, reasoning, usage = [], [], [], {}
    response_id = response_model = finish_reason = None
    byte_count, done = 0, False
    status = 'stream_incomplete_unknown'
    error = None
    data_lines = []
    wire = dict(payload, stream=True, stream_options={'include_usage': True})
    try:
        with _slot():
            req = urllib.request.Request('http://47.114.62.223/v1/chat/completions',
                data=json.dumps(wire).encode(), headers={'Authorization': 'Bearer ' + _api_key(),
                    'Content-Type': 'application/json', 'Accept': 'text/event-stream'})
            with urllib.request.urlopen(req, timeout=480) as response:
                while not done:
                    raw = response.readline(65537)
                    byte_count += len(raw)
                    assert len(raw) <= 65536 and byte_count <= MAX_BYTES, 'Stream size limit'
                    if not raw:
                        break
                    line = raw.decode('utf-8').rstrip('\r\n')
                    if line:
                        if line.startswith(':'):
                            continue
                        field, _, value = line.partition(':')
                        if field == 'data':
                            data_lines.append(value[1:] if value.startswith(' ') else value)
                        continue
                    if not data_lines:
                        continue
                    data = '\n'.join(data_lines)
                    data_lines.clear()
                    if data == '[DONE]':
                        done = True
                        events.append({'at_seconds': time.monotonic() - began, 'terminal': '[DONE]'})
                        break
                    event = json.loads(data)
                    assert isinstance(event, dict)
                    events.append({'at_seconds': time.monotonic() - began, 'body': event})
                    response_id = event.get('id') or response_id
                    response_model = event.get('model') or response_model
                    if event.get('usage'):
                        usage = event['usage']
                    for choice in event.get('choices') or []:
                        assert choice.get('index', 0) == 0, 'Unexpected multiple choices'
                        delta = choice.get('delta') or {}
                        chunk = delta.get('content') or ''
                        thought = delta.get('reasoning_content') or delta.get('reasoning') or ''
                        assert isinstance(chunk, str) and isinstance(thought, str)
                        content.append(chunk)
                        reasoning.append(thought)
                        finish_reason = choice.get('finish_reason') or finish_reason
            if done:
                status = 'response'
    except urllib.error.HTTPError as exc:
        status = 'http_error'
        error = {'http_status': exc.code, 'detail': exc.read(700).decode(errors='replace')}
    except Exception as exc:
        status = 'transport_unknown' if not isinstance(exc, (AssertionError, ValueError)) else 'stream_parse_or_size_failure'
        error = {'error_type': type(exc).__name__, 'detail': str(exc)[:500]}
    message = {'role': 'assistant', 'content': ''.join(content), 'reasoning_content': ''.join(reasoning)}
    body = {'id': response_id, 'model': response_model, 'choices': [{'index': 0, 'message': message,
            'finish_reason': finish_reason}], 'usage': usage}
    return {'status': status, 'body': body, 'text': message['content'], 'finish_reason': finish_reason,
            'usage': usage, 'elapsed_seconds': time.monotonic() - began, 'stream_events': events,
            'response_bytes': byte_count, 'terminal_done': done, 'error': error}
