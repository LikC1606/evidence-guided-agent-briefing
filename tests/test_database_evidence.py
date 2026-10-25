import json

import pytest

from scripts.database_evidence import annotate_receipt, blocked_sql, normalize_sql


def query(sql, observation, stage='current'):
    return {'action': {'action': 'QUERY', 'content': sql}, 'observation': observation, 'stage': stage}


def annotate(sql, observation):
    return annotate_receipt({'action': 'QUERY', 'content': sql}, observation)


def schema(table='event_log', column='logged_at'):
    return query(f'PRAGMA table_info({table})', 'Query result (1/15 queries used):\n\n'
                 'cid | name | type | notnull | dflt_value | pk\n'
                 '----+------+------ +---------+------------+---\n'
                 f'0 | {column} | TEXT | 0 | NULL | 0')


def test_normalization_ignores_comments_case_whitespace_and_terminal_limit_only():
    assert normalize_sql('SELECT missing FROM event_log;') == normalize_sql(' select /* comment */ MISSING from event_log LIMIT 1; -- tail')
    assert normalize_sql('SELECT missing FROM event_log LIMIT 9 OFFSET 3') == normalize_sql('SELECT missing FROM event_log')
    assert normalize_sql("SELECT 'MixedCase' FROM event_log") != normalize_sql("SELECT 'mixedcase' FROM event_log")
    assert normalize_sql('SELECT missing FROM event_log WHERE id=1') != normalize_sql('SELECT missing FROM event_log WHERE id=2')
    assert normalize_sql('SELECT * FROM (SELECT missing FROM event_log LIMIT 1)') != normalize_sql('SELECT * FROM (SELECT missing FROM event_log LIMIT 2)')


@pytest.mark.parametrize('sql,error,kind,missing', [
    ('SELECT wrong FROM event_log', 'ERROR: no such column: wrong', 'missing_column', 'wrong'),
    ('SELECT * FROM absent_log', 'ERROR: no such table: absent_log', 'missing_table', 'absent_log'),
    ('SELECT 1; SELECT 2', 'ERROR: You can only execute one statement at a time.', 'multiple_statements', None),
    ('SELECT FROM', 'ERROR: near "FROM": syntax error', 'syntax', None),
])
def test_errors_are_explicitly_negative_and_do_not_infer_success(sql, error, kind, missing):
    result = annotate(sql, error)
    assert result['outcome'] == 'error'
    assert result['error_kind'] == kind
    assert result['missing_identifier'] == missing
    assert not result['schema']


def test_empty_pragma_does_not_establish_table_absence():
    result = annotate('PRAGMA table_info(unknown_object)', 'Query result:\n\n(no results)')
    assert result['outcome'] == 'empty'
    assert result['error_kind'] is None
    assert result['knowledge'] == []


@pytest.mark.parametrize('action,observation', [
    ({'action': 'ANSWER', 'content': 'SECRET_ANSWER'}, 'Question 1: CORRECT!\nYour answer: SECRET_ANSWER'),
    ({'action': 'QUERY', 'content': 'SELECT 1'}, 'Question 1: INCORRECT.\nYour answer: SECRET_ANSWER'),
])
def test_terminal_feedback_is_not_metadata(action, observation):
    result = annotate_receipt(action, observation)
    assert result['outcome'] == 'terminal'
    assert result['knowledge'] == []
    assert 'SECRET_ANSWER' not in json.dumps(result)


def test_pragma_retains_column_types_not_defaults_or_rows():
    result = annotate('PRAGMA table_info(event_log)', 'Query result:\n\n'
                      'cid | name | type | notnull | dflt_value | pk\n'
                      '----+------+-------+---------+------------+---\n'
                      "0 | logged_at | TEXT | 0 | 'SECRET_DEFAULT' | 0")
    assert result['schema']['columns'] == [{'name': 'logged_at', 'type': 'TEXT'}]
    assert 'SECRET_DEFAULT' not in json.dumps(result)


def test_catalog_table_presence_is_not_a_category_mapping():
    result = annotate("SELECT name FROM sqlite_master WHERE type='table'", 'Query result:\n\nname\n----\nevent_log\nuser_log')
    assert result['schema']['tables'] == ['event_log', 'user_log']
    assert result['schema']['complete']
    assert all(item['kind'] == 'table_list' for item in result['knowledge'])


