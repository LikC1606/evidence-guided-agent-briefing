"""Lossless public table presentation across helper history and delivery."""

from copy import deepcopy
import json
import os
from pathlib import Path

import pytest

from egab import CollaborationConfig, EGAB
from scripts.collaboration_evidence import prepare_delivery, present_source
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import reply


TASK = 'Inspect public records without assuming their business meaning.'
QUERY = 'SELECT label, body FROM entries LIMIT 50;'


def encoded(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def native_table(columns, rows, *, prefix='Query result:\n\n', suffix=''):
    # The public producer measures Python string lengths and pads every cell,
    # including the final cell, with ASCII spaces.
    widths = [max(len(column), *(len(row[index]) for row in rows))
              for index, column in enumerate(columns)]
    return prefix + '\n'.join([
        ' | '.join(value.ljust(width) for value, width in zip(columns, widths)),
        '-+-'.join('-' * width for width in widths),
        *(' | '.join(value.ljust(width) for value, width in zip(row, widths)) for row in rows),
    ]) + suffix


def restore_public_text(table):
    assert table['encoding'] == 'sqlite_fixed_width_v1'
    widths = table['column_widths']
    lines = [table['header'], *table['rows']]
    padded = [' | '.join(value + ' ' * (width - len(value))
                         for value, width in zip(row, widths)) for row in lines]
    padded.insert(1, '-+-'.join('-' * width for width in widths))
    return table['prefix'] + '\n'.join(padded) + table['suffix']


@pytest.fixture
def table_source():
    rows = [['long row', '宽' * 900],
            *[[f'  row {index}  ', f'  值{index} | pipe  '] for index in range(1, 50)]]
    return {
        'evidence_id': 'O1', 'source': 'main_observation',
        'stage': 'before', 'status': 'current', 'outcome': 'success',
        'semantically_verified': False,
        'action': {'action': 'QUERY', 'content': QUERY},
        'observation': native_table([' label ', 'body'], rows),
    }


def test_padding_presentation_round_trips_unicode_spaces_and_literal_pipes(table_source):
    before = deepcopy(table_source)
    public = present_source(table_source)
    table = public['observation']
    assert isinstance(table, dict)
    assert restore_public_text(table) == table_source['observation']
    assert table['header'] == [' label', 'body']
    assert table['rows'][1] == ['  row 1', '  值1 | pipe']
    assert 'not original SQL value whitespace' in table['reconstruction']
    assert len(encoded(public)) < len(encoded(table_source))
    assert {key: value for key, value in public.items() if key != 'observation'} == {
        key: value for key, value in before.items() if key != 'observation'}
    assert table_source == before and present_source(public) == public


@pytest.mark.parametrize('prefix,suffix', [
    ('Query result:\n', ''),
    ('Query result (2/15 queries used, 13 remaining):\n\n', '\n'),
    ('Query result:\n\n', '\n... (showing first 50 rows)'),
    ('Query result:\n\n', '\n... (showing first 50 rows)\n\n'),
])
def test_native_envelope_and_row_cap_footer_are_preserved_exactly(table_source, prefix, suffix):
    rows = [['x' * 900, '1'], *[[f'value {index}', '0'] for index in range(1, 50)]]
    table_source['observation'] = native_table(['text', 'verified'], rows, prefix=prefix, suffix=suffix)
    table = present_source(table_source)['observation']
    assert table['prefix'] == prefix and table['suffix'] == suffix
    assert len(table['rows']) == 50
    assert restore_public_text(table) == table_source['observation']


def test_footer_like_last_value_in_a_single_column_remains_data(table_source):
    rows = [['x' * 900], *[[str(index)] for index in range(1, 49)], ['... (showing first 50 rows)']]
    table_source['observation'] = native_table(['body'], rows)
    table = present_source(table_source)['observation']
    assert len(table['rows']) == 50 and table['rows'][-1] == ['... (showing first 50 rows)']
    assert table['suffix'] == '' and restore_public_text(table) == table_source['observation']


@pytest.mark.parametrize('change', [
    'generic_action', 'answer_action', 'object_observation', 'non_table', 'no_envelope',
    'different_separator', 'ragged_row', 'bad_cell_boundary', 'multiline_value', 'truncated',
])
def test_generic_non_table_unknown_and_truncated_sources_stay_original(table_source, change):
    if change == 'generic_action':
        table_source['action'] = 'inspect public information'
    elif change == 'answer_action':
        table_source['action']['action'] = 'ANSWER'
    elif change == 'object_observation':
        table_source['observation'] = {'content': table_source['observation']}
    elif change == 'non_table':
        table_source['observation'] = 'Query result:\n\nERROR: no such column: body'
    elif change == 'no_envelope':
        table_source['observation'] = table_source['observation'].removeprefix('Query result:\n\n')
    elif change == 'different_separator':
        table_source['observation'] = table_source['observation'].replace('-+-', '+', 1)
    elif change == 'ragged_row':
        table_source['observation'] = table_source['observation'].rstrip(' ')
    elif change == 'bad_cell_boundary':
        table_source['observation'] = table_source['observation'].replace(' | ', ' / ', 1)
    elif change == 'multiline_value':
        table_source['observation'] = table_source['observation'].replace('宽宽', '宽\n宽', 1)
    elif change == 'truncated':
        table_source.update(truncated=True, excerpt='Only this public excerpt was shown.')
    before = deepcopy(table_source)
    assert present_source(table_source) == before
    assert table_source == before


def test_small_native_tables_keep_the_smaller_original_representation(table_source):
    table_source['observation'] = native_table(['n'], [['1']])
    assert present_source(table_source) == table_source


def test_delivery_encodes_only_visible_complete_bodies_without_restoring_excerpts(table_source):
    visible = {'O1': {'evidence_id': 'O1', 'source': 'main_observation',
                      'truncated': True, 'excerpt': 'A bounded public table excerpt.'}}
    registered = {'O1': table_source}
    before = deepcopy(registered)
    result = prepare_delivery('reply-1', 'This excerpt remains incomplete.', ['O1'], visible, registered, 12000)
    assert result['delivered_evidence'] == [visible['O1']]
    assert '宽' not in encoded(result)
    assert registered == before


def replay_complete_receipts(receipts, *, cited_id, outputs=None):
    seen = []

    def validator(arguments, **context):
        seen.append(deepcopy(context['sources']))

    model = Model(*(outputs or [reply('The cited public sample remains available.', [cited_id])]))
    session = EGAB(model, response_validator=validator,
                   config=CollaborationConfig(max_history_chars=24000, max_delivery_chars=12000)).start(
        TASK, environment_id='clbench-database')
    with session:
        for receipt in receipts:
            session.observe(action=receipt['action'], observation=receipt['observation'])
        result = session.chat('Review the actual public observation.')
    return result, session, model, seen


def test_history_helper_delivery_and_validator_use_one_lossless_presentation(table_source):
    original = table_source['observation']
    assert len(encoded(table_source)) > 24000
    result, session, model, seen = replay_complete_receipts([table_source], cited_id='O1')
    assert result.status == 'ok' and result.cost['model_calls'] == 1
    assert len(encoded(result.to_dict())) <= 12000
    table = result.delivered_evidence[0]['observation']
    assert restore_public_text(table) == original
    text = '\n'.join(message['content'] for message in model.requests[0]['messages'])
    assert encoded(table) in text and 'INCOMPLETE RECEIPT EXCERPT' not in text
    assert seen[0]['O1']['observation'] == original
    assert session._visible_sources['O1']['observation'] == original
    assert session.source_registry['O1']['observation'] == original
    assert session.public_receipts[0]['observation'] == original
    assert session.history[0]['observation'] == original


def test_existing_repeat_validator_still_receives_the_complete_original(table_source):
    alternative = QUERY.replace('LIMIT 50', 'LIMIT 51')
    result, session, model, seen = replay_complete_receipts(
        [table_source], cited_id='O1', outputs=[reply('Suggested query: ' + QUERY, ['O1']),
                                               reply('Suggested query: ' + alternative, ['O1'])])
    assert result.status == 'ok' and result.cost['model_calls'] == 2
    assert alternative in result.message and session.observation_count == 1
    assert 'already visible at O1' in encoded(model.requests[1])
    assert seen[0]['O1']['observation'] == table_source['observation']
    assert restore_public_text(result.delivered_evidence[0]['observation']) == table_source['observation']


def test_oversized_incomplete_presented_history_stays_an_excerpt(table_source):
    # Non-padding content still exceeds the history budget. Presentation must
    # neither hide this omission nor restore it from the original registry.
    rows = [[str(index), f'UNSEEN_SUFFIX_{index}:' + str(index) * 900] for index in range(50)]
    table_source['observation'] = native_table(['id', 'body'], rows)
    model = Model(reply('Only the visible excerpt can support this reply.', ['O1']))
    with EGAB(model, config=CollaborationConfig(max_history_chars=3000)).start(
            TASK, environment_id='clbench-database') as session:
        session.observe(action=table_source['action'], observation=table_source['observation'])
        result = session.chat('Review the visible excerpt.')
    assert result.status == 'ok'
    delivered, = result.delivered_evidence
    assert delivered['truncated'] is True and 'observation' not in delivered
    assert 'UNSEEN_SUFFIX_49' not in encoded(result.to_dict())
    assert 'UNSEEN_SUFFIX_49' in session.source_registry['O1']['observation']


@pytest.mark.skipif(not os.environ.get('EGAB_PUBLIC_TABLE_REPLAY'),
                    reason='Set EGAB_PUBLIC_TABLE_REPLAY to a sanitized public episode for local replay.')
def test_safe_q06_o2_round_trip_and_12k_delivery():
    # Read only the public_episode projection, never the native raw trajectory
    # or terminal/answer fields. The fixture path is supplied explicitly.
    episode = json.loads(Path(os.environ['EGAB_PUBLIC_TABLE_REPLAY']).read_text())
    receipts = [{key: receipt[key] for key in ('action', 'observation')}
                for receipt in episode['receipts'][:2]]
    original = receipts[1]['observation']
    assert len(original) == 27192
    result, session, _, seen = replay_complete_receipts(receipts, cited_id='O2')
    assert result.status == 'ok' and result.cost['model_calls'] == 1
    assert len(encoded(result.to_dict())) <= 12000
    assert restore_public_text(result.delivered_evidence[0]['observation']) == original
    assert seen[0]['O2']['observation'] == session.source_registry['O2']['observation'] == original
