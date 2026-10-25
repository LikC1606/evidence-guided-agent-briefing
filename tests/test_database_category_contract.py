"""Explicit public categories and category-wide price populations stay intact."""

import pytest

from scripts.database_task_contract import assess_query, build_task_contract


TASK = (
    "Among electronics products in the 'Computers & Accessories' top-level category, "
    "what percentage are priced above the category-wide average? Round to 2 decimal places. "
    "Only consider products with a non-zero price."
)
ENVIRONMENT = (
    '\n\nYou have access to a SQLite database that contains three separate product datasets '
    'covering office products, electronics, and musical instruments. Each dataset has its own tables.'
)


def requirement(contract, key):
    return next(item for item in contract['checklist'] if item['id'] == key)


def test_explicit_top_level_category_and_nonzero_mean_retain_public_scope():
    contract = build_task_contract(TASK + ENVIRONMENT)
    category = contract['required']['category_filter']
    assert category == {
        'label': 'Computers & Accessories', 'level': 'top_level',
        'task_excerpt': "in the 'Computers & Accessories' top-level category",
    }
    assert contract['required']['category_subset']
    assert contract['grain'] == 'products'
    assert contract['statistic'] == 'percentage'
    assert contract['format']['decimal_places'] == 2
    category_check = requirement(contract, 'category_subset')
    assert category['label'] in category_check['requirement']
    assert 'top_level' in category_check['requirement']
    assert 'title substring' in category_check['requirement']
    condition = contract['required']['category_relative_mean']
    assert condition['operator'] == '>'
    assert condition['population'] == 'same_category_nonzero_price'
    assert condition['task_excerpt'] in TASK
    assert 'non-zero price' in condition['task_excerpt']
    mean_check = requirement(contract, 'category_relative_mean')['requirement']
    assert all(word in mean_check for word in ('AVG', 'numerator', 'denominator', 'non-zero-price'))
    assert 'strictly greater' in mean_check and 'final percentage' in mean_check
    assert not {'table', 'column'} & category.keys()


def test_hyphenated_nonzero_price_products_keep_the_same_category_population():
    task = TASK.replace('Only consider products with a non-zero price.',
                        'Only consider non-zero-price products.')
    contract = build_task_contract(task)
    condition = contract['required']['category_relative_mean']
    assert condition['operator'] == '>'
    assert condition['population'] == 'same_category_nonzero_price'
    assert 'non-zero-price' in condition['task_excerpt']
    assert condition['task_excerpt'] in task
    assert 'AVG, numerator and denominator' in requirement(contract, 'category_relative_mean')['requirement']


@pytest.mark.parametrize('phrase,label,level', [
    ('in the "Audio & Video" category', 'Audio & Video', 'unspecified'),
    ("within 'Desk Supplies' top level category", 'Desk Supplies', 'top_level'),
    ("in the top-level category 'String Instruments'", 'String Instruments', 'top_level'),
    ('under category "Portable Audio"', 'Portable Audio', 'unspecified'),
    ("category = 'Charging Accessories'", 'Charging Accessories', 'unspecified'),
    ('top-level category is "Controllers"', 'Controllers', 'top_level'),
    ('category = Adapters', 'Adapters', 'unspecified'),
    ('category is Speakers', 'Speakers', 'unspecified'),
])
def test_category_label_is_literal_and_does_not_invent_taxonomy(phrase, label, level):
    task = 'How many products are ' + phrase + '?'
    contract = build_task_contract(task)
    category = contract['required']['category_filter']
    assert category['label'] == label and category['level'] == level
    assert category['task_excerpt'] in task
    assert contract['required']['category_subset']
    assert requirement(contract, 'category_subset')['source'] == 'public_task'


@pytest.mark.parametrize('task', [
    'How many electronics products have a price?',
    "How many products have 'Computers & Accessories' in their title?",
    'Which category is most popular?',
    'How many products have category = Audio Products with a listed price?',
    "How many products are in the 'A' category or in the 'B' category?",
])
def test_implicit_or_ambiguous_labels_do_not_become_one_category_filter(task):
    assert 'category_filter' not in build_task_contract(task)['required']


def test_environment_category_examples_are_not_task_filters():
    task = 'How many electronics products are there?'
    environment = ENVIRONMENT + " The database includes the 'Audio' category."
    contract = build_task_contract(task + environment)
    assert 'category_filter' not in contract['required']
    assert not contract['required']['category_subset']


@pytest.mark.parametrize('task', [
    TASK.replace('category-wide average', 'global average'),
    TASK.replace('category-wide average', 'category-wide median'),
    TASK.replace('priced above', 'priced below'),
    TASK.replace('non-zero price', 'positive price'),
    TASK.replace('Only consider products with a non-zero price.', ''),
    TASK.replace('priced above', 'priced 15% above'),
])
def test_different_or_missing_mean_population_is_not_inferred(task):
    contract = build_task_contract(task)
    assert 'category_relative_mean' not in contract['required']
    assert all(item['id'] != 'category_relative_mean' for item in contract['checklist'])


@pytest.mark.parametrize('predicate', [
    "main_cat = 'All Electronics'",
    "main_cat IN ('All Electronics', 'Computers')",
    "main_cat LIKE '%Electronics%'",
])
def test_whole_dataset_extra_category_still_blocks_without_certifying_table_or_summaries(predicate):
    contract = build_task_contract(
        'How many office products have zero reviews and a price listed?' + ENVIRONMENT)
    query = ('SELECT COUNT(*) FROM catalog WHERE ' + predicate
             + ' AND avg_rtg = 0 AND prc IS NOT NULL')
    issue = next(item for item in assess_query(contract, query, [])['blocking_issues']
                 if item['code'] == 'whole_dataset_category_filter')
    message = issue['message']
    assert 'fix only this extra-category restriction' in message
    assert 'Retain the table only if observed product titles support the requested dataset' in message
    assert 'does not certify stored review summaries or any other task condition' in message
    assert 'every condition' in message


def test_explicit_category_request_is_not_blocked_as_an_extra_whole_dataset_filter():
    contract = build_task_contract(TASK + ENVIRONMENT)
    report = assess_query(contract, 'SELECT AVG(prc) FROM catalog WHERE category = \'Some value\'', [])
    assert all(item['code'] != 'whole_dataset_category_filter' for item in report['blocking_issues'])
