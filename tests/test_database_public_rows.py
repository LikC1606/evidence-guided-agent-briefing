"""Public result parsing preserves the columns rendered by the SQLite runtime."""

import pytest

from scripts.database_evidence import _rows, annotate_receipt


def runtime_result(columns, rows, *, truncated=False):
    """Match database_exploration.task._format_results on synthetic values."""
    values = [[('NULL' if value is None else str(value)
                .replace('\r\n', ' ').replace('\n', ' ').replace('\r', ' ').replace('\t', ' '))
               for value in row] for row in rows]
    widths = [max(len(column), *(len(row[index]) for row in values))
              for index, column in enumerate(columns)]
    result = '\n'.join([
        ' | '.join(column.ljust(width) for column, width in zip(columns, widths)),
        '-+-'.join('-' * width for width in widths),
        *(' | '.join(value.ljust(width) for value, width in zip(row, widths)) for row in values),
    ])
    if truncated:
        result += '\n... (showing first 50 rows)'
    return 'Query result (1/15 queries used, 14 remaining):\n\n' + result


@pytest.mark.parametrize('columns,values,expected', [
    (['ttl', 'main_cat', 'price'],
     [('Panel | diffuser', 'Instruments', 12.5), ('Cable', 'Audio | Video', None), ('', '', 'a | b')],
     [['Panel | diffuser', 'Instruments', '12.5'], ['Cable', 'Audio | Video', 'NULL'], ['', '', 'a | b']]),
    (['ttl', 'kind'], [(' | leading', 'trailing | '), ('管乐 | brass', '乐器')],
     [['| leading', 'trailing |'], ['管乐 | brass', '乐器']]),
    (['title | subtitle', 'kind'], [('x | y', 'Music')], [['x | y', 'Music']]),
    (['ttl'], [('Panel | diffuser',)], [['Panel | diffuser']]),
    (['ttl', 'body'], [('A\tB', 'line one\r\nline two | suffix')],
     [['A B', 'line one line two | suffix']]),
])
def test_runtime_column_widths_preserve_embedded_pipes(columns, values, expected):
    assert _rows(runtime_result(columns, values)) == (columns, expected)


def test_truncated_runtime_table_keeps_all_fifty_rows_and_their_columns():
    values = [(f'Title {index} | extra', 1_600_000_000_000 + index) for index in range(50)]
    header, rows = _rows(runtime_result(['ttl', 'ts'], values, truncated=True))
    assert header == ['ttl', 'ts']
    assert rows == [[title, str(ts)] for title, ts in values]


@pytest.mark.parametrize('preceding_rows', [0, 49])
def test_single_column_value_resembling_footer_is_still_data(preceding_rows):
    values = [(f'row {index}',) for index in range(preceding_rows)]
    values.append(('... (showing first 50 rows)',))
    assert _rows(runtime_result(['ttl'], values)) == (['ttl'], [[row[0]] for row in values])


def test_real_footer_after_a_footer_like_fiftieth_value_preserves_the_value():
    values = [(f'row {index}',) for index in range(49)]
    values.append(('... (showing first 50 rows)',))
    assert _rows(runtime_result(['ttl'], values, truncated=True)) == (
        ['ttl'], [[row[0]] for row in values])


@pytest.mark.parametrize('observation', [
    'ttl | kind\n----+----------\nPanel | diffuser | Music',
    'ttl  | kind \n-----+------\nPanel | diffuser | Music',
    'ttl | kind\n----+-----\nPanel | Music\n... (showing first 50 rows)',
])
def test_ambiguous_or_incomplete_multicolumn_tables_are_not_reassigned(observation):
    assert _rows(observation) == ([], [])


def test_legacy_unpadded_public_tables_remain_supported():
    observation = 'Query result:\n\nttl | kind\n----+----\nPanel | Instrument\nCable | Audio'
    assert _rows(observation) == (['ttl', 'kind'], [['Panel', 'Instrument'], ['Cable', 'Audio']])


def test_damaged_rows_do_not_turn_an_embedded_header_pipe_into_an_extra_column():
    observation = runtime_result(['title | subtitle', 'kind'], [('Panel', 'Music')])
    lines = observation.splitlines()
    lines[-1] = 'Panel | detail | Music'
    assert _rows('\n'.join(lines)) == ([], [])


def test_recovered_product_sample_becomes_a_probe_without_inventing_identity():
    action = {'action': 'QUERY', 'content': 'SELECT ttl, main_cat, price FROM products LIMIT 5'}
    observation = runtime_result(['ttl', 'main_cat', 'price'], [
        ('Acoustic | diffuser', 'Music', 12.5), ('USB | adapter', 'Computers', None),
    ])
    result = annotate_receipt(action, observation)
    probe, = result['knowledge']
    assert probe['kind'] == 'public_probe' and probe['purpose'] == 'row_sample'
    assert probe['columns'] == ['ttl', 'main_cat', 'price']
    assert not {'dataset', 'unit', 'encoding'} & probe.keys()


def test_footer_does_not_turn_a_capped_catalog_into_a_complete_inventory():
    values = [(f'table_{index}',) for index in range(50)]
    result = annotate_receipt(
        {'action': 'QUERY', 'content': "SELECT name FROM sqlite_master WHERE type='table'"},
        runtime_result(['name'], values, truncated=True),
    )
    lists = [item for item in result['knowledge'] if item['kind'] == 'table_list']
    assert [name for item in lists for name in item['tables']] == [row[0] for row in values]
    assert lists and all(item['complete'] is False for item in lists)
