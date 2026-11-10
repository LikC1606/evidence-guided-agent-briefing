"""Conservative, source-bound trigger evaluation for a small memory prototype.

Conditions express applicability hypotheses, never factual correctness. Unknown
conditions retain the original advisory; this module restricts no agent action.
"""
from __future__ import annotations

import hashlib


def item_sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def evaluate(node, observations):
    """Strong Kleene logic. Missing observations are unknown, never false."""
    if isinstance(node, str):
        value = observations.get(node)
        if value is not None and type(value) is not bool:
            raise ValueError('observations must be boolean or unknown')
        return value
    if not isinstance(node, dict) or len(node) != 1:
        raise ValueError('invalid condition')
    operator, children = next(iter(node.items()))
    if operator == 'not':
        value = evaluate(children, observations)
        return None if value is None else not value
    if operator not in ('all', 'any') or not isinstance(children, list) or not children:
        raise ValueError('invalid condition operator or operands')
    values = [evaluate(child, observations) for child in children]
    if operator == 'all':
        return False if False in values else (None if None in values else True)
    return True if True in values else (None if None in values else False)


def select_memory(memory_items, cards, observations):
    """Drop only a source-matched item with a deterministically false trigger."""
    decisions, kept = [], []
    for index, text in enumerate(memory_items, 1):
        matches = [c for c in cards if c.get('item_sha256') == item_sha(text)]
        state, reason = None, 'uncompiled_or_ambiguous_source'
        if len(matches) == 1:
            try:
                state = evaluate(matches[0]['condition'], observations)
                reason = 'condition_evaluated'
            except (KeyError, ValueError, TypeError, RecursionError):
                reason = 'invalid_condition_or_observation'
        status = 'unknown' if state is None else ('true' if state else 'false')
        decisions.append({'item_index': index, 'trigger': status,
                          'keep': state is not False, 'reason': reason})
        if state is not False:
            kept.append(text)
    return {'decisions': decisions, 'brief': '\n\n'.join(kept)}


def observe_request(request):
    """Extract only the role and literal KNOWLEDGE availability from saved FIRE.

    No evidence relevance, sufficiency, truth, domain, or action count is inferred.
    Unexpected/ambiguous prompt structures yield no usable observations.
    """
    messages = request.get('messages', [])
    if (not isinstance(messages, list) or len(messages) != 2
            or any(not isinstance(m, dict) for m in messages)
            or messages[0].get('role') != 'system'
            or messages[1].get('role') != 'user'
            or messages[0].get('content') != 'You are a fact-checking agent responsible for verifying the accuracy of claims.'):
        return {}
    prompt = messages[1].get('content')
    knowledge_marker, claim_marker = '\nKNOWLEDGE:\n', '\n\nSTATEMENT:\n'
    if (not isinstance(prompt, str) or prompt.count(knowledge_marker) != 1
            or prompt.count(claim_marker) != 1):
        return {}
    prefix, claim = prompt.split(claim_marker)
    if knowledge_marker not in prefix or not claim.strip():
        return {}
    knowledge = prefix.split(knowledge_marker)[1].strip()
    return {'agent_claim_verification': True,
            'knowledge_empty': None if not knowledge else knowledge == 'N/A'}