def test_filtered_or_capped_catalog_does_not_claim_completeness():
    result = annotate("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE '%log%' LIMIT 2", 'Query result:\n\nname\n----\nevent_log')
    assert not result['schema']['complete']


@pytest.mark.parametrize('suffix', ["AND name='event_log'", "AND rootpage > 1", "AND tbl_name IN ('event_log')", 'GROUP BY type', 'LIMIT 1'])
@pytest.mark.parametrize('projection,body', [
    ('name', 'name\n----\nevent_log'),
    ('name, sql', 'name | sql\n-----+----\nevent_log | CREATE TABLE event_log(event_id INTEGER);'),
])
def test_every_extra_catalog_filter_or_group_is_partial(suffix, projection, body):
    result = annotate(f"SELECT {projection} FROM sqlite_master WHERE type='table' {suffix}", 'Query result:\n\n' + body)
    assert result['schema'] and not result['schema']['complete']
    assert all(not item['complete'] for item in result['knowledge'] if item['kind'] == 'table_list')


@pytest.mark.parametrize('sql', [
    'SELECT name FROM sqlite_master',
    "SELECT name FROM sqlite_master WHERE type='index'",
    "SELECT name FROM sqlite_master WHERE type='table' OR type='index'",
    "SELECT name FROM sqlite_master WHERE type='table'=false",
])
def test_catalog_objects_are_not_mislabeled_as_tables_without_a_table_filter(sql):
    assert annotate(sql, 'Query result:\n\nname\n----\nidx_log')['knowledge'] == []


def test_catalog_ddl_is_split_by_object_without_defaults_constraint_literals_or_solution_sql():
    result = annotate("SELECT name, sql FROM sqlite_master WHERE type='table' ORDER BY name", 'Query result:\n\nname | sql\n-----+----\n'
                      "event_log | CREATE TABLE event_log (id INTEGER PRIMARY KEY, logged_at TEXT DEFAULT 'SECRET_DEFAULT', score REAL CHECK(score > 7654321));\n"
                      'user_log | CREATE TABLE user_log (user_id TEXT, active INTEGER);')
    assert result['schema']['kind'] == 'catalog_schema'
    schemas = [item for item in result['knowledge'] if item['kind'] == 'table_schema']
    assert [item['table'] for item in schemas] == ['event_log', 'user_log']
    assert schemas[0]['columns'] == [{'name': 'id', 'type': 'INTEGER'}, {'name': 'logged_at', 'type': 'TEXT'}, {'name': 'score', 'type': 'REAL'}]
    stored = json.dumps({key: value for key, value in result.items() if key != 'normalized_sql'})
    assert 'SECRET_DEFAULT' not in stored and '7654321' not in stored


def test_schema_command_accepts_multiline_ddl_and_type_parameters():
    result = annotate('.schema', 'Query result:\n\nCREATE TABLE "event_log" (\n id INTEGER,\n note VARCHAR(40) DEFAULT \'SECRET_DEFAULT\',\n FOREIGN KEY(id) REFERENCES users(id)\n);\nCREATE TABLE flags (enabled BOOLEAN);')
    assert [item['table'] for item in result['knowledge'] if item['kind'] == 'table_schema'] == ['event_log', 'flags']
    assert result['knowledge'][0]['columns'] == [{'name': 'id', 'type': 'INTEGER'}, {'name': 'note', 'type': 'VARCHAR (40)'}]
    assert 'SECRET_DEFAULT' not in json.dumps(result)
    assert {'kind': 'declared_relation', 'relation_type': 'foreign_key', 'table': 'event_log',
            'columns': ['id'], 'referenced_table': 'users', 'referenced_columns': ['id']} in result['knowledge']


