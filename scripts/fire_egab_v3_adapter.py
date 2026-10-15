"""Opt-in development repairs. Keep the author's loop and all frozen experiments."""
from __future__ import annotations

import copy
import json
import re

from fire_egab_adapter import EvidenceModel
from fire_egab_repairs import calibrated_final_prompt
import run_fire_pilot as pilot


class RepairedEvidenceModel(EvidenceModel):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.phase, self.claim = 'unset', ''
        self.epoch = len(self.history)
        self.gate_events = self.fallback_queries = self.forced_final_calls = 0
        self.pending_gate_event = None
        self.action_repairs = 0
        for state in self.state.values():
            state.update(assessed_searches=-1, stale=True)

    def set_phase(self, phase, claim):
        self.phase, self.claim = phase, claim
        self.forced_final_calls += int(phase == 'forced')

    def sync_evidence(self):
        epoch = len(self.history)
        if epoch != self.epoch:
            for state in self.state.values():
                state['stale'] = True
            self.epoch = epoch

    def mark_search_executed(self, query, search_id):
        self.sync_evidence()

    def current_view(self):
        self.sync_evidence()
        return {key: ({'status': 'stale', 'assessed_searches': state['assessed_searches']}
                      if state['stale'] else {
                          'status': state['status'], 'assessed_searches': state['assessed_searches'],
                          'reason': state['reason'], 'evidence_refs': state['evidence_refs']})
                for key, state in self.state.items()}

    def active_card(self):
        view = self.current_view()
        candidates = [card for card in self.cards
                      if view[card['card_id']]['status'] in ('stale', 'unresolved')]
        return next((card for card in candidates
                     if self.state[card['card_id']]['status'] == 'unresolved'),
                    candidates[0] if candidates else None)

    def render_prompt(self, prompt):
        if self.phase == 'forced':
            # Exactly the selected frozen-evidence prompt; no old memory or method prior.
            return calibrated_final_prompt(prompt)
        if self.arm == 'fire':
            return prompt
        view = self.current_view()
        card = self.active_card()
        extra = ('\n\nSEARCH CONTROL: The original five-step budget and similarity stopping apply. '
                 'Search only for a specific missing fact or competing interpretation. '
                 'A paraphrase, extra quotation marks, or an exact repeat of an earlier query '
                 'does not establish a new information target. An unresolved check does not '
                 'require another search. Return exactly one original final_answer or search_query; '
                 'omit the other key, including null values. Missing support is not refutation.\n')
        extra += 'OBSERVED SEARCHES: ' + json.dumps([
            {'search_id': s['search_id'], 'query': s['query']} for s in self.history])
        extra += '\nEvidence epoch: ' + str(self.epoch)
        if card is not None:
            extra += ('\nONE ADVISORY CHECK (transfer unverified; does not veto an answer): '
                      + card['claim'] + ' Test: ' + card['test'])
            extra += '\nCurrent check: ' + json.dumps({card['card_id']: view[card['card_id']]})
            extra += ('\nOptionally include evidence_updates with at most one '
                      '{card_id, status, evidence_refs:[{search_id, quote}], reason, assessed_searches}. '
                      'assessed_searches must equal the displayed evidence epoch. '
                      'status is unresolved, supported, or contradicted relative to this hypothesis: '
                      + card['task_hypothesis'] + ' Cite a verbatim observed passage for a resolved '
                      'status. A stale assessment must be reconsidered using current KNOWLEDGE. '
                      'These are self-reports; matching a quote checks provenance, not meaning.')
        return prompt + extra

    def update_state(self, payload):
        self.sync_evidence()
        before = copy.deepcopy(self.state)
        if not isinstance(payload, dict):
            return before, [], []
        proposals = payload.get('evidence_updates', [])
        if not isinstance(proposals, list):
            self.rejected_updates += 1
            return before, [], [{'reason': 'updates_not_a_list'}]
        valid, rejected = [], []
        for item in proposals[:1]:
            if not isinstance(item, dict) or item.get('assessed_searches') != self.epoch:
                rejected.append({'reason': 'wrong_or_missing_evidence_epoch'})
            elif self.history and re.search(
                    r'\bno\s+(?:\w+\s+){0,4}knowledge\s+(?:\w+\s+){0,5}(?:provided|supplied)\b',
                    str(item.get('reason', '')), re.I):
                rejected.append({'reason': 'denies_observed_knowledge'})
            else:
                valid.append(item)
        _, accepted, quote_rejections = super().update_state({'evidence_updates': valid})
        for item in accepted:
            self.state[item['card_id']].update(assessed_searches=self.epoch, stale=False)
        self.rejected_updates += len(rejected)
        return before, accepted, rejected + quote_rejections

    def normalize_action(self, payload):
        """Never invent a query or use an unverified sufficiency flag to veto an action."""
        if not isinstance(payload, dict):
            return {}
        verdict = payload.get('final_answer')
        query = payload.get('search_query')
        has_final = isinstance(verdict, str) and verdict in ('True', 'False')
        has_query = isinstance(query, str) and bool(query.strip())
        if self.phase == 'forced':
            return {'final_answer': verdict} if has_final and not has_query else {}
        if has_final == has_query:
            return {}  # Preserve the author's bounded output retry for ambiguous/missing actions.
        return {'final_answer': verdict} if has_final else {'search_query': query.strip()}

    def generate(self, prompt):
        response, usage = super().generate(prompt)
        payload = self.parse(response)
        if self.arm == 'fire':
            pilot.write(self.folder / 'action_events' / f'{self.index:03d}.json', {
                'phase': self.phase, 'raw_payload': payload, 'returned_payload': payload,
                'evidence_epoch': self.epoch, 'action_repaired': False, 'gate': None})
            return response, usage
        action = self.normalize_action(payload)
        repaired = isinstance(payload, dict) and (
            ('final_answer' in payload and 'final_answer' not in action)
            or ('search_query' in payload and 'search_query' not in action))
        self.action_repairs += int(repaired)
        pilot.write(self.folder / 'action_events' / f'{self.index:03d}.json', {
            'phase': self.phase, 'raw_payload': payload, 'returned_payload': action,
            'evidence_epoch': self.epoch, 'action_repaired': repaired, 'gate': None})
        return json.dumps(action, ensure_ascii=False), usage
