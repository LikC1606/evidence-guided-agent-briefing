"""A complete main catalog constrains only its own physical table names."""

import pytest

from scripts.database_assistance import catalog_problem
from scripts.database_evidence import annotate_receipt
from tests.test_database_semantic_session import Model, DatabaseSession, observe, plan, query


CATALOG = {
    'action': {'action': 'QUERY', 'content': "SELECT name FROM sqlite_master WHERE type='table'"},
    'observation': 'Query result:\n\nname\n----\ninventory',
}
CATALOG.update(annotate_receipt(CATALOG['action'], CATALOG['observation']))


@pytest.mark.parametrize('sql', [
    'SELECT COUNT(*) FROM main.products',
    'SELECT COUNT(*) FROM "main"."products"',
    'PRAGMA table_info(products)',
    'PRAGMA main.table_info(products)',
])
def test_main_qualification_cannot_bypass_the_observed_catalog(sql):
    assert 'complete public catalog does not contain' in catalog_problem(sql, [CATALOG], check_pragma=True)


@pytest.mark.parametrize('sql', [
    'SELECT COUNT(*) FROM main.inventory',
    'SELECT COUNT(*) FROM archive.products',
    'PRAGMA main.table_info(inventory)',
    'PRAGMA archive.table_info(products)',
    'WITH products AS (SELECT * FROM inventory) SELECT COUNT(*) FROM products',
])
def test_other_databases_and_ctes_are_not_disproved_by_a_main_catalog(sql):
    assert catalog_problem(sql, [CATALOG], check_pragma=True) is None


def test_guarded_actor_can_repair_a_nonexistent_pragma_before_spending_a_query(tmp_path):
    model = Model([CATALOG['action'],
                   {'action': 'QUERY', 'content': 'PRAGMA table_info(products)'},
                   {'action': 'QUERY', 'content': 'PRAGMA table_info(inventory)'}])
    session = DatabaseSession(model, plan(), 'egab_no_experience', 0, tmp_path)
    action, _ = session.respond(query())
    observe(session, action, CATALOG['observation'])
    action, _ = session.respond(query())
    assert action == {'action': 'QUERY', 'content': 'PRAGMA table_info(inventory)'}
    assert len(session.receipts) == 1
    assert len(session.current['proposal_rejections']) == 1


def test_baseline_pragma_is_unchanged(tmp_path):
    missing = {'action': 'QUERY', 'content': 'PRAGMA table_info(products)'}
    session = DatabaseSession(Model([CATALOG['action'], missing]), plan(), 'baseline', 0, tmp_path)
    action, _ = session.respond(query())
    observe(session, action, CATALOG['observation'])
    assert session.respond(query())[0] == missing
    assert not session.current['proposal_rejections']
