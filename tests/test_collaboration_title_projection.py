"""Actor citation slots must preserve the helper's explicit title-only view."""

from copy import deepcopy
import json

import pytest

from scripts.collaboration_evidence import (
    EVIDENCE_SLOT, evidence_context, evidence_slot, prepare_delivery, receipt_marker,
)


@pytest.fixture
def title_view():
    return {
        'evidence_id': 'O1', 'source': 'main_observation', 'stage': 'before',
        'status': 'current', 'outcome': 'success', 'semantically_verified': False,
        'truncated': True,
        'projection': {
            'kind': 'product_title_sample', 'table': 'inventory', 'displayed_rows': 2,
            'original_columns': 3,
            'scope': 'All displayed title cells only; other columns, SQL and schema are omitted.',
        },
        'excerpt': json.dumps([
            {'row': 1, 'titles': ['Pencil']}, {'row': 2, 'titles': ['Stapler']},
        ]),
    }


@pytest.fixture
def original_receipt():
    return {
        'evidence_id': 'Q0:O1', 'stage': 'before', 'outcome': 'success',
        'action': {'action': 'QUERY', 'content': 'SELECT ttl,main_cat,prc FROM inventory LIMIT 2;'},
        'observation': 'UNSHOWN_CATEGORY_AND_PRICE_BODY',
    }


def slot_body(text):
    return json.loads(text.removeprefix(EVIDENCE_SLOT))


@pytest.mark.parametrize('fallback', [(), ('O1',)])
def test_title_field_projection_stays_exact_without_a_full_receipt_pointer(
        title_view, original_receipt, fallback):
    before = deepcopy(title_view)
    projected = slot_body(evidence_slot({'O1': title_view}, [original_receipt], fallback))
    assert projected == {'O1': before}
    assert 'body_in' not in projected['O1']
    assert 'UNSHOWN_CATEGORY_AND_PRICE_BODY' not in json.dumps(projected)
    assert title_view == before


def test_delivery_and_actor_slot_share_the_visible_title_projection(title_view, original_receipt):
    registered = {'O1': {**original_receipt, 'evidence_id': 'O1', 'source': 'main_observation'}}
    before = deepcopy(registered)
    delivered = prepare_delivery('reply-1', 'The titles support an office-products hypothesis.',
                                 ['O1'], {'O1': title_view}, registered, 12000)
    source, = delivered['delivered_evidence']
    assert source == title_view
    assert slot_body(evidence_slot({'O1': source}, [original_receipt])) == {'O1': title_view}
    assert registered == before


@pytest.mark.parametrize('include_trimmed_receipt', [False, True])
def test_missing_or_trimmed_original_never_reopens_omitted_fields(
        title_view, original_receipt, include_trimmed_receipt):
    messages = [{'role': 'system', 'content': 'Actor task.'}, {'role': 'user', 'content': ''}]
    if include_trimmed_receipt:
        messages.extend([
            {'role': 'assistant', 'content': 'Inspect original sample.'},
            {'role': 'user', 'content': 'UNSHOWN_CATEGORY_AND_PRICE_BODY' + 'x' * 10000
             + receipt_marker('O1', original_receipt['evidence_id'])},
        ])
    messages.extend([
        {'role': 'assistant', 'content': 'Inspect next observation.'},
        {'role': 'user', 'content': 'Recent observation.'},
    ])
    before = deepcopy(messages)
    context, omitted, fallback = evidence_context(
        messages, 2, 2000, {'O1': title_view}, [original_receipt], 1)
    assert slot_body(context[1]['content']) == {'O1': title_view}
    assert 'UNSHOWN_CATEGORY_AND_PRICE_BODY' not in json.dumps(context)
    assert fallback == []
    assert omitted == (2 if include_trimmed_receipt else 0)
    assert messages == before


def test_complete_current_receipt_keeps_original_visible_and_fallback_behavior(original_receipt):
    complete = {**deepcopy(original_receipt), 'evidence_id': 'O1', 'source': 'main_observation'}
    marker = receipt_marker('O1', original_receipt['evidence_id'])
    messages = [
        {'role': 'system', 'content': 'Actor task.'}, {'role': 'user', 'content': ''},
        {'role': 'assistant', 'content': 'Inspect sample.'},
        {'role': 'user', 'content': original_receipt['observation'] + marker},
    ]
    context, omitted, fallback = evidence_context(messages, 2, 2000, {'O1': complete},
                                                 [original_receipt], 1)
    assert slot_body(context[1]['content'])['O1']['body_in'] == marker
    assert original_receipt['observation'] in context[-1]['content']
    assert omitted == 0 and fallback == []
    context, _, fallback = evidence_context(messages[:2], 2, 2000, {'O1': complete},
                                            [original_receipt], 1)
    assert fallback == ['O1']
    assert slot_body(context[1]['content'])['O1']['observation'] == original_receipt['observation']
