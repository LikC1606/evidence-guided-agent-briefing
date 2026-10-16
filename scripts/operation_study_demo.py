"""A scripted FIRE-shaped host for engineering checks, never performance evidence."""
from __future__ import annotations

from dataclasses import dataclass
import json
import types

IDENTITY = {'host': 'egab-synthetic-fire-v1', 'model': 'scripted-v1',
            'search': 'fixture-v1', 'environment_id': 'fire-protocol-v1', 'synthetic': True}


@dataclass
class FinalAnswer:
    response: str
    answer: str


@dataclass
class SearchResult:
    query: str
    result: str


def _decision(atomic_claim, past_searches, model, diverse_prompt=False, tolerance=2):
    prompt = 'Synthetic verification: ' + atomic_claim + '\nKnowledge: ' + repr(past_searches)
    response, usage = model.generate(prompt)
    try:
        payload = json.loads(response)
    except ValueError:
        return None, None
    if 'final_answer' in payload:
        return FinalAnswer(response, payload['final_answer']), usage
    if 'search_query' in payload:
        query = payload['search_query']
        return SearchResult(query, call_search(search_query=query)), usage
    return None, None


def _final(atomic_fact, searches, model):
    response, usage = model.generate('Synthetic forced answer: ' + atomic_fact + repr(searches))
    payload = json.loads(response)
    return FinalAnswer(response, payload['final_answer']), usage


def _verify(atomic_claim, rater, max_steps=2, max_retries=1, diverse_prompt=False, tolerance=2):
    searches, total = [], {'input_tokens': 0, 'output_tokens': 0}
    for _ in range(max_steps):
        answer = None
        for _ in range(max_retries + 1):
            answer, usage = final_answer_or_next_search(atomic_claim=atomic_claim,
                past_searches=searches, model=rater, diverse_prompt=diverse_prompt, tolerance=tolerance)
            if usage:
                total = {key: total[key] + usage[key] for key in total}
            if answer is not None:
                break
        if isinstance(answer, FinalAnswer):
            return answer, {'google_searches': searches}, total
        if isinstance(answer, SearchResult):
            searches.append(answer)
        else:
            break
    answer, usage = must_get_final_answer(atomic_fact=atomic_claim, searches=searches, model=rater)
    if usage:
        total = {key: total[key] + usage[key] for key in total}
    return answer, {'google_searches': searches}, total


class ScriptedModel:
    def __init__(self):
        self.calls = 0

    def generate(self, prompt):
        self.calls += 1
        # Include a parse failure to verify all-call usage rather than native totals.
        response = ('invalid synthetic JSON' if self.calls == 1 else
                    json.dumps({'search_query': 'current synthetic entity primary records'})
                    if self.calls == 2 else json.dumps({'final_answer': 'True'}))
        return response, {'input_tokens': len(prompt.split()), 'output_tokens': len(response.split())}


def create_host(*, task, seed, out, config):
    core = types.ModuleType('synthetic_fire_study')
    core.__dict__.update(globals())
    core.final_answer_or_next_search = _decision
    core.must_get_final_answer = _final
    core.verify_atomic_claim = _verify
    return {'identity': dict(IDENTITY), 'core': core, 'model': ScriptedModel(),
            'search': lambda search_query: 'Synthetic current-entity record supports the claim.',
            'parse': json.loads, 'host_state': lambda: {'observations': {'needs_primary_lookup': True}}}
