"""Evidence adapter for v2: turn an unresolved early verdict into a search action."""
from __future__ import annotations

import json
from pathlib import Path

from fire_egab_adapter import EvidenceModel
import run_fire_pilot as pilot


class GatedEvidenceModel(EvidenceModel):
    """Keep v1 provenance checks while adding a common executable decision gate."""

    def __init__(self, folder, arm, brief, cards, history, proxy, parse):
        super().__init__(folder, arm, brief, cards, history, proxy, parse)
        self.phase = 'unset'
        self.claim = ''
        self.gate_events = 0
        self.fallback_queries = 0
        self.forced_final_calls = 0
        self.pending_gate_event = None

    def set_phase(self, phase, claim):
        self.phase, self.claim = phase, claim
        if phase == 'forced':
            self.forced_final_calls += 1

    def mark_search_executed(self, query, search_id):
        if self.pending_gate_event is None:
            return
        if self.pending_gate_event.get('query') != query:
            return
        path = Path(self.pending_gate_event['path'])
        event = json.loads(path.read_text())
        event['executed_search_id'] = search_id
        event['executed'] = True
        Path(path).write_text(json.dumps(event, ensure_ascii=False, indent=2) + '\n')
        self.pending_gate_event = None

    def render_prompt(self, prompt):
        rendered = super().render_prompt(prompt)
        if self.arm in ('prose', 'egab') and self.phase == 'decision':
            rendered += (
                '\n\nV2 DECISION GATE (required metadata for this non-final step): '
                'at the top level include evidence_sufficient as true or false and '
                'next_query as a single legal Google query string when evidence_sufficient is false '
                '(use null only when true). Keep exactly one original final_answer or search_query action. '
                'An early final requires at least one observed search and evidence sufficient either '
                'to support all material parts of the statement or explicitly refute a material part. '
                'Missing support alone is not refutation. It is unnecessary to settle every card: '
                'for example a supported statement need not have explicit counterevidence. '
                'If the verdict-relevant distinction remains unresolved, set evidence_sufficient '
                'to false and propose the most discriminating next_query. '
                'This metadata is an action-control report, not a request for a new verdict.')
        return rendered

    def _gate_final(self, response, payload):
        if self.arm not in ('prose', 'egab') or self.phase != 'decision':
            return response, None
        if not isinstance(payload, dict) or 'final_answer' not in payload:
            return response, None
        sufficient = bool(self.history) and payload.get('evidence_sufficient') is True
        if sufficient:
            return response, None
        query = payload.get('next_query')
        fallback = not isinstance(query, str) or not query.strip()
        query = query.strip() if isinstance(query, str) else ''
        if not query:
            # The original FIRE loop will execute this within its current step.
            # No extra model call or step is added when the metadata is absent.
            query = self.claim.strip()
        if not query:
            return response, {'blocked': True, 'reason': 'missing_claim_for_fallback'}
        self.gate_events += 1
        self.fallback_queries += int(fallback)
        event_path = self.folder / 'gate_events' / f'{self.index:03d}.json'
        event = {
            'phase': self.phase,
            'arm': self.arm,
            'raw_response': response,
            'parsed_payload': payload,
            'gate': 'blocked_early_final',
            'evidence_sufficient': payload.get('evidence_sufficient'),
            'reason': 'no_observed_search' if not self.history else 'sufficiency_not_true',
            'observed_search_ids': [s['search_id'] for s in self.history],
            'requested_query': payload.get('next_query'),
            'query': query,
            'fallback_query': fallback,
            'executed': False,
            'executed_search_id': None,
            'model_call': self.index,
        }
        event_path.parent.mkdir(parents=True, exist_ok=True)
        event_path.write_text(json.dumps(event, ensure_ascii=False, indent=2) + '\n')
        self.pending_gate_event = {'path': str(event_path), 'query': query}
        return json.dumps({'search_query': query}, ensure_ascii=False), {
            'gate_event': str(event_path.relative_to(self.folder)),
            'action_returned': 'search_query',
        }

    def generate(self, prompt):
        response, usage = super().generate(prompt)
        payload = self.parse(response)
        gated, audit = self._gate_final(response, payload)
        pilot.write(self.folder / 'action_events' / f'{self.index:03d}.json', {
            'phase': self.phase, 'raw_payload': payload,
            'returned_payload': self.parse(gated), 'gate': audit,
            'observed_search_ids': [s['search_id'] for s in self.history]})
        return gated, usage
