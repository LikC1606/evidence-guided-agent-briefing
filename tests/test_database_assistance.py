from decimal import Decimal
import pytest

from scripts.database_assistance import (advice_problem, calculate, pointless_catalog_query,
                                         public_tools, unsupported_mapping, contradicted_schema_claim)


def test_calculator_decimal_rounding_zero_denominator_and_no_eval():
    assert calculate({'expression': '3756/7949*100', 'decimal_places': 1})['rounded'] == '47.3'
    assert calculate({'expression': '0.1+0.2'})['value'] == '0.3'
    assert calculate({'expression': '-(4-6)/2'})['value'] == '1'
    for expression in ('0/0', '__import__("os")', '2**900', 'x+1', 'True+1', '1e100'):
        with pytest.raises((ValueError, SyntaxError)):
            calculate({'expression': expression})


def test_evidence_tool_exposes_only_public_sources_and_no_terminal():
    receipts = [{'action': {'action': 'QUERY', 'content': 'SELECT 1'}, 'observation': 'public',
                 'outcome': 'success', 'private_evaluator': 'never'},
                {'instance_complete': True, 'outcome': 'terminal', 'observation': 'secret'}]
    reader = public_tools(receipts, {})[1]
    assert reader.execute({'evidence_id': 'O1'})['source']['observation'] == 'public'
    assert 'private_evaluator' not in reader.execute({'evidence_id': 'O1'})['source']
    with pytest.raises(ValueError): reader.execute({'evidence_id': 'O2'})


def test_empty_catalog_must_broaden_but_or_and_data_queries_remain_allowed():
    old = "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE '%sound%'"
    receipts = [{'outcome': 'empty', 'action': {'content': old}}]
    assert pointless_catalog_query(old, receipts)
    assert pointless_catalog_query(old + " AND name LIKE '%items%'", receipts)
    assert pointless_catalog_query(old.replace('SELECT name', 'SELECT name, sql'), receipts)
    assert not pointless_catalog_query(old + " OR name LIKE '%items%'", receipts)
    assert not pointless_catalog_query(old.replace("type='table'", "type='view'"), receipts)
    assert not pointless_catalog_query("SELECT name FROM sqlite_master WHERE type='table'", receipts)
    assert not pointless_catalog_query("SELECT COUNT(*) FROM sounds WHERE name LIKE '%sound%'", receipts)


def test_advice_checks_only_complete_public_catalog_and_simple_schema():
    catalog = {'outcome': 'success', 'schema': {'kind': 'table_list', 'tables': ['inventory'], 'complete': True}}
    assert advice_problem('SELECT COUNT(*) FROM invented', [catalog])
    assert not advice_problem('SELECT COUNT(*) FROM invented', [{**catalog, 'schema': {**catalog['schema'], 'complete': False}}])
    assert advice_problem('SELECT COUNT(*) FROM invented UNION ALL SELECT COUNT(*) FROM inventory', [catalog])
    assert advice_problem("SELECT COUNT(*) AS n FROM invented WHERE category = 'music'", [catalog])
    assert advice_problem("SELECT COUNT(*) AS n FROM inventory WHERE category = 'music'", [catalog]) is None
    assert advice_problem("SELECT ROUND((SELECT COUNT(*) FROM invented) / (SELECT COUNT(*) FROM inventory), 2) AS ratio", [catalog])
    assert not advice_problem('WITH counts AS (SELECT COUNT(*) FROM invented) SELECT * FROM counts', [catalog])
    assert not advice_problem('SELECT * FROM inventory JOIN invented ON inventory.id=invented.id', [catalog])
    schema = {'outcome': 'success', 'schema': {'kind': 'table_schema', 'table': 'inventory', 'complete': True,
                                            'columns': [{'name': 'price', 'type': 'REAL'}]}}
    assert advice_problem('SELECT AVG(made_up) FROM inventory', [schema])
    assert not advice_problem('SELECT AVG(price) FROM inventory', [schema])
    assert not advice_problem('WITH x AS (SELECT price FROM inventory) SELECT AVG(price) FROM x', [catalog, schema])


def test_schema_is_not_category_mapping_and_observed_profile_is_scoped():
    schema = {'schema': {'kind': 'table_schema', 'table': 'inventory', 'columns': []}}
    text = "'inventory' is likely the table for musical instruments."
    assert unsupported_mapping(text, [schema])
    profile = {'knowledge': [{'kind': 'categorical_profile', 'table': 'inventory', 'column': 'category',
                              'values': ['Musical Instruments']}]}
    assert unsupported_mapping(text, [schema, profile])
    assert not unsupported_mapping("'inventory' contains observed category Musical Instruments.", [schema, profile])
    assert unsupported_mapping("'inventory' contains Electronics and Musical Instruments.", [schema, profile])
    assert not unsupported_mapping('Find the table for musical instruments.', [schema])


def test_identity_assertion_with_inserted_schema_clause_cannot_bypass_check():
    message = ("Since 'items_g1' schema was successfully retrieved and it likely contains the electronics dataset, "
               "start by querying this table.")
    assert unsupported_mapping(message, [])
    assert unsupported_mapping('The "inventory" table corresponds to office products.', [])
    assert not unsupported_mapping("'inventory' is an unverified hypothesis for electronics; inspect its categories.", [])


