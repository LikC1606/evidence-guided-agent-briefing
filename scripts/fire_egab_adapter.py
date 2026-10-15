"""A source-frozen EGAB prior and task-local evidence state for author FIRE."""
from __future__ import annotations

import copy
import json
import time

import run_fire_pilot as pilot


class ProviderUnavailable(BaseException):
    """Do not let FIRE's output retry loop hide exhausted transport failures."""


class EvidenceModel(pilot.RecordedModel):
    def __init__(self, folder, arm, brief, cards, history, proxy, parse):
        super().__init__(folder, 'deepseek', proxy)
        self.arm, self.brief, self.cards = arm, brief, cards
        self.history, self.parse = history, parse
        self.note = ''
        self.state = {c['card_id']: {'hypothesis': c['task_hypothesis'], 'status': 'unresolved',
                                   'evidence_refs': [], 'reason': '', 'next_test': ''} for c in cards}
        self.accepted_updates = self.rejected_updates = 0

    def render_prompt(self, prompt):
        if self.arm == 'fire':
            return prompt
        index = [{'search_id': s['search_id'], 'query': s['query']} for s in self.history]
        extra = '\n\nMETHOD PRIOR (advisory; all original actions remain legal):\n' + self.brief
        extra += '\nPUBLIC SEARCH INDEX (passages appear in KNOWLEDGE):\n' + json.dumps(index)
        if self.arm == 'prose':
            extra += '\nWORKING NOTE (your earlier unverified assessment):\n' + (self.note or 'None')
            extra += ('\nAlong with exactly one original final_answer or search_query, optionally include '
                      'a working_note string of at most 500 characters about evidence gaps and the next test. '
                      'Update it from the currently observed passages; distinguish support, contradiction, '
                      'and missing information. At mandatory finalization return final_answer.')
        else:
            extra += '\nTASK EVIDENCE STATE (your unverified assessments, not an external verdict):\n'
            extra += json.dumps(self.state, ensure_ascii=False)
            extra += ('\nAlong with exactly one original final_answer or search_query, include evidence_updates: '
                      'a list of {card_id, status, evidence_refs:[{search_id, quote}], reason, next_test}. '
                      'status is unresolved, supported, or contradicted relative to the displayed task hypothesis. '
                      'For a status change cite a verbatim passage from the observed search results. '
                      'No evidence or related keywords alone leave the hypothesis unresolved. '
                      'A quote reference checks provenance only; you must still assess its meaning and applicability. '
                      'For counterevidence, supported means an explicit incompatible fact was observed; '
                      'not finding support is insufficient. Reopen an earlier assessment when new evidence '
                      'undermines it. Prefer an affordable query that distinguishes an unresolved hypothesis '
                      'from its rival. Do not force every hypothesis to be supported before concluding False. '
                      'At mandatory finalization return final_answer and retain any uncertainty in the state.')
        return prompt + extra

    def update_state(self, payload):
        before = copy.deepcopy(self.state)
        accepted, rejected = [], []
        if not isinstance(payload, dict):
            return before, accepted, rejected
        if self.arm == 'prose':
            note = payload.get('working_note')
            if isinstance(note, str):
                self.note = note[:500]
            return before, accepted, rejected
        if self.arm != 'egab':
            return before, accepted, rejected
        proposals = payload.get('evidence_updates', [])
        if not isinstance(proposals, list):
            return before, accepted, [{'reason': 'updates_not_a_list'}]
        observed = {s['search_id']: s['knowledge'] for s in self.history}
        seen = set()
        for item in proposals[:7]:
            card_id = item.get('card_id') if isinstance(item, dict) else None
            status = item.get('status') if isinstance(item, dict) else None
            if card_id not in self.state or card_id in seen or status not in ('unresolved', 'supported', 'contradicted'):
                rejected.append({'card_id': card_id, 'reason': 'invalid_or_duplicate_update'})
                continue
            seen.add(card_id)
            refs = item.get('evidence_refs', [])
            valid = isinstance(refs, list) and bool(refs) and all(
                isinstance(ref, dict) and ref.get('search_id') in observed and
                isinstance(ref.get('quote'), str) and len(ref['quote'].strip()) >= 16 and
                ref['quote'] in observed[ref['search_id']] for ref in refs)
            changed = status != self.state[card_id]['status']
            if (status != 'unresolved' or changed or refs) and not valid:
                rejected.append({'card_id': card_id, 'reason': 'missing_or_unobserved_exact_quote'})
                continue
            self.state[card_id] = {'hypothesis': self.state[card_id]['hypothesis'], 'status': status,
                'evidence_refs': refs[:3], 'reason': str(item.get('reason', ''))[:300],
                'next_test': str(item.get('next_test', ''))[:240]}
            accepted.append({'card_id': card_id, 'changed': changed})
        self.accepted_updates += sum(item['changed'] for item in accepted)
        self.rejected_updates += len(rejected)
        return before, accepted, rejected

    def generate(self, prompt):
        from openai import APIConnectionError
        rendered = self.render_prompt(prompt)
        for attempt in range(3):
            try:
                response, usage = super().generate(rendered)
                break
            except Exception as exc:
                status = getattr(exc, 'status_code', None)
                transient = isinstance(exc, APIConnectionError) or status in (408, 429, 500, 502, 503, 504)
                if not transient and status is None:
                    raise
                folder = self.folder / 'calls' / f'{self.index:03d}'
                path = folder / 'error.json'
                if path.exists():
                    pilot.write(folder / 'attempt_errors' / f'{time.time_ns()}.json', json.loads(path.read_text()))
                if not transient or attempt == 2:
                    raise ProviderUnavailable(type(exc).__name__) from None
                self.index -= 1
                time.sleep(2 ** (attempt + 1))
        payload = self.parse(response)
        before, accepted, rejected = self.update_state(payload)
        if self.arm != 'fire':
            pilot.write(self.folder / 'state_events' / f'{self.index:03d}.json', {
                'assessment_origin': 'agent_self_report', 'quote_check_is_semantic_verification': False,
                'observed_search_ids': [s['search_id'] for s in self.history],
                'before': before if self.arm == 'egab' else None,
                'proposed': payload.get('evidence_updates') if isinstance(payload, dict) else None,
                'accepted': accepted, 'rejected': rejected,
                'after': self.state if self.arm == 'egab' else None,
                'working_note': self.note if self.arm == 'prose' else None})
        return response, usage