@pytest.mark.parametrize('sql,body,scope', [
    ('SELECT DISTINCT main_cat FROM inventory LIMIT 8', 'main_cat\n--------\nOffice Products\nMusical Instruments', 'unfiltered_distinct'),
    ('SELECT main_cat, COUNT(*) FROM inventory GROUP BY main_cat', 'main_cat | COUNT(*)\n---------+---------\nOffice Products | 7654321\nMusical Instruments | 1234567', 'unfiltered_group_by'),
])
def test_bounded_category_discovery_keeps_exact_labels_without_counts_or_dataset_identity(sql, body, scope):
    result = annotate(sql, 'Query result:\n\n' + body)
    assert result['knowledge'] == [{'kind': 'categorical_profile', 'table': 'inventory', 'column': 'main_cat',
                                    'values': ['Musical Instruments', 'Office Products'], 'complete': False,
                                    'null_observed': False, 'observed_label_count': 2,
                                    'retained_label_count': 2, 'omitted_label_count': 0,
                                    'observed_scope': scope}]
    safe = json.dumps(result['knowledge'])
    assert '7654321' not in safe and '1234567' not in safe
    assert 'dataset_identity' not in safe


@pytest.mark.parametrize('sql,body', [
    ("SELECT DISTINCT category FROM inventory WHERE category='SECRET_LABEL'", 'category\n--------\nSECRET_LABEL\nOther'),
    ('SELECT category, COUNT(*) FROM inventory GROUP BY category ORDER BY COUNT(*) DESC LIMIT 2', 'category | COUNT(*)\n---------+---------\nA | 100\nB | 80'),
    ('SELECT DISTINCT brand FROM inventory LIMIT 1', 'brand\n-----\nSECRET_BRAND_ANSWER'),
    ('SELECT DISTINCT item_id FROM inventory', 'item_id\n-------\nSECRET_ID_A\nSECRET_ID_B'),
    ('SELECT DISTINCT review_text FROM inventory', 'review_text\n-----------\nSECRET_FREE_TEXT_A\nSECRET_FREE_TEXT_B'),
    ('SELECT DISTINCT category FROM inventory', 'category\n--------\n1700000000000\n1700000001000'),
    ('SELECT DISTINCT category FROM inventory JOIN secondary USING(item_id)', 'category\n--------\nA\nB'),
])
def test_answer_like_filtered_ranked_numeric_or_free_text_values_never_become_memory(sql, body):
    assert annotate(sql, 'Query result:\n\n' + body)['knowledge'] == []


def test_explicit_pragma_primary_and_composite_foreign_keys_have_no_inferred_relation():
    primary = annotate('PRAGMA table_info(events)', 'Query result:\n\ncid | name | type | pk\n----+------+------ +---\n0 | tenant_id | INTEGER | 1\n1 | item_id | INTEGER | 2')
    assert primary['knowledge'][1] == {'kind': 'declared_relation', 'relation_type': 'primary_key', 'table': 'events', 'columns': ['tenant_id', 'item_id']}
    foreign = annotate('PRAGMA foreign_key_list(events)', 'Query result:\n\nid | seq | table | from | to | on_update | on_delete | match\n---+-----+-------+------+----+-----------+-----------+------\n0 | 0 | inventory | tenant_id | tenant_id | NO ACTION | NO ACTION | NONE\n0 | 1 | inventory | item_id | id | NO ACTION | NO ACTION | NONE')
    assert foreign['tables'] == ['events']
    assert foreign['knowledge'] == [{'kind': 'declared_relation', 'relation_type': 'foreign_key', 'table': 'events',
                                     'columns': ['tenant_id', 'item_id'], 'referenced_table': 'inventory',
                                     'referenced_columns': ['tenant_id', 'id']}]
    ambiguous = annotate('PRAGMA foreign_key_list(events)', 'Query result:\n\nid | seq | table | from | to\n---+-----+-------+------+----\n0 | 0 | inventory | item_id | NULL')
    assert ambiguous['knowledge'] == []
    assert annotate('SELECT item_id FROM events', 'Query result:\n\nitem_id\n-------\n1\n2')['knowledge'] == []


def test_catalog_declared_keys_drop_check_defaults_and_never_invent_missing_destination():
    result = annotate('.schema', "Query result:\n\nCREATE TABLE events (id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES inventory(id), owner INTEGER REFERENCES users, note TEXT DEFAULT 'SECRET_LITERAL', CONSTRAINT unique_pair FOREIGN KEY(id,item_id) REFERENCES pair(a,b));")
    relations = [item for item in result['knowledge'] if item['kind'] == 'declared_relation']
    assert [item['relation_type'] for item in relations] == ['primary_key', 'foreign_key', 'foreign_key']
    assert relations[-1]['columns'] == ['id', 'item_id'] and relations[-1]['referenced_columns'] == ['a', 'b']
    assert all(item.get('referenced_table') != 'users' for item in relations)
    assert 'SECRET_LITERAL' not in json.dumps(result['knowledge'])