@pytest.mark.parametrize('message', [
    "What observation is missing to confirm the 'items_g1' table contains electronics products and meets the specified conditions?",
    "Run the following query to verify if the 'inventory' table contains electronics products and meets the specified conditions.",
    "Verify that 'inventory' contains electronics products before using it.",
    "Check whether 'inventory' corresponds to office products.",
    "If 'inventory' contains musical instruments, inspect its category labels.",
    "Assuming 'inventory' contains electronics, first test the assumption against category values.",
    "'inventory' may contain electronics; inspect observed categories.",
    "'inventory' could be related to office products.",
    "Is it established that 'inventory' contains electronics products?",
    "'inventory' is a potential candidate for electronics.",
])
def test_questions_conditionals_and_explicit_hypotheses_are_not_identity_assertions(message):
    assert not unsupported_mapping(message, [])


@pytest.mark.parametrize('message', [
    "Since 'inventory' schema was successfully retrieved and it likely contains the electronics dataset, start by querying this table.",
    "'inventory' probably contains office products.",
    "'inventory' contains electronics products.",
    "What observation is needed? 'inventory' contains electronics products.",
    "If needed, inspect categories. The 'inventory' table corresponds to office products.",
    "Which evidence is missing? Since 'inventory' schema was retrieved it likely contains musical instruments.",
])
def test_assertions_do_not_inherit_question_or_conditional_exemption_from_other_sentences(message):
    assert unsupported_mapping(message, [])


def missing_column_source(table='inventory', column='verified_purchase'):
    return {'outcome': 'error', 'error_kind': 'missing_column', 'tables': [table], 'missing_identifier': column,
            'knowledge': [{'kind': 'missing_column', 'tables': [table], 'identifier': column, 'scope': 'table'}]}


@pytest.mark.parametrize('message', [
    "The 'inventory' table contains the 'verified_purchase' column.",
    "inventory has verified_purchase.",
    "The inventory table includes column verified_purchase.",
    "verified_purchase exists in inventory.",
    "The verified_purchase column is available in the inventory table.",
    "Schema and data confirm the presence of the 'verified_purchase' column.",
    "The 'verified_purchase' column exists.",
])
def test_positive_schema_claim_cannot_cite_explicit_missing_column_as_support(message):
    assert contradicted_schema_claim(message, [missing_column_source()])


@pytest.mark.parametrize('message', [
    "Does inventory have verified_purchase?",
    "What observation is missing to confirm inventory has verified_purchase?",
    "Verify that inventory has verified_purchase.",
    "If inventory has verified_purchase, use it after verification.",
    "inventory might contain verified_purchase.",
    "inventory does not have verified_purchase.",
    "inventory lacks verified_purchase.",
    "other_table has verified_purchase.",
    "inventory has order_flag.",
    "What observation is missing to confirm the presence of the 'verified_purchase' column?",
])
def test_schema_claim_checker_does_not_block_questions_conditions_negation_or_other_scopes(message):
    assert not contradicted_schema_claim(message, [missing_column_source()])


@pytest.mark.parametrize('message', [
    "Identified relevant tables: 'inventory' and 'feedback' for electronics products.",
    "Identified relevant tables: feedback, inventory for electronics products.",
    "Determined the relevant table: inventory for office products.",
    "Confirmed relevant tables inventory and feedback for musical instruments.",
    "Determined the relevant table: 'inventory' for office products.",
    "Verified tables 'inventory' for musical instruments.",
])
def test_preceding_identification_claim_does_not_turn_schema_into_category_identity(message):
    assert unsupported_mapping(message, [])
    profile = {'knowledge': [{'kind': 'categorical_profile', 'table': 'inventory',
                              'column': 'category', 'values': ['Electronics', 'Office Products', 'Musical Instruments']}]}
    assert unsupported_mapping(message, [profile])


@pytest.mark.parametrize('message', [
    "Have we identified relevant tables: 'inventory' for electronics products?",
    "Have we identified relevant tables: inventory for electronics products?",
    "If we identified relevant tables: inventory, feedback for electronics products, verify their categories.",
    "Identified relevant tables: inventory, feedback for electronics products remains an unverified hypothesis.",
    "If we identified relevant tables: 'inventory' for electronics products, verify their categories.",
    "Identified schema for 'inventory'; its electronics mapping remains unresolved.",
])
def test_identification_questions_and_explicitly_unresolved_mapping_remain_legal(message):
    assert not unsupported_mapping(message, [])


def test_schema_claim_respects_later_schema_stale_and_ambiguous_negative_evidence():
    message = 'inventory has verified_purchase.'
    negative = missing_column_source()
    fresh = {'outcome': 'success', 'schema': {'kind': 'table_schema', 'table': 'inventory',
                                              'columns': [{'name': 'verified_purchase', 'type': 'INTEGER'}]}}
    assert not contradicted_schema_claim(message, [negative, fresh])
    assert contradicted_schema_claim(message, [fresh, negative])
    assert not contradicted_schema_claim(message, [{**negative, 'status': 'stale'}])
    assert not contradicted_schema_claim(message, [{**negative, 'instance_complete': True}])
    ambiguous = {'outcome': 'error', 'knowledge': [{'kind': 'missing_column', 'tables': ['inventory', 'orders'],
                                                  'identifier': 'verified_purchase', 'scope': 'query'}]}
    assert not contradicted_schema_claim(message, [ambiguous])
    assert not contradicted_schema_claim("Schema confirms the presence of verified_purchase column.",
                                         [negative, missing_column_source('other_table')])