def test_category_projection_rejects_extra_payload_columns_and_bounds_label_text():
    extra = annotate('SELECT DISTINCT category FROM inventory', 'Query result:\n\ncategory | hidden\n---------+-------\nOffice | SECRET_A\nMusic | SECRET_B')
    assert extra['knowledge'] == []
    many_long = ['category_' + str(i) + '_' + 'a' * 40 for i in range(8)]
    bounded = annotate('SELECT DISTINCT category FROM inventory', 'Query result:\n\ncategory\n--------\n' + '\n'.join(many_long))
    profile, = bounded['knowledge']
    assert sum(map(len, profile['values'])) <= 256
    assert profile['omitted_label_count'] > 0
    assert profile['complete'] is False


def test_inline_declared_primary_key_with_compound_type_is_recognized():
    result = annotate('.schema', 'Query result:\n\nCREATE TABLE inventory (code VARCHAR(40) NOT NULL PRIMARY KEY, title TEXT);')
    assert {'kind': 'declared_relation', 'relation_type': 'primary_key', 'table': 'inventory', 'columns': ['code']} in result['knowledge']


def test_sample_dates_establish_format_without_dates_or_epoch_inference():
    result = annotate('SELECT logged_at FROM event_log LIMIT 3', 'Query result:\n\nlogged_at\n---------\n2042-03-04\n2042-04-05\n2042-05-06')
    assert result['knowledge'] == [{'kind': 'value_format', 'table': 'event_log', 'column': 'logged_at', 'format': 'ISO 8601 calendar date (YYYY-MM-DD)'}]
    assert '2042-03-04' not in json.dumps(result)
    epoch = annotate('SELECT logged_at FROM event_log LIMIT 2', 'Query result:\n\nlogged_at\n---------\n1700000000000\n1700000001000')
    assert epoch['knowledge'] == []


def test_single_answer_row_and_aggregate_are_not_reusable_metadata():
    assert annotate('SELECT logged_at FROM event_log ORDER BY logged_at DESC LIMIT 1', 'Query result:\n\nlogged_at\n---------\n2042-03-04')['knowledge'] == []
    assert annotate('SELECT COUNT(*) FROM event_log', 'Query result:\n\nCOUNT(*)\n--------\n7654321')['knowledge'] == []


def test_guard_accepts_typed_memory_projection_and_blocks_known_missing_columns():
    failed = query('SELECT missing FROM event_log', 'ERROR: no such column: missing')
    typed = annotate_receipt(failed['action'], failed['observation'])
    typed.pop('normalized_sql')
    typed['stage'] = 'current'
    assert blocked_sql('SELECT missing FROM event_log LIMIT 1', [typed])
    assert blocked_sql('SELECT id FROM event_log WHERE missing IS NOT NULL', [typed])
    assert blocked_sql('SELECT id FROM user_log WHERE missing IS NOT NULL', [typed]) is None
    assert blocked_sql("SELECT 'missing' FROM event_log", [typed]) is None
    assert blocked_sql('PRAGMA table_info(event_log)', [typed]) is None


def test_guard_does_not_confuse_output_alias_with_missing_source_column():
    failed = query('SELECT missing FROM event_log', 'ERROR: no such column: missing')
    assert blocked_sql('SELECT 1 AS missing FROM event_log ORDER BY missing', [failed]) is None
    assert blocked_sql('SELECT 1 missing FROM event_log ORDER BY missing', [failed]) is None
    assert blocked_sql('SELECT DISTINCT 1 missing FROM event_log ORDER BY missing', [failed]) is None


@pytest.mark.parametrize('direction', ['FIRST', 'LAST'])
def test_nulls_order_modifier_is_not_a_missing_column_reference(direction):
    failed = query(f'SELECT {direction.lower()} FROM event_log', f'ERROR: no such column: {direction.lower()}')
    assert blocked_sql(f'SELECT event_id FROM event_log ORDER BY event_id NULLS {direction}', [failed]) is None
    assert blocked_sql(f'SELECT event_id FROM event_log WHERE {direction.lower()} IS NOT NULL', [failed])


def test_guard_leaves_quoted_literal_fallback_and_noncolumn_identifiers_to_sqlite():
    failed = query('SELECT missing FROM event_log', 'ERROR: no such column: missing')
    assert blocked_sql('SELECT "missing" FROM event_log', [failed]) is None
    assert blocked_sql('SELECT event_id FROM event_log INDEXED BY missing', [failed]) is None
    assert blocked_sql('SELECT event_id FROM event_log ORDER BY event_id COLLATE missing', [failed]) is None
    assert blocked_sql('SELECT sum(event_id) OVER missing FROM event_log WINDOW missing AS ()', [failed]) is None


def test_guard_does_not_confuse_cte_or_derived_scope_with_failed_table():
    failed = query('SELECT missing FROM event_log', 'ERROR: no such column: missing')
    assert blocked_sql('WITH event_log(missing) AS (SELECT 1) SELECT missing FROM event_log', [failed]) is None
    assert blocked_sql('SELECT missing FROM (SELECT 1 AS missing) event_log', [failed]) is None
    missing_table = query('SELECT * FROM temporary_log', 'ERROR: no such table: temporary_log')
    assert blocked_sql('WITH temporary_log AS (SELECT 1) SELECT * FROM temporary_log', [missing_table]) is None


def test_complex_scope_only_rejects_exact_failure_repeat():
    sql = 'WITH temporary_log AS (SELECT missing FROM event_log) SELECT * FROM temporary_log'
    failed = query(sql, 'ERROR: no such column: missing')
    assert blocked_sql(sql + ' LIMIT 1', [failed])
    assert blocked_sql('WITH temporary_log AS (SELECT id FROM event_log) SELECT * FROM temporary_log', [failed]) is None


def test_ambiguous_multitable_missing_column_is_not_globally_banned():
    failed = query('SELECT missing FROM event_log JOIN user_log ON event_log.id=user_log.id', 'ERROR: no such column: missing')
    assert blocked_sql('SELECT missing FROM event_log', [failed]) is None
    assert blocked_sql('SELECT missing FROM user_log', [failed]) is None


def test_stage_migration_and_fresh_schema_discharge_old_constraints():
    old = query('SELECT logged_at FROM event_log', 'ERROR: no such column: logged_at', stage='old')
    new = schema()
    new['stage'] = 'new'
    assert blocked_sql('SELECT logged_at FROM event_log', [old, new]) is None
    old['stage'] = 'current'
    new['stage'] = 'current'
    assert blocked_sql('SELECT logged_at FROM event_log', [old, new]) is None
    assert blocked_sql('SELECT logged_at FROM event_log', [new, old])


def test_fresh_catalog_ddl_also_discharges_missing_column_guard():
    failed = query('SELECT logged_at FROM event_log', 'ERROR: no such column: logged_at')
    fresh = query("SELECT name, sql FROM sqlite_master WHERE type='table'", 'Query result:\n\nname | sql\n-----+----\nevent_log | CREATE TABLE event_log(logged_at TEXT);')
    assert blocked_sql('SELECT logged_at FROM event_log', [failed, fresh]) is None


def test_guard_blocks_missing_table_use_but_allows_schema_discovery():
    failed = query('SELECT * FROM absent_log', 'ERROR: no such table: absent_log')
    assert blocked_sql('SELECT COUNT(*) FROM absent_log', [failed])
    assert blocked_sql("SELECT name FROM sqlite_master WHERE type='table'", [failed]) is None
    present = query('.tables', 'Query result:\n\nabsent_log\nevent_log')
    assert blocked_sql('SELECT * FROM absent_log', [failed, present]) is None


def test_unknown_observations_do_not_create_facts_or_execute_anything():
    assert annotate('SELECT 1', 'The operation completed successfully.')['outcome'] == 'unknown'
    assert annotate('DROP TABLE event_log', 'Some prose')['knowledge'] == []
