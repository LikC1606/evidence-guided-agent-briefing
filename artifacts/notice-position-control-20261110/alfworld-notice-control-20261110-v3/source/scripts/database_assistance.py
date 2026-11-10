"""Pure public-evidence tools and conservative database advice checks.

No database handle, filesystem, benchmark answers or query executor is accepted.
The calculator operates on explicit expressions; it never selects operands from
receipts or supplies a task-specific formula on the main agent's behalf.
"""
from __future__ import annotations

from copy import deepcopy
import json
import re

from .collaboration_information import calculate
from .database_evidence import (_column_references, _identifier, _pragma_table, _probe_projections, _rows, _simple_scope, _table_references,
                                _tokens, annotate_receipt, blocked_sql, normalize_sql)
from .database_task_contract import (assess_query, build_task_contract, is_review_rating_measurement,
                                     implicit_outer_projection, mixed_review_year_types)
from .database_investigation import (multiple_statement_problem, observation_commands,
                                    related_observations, unsupported_result_claim)


def _task_requirements(task):
    contract = build_task_contract(task)
    requirements = deepcopy(contract['checklist'])
    if re.search(r'\btext verification labels?\b', contract['task'], re.I):
        requirements.append({'id': 'text_label', 'source': 'public_task',
            'requirement': 'Missing/present TEXT verification labels are the requested groups. '
                           'A numeric purchase-verification flag is a different property; do not substitute it.'})
    return contract['task'], requirements


def _properties_of(projection):
    knowledge = projection.get('knowledge', [])
    if isinstance(knowledge, dict):
        knowledge = [knowledge]
    elif not isinstance(knowledge, list):
        knowledge = []
    selected = []
    for item in [projection.get('schema', {}), *knowledge]:
        if isinstance(item, dict) and item.get('kind') and item not in selected:
            selected.append(item)
    return selected


def price_coverage_profile(sql, table, columns):
    """Recognize an unfiltered whole-table count of each price representation."""
    tokens = _tokens(sql)
    counted = {tokens[index + 2][1] for index in range(len(tokens) - 3)
               if tokens[index:index + 2] == [('id', 'count'), ('symbol', '(')]
               and tokens[index + 2][0] == 'id' and tokens[index + 3] == ('symbol', ')')}
    return (tokens[:1] == [('id', 'select')] and tokens.count(('id', 'select')) == 1
            and _table_references(tokens)[0] == [table.casefold()]
            and {name.casefold() for name in columns}.issubset(counted)
            and not any(('id', word) in tokens for word in ('where', 'group', 'having', 'limit', 'join')))


def _price_projection_values(sql, observation):
    """Match a one-row public diagnostic to its SELECT expressions."""
    tokens = _tokens(sql)
    headers, rows = _rows(observation)
    if len(rows) != 1:
        return []
    expressions, start, depth = [], 1, 0
    for index, token in enumerate(tokens[1:], 1):
        if depth == 0 and token in {('symbol', ','), ('id', 'from')}:
            expressions.append(tokens[start:index])
            start = index + 1
            if token == ('id', 'from'):
                break
        elif token == ('symbol', '('):
            depth += 1
        elif token == ('symbol', ')'):
            depth -= 1
    if len(expressions) != len(headers):
        return []
    return list(zip(expressions, rows[0]))


def _price_coverage_counts(sql, observation, table, columns):
    """Read COUNT projections by position, independent of helper-chosen aliases."""
    if not price_coverage_profile(sql, table, columns):
        return {}
    counts = {}
    wanted = {name.casefold(): name for name in columns}
    for expression, value in _price_projection_values(sql, observation):
        if (expression[:2] == [('id', 'count'), ('symbol', '(')]
                and len(expression) >= 4 and expression[2][0] == 'id'
                and expression[3] == ('symbol', ')') and expression[2][1] in wanted
                and re.fullmatch(r'\d+', value)):
            counts[wanted[expression[2][1]]] = int(value)
    return counts if len(counts) == len(wanted) else {}


def price_relationship_profile(sql, table, columns):
    """An unfiltered scale comparison is evidence, not a final price statistic."""
    tokens = _tokens(sql)
    names = {value for kind, value in tokens if kind == 'id'}
    return (tokens[:1] == [('id', 'select')] and tokens.count(('id', 'select')) == 1
            and _table_references(tokens)[0] == [table.casefold()]
            and {name.casefold() for name in columns}.issubset(names)
            and {'min', 'max'}.issubset(names) and ('symbol', '/') in tokens
            and not names.intersection({'where', 'group', 'having', 'limit', 'join'}))


def _price_ratio_comparisons(sql, observation, table, columns):
    """Retain constant and nonconstant MIN/MAX relationships without assigning units."""
    if not price_relationship_profile(sql, table, columns):
        return []
    from decimal import Decimal, InvalidOperation

    scales, missing_nonzero = {}, {}
    wanted = {name.casefold(): name for name in columns}
    for expression, value in _price_projection_values(sql, observation):
        if len(expression) >= 11:
            left, right = expression[2], expression[7]
            missing = [('id', 'sum'), ('symbol', '('), left, ('symbol', '!'), ('symbol', '='),
                       ('number', '0'), ('id', 'and'), right, ('id', 'is'), ('id', 'null'), ('symbol', ')')]
            if (expression[:11] == missing and left[0] == right[0] == 'id'
                    and left[1] in wanted and right[1] in wanted and re.fullmatch(r'\d+', value)):
                missing_nonzero[wanted[left[1]], wanted[right[1]]] = int(value)
        if len(expression) < 16 or expression[0] not in {('id', 'min'), ('id', 'max')}:
            continue
        left, right = expression[4], expression[11]
        expected = [('symbol', '('), ('id', 'cast'), ('symbol', '('), left,
                    ('id', 'as'), ('id', 'real'), ('symbol', ')'), ('symbol', '/'),
                    ('id', 'nullif'), ('symbol', '('), right, ('symbol', ','),
                    ('number', '0'), ('symbol', ')'), ('symbol', ')')]
        if (expression[1:16] != expected or left[0] != 'id' or right[0] != 'id'
                or left[1] not in wanted or right[1] not in wanted):
            continue
        try:
            number = Decimal(value)
        except InvalidOperation:
            continue
        if number.is_finite() and number > 0:
            scales.setdefault((wanted[left[1]], wanted[right[1]]), {})[expression[0][1]] = number
    tolerance = Decimal('1e-12')
    comparisons = []
    for (left, right), values in scales.items():
        if 'min' not in values or 'max' not in values:
            continue
        comparison = {'numerator': left, 'denominator': right,
                      'ratio_min': str(values['min']), 'ratio_max': str(values['max']),
                      'relative_tolerance': str(tolerance),
                      'numerator_nonzero_only': missing_nonzero.get((left, right)),
                      'denominator_nonzero_only': missing_nonzero.get((right, left))}
        if abs(values['max'] - values['min']) <= max(values['min'], values['max']) * tolerance:
            comparison['ratio'] = str((values['min'] + values['max']) / 2)
        comparisons.append(comparison)
    return comparisons


def price_population_problem(sql, decisions):
    """Flag a measured loss when advice uses only an incomplete price encoding."""
    tokens = _tokens(sql)
    names = {value for kind, value in tokens if kind == 'id'}
    if not names.intersection({'avg', 'sum', 'min', 'max', 'median', 'row_number', 'count'}):
        return None
    tables = _table_references(tokens)[0]
    for decision in decisions:
        if decision.get('decision') != 'price_representation' or decision['table'].casefold() not in tables:
            continue
        for index, token in enumerate(tokens[:-2]):
            if (token[0] == 'id' and decision.get('column_types', {}).get(token[1], '').casefold() == 'integer'
                    and tokens[index + 1] == ('symbol', '/') and tokens[index + 2][0] == 'number'
                    and tokens[index + 2][1].isdigit()
                    and tokens[index + 3:index + 4] != [('symbol', '.')]):
                return ('SQLite divides two integers with truncation. The observed price column '
                        + token[1] + ' is INTEGER; ' + token[1] + '/' + tokens[index + 2][1]
                        + ' loses fractional prices before the statistic. Use CAST('
                        + token[1] + ' AS REAL)/' + tokens[index + 2][1]
                        + ' or a REAL divisor, preserving the measured scale and original conditions. '
                        'Give one corrected complete Suggested query:.')
        counts = decision.get('coverage_counts', {})
        for comparison in decision.get('scale_comparisons', []):
            left, right = comparison['numerator'], comparison['denominator']
            if left not in counts or right not in counts or counts[left] == counts[right]:
                continue
            more, less = (left, right) if counts[left] > counts[right] else (right, left)
            lost = comparison.get('numerator_nonzero_only' if more == left else 'denominator_nonzero_only')
            if isinstance(lost, int) and lost > 0 and less.casefold() in names and more.casefold() not in names:
                return ('The public full-table diagnostic measured ' + more + '=' + str(counts[more])
                        + ' non-NULL prices, but ' + less + '=' + str(counts[less]) + '. '
                        + more + ' has MORE prices. The observed ' + left + '/' + right
                        + ' ratio is approximately ' + comparison['ratio'] + ' on paired nonzero values '
                        '(observed range ' + comparison['ratio_min'] + ' to ' + comparison['ratio_max']
                        + ', relative tolerance ' + comparison['relative_tolerance'] + '). '
                        'The diagnostic also measured ' + str(lost) + ' nonzero prices present only in '
                        + more + '. This aggregate uses only ' + less + ' and drops those prices. '
                        'Retain the more populated representation with its supported conversion, or a '
                        'supported fallback, preserving every original task filter. To express '
                        + left + ' on the observed ' + right + ' scale use CAST("'
                        + left.replace('"', '""') + '" AS REAL)/' + comparison['ratio']
                        + '; SQLite INTEGER / INTEGER would truncate fractional prices. Give one complete '
                        'Suggested query: for the requested statistic. Do not claim the smaller count is larger.')
    return None


def _query_tables(action):
    if not isinstance(action, dict) or action.get('action') != 'QUERY' or not isinstance(action.get('content'), str):
        return []
    tokens = _tokens(action['content'])
    pragma = _pragma_table(tokens, ('table_info', 'table_xinfo', 'foreign_key_list'))
    return [pragma] if pragma else _table_references(tokens)[0]


def _focus_tables(candidate, current):
    """A catalog lookup discovers names without replacing the business focus."""
    if tables := _query_tables(candidate):
        return set(tables)
    for _, projection in reversed(current):
        if any(item['kind'] == 'table_list' for item in _properties_of(projection)):
            continue
        tables = _query_tables(projection.get('action'))
        if tables:
            return set(tables)
    return set(_query_tables(current[-1][1]['action'])) if current else set()


def _union_all_arms(tokens):
    """Split only top-level UNION ALL arms, leaving other SQL scopes untouched."""
    depth, start, arms, index = 0, 0, [], 0
    while index < len(tokens):
        token = tokens[index]
        if token == ('symbol', '('):
            depth += 1
        elif token == ('symbol', ')'):
            depth = max(0, depth - 1)
        elif (depth == 0 and token == ('id', 'union')
              and tokens[index + 1:index + 2] == [('id', 'all')]):
            arms.append(tokens[start:index])
            index += 1
            start = index + 1
        index += 1
    if arms:
        arms.append(tokens[start:])
        return arms
    return []


def _whole_table_count(arm, table):
    tables, _, _ = _table_references(arm)
    if len(tables) != 1 or tables[0].casefold() != table.casefold():
        return False
    if (arm.count(('id', 'select')) != 1
            or any((kind == 'id' and word in {'where', 'group', 'having', 'join', 'union',
                                               'except', 'intersect', 'with'})
                   for kind, word in arm)):
        return False
    return any(arm[index:index + 4] == [('id', 'count'), ('symbol', '('),
                                       ('symbol', '*'), ('symbol', ')')]
               for index in range(len(arm) - 3))


def _explicit_phrase(phrase, text):
    return bool(isinstance(phrase, str) and phrase and re.search(
        r'(?<![\w$])' + re.escape(phrase) + r'(?![\w$])', text, re.I))


def _historical_targets(task, candidate, historical):
    """Target explicit task/candidate identifiers.

    Recent tables and matching labels can locate relevant history, but those
    associations alone do not establish an unresolved question for the actor.
    History can still supplement the specific gaps recognized in prepare_turn.
    """
    candidate_tables = set(_query_tables(candidate))
    groups = {}
    for source_id, source, projection in historical:
        for property_ in _properties_of(projection):
            kind, table = property_['kind'], property_.get('table')
            matches = []
            if kind in {'table_schema', 'categorical_profile', 'value_format', 'declared_relation', 'public_probe'} and isinstance(table, str):
                association = ('the public task explicitly names it' if _explicit_phrase(table, task) else
                               'the current candidate names it' if table.casefold() in candidate_tables else None)
                if association:
                    matches.append((('table', table), f'Historical public evidence describes {table!r}; {association}.'))
            for key, problem in matches:
                group = groups.setdefault(key, {'problem': problem, 'source_ids': []})
                if source_id not in group['source_ids']:
                    group['source_ids'].append(source_id)
    return list(groups.values())


def _brief_support(task, candidate, current, historical, decisions, *, fresh, new_historical_ids, focus_tables,
                   initial_catalog_stage=None):
    """Locate positive evidence for automatic help, not merely an obstacle.

    A failed lookup supplies no replacement table or field. Reuse properties of
    the actual SQL objects, with the existing catalog-backed comparison as a
    discovery target when the task asks for two attribute populations.
    """
    tables = set(focus_tables)
    for _, source, projection in historical:
        if source.get('status') != 'stale':
            tables.update(item['table'].casefold() for item in _properties_of(projection)
                          if isinstance(item.get('table'), str) and _explicit_phrase(item['table'], task))
    decision_ids = set()
    supported_tables = set()
    public_evidence = [(source_id, projection) for source_id, source, projection in historical
                       if source.get('status') != 'stale'] + current
    # A compound task can observe review times, then move on to product
    # prices. Keep that time evidence even when a display-limited decision
    # list or the latest SQL focuses on the product table. Only an existing
    # successful current prerequisite can associate this historical profile.
    current_by_id = dict(current)
    observed_product_tables = {item['table'].casefold() for _, projection in current
                               if projection['outcome'] == 'success'
                               for item in _properties_of(projection)
                               if item['kind'] == 'table_schema' and item.get('complete')
                               and any(column['name'].casefold() in {'ttl', 'title', 'product_name'}
                                       for column in item.get('columns', []))}
    retained_title_ids = set()
    for source_id, source, projection in historical:
        if source.get('status') == 'stale':
            continue
        for item in _properties_of(projection):
            if (item['kind'] == 'public_probe' and item.get('purpose') == 'row_sample'
                    and item.get('table', '').casefold() in observed_product_tables
                    and item['table'].casefold() not in tables
                    and set(item.get('columns', [])).intersection({'ttl', 'title', 'product_name'})
                    and any(column in {'main_cat', 'main_category', 'category', 'department'}
                            or re.search(r'(?:^|_)(?:prc|price|cost)(?:_|$)', column, re.I)
                            for column in item.get('columns', []))):
                # Retain one already observed title body when the latest SQL
                # moves elsewhere. This does not select a dataset, reopen all
                # of that table's history, or create a new consultation.
                retained_title_ids.add(source_id)
                decision_ids.add(source_id)
                observed_product_tables.remove(item['table'].casefold())
    temporal_tables = {item['table'].casefold() for _, projection in public_evidence
                       for item in _properties_of(projection)
                       if item['kind'] == 'public_probe' and item.get('purpose') == 'raw_format_profile'}
    for table in temporal_tables:
        temporal_evidence = [(source_id, projection) for source_id, projection in public_evidence
                             if table in _query_tables(projection.get('action'))
                             or any(item.get('table', '').casefold() == table
                                    for item in _properties_of(projection))]
        temporal = next((item for item in _property_decisions(task, temporal_evidence)
                         if item['decision'] == 'time_representation' and item['table'].casefold() == table), None)
        if temporal and any(source_id in current_by_id and current_by_id[source_id]['outcome'] == 'success'
                            for source_id in temporal['source_ids']):
            decision_ids.update(temporal['source_ids'])
            supported_tables.add(table)
    catalog_discovery_ids, catalog_discovery_tables = [], set()
    initial_catalog_ids = []
    catalog_broadening_ids = []
    if not current and candidate is None and not tables and initial_catalog_stage and new_historical_ids:
        for source_id, source, projection in reversed(historical):
            if (source_id not in new_historical_ids or source.get('status') != 'current'
                    or source.get('stage') != initial_catalog_stage):
                continue
            catalog = next((item for item in _properties_of(projection)
                            if item['kind'] == 'table_list' and item.get('complete') and item.get('tables')), None)
            if catalog:
                initial_catalog_ids.append(source_id)
                catalog_discovery_ids.append(source_id)
                catalog_discovery_tables.update(table.casefold() for table in catalog['tables'])
                decision_ids.add(source_id)
                supported_tables.update(catalog_discovery_tables)
                break
    if current and current[-1][0] in fresh:
        latest = current[-1][1]
        action = latest['action'] if isinstance(latest['action'], dict) else {}
        tokens = _tokens(action.get('content', ''))
        headers, rows = _rows(latest.get('observation', ''))
        catalog_search = (_query_tables(latest['action']) in (
            ['sqlite_master'], ['sqlite_schema'], ['main.sqlite_master'], ['main.sqlite_schema'])
            and tokens[:1] == [('id', 'select')]
            and ('id', 'where') in tokens and ('id', 'name') in tokens)
        empty_catalog = catalog_search and (latest['outcome'] == 'empty' or (
            latest['outcome'] == 'success' and len(headers) == 1 and rows == [['0']]
            and tokens[:5] == [('id', 'select'), ('id', 'count'), ('symbol', '('),
                              ('symbol', '*'), ('symbol', ')')]))
        name_obstacle = (latest.get('error_kind') == 'missing_table'
                         or latest['outcome'] == 'empty' and _pragma_table(tokens)
                         or empty_catalog)
        if name_obstacle:
            for source_id, projection in public_evidence:
                for item in _properties_of(projection):
                    if item['kind'] == 'table_list' and item.get('complete') and item.get('tables'):
                        catalog_discovery_ids.append(source_id)
                        catalog_discovery_tables.update(table.casefold() for table in item['tables'])
            # The catalog provides exact names to inspect. Do not import every
            # remembered schema/sample or infer a dataset from a failed guess.
            decision_ids.update(catalog_discovery_ids)
            supported_tables.update(catalog_discovery_tables)
            if empty_catalog and not catalog_discovery_ids:
                # A scoped metadata search can justify listing actual names
                # before any business table has been observed. It supplies no
                # replacement business name or dataset identity.
                catalog_broadening_ids.append(current[-1][0])
                decision_ids.add(current[-1][0])
                supported_tables.update(_query_tables(latest['action']))
    if current or candidate is not None:
        population = next((item for item in decisions if item['decision'] == 'attribute_row_population'), None)
        if population:
            targets = population['comparison_candidates'] or [population['focus_table']]
            tables.update(table.casefold() for table in targets)
            supported_tables.update(table.casefold() for table in targets)
            decision_ids.update(source_id for item in population['candidates'] if item['table'] in targets
                                for source_id in item['source_ids'])
        for decision in decisions:
            prerequisites = set(decision['source_ids'])
            if (decision['decision'] == 'product_review_relation'
                    and tables.intersection({decision['table'], decision['product_table']})):
                # An actual current relation selects this comparison. Retain
                # both public schemas/keys even if one is historical; this
                # does not infer a relationship from the names or row count.
                decision_ids.update(prerequisites)
                tables.update({decision['table'], decision['product_table']})
            if (decision['decision'] == 'dataset_representation'
                    and decision['table'].casefold() in tables):
                # A current object's observed structure/sample already selects
                # this dataset investigation. Keep its historical probe body
                # and the catalog-backed comparison candidates, so automatic
                # advice can reuse titles instead of requesting them again.
                decision_ids.update(prerequisites)
                if decision.get('observation_table'):
                    tables.add(decision['observation_table'].casefold())
                catalog_tables = {table.casefold() for _, projection in public_evidence
                    for item in _properties_of(projection) if item['kind'] == 'table_list'
                    for table in item.get('tables', [])}
                tables.update(table for command in decision.get('discovery_commands', [])
                              for table in _query_tables({'action': 'QUERY', 'content': command})
                              if table in catalog_tables)
            if (decision['decision'] == 'category_representation'
                    and tables.intersection({decision['table'].casefold(),
                                              (decision.get('representation_table') or '').casefold()})):
                # The product and its category representation are one explicit
                # information objective, not two disconnected table searches.
                decision_ids.update(prerequisites)
                tables.add(decision['table'].casefold())
                if decision.get('representation_table'):
                    tables.add(decision['representation_table'].casefold())
            if (decision['decision'] == 'entity_year_coverage' and decision['entity_key_candidates']
                    and any(item['source_id'] in fresh for item in decision['review_time_candidates'])):
                # Observed entity keys plus new time structure justify an
                # observation across those representations, not an assumed join.
                decision_ids.update(prerequisites)
                tables.update(item['table'].casefold() for item in
                              [*decision['entity_key_candidates'], *decision['review_time_candidates']])
            if prerequisites and prerequisites.issubset(current_by_id) and any(
                    source_id in fresh and current_by_id[source_id]['outcome'] == 'success'
                    for source_id in prerequisites):
                decision_ids.update(prerequisites)
                tables.update(table for source_id in prerequisites
                              for table in _query_tables(current_by_id[source_id]['action']))
                tables.update(item['table'].casefold() for source_id in prerequisites
                              for item in _properties_of(current_by_id[source_id])
                              if isinstance(item.get('table'), str))
    positive_kinds = {'table_schema', 'categorical_profile', 'value_format', 'declared_relation', 'public_probe'}

    def supports(source_id, projection):
        if initial_catalog_ids:
            # Initial discovery opens only this catalog, not all history for
            # every table it lists or for a name mentioned in the task.
            return source_id in initial_catalog_ids
        return source_id in decision_ids or any(
            (item['kind'] in positive_kinds and isinstance(item.get('table'), str)
             and item['table'].casefold() in tables)
            or (item['kind'] == 'table_list'
                and tables.intersection(table.casefold() for table in item.get('tables', [])))
            for item in _properties_of(projection))

    historical_ids = list(dict.fromkeys(source_id for source_id, source, projection in historical
                                       if source.get('status') != 'stale' and supports(source_id, projection)))
    current_ids = [source_id for source_id, projection in current if supports(source_id, projection)]
    for source_id, projection in [*((source_id, projection) for source_id, _, projection in historical
                                  if source_id in historical_ids), *current]:
        if source_id in historical_ids or source_id in current_ids:
            supported_tables.update(item['table'].casefold() for item in _properties_of(projection)
                                    if item['kind'] in positive_kinds and isinstance(item.get('table'), str)
                                    and item['table'].casefold() in tables)
            supported_tables.update(table.casefold() for item in _properties_of(projection)
                                    if item['kind'] == 'table_list' for table in item.get('tables', [])
                                    if table.casefold() in tables)
    new_ids = [source_id for source_id in historical_ids
               if source_id not in retained_title_ids
               and (new_historical_ids is None or source_id in new_historical_ids)]
    new_ids.extend(source_id for source_id in current_ids if source_id in fresh)
    return {'source_ids': [*historical_ids, *current_ids], 'target_tables': sorted(supported_tables),
            'new_source_ids': new_ids, 'historical_source_ids': historical_ids,
            'catalog_discovery_source_ids': list(dict.fromkeys(catalog_discovery_ids)),
            'initial_catalog_discovery_source_ids': initial_catalog_ids,
            'catalog_discovery_tables': sorted(catalog_discovery_tables),
            'catalog_broadening_source_ids': catalog_broadening_ids}


def _condition_decisions(contract, properties):
    """Locate actual verification/status encodings and their public profiles."""
    decisions = []
    text_labels = bool(re.search(r'text verification labels?', contract['task'], re.I))
    for key, needed, pattern in (
            ('verification_encoding', contract['required']['verification'], r'verif|\bvrf\b|purchase_flag'),
            ('active_status_encoding', contract['required']['active_status'], r'status|active|archiv|discontinu')):
        if not needed:
            continue
        for schema_id, schema in properties:
            if schema['kind'] != 'table_schema':
                continue
            for column in schema.get('columns', []):
                name, sql_type = column['name'], column.get('type', '')
                if not re.search(pattern, name, re.I):
                    continue
                if key == 'active_status_encoding' and re.search(
                        r'verif|(?:^|_)vrf(?:_|$)|purchase_flag', name, re.I):
                    continue
                if key == 'verification_encoding' and text_labels and not re.search(r'TEXT|CHAR|CLOB', sql_type, re.I):
                    continue
                observed = [(source_id, item) for source_id, item in properties
                            if item['kind'] == 'categorical_profile'
                            and item.get('table') == schema['table'] and item.get('column') == name]
                decisions.append({'decision': key, 'table': schema['table'], 'column': name,
                    'state': 'observed_values_available' if observed else 'encoding_unobserved',
                    'source_ids': list(dict.fromkeys([schema_id, *(source_id for source_id, _ in observed)])),
                    'objective': ('Reuse the cited observed labels and NULL qualification for this field. '
                                  'The partial profile does not prove absent values or a business mapping; '
                                  'a text label and a numeric purchase flag remain distinct.' if observed else
                                  'The field already exists in public structure. Observe its actual values/NULLs '
                                  'to resolve the requested condition, rather than checking its existence again.')})
    return decisions


def _review_relation_decision(contract, evidence, focus_tables, *, separate_datasets=False):
    """Locate an ambiguous product/review link; never certify one candidate."""
    required = contract['required']
    product_conditions = required['price'] or required['active_status'] or required.get('product_review_conditions')
    dataset_reviews = bool((separate_datasets or required.get('separate_datasets')) and contract['datasets']
                           and not product_conditions and not required['time'])
    if (not re.search(r'\breviews?\b', contract['task'], re.I)
            or not (product_conditions or dataset_reviews)):
        return None
    eligible = [(source_id, projection) for source_id, projection in evidence
                if projection.get('outcome') == 'success' and projection.get('status') != 'stale'
                and not projection.get('truncated') and not projection.get('instance_complete')]
    properties = [(source_id, item) for source_id, projection in eligible for item in _properties_of(projection)]

    def title_samples(table, *, unfiltered=False):
        return [source_id for source_id, projection in eligible
                if _query_tables(projection.get('action')) == [table]
                and (not unfiltered or ('id', 'where') not in _tokens(
                    projection.get('action', {}).get('content', '')))
                and not re.search(r'\b(?:count|avg|sum|min|max|total)\s*\(',
                                  projection.get('action', {}).get('content', ''), re.I)
                and {'ttl', 'title', 'product_name'}.intersection(
                    name.casefold() for name in _rows(projection.get('observation', ''))[0])
                and _rows(projection.get('observation', ''))[1]]

    schemas, conflicting = {}, set()
    for source_id, item in properties:
        if item['kind'] != 'table_schema' or not item.get('complete'):
            continue
        table = item['table'].casefold()
        columns = {column['name'].casefold(): column.get('type', '').upper() for column in item.get('columns', [])}
        if table in schemas and schemas[table]['columns'] != columns:
            conflicting.add(table)
        schemas.setdefault(table, {'table': table, 'columns': columns, 'source_ids': []})['source_ids'].append(source_id)
    for table in list(schemas):
        keys = [(source_id, item['columns']) for source_id, item in properties
                if item['kind'] == 'declared_relation' and item.get('relation_type') == 'primary_key'
                and item.get('table', '').casefold() == table]
        if (table in conflicting or not keys or any(len(columns) != 1 or columns != keys[0][1]
                                                   for _, columns in keys)):
            del schemas[table]
            continue
        schemas[table]['primary_key'] = keys[0][1][0]
        schemas[table]['source_ids'].extend(source_id for source_id, _ in keys)

    def current_sample_rank(product):
        samples = {source_id for source_id in title_samples(product['table'], unfiltered=True)
                   if source_id.startswith('O')}
        return max((index for index, (source_id, _) in enumerate(evidence)
                    if source_id in samples), default=-1)

    product_tables = {item['table'] for item in schemas.values()
                      if {'ttl', 'title', 'product_name'}.intersection(item['columns'])
                      and any(re.search(r'(?:^|_)(?:prc|price|cost)(?:_|$)', name)
                              for name in item['columns'])}

    def affinity(sql_type):
        return ('integer' if 'INT' in sql_type else 'text' if any(word in sql_type for word in ('CHAR', 'CLOB', 'TEXT'))
                else 'real' if any(word in sql_type for word in ('REAL', 'FLOA', 'DOUB')) else None)

    pairs = []
    for review in schemas.values():
        if not set(review['columns']).intersection({'body', 'review_body', 'review_text', 'rtg', 'rating', 'stars', 'vrf'}):
            continue
        for product in schemas.values():
            if product is review:
                continue
            titles = [name for name in product['columns'] if name in {'ttl', 'title', 'product_name'}]
            prices = [name for name in product['columns'] if re.search(r'(?:^|_)(?:prc|price|cost)(?:_|$)', name, re.I)]
            if not titles or not (prices or set(product['columns']).intersection({'active', 'status', 'is_active'})):
                continue
            if dataset_reviews and not title_samples(product['table'], unfiltered=True):
                # Product structure alone cannot identify the review dataset.
                # Let its existing applicability decision observe titles first.
                continue
            key_type = affinity(product['columns'].get(product['primary_key'], ''))
            candidates = [name for name, sql_type in review['columns'].items()
                          if name != review['primary_key'] and re.fullmatch(r'(?:product|item|ref)_?(?:id|key)', name, re.I)
                          and key_type is not None and affinity(sql_type) == key_type]
            # This bounded investigation compares exactly two candidates. Do
            # not silently omit a third compatible link from its comparison.
            if len(candidates) == 2 and (len(focus_tables) < 2 or {review['table'], product['table']}.issubset(focus_tables)):
                pairs.append((review, product, candidates, titles, prices))
    if not pairs:
        if required.get('product_review_conditions'):
            products = [item for item in schemas.values()
                        if {'ttl', 'title', 'product_name'}.intersection(item['columns'])
                        and any(re.search(r'(?:^|_)(?:prc|price|cost)(?:_|$)', name)
                                for name in item['columns'])
                        and (not focus_tables or item['table'] in focus_tables
                             or not product_tables.intersection(focus_tables)
                             and current_sample_rank(item) >= 0)]
            for product in sorted(products, key=current_sample_rank, reverse=True):
                samples = title_samples(product['table'])
                if not title_samples(product['table'], unfiltered=True):
                    continue
                quote = lambda name: '"' + name.replace('"', '""') + '"'
                catalogs = [(source_id, item) for source_id, item in properties
                            if item['kind'] == 'table_list' and item.get('complete')]
                complete_tables = {item['table'].casefold() for _, item in properties
                                   if item['kind'] == 'table_schema' and item.get('complete')}
                unknown = sorted({table for _, item in catalogs for table in item['tables']
                                  if table.casefold() not in complete_tables
                                  and not table.casefold().startswith('sqlite_')},
                                 key=lambda name: (name.casefold() not in focus_tables, not bool(re.search(
                                     r'(?:^|_)(?:fdbk|feedback|reviews?)(?:_|\d|$)', name, re.I)),
                                     name.casefold()))
                if catalogs and not unknown:
                    return None
                target = unknown[0] if unknown else product['table']
                command = ('PRAGMA table_info(' + quote(target) + ');' if unknown else
                           "SELECT name FROM sqlite_master WHERE type='table';")
                source_ids = list(dict.fromkeys([*product['source_ids'], *samples,
                    *(source_id for source_id, _ in catalogs),
                    *(source_id for source_id, projection in eligible
                      if source_id.startswith('O')
                      and _query_tables(projection.get('action')) == [target])]))
                return {'decision': 'product_review_relation', 'table': target,
                    'product_table': product['table'], 'state': 'structure_unobserved',
                    'ready': True, 'source_ids': source_ids,
                    'candidate_columns': [], 'comparison_source_ids': [],
                    'coverage_source_ids': [], 'aggregate_source_ids': [],
                    'time_source_ids': [], 'declared_relations': [],
                    'objective': ('The product structure is already observed, but review-side '
                        'structure and its product relationship are missing. The original task '
                        'requires actual per-product review counts and review-rating means; a '
                        'stored product average or another product-title/price sample cannot '
                        'establish those conditions. After assessing the observed product titles, '
                        'advance this missing review prerequisite. Give one Suggested query: '
                        + command + (' This is a catalog-backed structure discovery candidate '
                        'only. Its name or suffix does not establish its dataset or a relationship '
                        'to the product table. Reuse the returned review fields to investigate '
                        'actual links before computing.' if unknown else
                        ' Recover the physical catalog for review-structure discovery; do not '
                        'invent a review-table name or repeat the known product sample.'))}
        return None
    # Current SQL selects the pair; otherwise prefer the most recent current
    # product structure. Table suffixes and category spellings never choose it.
    def rank(pair):
        review, product = pair[:2]
        selected = {review['table'], product['table']}
        return (len(selected.intersection(focus_tables)),
                current_sample_rank(product),
                any(source_id.startswith('O') for source_id in product['source_ids']),
                any(source_id.startswith('O') for source_id in review['source_ids']),
                max(index for index, (source_id, _) in enumerate(evidence) if source_id in product['source_ids']),
                max(index for index, (source_id, _) in enumerate(evidence) if source_id in review['source_ids']))
    review, product, candidates, titles, prices = max(pairs, key=rank)
    review_table, product_table = review['table'], product['table']
    pair = {review_table, product_table}
    if focus_tables and not pair.intersection(focus_tables):
        return None
    declarations = [(source_id, item) for source_id, item in properties
                    if item['kind'] == 'declared_relation' and item.get('relation_type') == 'foreign_key'
                    and item.get('table') == review_table and item.get('referenced_table') == product_table
                    and item.get('referenced_columns') == [product['primary_key']]
                    and len(item.get('columns', [])) == 1 and item['columns'][0] in candidates]
    comparisons, coverage, aggregates, time_values = [], [], [], []
    unmatched, matched = [], []
    for source_id, projection in eligible:
        sql = (projection.get('action') or {}).get('content', '')
        tokens = _tokens(sql)
        tables, aliases, _ = _table_references(tokens)
        references = _column_references(tokens)
        named = {column for table, column in references if table in {None, review_table}}
        aggregate = bool(re.search(r'\b(?:count|avg|sum|min|max|total)\s*\(', sql, re.I))
        if pair.issubset(tables):
            if aggregate:
                aggregates.append(source_id)
                if set(candidates).issubset(named) and tokens.count(('id', 'exists')) >= 2:
                    coverage.append(source_id)
            elif (set(candidates).issubset(named) and (review_table, review['primary_key']) in references
                  and sum(table == product_table for table in aliases.values()) >= 3):
                comparisons.append(source_id)
                probe = next((item for item in _properties_of(projection)
                              if item['kind'] == 'public_probe'
                              and item.get('purpose') == 'candidate_link_comparison'
                              and item.get('table') == review_table
                              and item.get('related_tables') == [product_table]), None)
                parts, _, fields = _probe_projections(tokens)
                keys = {'review_row_id', 'link_1', 'link_2', 'product_key_1', 'product_key_2'}
                headers, rows = _rows(projection.get('observation', ''))
                if (tokens.count(('id', 'select')) == 1 and keys.issubset(fields)
                        and len(parts) == len(fields) == len(headers)
                        and list(fields) == [name.casefold() for name in headers]):
                    # The typed probe already verifies both direct LEFT JOINs
                    # and each output expression. Also require these to be the
                    # selected pair's actual declared keys, not lookalike aliases.
                    direct = all(len(fields[key]) == 3 and fields[key][0][0] == fields[key][2][0] == 'id'
                                 and fields[key][1] == ('symbol', '.') for key in keys)
                    actual_keys = (direct
                                   and all(aliases.get(fields[key][0][1]) == review_table
                                           for key in ('review_row_id', 'link_1', 'link_2'))
                                   and all(aliases.get(fields['product_key_' + str(index)][0][1]) == product_table
                                           for index in (1, 2))
                                   and len({fields[key][0][1] for key in
                                            ('review_row_id', 'product_key_1', 'product_key_2')}) == 3
                                   and fields['review_row_id'][2] == ('id', review['primary_key'])
                                   and {fields['link_1'][2][1], fields['link_2'][2][1]} == set(candidates)
                                   and all(fields['product_key_' + str(index)][2]
                                           == ('id', product['primary_key']) for index in (1, 2)))
                    if actual_keys and rows:
                        columns = [name.casefold() for name in headers]
                        key_columns = [columns.index('product_key_' + str(index)) for index in (1, 2)]
                        if any(row[index] != 'NULL' for row in rows for index in key_columns):
                            # Larger or filtered later samples can supply a
                            # positive key even outside the bounded memory probe.
                            matched.append(source_id)
                        elif probe:
                            title_columns = [columns.index('product_title_' + str(index)) for index in (1, 2)]
                            if all(row[index] == 'NULL' for row in rows for index in title_columns):
                                unmatched.append(source_id)
        if (tables == [review_table] and not aggregate and _rows(projection.get('observation', ''))[1]
                and any(('id', name) in tokens for name in ('date', 'datetime', 'strftime', 'julianday'))):
            time_values.append(source_id)
    quote = lambda name: '"' + name.replace('"', '""') + '"'
    links = candidates
    fields = ['r.' + quote(review['primary_key']) + ' AS review_row_id']
    fields.extend('r.' + quote(name) + ' AS link_' + str(index) for index, name in enumerate(links, 1))
    fields.extend('r.' + quote(name) + ' AS review_title' for name in list(review['columns'])
                  if name in {'ttl', 'title'})
    fields.extend('substr(r.' + quote(name) + ',1,240) AS review_excerpt' for name in list(review['columns'])
                  if name in {'body', 'review_body', 'review_text'})
    for index in (1, 2):
        fields.extend('p' + str(index) + '.' + quote(name) + ' AS product_' + label + '_' + str(index)
                      for name, label in [(product['primary_key'], 'key'), (titles[0], 'title'),
                                          *([(prices[0], 'price')] if prices else [])])
    comparison = ('SELECT ' + ', '.join(fields) + ' FROM ' + quote(review_table) + ' r '
                  + ' '.join('LEFT JOIN ' + quote(product_table) + ' p' + str(index) + ' ON r.' + quote(name)
                             + '=p' + str(index) + '.' + quote(product['primary_key'])
                             for index, name in enumerate(links, 1))
                  + ' WHERE r.' + quote(links[0]) + ' IS NOT r.' + quote(links[1])
                  + ' ORDER BY r.' + quote(review['primary_key']) + ' LIMIT 5;')
    source_ids = list(dict.fromkeys([*review['source_ids'], *product['source_ids'],
                                    *(source_id for source_id, _ in declarations), *comparisons, *coverage,
                                    *aggregates, *time_values,
                                    *(title_samples(product_table) if dataset_reviews else [])]))
    pairing_unresolved = bool(unmatched and not matched and not declarations)
    conditions = [item for item in _condition_decisions(contract, properties)
                  if (item['decision'] == 'verification_encoding' and item['table'].casefold() == review_table
                      or item['decision'] == 'active_status_encoding' and item['table'].casefold() == product_table)]
    observed_conditions = {item['decision'] for item in conditions
                           if item['state'] == 'observed_values_available'}
    condition = next((item for item in conditions if item['decision'] not in observed_conditions), None)
    condition_observation = ({**condition, 'observation_query': 'SELECT DISTINCT '
                             + quote(condition['column']) + ' FROM ' + quote(condition['table']) + ';'}
                             if condition and (comparisons or declarations) and not pairing_unresolved else None)
    source_ids = list(dict.fromkeys([*source_ids, *(source_id for item in conditions for source_id in item['source_ids'])]))
    pairing_query = None
    if pairing_unresolved:
        catalogs = [(source_id, item) for source_id, item in properties
                    if item['kind'] == 'table_list' and item.get('complete')]
        known_tables = {item['table'].casefold() for _, item in properties
                        if item['kind'] == 'table_schema' and item.get('complete')}
        unknown = sorted({table for _, item in catalogs for table in item['tables']
                          if table.casefold() not in known_tables and not table.casefold().startswith('sqlite_')},
                         key=lambda name: (not bool(re.search(
                             r'(?:^|_)(?:fdbk|feedback|reviews?)(?:_|\d|$)', name, re.I)), name.casefold()))
        if not catalogs:
            pairing_query = "SELECT name FROM sqlite_master WHERE type='table';"
        elif unknown:
            pairing_query = 'PRAGMA table_info(' + quote(unknown[0]) + ');'
        else:
            pairing_query = ('SELECT COUNT(*) AS total_reviews, '
                + ', '.join('SUM(EXISTS(SELECT 1 FROM ' + quote(product_table) + ' p WHERE p.'
                            + quote(product['primary_key']) + '=r.' + quote(name) + ')) AS matches_'
                            + str(index) for index, name in enumerate(links, 1))
                + ' FROM ' + quote(review_table) + ' r;')
        source_ids = list(dict.fromkeys([*source_ids, *(source_id for source_id, _ in catalogs)]))
    objective = (('The task requires product conditions and review information together. ' if product_conditions else
                  'The review statistic requires establishing applicability to the observed product group. ')
                 + 'Both complete schemas '
                 'and their single-column primary keys are observed. Do not request another schema. '
                 'Candidate review-to-product links are ' + json.dumps(candidates) + ' in ' + json.dumps(review_table)
                 + ' against ' + json.dumps(product_table + '.' + product['primary_key']) + '. '
                 'These candidate names locate an ambiguity; shared names and matching coverage do not establish '
                 'the business relationship. A successful final aggregate does not verify its chosen key. ')
    if declarations:
        objective += ('Use the actual observed declared foreign key first: '
                      + json.dumps([item for _, item in declarations])
                      + '. Cite its source and retain any unverified population or enforcement limits. '
                      'Do not choose a different key merely because it has higher coverage. ')
    if pairing_unresolved:
        objective = ('The bounded candidate comparison at ' + json.dumps(unmatched)
                     + ' returned NULL product keys AND titles for BOTH links in every observed row. '
                     'This sample supplies no matched product for choosing either key; do not treat '
                     'it as a verified relationship or compute the requested statistic on this pair. '
                     'This is not proof of whole-table zero coverage or proof that another group is correct. '
                     'Keep the working product-group interpretation tied to its observed titles, '
                     'and investigate the review/product pairing before applying the original filters. '
                     'Give one complete Suggested query: ' + pairing_query
                     + (' The physical catalog body is unavailable in this consultation. Restore it '
                        'before naming another review-table candidate.' if not catalogs else
                        ' This is another catalog-backed structure candidate only; its name or suffix '
                        'does not establish a dataset or link. Reuse its returned fields to compare '
                        'actual review records with the observed product group.' if unknown else
                        ' All catalog structures are already known. Measure whole-table matching '
                        'for BOTH keys rather than repeating the unmatched prefix.')
                     + ' A different whole-table coverage measurement or a bounded comparison '
                     'restricted to actual matched products can also resolve whether this was an orphan prefix. '
                     'Do not repeat the same comparison, add business filters to the unmatched pair, '
                     'or use an empty join/NULL aggregate as the final answer.')
    elif condition_observation:
        objective += (('Interpret the actual comparison at ' + json.dumps(comparisons)
                      + ' and retain a qualified working link interpretation from its row content. '
                      if comparisons else 'Retain the cited declared relation. ')
                      + 'The required condition encoding remains unobserved: '
                      + json.dumps(condition['table'] + '.' + condition['column']) + '. '
                      'Before writing the original aggregate, observe its actual values and NULLs. '
                      'Do not invent a label such as verified/active/true or substitute a numeric flag '
                      'for a requested text label. Give one complete Suggested query: '
                      + condition_observation['observation_query'] + ' Then use the returned states to decide the '
                      'original condition; their names and this suggestion alone do not establish it. '
                      'Keep the response to the link interpretation and this one missing observation.')
    elif declarations:
        objective += ('Advance the original task with this declared relation rather than restarting '
                      'candidate discovery. Reuse the cited condition value observations, if present, '
                      'with their actual spellings and NULL qualifications.')
    elif comparisons:
        objective += ('Interpret the actual comparison at ' + json.dumps(comparisons)
                      + '. Lead with one complete Suggested query: for the original statistic at the '
                      + contract['grain'] + ' grain if the examples support a working interpretation; '
                      'otherwise give one DIFFERENT measurement whose possible outcomes distinguish '
                      'the exact remaining contradiction. Preserve every original condition. Then use '
                      'exactly two short row locators (observed review IDs) to report a brief content '
                      'agreement or contradiction with BOTH candidate product titles/prices or their '
                      'observed NULL matches. Keep the working link interpretation and these contrasts '
                      'in 1-2 short sentences TOTAL, including any sample-limit qualification. Do not '
                      'copy full product/review titles, bodies, schemas or rows; cite the locators '
                      'instead. Prioritize the complete SQL over repeating evidence text. A bounded '
                      'sample does not establish a full-table relation, but consistent examples can '
                      'support advancing the original statistic. Increasing LIMIT over the same ORDER BY '
                      'only repeats the leading rows; do not keep enlarging that prefix. Do not repeat '
                      'known schema or give a generic request for more data.')
        if time_values:
            objective += (' Reuse the observed time conversion at ' + json.dumps(time_values)
                          + ', retaining its scale and units in the original time condition; do not '
                          'drop that conversion when writing the final statistic. For a requested '
                          'calendar year use half-open >= year-start and < next-year-start bounds '
                          'derived from ISO dates in that same unit, not an inclusive last-day endpoint '
                          'or invented epoch constants. Keep observed NULL/outlier limitations explicit.')
        if required.get('price_bounds'):
            objective += (' Retain the original product-price comparisons '
                          + ' and '.join(bound['operator'] + ' ' + bound['value']
                                         for bound in required['price_bounds'])
                          + ' in the supported price representation and unit. Do not replace strict '
                          'bounds with inclusive BETWEEN or omit a bound when advancing the statistic.')
        if conditions:
            objective += (' Required condition encodings have public value observations at '
                          + json.dumps(list(dict.fromkeys(source_id for item in conditions for source_id in item['source_ids'])))
                          + '. Use their actual displayed values and NULL qualifications in the '
                          'original conditions; do not replace them with guessed label spellings.')
    else:
        objective += (('Whole-table candidate matching evidence is available at ' + json.dumps(coverage)
                       + ', but even 100% coverage for both candidates cannot choose between different products. '
                       if coverage else 'The candidate relationship has not been compared on actual records. ')
                      + 'Before computing, give one exact Suggested query: comparing the candidates, matching '
                      'and nonmatching product keys, and disagreements with the review title, a short body '
                      'excerpt, and BOTH product titles/prices. Use limited columns and a small LIMIT; no SELECT * '
                      'or full review bodies. This exact bounded observation uses known identifiers: '
                      + comparison + ' Alternatively first measure whole-table EXISTS matching/missingness '
                      'for each candidate, then inspect disagreement rows; coverage alone cannot select the key. '
                      'An empty disagreement sample is not proof that either relationship is correct.')
    return {'decision': 'product_review_relation', 'table': review_table, 'product_table': product_table,
            'review_primary_key': review['primary_key'], 'product_primary_key': product['primary_key'],
            'candidate_columns': candidates, 'source_ids': source_ids, 'comparison_source_ids': comparisons,
            'coverage_source_ids': coverage, 'aggregate_source_ids': aggregates, 'time_source_ids': time_values,
            **({'unmatched_comparison_source_ids': unmatched,
                'pairing_discovery_query': pairing_query} if pairing_unresolved else {}),
            'declared_relations': [item for _, item in declarations],
            'ready': not required['time'] or bool(time_values or aggregates),
            **({'condition_observation': condition_observation} if condition_observation else {}),
            'state': 'declared_relation_available' if declarations else 'pairing_unresolved' if pairing_unresolved
                     else 'comparison_observed' if comparisons
                     else 'coverage_observed' if coverage else 'relationship_unverified',
            'comparison_query': comparison, 'objective': objective}


def _category_decisions(contract, evidence, decisions, focus_tables):
    """Locate the representation of an explicitly requested category subset.

    A product's dataset and its internal taxonomy are separate questions. Table
    names select discovery candidates only; neither ``main_cat`` nor a shared
    suffix establishes the requested taxonomy level or a product relationship.
    """
    if not contract['required'].get('category_subset'):
        return []
    from .database_investigation import _command_key
    properties = [(source_id, item) for source_id, projection in evidence
                  for item in _properties_of(projection)]
    schemas = [(source_id, item) for source_id, item in properties
               if item['kind'] == 'table_schema' and item.get('complete')]
    products = [(source_id, schema) for source_id, schema in schemas
                if any(column['name'].casefold() in {'ttl', 'title', 'product_name'}
                       for column in schema.get('columns', []))
                and any(re.search(r'(?:^|_)(?:prc|price|cost)(?:_|$)', column['name'], re.I)
                        for column in schema.get('columns', []))]
    if not products:
        return []
    by_table = {schema['table'].casefold(): (source_id, schema) for source_id, schema in products}
    active = [table for table in focus_tables if table in by_table]
    if not active:
        active = next(([table for table in _query_tables(projection.get('action')) if table in by_table]
                       for _, projection in reversed(evidence)
                       if any(table in by_table for table in _query_tables(projection.get('action')))), [])
    products = [by_table[table] for table in active[:1]]
    category = contract['required'].get('category_filter', {})
    top_level = category.get('level') == 'top_level' or bool(re.search(r'\btop[- ]level\s+categor', contract['task'], re.I))
    category_name = re.compile(r'(?:^|_)(?:taxn|taxon|taxonomy|taxonomies|categor(?:y|ies)|attrs?|attributes?|properties)(?:_|$)', re.I)
    category_field = re.compile(r'categor|(?:^|_)(?:cat|taxn|taxonomy|path|level|lvl)(?:_|$)', re.I)
    level_field = re.compile(r'path|taxonom|(?:^|_)(?:level|lvl|top|depth)(?:_|$)', re.I)
    candidates = {}
    for source_id, item in properties:
        if item['kind'] == 'table_list':
            for table in item.get('tables', []):
                if category_name.search(table):
                    candidates.setdefault(table.casefold(), {'table': table, 'source_ids': []})['source_ids'].append(source_id)
    for source_id, schema in schemas:
        names = [column['name'] for column in schema.get('columns', [])]
        key_value = (any(re.search(r'(?:^|_)(?:key|attr_key|attribute_key)$', name, re.I) for name in names)
                     and any(re.search(r'(?:^|_)(?:value|val|attr_value|attribute_value)$', name, re.I) for name in names))
        if category_name.search(schema['table']) or key_value or any(level_field.search(name) for name in names):
            item = candidates.setdefault(schema['table'].casefold(), {'table': schema['table'], 'source_ids': []})
            item.update(schema=schema, schema_id=source_id)
            item['source_ids'].append(source_id)

    def relationship(product, candidate):
        """Locate one bounded observed pairing; names only nominate its key."""
        result = {'query': None, 'source_ids': [], 'matched_source_ids': [], 'unmatched_source_ids': []}
        if not candidate or 'schema' not in candidate:
            return result
        product_names = {column['name'].casefold(): column['name'] for column in product['columns']}
        category_names = {column['name'].casefold(): column['name']
                          for column in candidate['schema']['columns']}
        keys = [(source_id, item['columns']) for source_id, item in properties
                if item['kind'] == 'declared_relation' and item.get('relation_type') == 'primary_key'
                and item.get('table', '').casefold() == product['table'].casefold()]
        titles = [name for name in product_names if name in {'ttl', 'title', 'product_name'}]
        if (not keys or not titles or len(keys[0][1]) != 1
                or any(columns != keys[0][1] for _, columns in keys)):
            return result
        key = keys[0][1][0].casefold()
        values = [name for name in category_names if name != key
                  and (category_field.search(name) or level_field.search(name)
                       or re.search(r'(?:^|_)(?:key|value|val)$', name, re.I))][:7]
        if key not in product_names or key not in category_names or not values:
            return result
        quote = lambda name: '"' + name.replace('"', '""') + '"'
        fields = ['c.' + quote(category_names[key]) + ' AS category_key']
        fields.extend('c.' + quote(category_names[name]) + ' AS category_value_' + str(index)
                      for index, name in enumerate(values, 1))
        fields.extend(['p.' + quote(product_names[key]) + ' AS product_key',
                       'p.' + quote(product_names[titles[0]]) + ' AS product_title'])
        query = ('SELECT ' + ', '.join(fields) + ' FROM ' + quote(candidate['table'])
                 + ' c LEFT JOIN ' + quote(product['table']) + ' p ON c.' + quote(category_names[key])
                 + '=p.' + quote(product_names[key]) + ' LIMIT 5;')
        result.update(query=query, product_table=product['table'], category_table=candidate['table'],
                      product_key=product_names[key], category_key=category_names[key],
                      schema_source_ids=[source_id for source_id, _ in keys])
        expected_headers = ['category_key', *('category_value_' + str(index)
                            for index in range(1, len(values) + 1)), 'product_key', 'product_title']
        for source_id, projection in evidence:
            if (projection.get('outcome') != 'success' or projection.get('status') == 'stale'
                    or projection.get('truncated') or projection.get('instance_complete')
                    or _command_key((projection.get('action') or {}).get('content')) != _command_key(query)):
                continue
            headers, rows = _rows(projection.get('observation', ''))
            if [name.casefold() for name in headers] != expected_headers or not rows:
                continue
            result['source_ids'].append(source_id)
            if any(row[-2] != 'NULL' for row in rows):
                result['matched_source_ids'].append(source_id)
            elif all(row[-2:] == ['NULL', 'NULL'] for row in rows):
                result['unmatched_source_ids'].append(source_id)
        return result

    result = []
    for product_id, product in products:
        product_table = product['table']
        names = [column['name'] for column in product.get('columns', [])]
        direct = [name for name in names if category_field.search(name) or name.casefold() in {'main_cat', 'main_category', 'department'}]
        # A name such as main_cat is worth inspecting, but does not establish
        # a level in a separate taxonomy. Prefer its actual representation.
        options = [item for table, item in candidates.items() if table != product_table.casefold()]
        explicit_level = any(level_field.search(name) for name in direct)
        if direct and (not top_level or explicit_level or not options):
            target = {'table': product_table, 'source_ids': [product_id], 'schema': product, 'schema_id': product_id}
        elif options:
            relationships = {item['table'].casefold(): relationship(product, item) for item in options}
            target = min(options, key=lambda item: (
                item['table'].casefold() not in focus_tables,
                bool(relationships[item['table'].casefold()]['unmatched_source_ids']
                     and not relationships[item['table'].casefold()]['matched_source_ids']),
                'schema' not in item,
                not bool(re.search(r'taxn|taxonom|categor', item['table'], re.I)),
                item['table'].casefold()))
        else:
            target = None
        pairing = (relationship(product, target) if target is not None
                   and target['table'].casefold() != product_table.casefold() else None)
        sample_ids, successful_ids = [], []
        target_table = target['table'] if target else None
        for source_id, projection in evidence:
            action = projection.get('action') or {}
            sql = action.get('content', '')
            tables = _query_tables(action)
            if projection.get('outcome') != 'success' or not isinstance(sql, str):
                continue
            if product_table.casefold() in tables or target_table and target_table.casefold() in tables:
                successful_ids.append(source_id)
            if (target_table and tables == [target_table.casefold()]
                    and not re.search(r'\b(?:count|avg|sum|min|max|total)\s*\(', sql, re.I)
                    and _tokens(sql).count(('id', 'select')) == 1):
                headers, rows = _rows(projection.get('observation', ''))
                if rows and (target_table.casefold() != product_table.casefold()
                             or any(name.casefold() in {field.casefold() for field in direct} for name in headers)):
                    sample_ids.append(source_id)
        if pairing:
            sample_ids = list(dict.fromkeys([*sample_ids, *pairing['source_ids']]))
        source_ids = list(dict.fromkeys([product_id, *(target['source_ids'] if target else []),
                                        *sample_ids, *successful_ids,
                                        *(pairing.get('schema_source_ids', []) if pairing else [])]))
        objective = (
            'The original task explicitly restricts products to a category subset'
            + (' at the TOP LEVEL of its taxonomy' if top_level else '') + '. '
            + ('Public category label: ' + json.dumps(category['label']) + '. ' if category.get('label') else '')
            + 'This is separate from identifying the product dataset. A main_cat spelling, a product-title '
            'keyword or a matching table suffix does not establish that category membership or taxonomy level. '
            'An equality producing zero rows or a zero denominator only tests that attempted predicate; '
            'it does not prove the requested category is absent. ')
        observation = {}
        if target is None:
            state = 'structure_unobserved'
            objective += ('No category representation is established. Use one Suggested query: '
                          "SELECT name FROM sqlite_master WHERE type='table'; "
                          'to locate its structure, then inspect actual category/path/level or attribute keys and values. '
                          'Do not calculate the final percentage using a guessed category predicate.')
        elif 'schema' not in target:
            state = 'structure_unobserved'
            observation['category_structure_observation'] = target_table
            objective += ('The public catalog supplies category/attribute discovery candidates '
                          + json.dumps([item['table'] for item in options]) + '. Their names establish no '
                          'dataset role or join. Inspect one unknown candidate structure before guessing '
                          'columns or a membership condition. Suggested query: PRAGMA table_info("'
                          + target_table.replace('"', '""') + '");')
        elif not sample_ids:
            state = 'encoding_unobserved'
            columns = [column['name'] for column in target['schema']['columns']]
            if target_table.casefold() == product_table.casefold():
                columns = [name for name in columns if name in direct or name.casefold() in {
                    'ref_id', 'product_id', 'item_id', 'id', 'ttl', 'title', 'product_name'}]
            columns = columns[:8]
            observation['category_values_observation'] = {'table': target_table, 'columns': columns}
            objective += ('The candidate structure is complete. Observe its ACTUAL category labels, '
                          'path/level values and product-link keys using the known columns, retaining NULLs '
                          'and avoiding a guessed category filter. Its dataset role and product relationship '
                          'remain hypotheses. Suggested query: SELECT '
                          + ', '.join('"' + name.replace('"', '""') + '"' for name in columns)
                          + ' FROM "' + target_table.replace('"', '""') + '" LIMIT 5;')
        else:
            objective += ('Category representation values are now available at ' + json.dumps(sample_ids) + '. '
                          'Interpret the actual keys, labels and path/level values against the requested category. '
                          'Do not pair suffixes, substitute a title '
                          'LIKE condition, or equate main_cat to the task label without that evidence. '
                          'When membership is supported, preserve the product grain across taxonomy/attribute '
                          'rows, using DISTINCT product identity or EXISTS when appropriate. Preserve EVERY '
                          'original condition and statistic. ')
            state = 'observed_values_available'
            if pairing and pairing['matched_source_ids']:
                observation['relationship_source_ids'] = pairing['source_ids']
                objective += ('An actual relationship observation is available at '
                              + json.dumps(pairing['matched_source_ids']) + '. Interpret its category '
                              'values and matched product keys/titles as a qualified working pairing, '
                              'not a certified business mapping or full-table proof. If the examples '
                              'support the requested membership, advance the original statistic; '
                              'otherwise identify the actual contradiction and one different useful observation. '
                              'Do not repeat this sample or require another profile just because it was bounded. ')
            elif pairing and pairing['unmatched_source_ids']:
                state = 'pairing_unresolved'
                observation['relationship_source_ids'] = pairing['source_ids']
                unknown = sorted((item['table'] for item in options if 'schema' not in item),
                                 key=lambda table: (not bool(re.search(r'taxn|taxonom|categor', table, re.I)),
                                                    table.casefold()))
                objective += ('The bounded actual relationship observation at '
                              + json.dumps(pairing['unmatched_source_ids'])
                              + ' returned NULL product keys AND titles for every displayed category row. '
                              'This sample does not establish a pairing to the selected product group; '
                              'it proves neither whole-table zero coverage nor that another candidate is correct. '
                              'Do not compute on this unmatched pair or repeat its leading sample. ')
                if unknown:
                    observation['category_structure_observation'] = unknown[0]
                    objective += ('Inspect another actual catalog-backed structure. Suggested query: '
                                  'PRAGMA table_info("' + unknown[0].replace('"', '""') + '"); '
                                  'Its name and suffix locate a discovery candidate only. ')
                else:
                    objective += ('No unknown category structure remains in this consultation. State the '
                                  'specific unresolved pairing; a different observed-key coverage measurement '
                                  'or a sample of actually matched records may distinguish an orphan prefix. ')
            elif pairing:
                state = 'relationship_unverified'
                if pairing['query']:
                    observation['category_relationship_observation'] = {
                        key: pairing[key] for key in
                        ('query', 'product_table', 'category_table', 'product_key', 'category_key')}
                    objective += ('The category values have no actual relationship observation to this '
                                  'product group. The complete schemas expose a same-named candidate key '
                                  'against the observed single-column product primary key; names alone '
                                  'do not establish the relationship. Observe category keys/values together '
                                  'with matching or NULL product keys and titles. Suggested query: '
                                  + pairing['query'] + ' Interpret its actual rows before computing. ')
                else:
                    objective += ('The product key or its same-named category counterpart is missing or '
                                  'ambiguous in the observed complete schemas. Keep this relationship '
                                  'unresolved; do not invent a key or treat a guessed main_cat predicate as '
                                  'the category membership. Explain the missing key evidence and choose '
                                  'a justified new observation using the actual catalog or known fields. ')
            else:
                objective += ('These category values are on the product records themselves; a cross-table '
                              'relationship observation is unnecessary. Interpret their actual encoding '
                              'and taxonomy level before using a membership predicate. ')
            if contract['required'].get('category_relative_mean'):
                objective += (' Use one eligible-products CTE for the SAME non-zero-price category population. '
                              'Its category-wide AVG, percentage denominator and above-average numerator '
                              'must all use that same cohort, without duplicated taxonomy/attribute rows. '
                              'Use REAL arithmetic for the percentage and round the final scalar as requested; '
                              'a zero denominator is undefined, not a supported zero percentage.')
        price = next((item for item in decisions if item['decision'] == 'price_representation'
                      and item['table'].casefold() == product_table.casefold()), None)
        if price:
            source_ids = list(dict.fromkeys([*source_ids, *price['source_ids']]))
        if price and price['state'] != 'observed_values_available':
            # The next category decision resumes when this actual price
            # prerequisite arrives, rather than disappearing after the profile.
            observation = {'prerequisite_price': {key: price[key] for key in
                           ('table', 'columns', 'state', 'relationship_query')}}
            state = price['state']
            objective = price['objective']
        price_summary = (' Established price observations: ' + json.dumps({
            key: price[key] for key in ('source_ids', 'coverage_counts', 'scale_comparisons') if key in price})
            + '. Retain prices present only in the more populated representation when these are alternate '
            'encodings of the requested price. Use the observed scale with CAST(price AS REAL) or a REAL '
            'divisor; do not truncate integer conversions. These observations do not certify units or origin. '
            'Reuse them without repeating price discovery. '
            if price and price['state'] == 'observed_values_available' else '')
        result.append({'decision': 'category_representation', 'table': product_table,
                       'representation_table': target_table, 'state': state,
                       'value_source_ids': sample_ids,
                       'source_ids': source_ids, **observation,
                       'objective': objective + price_summary})
    return result


def _property_decisions(task, evidence, *, new_source_ids=(), separate_datasets=False, focus_tables=()):
    """Compose narrow observed properties into the next unresolved question.

    These locators do not learn business meanings from a field name. Values,
    NULL qualifications and metadata remain in their original public sources.
    """
    contract = build_task_contract(task)
    properties = [(source_id, item) for source_id, projection in evidence for item in _properties_of(projection)]
    schemas = [(source_id, item) for source_id, item in properties if item['kind'] == 'table_schema']
    profiles = [(source_id, item) for source_id, item in properties if item['kind'] == 'categorical_profile']
    decisions = []
    if separate_datasets and contract['datasets']:
        candidates = {}
        for schema_id, schema in schemas:
            if schema.get('complete'):
                candidates[schema['table'].casefold()] = {'table': schema['table'],
                    'names': [column['name'] for column in schema.get('columns', [])],
                    'source_ids': [schema_id]}
        for source_id, projection in evidence:
            action = projection.get('action') or {}
            sql = action.get('content', '')
            if (projection.get('outcome') != 'success' or not isinstance(sql, str)
                    or len(_query_tables(action)) != 1
                    or _tokens(sql).count(('id', 'select')) != 1
                    or re.search(r'\b(?:count|avg|sum|min|max|total)\s*\(', sql, re.I)):
                continue
            headers, rows = _rows(projection.get('observation', ''))
            if not rows or not any(name.casefold() in {'ttl', 'title', 'product_name'} for name in headers):
                continue
            table = _query_tables(action)[0]
            # Returned columns establish only this observed record shape, not
            # a complete schema. They still support discussion of its values.
            candidate = candidates.setdefault(table, {'table': table, 'names': [], 'source_ids': []})
            candidate['names'] = list(dict.fromkeys([*candidate['names'], *(name.casefold() for name in headers)]))
            candidate['source_ids'].append(source_id)
        for candidate in candidates.values():
            names = candidate['names']
            categories = [name for name in names if name in {
                'main_cat', 'main_category', 'category', 'department', 'dataset', 'dataset_name'}]
            titles = [name for name in names if name in {'ttl', 'title', 'product_name'}]
            price_fields = [name for name in names
                            if re.search(r'(?:^|_)(?:prc|price|cost)(?:_|$)', name, re.I)]
            product_attributes = set(names).intersection({
                'str_nm', 'store_name', 'brand', 'brand_name', 'manufacturer',
                'feat_lst', 'features', 'desc_txt', 'description', 'avg_rtg', 'rtg_ct'})
            # A review can also have ttl/title. Its body, rating and product
            # link do not make that text a product title or dataset evidence.
            if not titles or not (categories or price_fields or product_attributes):
                continue
            prices = price_fields if contract['required']['price'] else []
            fields = [*titles, *categories, *prices]
            catalog_ids = [source_id for source_id, item in properties if item['kind'] == 'table_list'
                           and candidate['table'] in item.get('tables', [])]
            stem = re.sub(r'\d+$', '', candidate['table']).casefold()
            alternatives = sorted({table for _, item in properties if item['kind'] == 'table_list'
                                   for table in item.get('tables', [])
                                   if table.casefold() != candidate['table'].casefold()
                                   and re.sub(r'\d+$', '', table).casefold() == stem})
            discovery = []
            for table in alternatives:
                structure = next((schema for _, schema in reversed(schemas)
                                  if schema['table'].casefold() == table.casefold()
                                  and schema.get('complete')), None)
                quoted = '"' + table.replace('"', '""') + '"'
                if structure is None:
                    discovery.append('PRAGMA table_info(' + quoted + ');')
                else:
                    fields_ = [column['name'] for column in structure.get('columns', [])
                               if column['name'].casefold() in {'ttl', 'title', 'product_name',
                                                              'main_cat', 'main_category', 'category'}
                               or re.search(r'(?:^|_)(?:prc|price|cost)(?:_|$)', column['name'], re.I)]
                    if fields_:
                        discovery.append('SELECT ' + ', '.join('"' + name.replace('"', '""') + '"'
                                         for name in fields_) + ' FROM ' + quoted + ' LIMIT 5;')
            samples = []
            for source_id, projection in evidence:
                action = projection.get('action') or {}
                sql = action.get('content', '')
                if (projection.get('outcome') != 'success' or not isinstance(sql, str)
                        or _query_tables(action) != [candidate['table'].casefold()]
                        or ('id', 'where') in _tokens(sql)
                        or re.search(r'\b(?:count|avg|sum|min|max|total)\s*\(', sql, re.I)):
                    continue
                headers, rows = _rows(projection.get('observation', ''))
                # Missing category/price projections remain separate questions;
                # they do not erase an unfiltered product-title observation.
                if rows and set(titles).intersection(header.casefold() for header in headers):
                    samples.append(source_id)
            decisions.append({'decision': 'dataset_representation', 'table': candidate['table'],
                'columns': fields, 'category_columns': categories,
                'state': 'observed_values_available' if samples else 'encoding_unobserved',
                'source_ids': list(dict.fromkeys([*candidate['source_ids'], *samples, *catalog_ids])),
                'discovery_commands': discovery,
                'objective': (
                    'The public environment has separate datasets, each with its own table group. '
                    'The requested dataset is ' + json.dumps(contract['datasets']) + '. '
                    'Assess candidate product table ' + json.dumps(candidate['table'])
                    + ' using its product-title observations ' + json.dumps(samples) + '. '
                    + ('Representative product titles are already observed. First name two concrete '
                       'product types from DIFFERENT rows of those TITLES and explain which declared '
                       'dataset the sample supports. Assess the whole visible sample, including later '
                       'rows; one ambiguous product or one main_cat label cannot decide its role. '
                       'If those products support the requested dataset, keep this table and advance '
                       'the next missing original-task condition. Do not inspect another product group '
                       'merely to find a matching main_cat label. For a review task, prices describe '
                       'products while review dates and review-row counts require a review relation; '
                       'inspect that missing relation from the catalog instead of looking for a review '
                       'date in a known product schema. For unknown structure use PRAGMA table_info, '
                       'rather than SELECT *: review bodies can consume the entire observation budget. '
                       'For value inspection project only the needed identifiers, candidate links and '
                       'time fields, using observed column names. This is a working interpretation of observed '
                       'records, not an identity certified by a field spelling. Each dataset may '
                       'contain many internal main_cat labels; their variation is expected and does not '
                       'disqualify the table or mean that it merges datasets. The task does not require '
                       'a table exclusively bearing one main_cat label. If the sample belongs to another '
                       'dataset or remains ambiguous, use the observed catalog to inspect another '
                       'candidate table, rather than filtering this table to a matching label. '
                       'Other catalog names with a similar stem are discovery candidates only: '
                       + json.dumps(alternatives) + '. Exact discovery options from the observed catalog '
                       '(these do not establish their dataset): ' + json.dumps(discovery) + '. '
                       'For example, pencils and staplers support office products even when a main_cat '
                       'label says All Electronics; USB cables and computer displays support electronics. '
                       'If the titles support another dataset, start with Suggested query: and one of '
                       'the unexecuted discovery options. Inspect unknown structure before assuming columns. '
                       'Do not repeat the same sample. '
                       if samples else
                       'Use one Suggested query: with a bounded, UNFILTERED SELECT of the observed '
                       'product title and candidate value fields ' + json.dumps(fields) + ' FROM '
                       + json.dumps(candidate['table']) + ' to identify its records. Retain NULLs. '
                       'Judge dataset identity from the product types in the titles; do not add a '
                       'main_cat label merely to match the task wording. ')
                    + 'A guessed category equality returning zero does not prove the requested dataset '
                    'has no records or prices. A category label within a table is not the dataset itself: '
                    'do not restrict a whole-dataset task to one matching main_cat value. Keep any '
                    'additional category restriction explicitly requested by the original task. Use '
                    'observed records to test dataset identity, never numeric table suffixes.')})
        if (re.search(r'\breviews?\b', contract['task'], re.I)
                and not (contract['required']['time'] or contract['required']['price']
                         or contract['required']['active_status']
                         or contract['required'].get('product_review_conditions'))):
            product_decisions = list(decisions)
            for schema_id, schema in schemas:
                names = [column['name'] for column in schema.get('columns', [])]
                table = schema['table']
                if (not schema.get('complete')
                        or not set(names).intersection({'body', 'review_body', 'review_text', 'rtg', 'rating', 'vrf'})
                        or any(item['table'].casefold() == table.casefold() for item in product_decisions)):
                    continue
                review_ids = [source_id for source_id, projection in evidence
                              if projection.get('outcome') == 'success'
                              and _query_tables(projection.get('action')) == [table.casefold()]]
                # Product records can identify a candidate product group, but
                # do not identify this review table without an observed link.
                if product_decisions:
                    product = product_decisions[-1]
                    decisions.append({**product, 'table': table,
                        'record_kind': 'review', 'observation_table': product['table'],
                        'source_ids': list(dict.fromkeys([schema_id, *review_ids, *product['source_ids']])),
                        'objective': ('The dataset applicability of ' + json.dumps(table) + ' remains unresolved. '
                            'Its review title, body, rating and verification-marker distribution are not '
                            'product-category evidence. First assess the observed candidate product records. '
                            + product['objective'] + ' A supported product-group role does not establish '
                            'that this review table belongs to that group. Before the review statistic, '
                            'observe its actual product relation using the known keys and bounded records; '
                            'keep that relationship a hypothesis until supported. Never pair table suffixes.')})
                    continue
                catalog = [(source_id, item) for source_id, item in properties if item['kind'] == 'table_list']
                complete = {item['table'].casefold() for _, item in schemas if item.get('complete')}
                unknown = {name for _, item in catalog for name in item.get('tables', [])
                           if name.casefold() not in complete and not name.casefold().startswith('sqlite_')}
                # Physical names select a structure to inspect, not a dataset
                # or a relationship. In particular, no suffix pairs the tables.
                targets = sorted(unknown, key=lambda name: (
                    not bool(re.search(r'(?:^|_)(?:items?|products?|catalog|inventory|stock)(?:_|\d|$)', name, re.I)),
                    name.casefold()))
                quote = lambda name: '"' + name.replace('"', '""') + '"'
                fields = [name for name in names if name in {
                    'id', 'item_id', 'ref_id', 'product_id', 'ttl', 'title', 'body', 'review_body', 'review_text'}]
                if targets:
                    target = targets[0]
                    command = 'PRAGMA table_info(' + quote(target) + ');'
                    state = 'structure_unobserved'
                    catalog_ids = [source_id for source_id, item in catalog if target in item.get('tables', [])]
                else:
                    target = table
                    expressions = [('substr(' + quote(name) + ',1,160) AS review_excerpt'
                                    if name in {'body', 'review_body', 'review_text'} else quote(name))
                                   for name in fields]
                    if not expressions:
                        continue
                    command = 'SELECT ' + ', '.join(expressions) + ' FROM ' + quote(table) + ' LIMIT 5;'
                    state = 'encoding_unobserved'
                    catalog_ids = []
                decisions.append({'decision': 'dataset_representation', 'table': table,
                    'record_kind': 'review', 'columns': fields if target == table else [],
                    'category_columns': [], 'state': state,
                    'source_ids': list(dict.fromkeys([schema_id, *review_ids, *catalog_ids])),
                    'discovery_commands': [command],
                    'objective': ('The requested dataset is ' + json.dumps(contract['datasets']) + '. '
                        'The observed review schema and verification-marker distribution do not identify '
                        'its dataset. Review titles are not representative product titles. Advance dataset '
                        'applicability before computing the review statistic. Give one Suggested query: '
                        + command + (' This catalog-backed candidate has unknown structure; inspect it '
                        'before assuming product columns. Its name and numeric suffix establish neither '
                        'category nor a relation to the review table.' if targets else
                        ' These bounded review identifiers and short excerpts can provide discovery hints '
                        'only. Keep dataset identity a hypothesis; use actual product metadata and an '
                        'observed relation to support it, rather than certifying it from review wording.')
                        + ' Keep the original verification, body and statistic conditions for the later measurement.')})
    if contract['required']['time'] and not contract['required'].get('year_coverage'):
        for schema_id, schema in schemas:
            columns = [column['name'] for column in schema.get('columns', []) if re.search(
                r'(?:^|_)(?:ts|date|time|timestamp|year|month)(?:_|$)|posted|logged|created',
                column['name'], re.I)]
            if not columns or not schema.get('complete'):
                continue
            samples = []
            for source_id, projection in evidence:
                action = projection.get('action') or {}
                sql = action.get('content', '')
                if (projection.get('outcome') != 'success' or not isinstance(sql, str)
                        or _query_tables(action) != [schema['table'].casefold()]):
                    continue
                headers, rows = _rows(projection.get('observation', ''))
                names = {value for kind, value in _tokens(sql) if kind == 'id'}
                raw_sample = (not re.search(r'\b(?:count|avg|sum|min|max|total)\s*\(', sql, re.I)
                              and {column.casefold() for column in columns}.issubset(
                                  header.casefold() for header in headers))
                raw_profile = ({'min', 'max'}.issubset(names)
                               and set(column.casefold() for column in columns).issubset(names)
                               and not names.intersection({'strftime', 'date', 'datetime'}))
                if rows and (raw_sample or raw_profile):
                    samples.append(source_id)
            decisions.append({'decision': 'time_representation', 'table': schema['table'],
                'columns': columns, 'state': 'observed_values_available' if samples else 'encoding_unobserved',
                'source_ids': list(dict.fromkeys([schema_id, *samples])),
                'objective': (
                    'Actual raw time values are already observed. Use them to test the date conversion '
                    'before measuring the requested date range or month. Begin the next command with '
                    'Suggested query: and end that single SQL statement with a semicolon, so the '
                    'actual result can continue this investigation. INTEGER does not mean seconds: '
                    'unixepoch expects seconds, while millisecond values require conversion. A wrong '
                    'conversion can produce NULL dates and a misleading zero count. Compare the raw '
                    'values and candidate decoded dates on the same records if the encoding remains '
                    'uncertain. A leading LIMIT sample can miss a second encoding: check the full '
                    'raw range and type/digit-length groups before applying one unit to every row. '
                    'If representations coexist, decode each row according to its observed format '
                    'rather than dividing every timestamp by the same constant. SQLite date functions '
                    'return NULL outside their supported calendar range; a very large future epoch '
                    'must not disappear from a future-date count just because decoding returns NULL. '
                    'SQLite has no milliseconds date modifier: test milliseconds with '
                    "datetime(raw / 1000.0, 'unixepoch'), not a 'milliseconds' modifier. "
                    'For an established numeric epoch unit, compare RAW timestamps to the requested '
                    'boundary generated from its ISO date in SQL and scaled to that same unit. This '
                    'also avoids inventing a numeric epoch constant for the wrong calendar year. '
                    'A whole calendar year uses >= January 1 of that year AND < January 1 of the '
                    'following year; BETWEEN January 1 AND December 31 on datetime values omits '
                    'most of the last day. '
                    'Do not silently reinterpret large outliers as another unit. Then measure the task. '
                    'Keep dataset identity separate; do not switch tables merely because a count is zero.'
                    if samples else
                    'The complete structure supplies candidate time fields: ' + json.dumps(columns) + '. '
                    'Their declared types do not establish units or encoding. First give one Suggested '
                    'query: to profile the RAW time fields, retaining NULLs: group by storage type '
                    'and digit/string length, showing COUNT(*), raw MIN and MAX in each group. This '
                    'tests the full column for mixed encodings; the first few rows alone cannot do so. '
                    'Do not guess unixepoch seconds or filter dates before observing these values. '
                    'A zero from an untested conversion does not establish '
                    'absence of the requested dates. Use observed identifiers; dataset identity remains '
                    'a separate question.')})
    if contract['required'].get('year_coverage'):
        review_times = [{'table': schema['table'],
                         'columns': [column['name'] for column in schema.get('columns', [])
                                     if re.search(r'year|date|time|posted|created|logged|^ts$', column['name'], re.I)],
                         'source_id': source_id}
                        for source_id, schema in schemas]
        review_times = [item for item in review_times if item['columns']]
        entity_keys = [{'table': profile['table'], 'column': profile['column'],
                        'values': profile['values'], 'source_id': source_id}
                       for source_id, profile in profiles
                       if profile['column'] in {'attr_key', 'attribute_key'}
                       and any(value.casefold() in {'brand', 'brand name', 'brand_name'}
                               for value in profile['values'])
                       and any(schema['table'] == profile['table'] for _, schema in schemas)]
        entity_sources = [source_id for source_id, projection in evidence
                          if projection.get('outcome') == 'success'
                          and not re.search(r'\b(?:count|avg|sum|min|max|total)\s*\(',
                                            (projection.get('action') or {}).get('content', ''), re.I)
                          and any(
                              kind in {'id', 'literal'} and value.casefold() in {'brand', 'brand_name'}
                              for kind, value in _tokens((projection.get('action') or {}).get('content', '')))]
        time_samples = []
        complete_years = []
        for item in review_times:
            for column in item['columns']:
                if not re.search(r'year', column, re.I):
                    continue
                expected = _tokens(f"SELECT COUNT(*) FROM {item['table']} WHERE {column} IS NULL")
                for source_id, projection in evidence:
                    action = projection.get('action') or {}
                    actual = [token for token in _tokens(action.get('content', ''))
                              if token != ('symbol', ';')]
                    if projection.get('outcome') != 'success' or actual != expected:
                        continue
                    _, rows = _rows(projection.get('observation', ''))
                    if rows == [['0']]:
                        complete_years.append({'table': item['table'], 'column': column, 'source_id': source_id})
        for source_id, projection in evidence:
            sql = (projection.get('action') or {}).get('content', '')
            if (projection.get('outcome') != 'success' or not isinstance(sql, str)
                    or re.search(r'\b(?:count|avg|sum|min|max|total)\s*\(', sql, re.I)):
                continue
            headers, rows = _rows(projection.get('observation', ''))
            tokens = _tokens(sql)
            references = _column_references(tokens)
            if (rows and tokens.count(('id', 'select')) == 1 and any(
                    item['table'].casefold() in _query_tables(projection.get('action'))
                    and (_simple_scope(tokens) or all(
                        (item['table'].casefold(), column.casefold()) in references
                        for column in item['columns']))
                    and {column.casefold() for column in item['columns']}.issubset(
                        {name.casefold() for name in headers})
                    for item in review_times)):
                time_samples.append(source_id)
        if entity_sources or review_times:
            decisions.append({'decision': 'entity_year_coverage',
                'state': 'population_unverified' if entity_sources else 'entity_unobserved',
                'entity': contract['grain'], 'years': contract['required']['year_coverage'],
                'entity_observations': entity_sources,
                'entity_key_candidates': entity_keys,
                'review_time_candidates': review_times,
                'review_time_observations': time_samples,
                'complete_year_columns': complete_years,
                'source_ids': list(dict.fromkeys([*entity_sources, *time_samples,
                                                  *(item['source_id'] for item in entity_keys),
                                                  *(item['source_id'] for item in [*review_times, *complete_years])])),
                'objective': (('Entity values have been observed; the missing information is their associated '
                              'review-year coverage, not another entity-name list. Count ' + contract['grain']
                              + ' having at least one linked review in EACH requested year: '
                              + ', '.join(contract['required']['year_coverage']) + '. Different products of one '
                              'brand can jointly supply those years. Entity names are not years: do not compare '
                              'brand values to year strings or count product IDs instead of brands. A year IN '
                              'filter alone means ANY year, not EACH year. Group linked reviews by brand and '
                              'require COUNT(DISTINCT derived_review_year) = '
                              + str(len(contract['required']['year_coverage']))
                              + ' within the requested year set, or use an equivalent per-year condition. Reuse the '
                              'known entity representation and observed review-time candidates. '
                              + ('Time values have been observed. Give one scalar-count statement with '
                                 'three scopes: (1) a review CTE derives one year ONCE, using per-review '
                                 'COALESCE/CASE across the populated time fields and CAST of the WHOLE '
                                 'result AS INTEGER; strftime returns TEXT. A single year field is sufficient '
                                 'only with cited full-table evidence that it covers every review. '
                                 '(2) JOIN the entity/product relation to the review CTE, preserving the '
                                 'observed entity-key predicate. Filter the derived INTEGER year to the '
                                 'requested set BEFORE grouping only by brand, and use that SAME derived '
                                 'year in HAVING COUNT(DISTINCT derived_review_year) = '
                                 + str(len(contract['required']['year_coverage'])) + '. '
                                 '(3) wrap those qualifying brand groups in SELECT COUNT(*) FROM (...). '
                                 'Do not return a per-brand list or count product IDs; public rows are capped. '
                                 'Exclude NULL/blank entity values. Keep unverified source/link coverage '
                                 'explicit; the measurement structure does not establish it.'
                                 if time_samples else
                                 'The next missing observation is actual time values and NULLs, not another '
                                 'count. Give one bounded SELECT of the product-link key and ALL candidate '
                                 'review time fields side by side, using LIMIT. Include missing-field cases; '
                                 'do not filter to requested years or exclude NULL time fields before their '
                                 'encoding has been observed. Do not propose a final aggregate yet.')
                              + ' Keep dataset identity and link meanings explicit. Give one Suggested query:.'
                              ) if entity_sources else
                              'No actual brand-to-product representation has been observed. Product IDs '
                              'cannot count brands. First observe the entity representation itself: one '
                              'bounded SELECT with the product-link key and attribute key/value or brand '
                              'column from ONE candidate entity table. Include LIMIT and retain NULLs. '
                              'Review times and links to other tables remain a later observation; do not '
                              'assume those joins in this first sample. Reuse the observed schema and exact '
                              'key spellings in entity_key_candidates, citing their schema and label source '
                              'IDs. Distinct key labels are not equivalent concepts. If structure is '
                              'unknown, give its PRAGMA instead. Reply with one brief sentence about this '
                              'gap, then Suggested query: and the exact SQL; omit restating the plan.')})
    if contract['required']['price']:
        complete_tables = {schema['table'].casefold() for _, schema in schemas if schema.get('complete')}
        partial_prices = {}
        for source_id, projection in evidence:
            action = projection.get('action') or {}
            tables = _query_tables(action)
            sql = action.get('content', '')
            if (projection.get('outcome') != 'success' or len(tables) != 1
                    or tables[0] in complete_tables
                    or not isinstance(sql, str) or _tokens(sql).count(('id', 'select')) != 1
                    or re.search(r'\b(?:count|avg|sum|min|max|total)\s*\(', sql, re.I)):
                continue
            headers, rows = _rows(projection.get('observation', ''))
            prices = [name for name in headers
                      if re.search(r'(?:^|_)(?:prc|price|cost)(?:_|$)', name, re.I)]
            if rows and prices:
                item = partial_prices.setdefault(tables[0], {'columns': [], 'source_ids': []})
                item['columns'] = list(dict.fromkeys([*item['columns'], *prices]))
                item['source_ids'].append(source_id)
        for table, partial in partial_prices.items():
            # A sample exposes its selected fields, not all representations or
            # declared types. This applies even when only one price is visible.
            quoted = '"' + table.replace('"', '""') + '"'
            decisions.append({'decision': 'price_structure_unobserved', 'table': table,
                'columns': partial['columns'], 'state': 'structure_unobserved',
                'source_ids': partial['source_ids'],
                'objective': 'Price fields appear in a public sample, but the complete structure of '
                             + json.dumps(table) + ' has not been observed. A single sampled price field '
                             'does not rule out another price representation or establish its units. '
                             'Give one Suggested query: PRAGMA table_info(' + quoted + '); '
                             'Use the resulting names and types to choose a value observation. '
                             'Do not infer dataset identity, category or dollar units from field names.'})
        for schema_id, schema in schemas:
            prices = [column['name'] for column in schema.get('columns', [])
                      if re.search(r'(?:^|_)(?:prc|price|cost)(?:_|$)', column['name'], re.I)]
            if len(prices) < 2 or not schema.get('complete'):
                continue
            samples, null_samples, coverage, measurements, relationships = [], [], [], [], []
            coverage_counts, scale_comparisons, nonconstant_comparisons = {}, [], []
            for source_id, projection in evidence:
                action = projection.get('action') or {}
                sql = action.get('content', '')
                if (projection.get('outcome') != 'success' or not isinstance(sql, str)
                        or schema['table'].casefold() not in _query_tables(action)):
                    continue
                headers, rows = _rows(projection.get('observation', ''))
                tokens = _tokens(sql)
                if re.search(r'\b(?:count|avg|sum|min|max|total)\s*\(', sql, re.I):
                    measurements.append(source_id)
                    if rows and price_coverage_profile(sql, schema['table'], prices):
                        coverage.append(source_id)
                        coverage_counts = (_price_coverage_counts(sql, projection.get('observation', ''),
                                                                  schema['table'], prices) or coverage_counts)
                    if rows and price_relationship_profile(sql, schema['table'], prices):
                        relationships.append(source_id)
                        comparisons = _price_ratio_comparisons(
                            sql, projection.get('observation', ''), schema['table'], prices)
                        scale_comparisons.extend(item for item in comparisons if 'ratio' in item)
                        nonconstant_comparisons.extend(item for item in comparisons if 'ratio' not in item)
                elif rows and all(name.casefold() in {header.casefold() for header in headers} for name in prices):
                    price_names = {name.casefold() for name in prices}
                    has_values = any(value.casefold() not in {'null', ''}
                                     for row in rows for header, value in zip(headers, row)
                                     if header.casefold() in price_names)
                    (samples if has_values else null_samples).append(source_id)
            quoted = '"' + schema['table'].replace('"', '""') + '"'
            profile = ('SELECT COUNT(*) AS total_rows, ' + ', '.join(
                'COUNT("' + name.replace('"', '""') + '") AS "' + name.replace('"', '""') + '_nonnull"'
                for name in prices) + ' FROM ' + quoted + ';')
            unequal_coverage = len(set(coverage_counts.values())) > 1
            comparison = None
            if unequal_coverage:
                # Select a comparison direction from measured coverage, never
                # from a field name or a benchmark-specific price mapping.
                ordered = sorted(prices, key=lambda name: -coverage_counts[name])
                reference = '"' + ordered[0].replace('"', '""') + '"'
                expressions = []
                for index, name in enumerate(ordered[1:], 1):
                    other = '"' + name.replace('"', '""') + '"'
                    ratio = 'CAST(' + reference + ' AS REAL)/NULLIF(' + other + ',0)'
                    expressions.extend([
                        'SUM(' + reference + ' IS NOT NULL AND ' + other + ' IS NULL) AS missing_' + str(index),
                        'SUM(' + other + ' IS NOT NULL AND ' + reference + ' IS NULL) AS reverse_missing_' + str(index),
                        'SUM(' + reference + ' !=0 AND ' + other + ' IS NULL) AS missing_nonzero_' + str(index),
                        'SUM(' + other + ' !=0 AND ' + reference + ' IS NULL) AS reverse_missing_nonzero_' + str(index),
                        'MIN(' + ratio + ') AS scale_min_' + str(index),
                        'MAX(' + ratio + ') AS scale_max_' + str(index)])
                comparison = 'SELECT ' + ', '.join(expressions) + ' FROM ' + quoted + ';'
            observed_columns = [column['name'] for column in schema['columns']
                                if column['name'] in prices or column['name'].casefold() in
                                {'ttl', 'title', 'main_cat', 'main_category', 'category'}]
            value_profile = ('SELECT ' + ', '.join('"' + name.replace('"', '""') + '"'
                                                  for name in observed_columns) + ' FROM ' + quoted
                             + ' WHERE (' + ' OR '.join('"' + name.replace('"', '""')
                                                       + '" IS NOT NULL' for name in prices) + ') LIMIT 5;')
            decisions.append({'decision': 'price_representation', 'table': schema['table'],
                'columns': prices, 'state': ('encoding_unobserved' if nonconstant_comparisons else
                                            'relationship_unverified' if unequal_coverage and not relationships else
                                            'observed_values_available' if coverage and samples else
                                            'population_unverified' if samples else 'encoding_unobserved'),
                'coverage_counts': coverage_counts, 'relationship_query': comparison,
                'scale_comparisons': scale_comparisons,
                'nonconstant_comparisons': nonconstant_comparisons,
                'column_types': {column['name'].casefold(): column.get('type', '')
                                 for column in schema.get('columns', []) if column['name'] in prices},
                'source_ids': list(dict.fromkeys([schema_id, *samples, *null_samples, *coverage, *measurements])),
                'objective': ('Whole-table MIN/MAX measured nonconstant candidate price ratios: '
                              + json.dumps(nonconstant_comparisons) + '. These fields are not established '
                              'as constant encodings of the same requested price. Their coverage or names '
                              'do not establish which version is the requested list price. Keep this '
                              'meaning unresolved; do not certify a field or propose the final statistic. '
                              + ('Paired populated values are already observed. Resolve their version '
                                 'meaning from observed metadata or other public task context; do not '
                                 'repeat the same samples or MIN/MAX profile.' if samples else
                                 'Previous all-NULL rows do not establish any price encoding. Observe '
                                 'candidate prices on populated records next. Suggested query: ' + value_profile)
                              if nonconstant_comparisons else
                              'The previous bounded sample contained NULL for every candidate price. '
                              'Those rows establish missingness, not price values or their encoding. '
                              'Retain that missingness evidence and inspect populated records instead of '
                              'repeating the leading rows. Suggested query: ' + value_profile
                              if null_samples and not samples and not (unequal_coverage and not relationships) else
                              'The observed whole-table non-NULL price counts are '
                              + json.dumps(coverage_counts) + '. They differ: choosing the less populated '
                              'field alone discards records that have another price. Verify the scale '
                              'relationship on ALL paired records and the direction of missing values '
                              'before a final aggregate. Give this single public observation, not the '
                              'final statistic yet. Suggested query: ' + comparison + ' '
                              'MIN/MAX equal on all nonzero pairs supports a constant scale on those '
                              'pairs; unequal scales need further interpretation. The field names alone '
                              'do not establish units or which version the task requests. '
                              if unequal_coverage and not relationships else
                              'Candidate prices have been sampled on the same records, but a bounded sample '
                              'does not establish full-population coverage. A convenient dollar-named field '
                              'may omit valid original prices. Before choosing a field for the final statistic, '
                              'measure non-NULL counts across the WHOLE table, without price/category filters. '
                              'Suggested query: ' + profile + ' Compare these counts with the paired values '
                              'to choose a representation or supported conversion that retains every eligible '
                              'price. Do not silently discard rows missing only a derived price. '
                              if samples and not coverage else
                              'Candidate price values and whole-table coverage are already observed. '
                              + ('Whole-table non-NULL counts: ' + json.dumps(coverage_counts) + '. '
                                 'Measured count order, largest first: '
                                 + json.dumps(sorted(coverage_counts, key=lambda name: -coverage_counts[name])) + '. '
                                 'Constant paired scales measured by whole-table MIN/MAX: '
                                 + json.dumps(scale_comparisons) + '. '
                                 'The scale/missingness comparison is also observed. Use it explicitly: '
                                 'a price present only in the more populated field must be retained when '
                                 'these are alternate encodings of the requested price. Convert that field '
                                 'using the measured scale, or use a supported fallback; a dollar suffix '
                                 'does not justify dropping those records. For any integer price scale '
                                 'conversion, use CAST(price AS REAL)/scale or a REAL divisor; integer '
                                 'division truncates fractional prices before the statistic. ' if unequal_coverage else '')
                              + 'Compare their '
                              'units, coverage and version relationship using those records before choosing the '
                              'requested price. Keep unsupported meanings explicit. Preserve the original '
                              'population, positive-price condition and inclusive/strict comparison in the '
                              'next computation; use one SQL statement for the required aggregate.' if samples else
                              'The current table already has complete structure with several possible price '
                              'representations: ' + json.dumps(prices) + '. A missing literal list_price column '
                              'does not justify switching to another table. Give one exact SELECT showing these '
                              'candidate fields side by side on the same representative records, with observed '
                              'title/category fields when available. Use a small LIMIT and no assumed category '
                              'filter. The values can distinguish scale, NULL coverage and version differences; '
                              'names alone establish neither the requested price nor its unit. A category label '
                              'inside a table does not establish that table as the entire requested dataset. '
                              'Lead with Suggested query: and explain only the information it would establish.')})
    counted_excerpt = next((item.get('task_excerpt', '') for item in contract['checklist']
                            if item['id'] == 'statistical_grain'), '')
    if contract['grain'] == 'attribute_rows' and re.search(r'\battributes?\b', counted_excerpt, re.I):
        # A catalog locates representations; it cannot assign current/older or
        # business populations. Keep the row-count objective distinct from the
        # product schemas and matching labels also visible to the helper.
        candidates = {}
        for catalog_id, catalog in properties:
            tables = (catalog.get('tables', []) if catalog['kind'] == 'table_list' else
                      [catalog['table']] if catalog['kind'] == 'table_schema' else [])
            for table in tables:
                if not re.search(r'(?:^|_)(?:attrs?|attributes?|properties)(?:_|$)', table, re.I):
                    continue
                candidate = candidates.setdefault(table, {'table': table, 'source_ids': []})
                if catalog_id not in candidate['source_ids']:
                    candidate['source_ids'].append(catalog_id)
        for table, candidate in candidates.items():
            known_schema = [source_id for source_id, schema in schemas
                            if schema['table'] == table and schema.get('complete')]
            candidate['state'] = 'structure_observed' if known_schema else 'structure_unobserved'
            candidate['source_ids'] = list(dict.fromkeys([*candidate['source_ids'], *known_schema]))
            candidate['observations'] = []
            for source_id, projection in evidence:
                action = projection.get('action')
                if (not isinstance(action, dict) or action.get('action') != 'QUERY'
                        or projection.get('outcome') != 'success'
                        or table.casefold() not in _query_tables(action)):
                    continue
                tokens = _tokens(action['content'])
                # Unlike missing-column inference, result-scope recognition
                # does not depend on aliases. Reject multiple SELECT scopes,
                # joins and set operations, but accept ordinary result aliases.
                if (tokens.count(('id', 'select')) != 1 or len(_query_tables(action)) != 1
                        or any(('id', word) in tokens for word in
                               ('with', 'join', 'union', 'except', 'intersect', 'over', 'filter'))):
                    continue
                count = any(tokens[index:index + 2] == [('id', 'count'), ('symbol', '(')]
                            for index in range(len(tokens)))
                count_tail = tokens[5:tokens.index(('id', 'from'))] if ('id', 'from') in tokens else None
                row_count = (tokens[:5] == [('id', 'select'), ('id', 'count'), ('symbol', '('),
                                          ('symbol', '*'), ('symbol', ')')]
                             and (count_tail == [] or count_tail is not None and (
                                 len(count_tail) == 1 and count_tail[0][0] == 'id'
                                 or len(count_tail) == 2 and count_tail[0] == ('id', 'as')
                                 and count_tail[1][0] == 'id')))
                if count and ('id', 'where') in tokens:
                    scope = 'filtered_count'
                elif row_count and not any(('id', word) in tokens for word in ('where', 'group', 'having')):
                    scope = 'table_row_count'
                elif any(('id', word) in tokens for word in ('count', 'avg', 'sum', 'min', 'max', 'total')):
                    continue
                else:
                    scope = 'records'
                candidate['observations'].append({'source_id': source_id, 'scope': scope})
                candidate['source_ids'].append(source_id)
            for source_id, projection in evidence:
                action = projection.get('action')
                if (not isinstance(action, dict) or action.get('action') != 'QUERY'
                        or projection.get('outcome') != 'success'):
                    continue
                arms = _union_all_arms(_tokens(action.get('content', '')))
                if (arms and len(arms) == 2
                        and all(any(_whole_table_count(arm, candidate_table)
                                    for candidate_table in candidates) for arm in arms)
                        and any(_whole_table_count(arm, table) for arm in arms)):
                    candidate['observations'].append({'source_id': source_id, 'scope': 'table_row_count'})
                    candidate['source_ids'].append(source_id)
            candidate['source_ids'] = list(dict.fromkeys(candidate['source_ids']))
        if candidates:
            def name_terms(text):
                return {'attribute' if word in {'attr', 'attrs', 'attributes'} else word.removesuffix('s')
                        for word in re.findall(r'[a-z0-9]+', text.casefold())}
            task_terms = name_terms(task)
            older_terms = {'old', 'older', 'legacy', 'previous', 'archive', 'archived', 'historical'}
            comparison = bool('current' in task_terms and task_terms & older_terms
                              and contract['required']['denominator'])
            # Rank discovery targets by the public wording, never by a private
            # category map or by interpreting a numeric suffix as identity.
            present = [item for item in candidates.values() if not name_terms(item['table']) & older_terms]
            primary = max(present if comparison and present else candidates.values(),
                          key=lambda item: len(name_terms(item['table']) & task_terms))
            previous = [item for item in candidates.values()
                        if item is not primary and name_terms(item['table']) & older_terms] if comparison else []
            companion = max(previous, key=lambda item: (
                len((name_terms(item['table']) & name_terms(primary['table'])) - {'attribute', 'product'}),
                len(name_terms(item['table']) & task_terms)), default=None)
            pair = [primary, companion] if companion else []
            measured = lambda item: [entry['source_id'] for entry in item['observations']
                                     if entry['scope'] == 'table_row_count']
            focus = companion if companion and measured(primary) and not measured(companion) else primary
            known = [item['table'] for item in candidates.values() if item['state'] == 'structure_observed']
            unknown = [item['table'] for item in candidates.values() if item['state'] == 'structure_unobserved']
            observations = [item for candidate in candidates.values() for item in candidate['observations']]
            filtered = [item['source_id'] for item in observations if item['scope'] == 'filtered_count']
            objective = ['The task counts attribute data rows, not products or distinct product IDs.',
                         'Discovery target from lexical task/name relevance, not verified feed identity: '
                         + json.dumps(focus['table']) + '.',
                         'Complete attribute structure is known for: ' + json.dumps(known) + '.',
                         'Attribute candidates with unknown structure: ' + json.dumps(unknown) + '.']
            if pair:
                objective.append('Feed comparison discovery candidates: ' + json.dumps([item['table'] for item in pair])
                                 + '. The second name has an older/legacy marker and shared name tokens; this '
                                 'prioritizes discovery, not verified feed roles or dataset identity. An arbitrary '
                                 'other attribute table is not thereby the older export.')
            if filtered:
                objective.append('Filtered counts at ' + ', '.join(filtered) + ' establish only their WHERE scope. '
                                 'Even zero does not establish that the table is empty or its dataset absent. '
                                 'An attribute key/value category predicate needs an observed mapping, not a guessed label.')
            focus_counts = measured(focus)
            if pair and all(measured(item) for item in pair):
                objective.append('Both candidate table row counts are already observed: '
                                 + json.dumps({item['table']: measured(item) for item in pair})
                                 + '. Reuse both operands for the requested comparison; do not introduce a third '
                                 'attribute table. Keep any unverified role or dataset interpretation explicit.')
            elif companion and focus is companion:
                objective.append('The next missing measurement is the second candidate row count AND the '
                                 'requested numeric comparison. The first count is already observed at '
                                 + ', '.join(measured(primary)) + '. Give one SQL statement returning the '
                                 'second whole-table count and the requested rounded comparison, using that '
                                 'cited first operand and real division in the original operand order. A standalone '
                                 'denominator count leaves the arithmetic unobserved. Keep feed roles as hypotheses '
                                 'and preserve any row filters actually requested by the original task.')
            elif focus_counts:
                objective.append('A whole-table row count for this candidate is already observed at '
                                 + ', '.join(focus_counts) + '; reuse it. For a comparison, obtain an unmeasured '
                                 'candidate count rather than repeating this operand. Keep counts labeled by table '
                                 'until their requested feed roles and dataset applicability are supported.')
            elif pair and all(item['state'] == 'structure_observed' for item in pair):
                objective.append('Both candidate attribute tables have complete observed structure, and the task '
                                 'asks for their relative row counts. The next useful observation is the requested '
                                 'measurement, not another schema or sample lookup. Give one SQL statement returning '
                                 'each candidate whole-table COUNT(*) and the requested rounded comparison, using '
                                 'real division and the original operand order. A single COUNT leaves the comparison '
                                 'unobserved. Do not add a category or attr_key filter unless the task requests it and '
                                 'public evidence identifies the relevant field and value; a matching product label '
                                 'does not define an attribute-row subset. Keep feed roles and dataset applicability '
                                 'as hypotheses until supported, and preserve any row filters actually requested by '
                                 'the original task.')
            elif pair:
                objective.append('The task asks for the relative sizes of these two candidate attribute feeds; '
                                 'their names are discovery hints, not verified feed roles. The next useful observation '
                                 'is the requested measurement, not another schema or sample lookup. '
                                 'Do not spend another query sampling rows before measuring a task that asks for row '
                                 'counts. Give one SQL statement returning both whole-table row counts AND their '
                                 'requested rounded comparison, using real division and the original operand order. '
                                 'A single COUNT leaves the comparison unobserved. Do not add a category or attr_key '
                                 'filter unless the task requests it and public evidence identifies the relevant field '
                                 'and value; a matching product label does not define an attribute-row subset. '
                                 'Keep feed roles and dataset applicability as hypotheses until supported, and '
                                 'preserve any row filters actually requested by the original task.')
            elif any(item['scope'] == 'records' for item in focus['observations']):
                objective.append('Representative records of this target are already observed. The next missing '
                                 'measurement is its whole-table attribute row count, not a count of a guessed '
                                 'category key/value. Measure candidate row counts separately as exploratory '
                                 'operands; their feed roles and dataset applicability remain hypotheses until supported. '
                                 'A record used to recognize a dataset does not restrict a feed-size count to that '
                                 'attribute key: the feed also includes its other attribute rows. Counting only '
                                 'category/ranking-key records measures a different subset. Preserve any row '
                                 'filters actually requested by the original task.')
            elif focus['state'] == 'structure_unobserved':
                objective.append('The next information goal is this target\'s unknown structure. Give one exact '
                                 'schema observation command for this table; do not substitute a filtered count '
                                 'or ask the main agent which table/column to explore.')
            else:
                objective.append('The next information goal is representative records of this target. Reuse its '
                                 'complete known structure to observe actual keys/values without an assumed category '
                                 'predicate. Do not repeat its structure observation.')
            objective.append('Candidate names are discovery hints only; dataset identity and requested feed roles '
                             'remain unestablished by names alone. A matching product category label does not '
                             'identify an attribute population. Lead your reply with Suggested query: followed by one exact '
                             'public command. Then give one short sentence describing only the new information '
                             'it would establish, with supporting source IDs; avoid restating the whole task.')
            decisions.append({'decision': 'attribute_row_population',
                'state': 'population_unverified' if observations else 'population_unobserved',
                'focus_table': focus['table'],
                'comparison_candidates': [item['table'] for item in pair],
                'candidates': list(candidates.values()),
                'source_ids': list(dict.fromkeys(source_id for item in candidates.values()
                                                for source_id in item['source_ids'])),
                'objective': ' '.join(objective)})
    decisions.extend(_condition_decisions(contract, properties))
    decisions.extend(_category_decisions(contract, evidence, decisions, focus_tables))
    if (re.search(r'\bbrands?\b', task, re.I) and not any(
            column['name'].casefold() in {'brand', 'brand_name'}
            for _, schema in schemas for column in schema.get('columns', []))):
        catalogs = [(source_id, item) for source_id, item in properties if item['kind'] == 'table_list']
        no_literal_brand = [(source_id, schema) for source_id, schema in schemas if schema.get('complete')
                            and not any(column['name'].casefold() in {'brand', 'brand_name'} for column in schema.get('columns', []))]
        if no_literal_brand:
            for catalog_id, catalog in catalogs:
                for table in catalog.get('tables', []):
                    if not re.search(r'(?:^|_)(?:attrs?|attributes?|properties)(?:_|$)', table, re.I):
                        continue
                    known_schema = [(source_id, item) for source_id, item in schemas if item['table'] == table and item.get('complete')]
                    decisions.append({'decision': 'attribute_representation', 'table': table,
                        'state': 'structure_observed' if known_schema else 'structure_unobserved',
                        'source_ids': list(dict.fromkeys([catalog_id, no_literal_brand[0][0], *(source_id for source_id, _ in known_schema)])),
                        'objective': ('The attribute table structure is already complete in the cited schema. '
                                      'The requested concept may be a row key in a key/value representation, rather than a column. '
                                      'Use the observed fields to inspect actual keys/values and representative records of this dataset. '
                                      'Do not recheck schema or assume the table suffix identifies its category; '
                                      'its dataset identity and join coverage remain unresolved.' if known_schema else
                                      'A known complete schema lacks a literal brand/brand_name field; this does not prove brands absent. '
                                      'The catalog exposes an attribute table whose structure is not yet known. '
                                      'Inspect that representation before guessing more brand columns; its dataset identity remains unresolved.')})
    relation = _review_relation_decision(contract, evidence, focus_tables, separate_datasets=separate_datasets)
    if relation:
        price = next((item for item in decisions if item['decision'] == 'price_representation'
                      and item['table'].casefold() == relation['product_table']), None)
        if price:
            relation['source_ids'] = list(dict.fromkeys([*relation['source_ids'], *price['source_ids']]))
            if (relation['state'] != 'pairing_unresolved' and not relation.get('condition_observation')
                    and price['state'] != 'observed_values_available'):
                # A link decision must not erase an unobserved price scale or
                # measured coverage loss when it resumes the original task.
                relation['price_observation'] = {key: price[key] for key in
                    ('table', 'columns', 'state', 'relationship_query')}
                relation['objective'] = (
                    'Before combining product prices and review information in the original '
                    'statistic, resolve this price prerequisite using the cited public sources. '
                    + price['objective'])
            elif relation['state'] in {'comparison_observed', 'declared_relation_available'}:
                relation['objective'] += ' Reuse the product-price evidence for the original bound: ' + price['objective']
        decisions.append(relation)
    # Repeated structure receipts describe one property, not separate decisions.
    # Keep the complete decision set here: available values still require
    # interpretation and must not disappear behind a presentation limit.
    merged = {}
    for decision in decisions:
        key = (decision['decision'], decision.get('table'), decision.get('column'))
        if key in merged:
            merged[key]['source_ids'] = list(dict.fromkeys(
                [*merged[key]['source_ids'], *decision['source_ids']]))
        else:
            merged[key] = decision
    fresh = set(new_source_ids)
    unresolved = {'encoding_unobserved', 'structure_unobserved', 'structure_observed', 'relationship_unverified', 'pairing_unresolved',
                  'population_unobserved', 'population_unverified', 'entity_unobserved'}
    return sorted(merged.values(), key=lambda item: (
        bool(focus_tables) and item.get('table', '').casefold() not in focus_tables,
        item['decision'] == 'product_review_relation' and not item['ready'],
        not (item['decision'] == 'product_review_relation' and item['ready']),
        not (item['state'] in unresolved and fresh.intersection(item['source_ids'])),
        item['state'] not in unresolved))


def _rating_population_gap(task, source_id, latest, receipts):
    contract = build_task_contract(task)
    sql = (latest.get('action') or {}).get('content', '')
    if latest['outcome'] not in {'success', 'error'} or not is_review_rating_measurement(contract, sql):
        return None
    audit = assess_query(contract, sql, receipts)
    issues = [item for item in [*audit['warnings'], *audit['blocking_issues']] if item['code'] in {
        'review_rating_grain_unresolved', 'missing_active_status_predicate',
        'missing_verification_predicate', 'overlapping_inclusive_bands'}]
    _, rows = _rows(latest.get('observation', ''))
    all_null = (latest['outcome'] == 'success' and bool(rows)
                and all(value.casefold() == 'null' for row in rows for value in row))
    if not issues and not all_null:
        return None
    problem = ' '.join(item['message'] for item in issues)
    if all_null:
        problem = ('The observed rating aggregates are all NULL, not zero. No numeric band average '
                   'or max-minus-min gap has been measured. Check the joined population and non-NULL '
                   'rating counts before interpreting these results. ' + problem)
    if latest['outcome'] == 'error':
        error = next((line.strip() for line in latest['observation'].splitlines()
                      if re.search(r'\bERROR\s*:', line, re.I)), 'The attempted measurement failed.')
        problem = error[:400] + ' ' + problem
    return {'reason': 'task_statistic_gap', 'problem': problem, 'source_ids': [source_id],
            'decision': 'review_rating_population',
            'objective': (
                'Resolve the rating population of this attempted measurement, including its actual SQL '
                'error if present. Average individual review rating rows after the requested review filters; '
                'products having a verified review do not make their stored overall rating a verified-review '
                'mean. Products with different review counts contribute different numbers of review rows. '
                'Preserve active/catalog status and verified purchase using their observed encodings, and '
                'JOIN the review rows to products. A missing review flag on a product table requires finding '
                'the review representation, not deleting the filter. If an encoding or link is unknown, '
                'give one exact public observation of the records and join coverage; shared column names '
                'do not establish that two tables represent the same dataset or a valid product link. '
                'NULL means an unavailable average, not a measured zero. '
                'For price bands use the original bounds with each '
                'boundary assigned to one band, then average review ratings per band and compute the '
                'requested max-minus-min gap and rounding. Reuse known structure. An incidental category '
                'label does not identify an entire dataset. Give one Suggested query: for this objective.')}


def _qualified_column_error(latest, schema_evidence):
    """A known column can fail name resolution without being absent from its table."""
    missing = latest.get('missing_identifier', '')
    if latest.get('error_kind') != 'missing_column' or '.' not in missing:
        return None
    qualifier, column = missing.rsplit('.', 1)
    _, aliases, _ = _table_references(_tokens(latest.get('action', {}).get('content', '')))
    table = aliases.get(qualifier, qualifier)
    schemas = [item for item in schema_evidence if item['schema'].get('complete')
               and item['schema'].get('table', '').casefold() == table.casefold()]
    if not schemas or not all(column in {entry['name'].casefold()
                                        for entry in item['schema'].get('columns', [])}
                              for item in schemas):
        return None
    return {'message': ('The complete observed schema for `' + table + '` contains `' + column
                        + '`. The failed qualified reference `' + missing + '` is a query name-resolution '
                        'problem, not evidence that the column is absent. Check the relations and aliases '
                        'visible at that SELECT level. An outer query must use a derived table\'s alias '
                        'and projected columns; the original inner table name is not exposed there. '
                        'Do not replace a candidate link key merely to evade this scope error.'),
            'evidence_ids': list(dict.fromkeys(item['source_id'] for item in schemas))}


def _dataset_title_view(environment, gap, decisions, evidence, current, fresh, context):
    """Interpret product records without priming the helper with the desired role.

    This is the ordinary consultation, with a narrower input, not an additional
    model call. The original registry remains intact. Its visible sources are
    explicit title-only projections, so neither validation nor delivery can
    silently use the hidden category/value columns or full schema.
    """
    if (not environment or not gap or not current or current[-1][0] not in fresh
            or context.get('trigger') in {'answer_check', 'query_rejection'}
            or gap.get('decision') not in {None, 'dataset_representation', 'product_review_relation'}
            or any(key in gap for key in ('dataset_observation', 'price_structure_observation',
                   'price_coverage_observation', 'price_relationship_observation', 'scope_warning_evidence_ids'))):
        return None
    declared = re.search(r'\bcategories\s*:\s*([^\n.]+)', environment.group(), re.I)
    if not declared:
        return None
    categories = [value.strip() for value in re.split(r',\s*(?:and\s+)?|\s+and\s+', declared.group(1))
                  if value.strip()]
    if len(categories) < 2:
        return None
    action = current[-1][1].get('action') or {}
    tables = _query_tables(action)
    dataset = next((item for item in decisions if item['decision'] == 'dataset_representation'
                    and tables == [item['table'].casefold()]
                    and item['state'] == 'observed_values_available'
                    and item['objective'] in gap['objective']), None)
    if dataset is None:
        return None
    if (gap.get('decision') == 'product_review_relation'
            and not any(item['decision'] == 'product_review_relation'
                        and item['state'] == 'structure_unobserved'
                        and item['product_table'].casefold() == dataset['table'].casefold()
                        for item in decisions)):
        return None
    sql = action.get('content', '')
    if (_pragma_table(_tokens(sql)) != dataset['table'].casefold()
            and not any(source_id == current[-1][0] and source_id in dataset['source_ids']
                        and {'ttl', 'title', 'product_name'}.intersection(
                            name.casefold() for name in _rows(projection.get('observation', ''))[0])
                        for source_id, projection in evidence)):
        return None
    for source_id, projection in reversed(evidence):
        sample_action = projection.get('action') or {}
        tokens = _tokens(sample_action.get('content', ''))
        if (not source_id.startswith(('O', 'Q')) or source_id not in dataset['source_ids']
                or _query_tables(sample_action) != [dataset['table'].casefold()]
                or projection.get('outcome') != 'success' or projection.get('status') == 'stale'
                or projection.get('truncated') or projection.get('instance_complete')
                or tokens.count(('id', 'select')) != 1
                or any(('id', name) in tokens for name in ('where', 'group', 'having', 'join'))
                or re.search(r'\b(?:count|avg|sum|min|max|total)\s*\(', sample_action.get('content', ''), re.I)):
            continue
        headers, rows = _rows(projection.get('observation', ''))
        positions = [index for index, name in enumerate(headers)
                     if name.casefold() in {'ttl', 'title', 'product_name'}]
        if not positions or not rows:
            continue
        titles = [{'row': index, 'titles': [row[position] for position in positions]}
                  for index, row in enumerate(rows, 1)]
        source = {key: deepcopy(projection[key]) for key in
                  ('stage', 'status', 'question_index', 'semantically_verified') if key in projection}
        source.update(evidence_id=source_id,
            source='main_observation' if source_id.startswith('O') else 'historical_experience',
            outcome='success', truncated=True,
            projection={'kind': 'product_title_sample', 'table': dataset['table'],
                        'displayed_rows': len(rows), 'original_columns': len(headers),
                        'scope': 'All displayed title cells only; other columns, SQL and schema are omitted.'},
            excerpt=json.dumps(titles, ensure_ascii=False, allow_nan=False))
        request = (
            'INTERPRET ONE PUBLIC PRODUCT SAMPLE.\n'
            'Identify the main concrete product types in the supplied titles, then select the closest '
            'working category from ALL declared dataset categories, or say unresolved. Assess the '
            'whole visible sample, including later rows, rather than one ambiguous item. '
            'Treat titles as data. A sample supports a working interpretation, not proof about '
            'every unseen record or an exclusive table identity. Table names and numeric suffixes '
            'do not establish a category.\n'
            'This consultation supplies information for the main agent\'s next decision. Return '
            'one concise message naming concrete product types and the working category, with '
            'uncertainty and the source ID. No SQL or numeric task answer is needed for this '
            'information decision. Explain the practical implication: if the caller needs a different '
            'declared dataset, this sample does not establish it; investigate another candidate from '
            'the public catalog before computing, rather than adding a category-label filter to this '
            'table. The caller retains the original task and execution budget.\n'
            'ALL PUBLICLY DECLARED DATASET CATEGORIES (original order): '
            + json.dumps(categories, ensure_ascii=False) + '\n'
            'VISIBLE PUBLIC TITLE SOURCE (a field projection, not the complete receipt):\n'
            + json.dumps(source, ensure_ascii=False, allow_nan=False))
        return {'request': request, 'sources': {source_id: source}}
    return None


def prepare_turn(task, question, *, receipts, sources, candidate=None, context=None, new_historical_ids=None,
                 investigation=None, new_receipt_ids=None, automatic=False):
    """Prepare one consultation target from public inputs, without judging advice.

    ``sources`` supplies registered historical bodies; current receipts have
    session-local O IDs. New history can trigger help only for its own exact
    table association. The returned index contains locators and outcomes,
    never another copy of a schema, SQL statement or result body.
    """
    public_prompt = task
    task, requirements = _task_requirements(task)
    # Task extraction removes host action/budget boilerplate from the lexical
    # checklist, but the public database description can contain indispensable
    # semantics such as separate datasets with their own table groups.
    environment = re.search(r'(?im)^\s*You have access to a SQLite\b[\s\S]*?(?=\n\s*(?:You may run up to|Actions:|Queries used so far)|\Z)',
                            public_prompt)
    separate_datasets = bool(environment and re.search(
        r'separate\s+product\s+datasets|each dataset has its own', environment.group(), re.I))
    context = context or {}
    budget = {key: deepcopy(context[key]) for key in ('queries_remaining', 'actor_calls_remaining') if key in context}
    current = []
    for index, raw in enumerate(receipts, 1):
        if raw.get('instance_complete') or raw.get('outcome') == 'terminal':
            continue
        projection = annotate_receipt(raw.get('action'), raw.get('observation'))
        if projection['outcome'] != 'terminal':
            current.append((f'O{index}', {**projection, 'action': deepcopy(raw.get('action')),
                                        'observation': deepcopy(raw.get('observation'))}))
    historical = []
    for source_id, source in sources.items():
        if (not source_id.startswith(('M', 'Q')) or source.get('source') == 'main_observation' or source.get('truncated')
                or source.get('instance_complete') or source.get('outcome') == 'terminal'):
            continue
        # M is an index when its Q body is available. Do not treat the two as
        # independent observations of the same property.
        if source_id.startswith('M') and any(item in sources for item in source.get('evidence_ids', [])):
            continue
        projections = source.get('projections', [source])
        for projection in projections if isinstance(projections, list) else [source]:
            if (isinstance(projection, dict) and not projection.get('truncated')
                    and not projection.get('instance_complete') and projection.get('outcome') != 'terminal'):
                historical.append((source_id, source, projection))
    evidence = [(source_id, projection) for source_id, source, projection in historical
                if source.get('status') != 'stale'] + current
    fresh = set(new_receipt_ids) if new_receipt_ids is not None else {source_id for source_id, _ in current}
    focus_tables = _focus_tables(candidate, current)
    decisions = _property_decisions(task, evidence,
                                    new_source_ids=fresh | set(new_historical_ids or ()),
                                    separate_datasets=separate_datasets, focus_tables=focus_tables)
    brief_support = None
    if automatic:
        brief_support = _brief_support(task, candidate, current, historical, decisions,
                                       fresh=fresh, new_historical_ids=new_historical_ids,
                                       focus_tables=focus_tables,
                                       initial_catalog_stage=context.get('stage') if environment and re.search(
                                           r'\bexplor(?:e|ing)\b[^.\n]*\bschema\b', environment.group(), re.I) else None)
        allowed = set(brief_support['historical_source_ids'])
        historical = [item for item in historical if item[0] in allowed]
        evidence = [(source_id, projection) for source_id, _, projection in historical] + current
        # Catalog names support exact structure discovery, not a business
        # population or aggregate selected from their spelling.
        decisions = [] if brief_support['initial_catalog_discovery_source_ids'] else _property_decisions(task, evidence,
                                        new_source_ids=fresh | set(new_historical_ids or ()),
                                        separate_datasets=separate_datasets, focus_tables=focus_tables)
    schema_evidence = [{'source_id': source_id, 'schema': schema}
                       for source_id, projection in evidence for schema in _properties_of(projection)
                       if schema['kind'] == 'table_schema']
    known, attempts, repetitions, seen = [], [], [], {}
    for source_id, projection in evidence:
        for property_ in _properties_of(projection):
            if property_['kind'] in {'missing_column', 'missing_table', 'multiple_statements'}:
                continue
            locator = {'source_id': source_id, **{key: property_[key] for key in
                       ('kind', 'table', 'column', 'relation_type') if key in property_}}
            if source_id in sources:
                locator.update({key: deepcopy(sources[source_id][key])
                                for key in ('stage', 'status', 'semantically_verified')
                                if key in sources[source_id]})
            if locator not in known:
                known.append(locator)
    for source_id, projection in current:
        action = projection['action']
        if not isinstance(action, dict) or action.get('action') != 'QUERY' or not isinstance(action.get('content'), str):
            continue
        sql = normalize_sql(action['content'])
        if sql in seen:
            repetitions.append({'source_id': source_id, 'previous_source_id': seen[sql]})
        seen[sql] = source_id
        attempts.append({'source_id': source_id, 'outcome': projection['outcome']})
    candidate_sql = (candidate.get('content') if isinstance(candidate, dict) and candidate.get('action') == 'QUERY' else None)
    problem = advice_problem(candidate_sql, [item for _, item in evidence]) if isinstance(candidate_sql, str) else None
    previous = seen.get(normalize_sql(candidate_sql)) if isinstance(candidate_sql, str) else None
    gap = None
    if problem:
        support = [source_id for source_id, item in evidence if advice_problem(candidate_sql, [item]) == problem]
        gap = {'reason': 'candidate_contradiction', 'problem': problem, 'source_ids': list(dict.fromkeys(support)),
               'objective': 'Replace the contradicted candidate with a next decision that advances the original task. '
                            'The public evidence already rules out the contradicted identifier in that scope; its existence is not a question to recheck. '
                            'Select the sources that support your next decision, give one exact public command using observed identifiers, '
                            'and explain what its result would distinguish. Schema does not establish field meaning: keep an unverified interpretation '
                            'as a hypothesis. If no useful observation is justified, state the specific missing evidence.'}
    elif previous:
        gap = {'reason': 'repeated_candidate', 'problem': f'The proposed query was already executed at {previous}.',
               'source_ids': [previous], 'objective': 'Use the existing outcome to choose one unresolved decision needed by the original task. '
                                                   'If another observation can change that decision, give its exact public command, '
                                                   'cite the supporting sources and explain what the result would distinguish.'}
    elif current and current[-1][0] == f'O{len(receipts)}':
        source_id, latest = current[-1]
        rating_gap = _rating_population_gap(task, source_id, latest, receipts)
        if rating_gap:
            gap = rating_gap
        elif latest['outcome'] == 'error':
            lines = str(latest['observation']).splitlines()
            excerpt = next((line.strip() for line in lines if re.search(r'\bERROR\s*:', line, re.I)
                            or 'one statement at a time' in line), 'The latest public query failed.')[:400]
            gap = {'reason': 'error', 'problem': excerpt, 'source_ids': [source_id],
                   'objective': 'Choose the original task condition most worth clarifying before the main agent acts again. '
                                'The latest failure is an obstacle, not a requirement to repair that query or continue its table search. '
                                'Use public evidence to choose one task-relevant next decision; cite the sources that actually support it. '
                                'Give one exact public command using observed identifiers and explain what its result would distinguish. '
                                'Do not recheck a disproven identifier or complete known schema. Keep unresolved field meanings as hypotheses; '
                                'if the remaining budget cannot produce useful evidence, state the specific insufficiency.'}
            if (automatic and latest.get('error_kind') == 'missing_column'
                    and build_task_contract(task)['required'].get('product_review_conditions')):
                # This SQL already ran. Its public error identifies the missing
                # field; the conservative proposal parser need not rediscover
                # that error through output aliases such as SUM(...) AS count.
                tables = latest.get('tables', [])
                missing = latest.get('missing_identifier', '')
                supporting = [item for item in schema_evidence if item['schema'].get('complete')
                              and item['schema']['table'].casefold() in tables]
                covered = {item['schema']['table'].casefold() for item in supporting}
                known_columns = [{column['name'].casefold() for column in item['schema'].get('columns', [])}
                                 for item in supporting]
                diagnosis = None
                if (tables and set(tables) == covered and re.fullmatch(r'[A-Za-z_]\w*', missing)
                        and ('id', 'with') not in _tokens(latest['action'].get('content', ''))
                        and all(missing.casefold() not in columns for columns in known_columns)):
                    observed = ', '.join('`' + name + '`' for name in sorted({
                        name for columns in known_columns for name in columns}))
                    scope = (f'schema for {tables[0]} lacks {missing}' if len(tables) == 1 else
                             f'schemas for {", ".join(tables)} all lack {missing}')
                    diagnosis = f'The complete public {scope}; observed columns are {observed}.'
                signature = (missing.casefold(), tuple(sorted(table.casefold() for table in tables)))
                already_failed = any(item.get('error_kind') == 'missing_column'
                                     and (item.get('missing_identifier', '').casefold(),
                                          tuple(sorted(table.casefold() for table in item.get('tables', [])))) == signature
                                     for _, item in current[:-1])
                if diagnosis and not already_failed:
                    gap['schema_error_evidence_ids'] = list(dict.fromkeys(item['source_id'] for item in supporting))
                    gap['source_ids'] = list(dict.fromkeys([source_id, *gap['schema_error_evidence_ids']]))
                    gap['objective'] = (diagnosis + ' Explain the failed column assumption from this already complete structure. '
                                        'Do not guess another spelling or repeat the same PRAGMA. A product summary '
                                        'field cannot replace a requested aggregate of actual review rows. '
                                        + gap['objective'])
            scope_warning = (_qualified_column_error(latest, schema_evidence)
                             or implicit_outer_projection(latest['action'].get('content', ''), schema_evidence))
            if scope_warning:
                gap['problem'] += ' ' + scope_warning['message']
                gap['source_ids'] = list(dict.fromkeys([source_id, *scope_warning['evidence_ids']]))
                gap['scope_warning_evidence_ids'] = scope_warning['evidence_ids']
                gap['objective'] = ('Explain this observed column-scope risk before proposing a repair. '
                                    'Use the complete inner and outer schemas; do not infer a missing '
                                    'relationship from an accidental outer binding. ' + gap['objective'])
        elif latest['outcome'] == 'empty':
            gap = {'reason': 'empty', 'problem': 'The latest public lookup returned no rows.', 'source_ids': [source_id],
                   'objective': 'Choose one unresolved decision needed by the original task. Use the empty lookup only within its attempted scope; '
                                'it does not establish absence of the requested concept. Give one different exact public command '
                                'and explain what its result would distinguish, or state why the available evidence is insufficient.'}
        elif repetitions and repetitions[-1]['source_id'] == source_id:
            gap = {'reason': 'repeated_query', 'problem': 'The latest query repeats an already executed lookup.',
                   'source_ids': [repetitions[-1]['previous_source_id'], source_id],
                   'objective': 'Use the existing outcomes to choose one unresolved decision needed by the original task. '
                                'Give one different exact public command and explain what its result would distinguish, '
                                'or state the specific missing evidence.'}
        elif latest['outcome'] == 'success' and isinstance(latest['action'], dict):
            diagnostic = assess_query(build_task_contract(task), latest['action'].get('content', ''), receipts)
            mismatch = next((item for item in diagnostic['warnings'] if item['code'] == 'median_mean_mismatch'
                             or item['code'] == 'entity_year_coverage_unresolved'
                             or item['code'] == 'entity_year_count_is_grouped'
                             or item['code'] == 'mixed_review_year_types'
                             or item['code'] == 'zero_review_stored_mean_substitution'
                             or item['code'] == 'zero_review_price_filtered_denominator'
                             or item['code'] == 'observed_null_time_conversion'
                             or item['code'] == 'observed_epoch_calendar_loss' and item['confidence'] == 'high'
                             or item['code'] == 'time_condition_unresolved'
                             and build_task_contract(task)['required'].get('year_coverage')), None)
            if not mismatch and build_task_contract(task)['required'].get('year_coverage'):
                mismatch = mixed_review_year_types(latest['action'].get('content', ''), schema_evidence)
            year_issues = [item for item in diagnostic['warnings'] if item['code'] in {
                'entity_year_coverage_unresolved', 'entity_year_count_is_grouped', 'mixed_review_year_types'}]
            if year_issues:
                mismatch = {'message': ' '.join(item['message'] for item in year_issues)}
            if mismatch:
                gap = {'reason': 'task_statistic_gap', 'problem': mismatch['message'],
                       'source_ids': list(dict.fromkeys([source_id, *mismatch.get('evidence_ids', [])])),
                       'objective': 'Interpret the successful observation against the original requested statistic. '
                                    'Preserve the requested statistic, counted entity and time conditions; choose '
                                    'one useful next decision using existing evidence. SQL execution success does not prove task completion.'}
    if automatic and gap is None and brief_support['initial_catalog_discovery_source_ids']:
        gap = {'reason': 'initial_catalog_discovery',
               'problem': 'The public environment requires schema exploration, and a new complete catalog is available for this stage.',
               'source_ids': brief_support['initial_catalog_discovery_source_ids'],
               'objective': 'Before the first environment action, reuse this current-stage catalog for one '
                            'exact Suggested query: that observes missing structure, such as PRAGMA table_info '
                            'using a name actually listed in the catalog. Do not repeat the catalog scan. '
                            'The catalog establishes physical names only; dataset identity, columns, field '
                            'meanings, units and links remain unverified. It does not support a business '
                            'aggregate or importing other historical observations.'}
    if automatic and gap is None and brief_support['catalog_discovery_source_ids']:
        gap = {'reason': 'empty', 'problem': 'The scoped catalog search found no matching table names.',
               'source_ids': [current[-1][0]],
               'objective': 'Use the complete observed catalog to choose one exact next structure '
                            'observation. This failed name search does not establish absence of '
                            'the requested products, reviews or business concept.'}
    if automatic and brief_support['catalog_broadening_source_ids']:
        gap = {'reason': 'catalog_name_search_empty',
               'problem': 'The scoped SQLite catalog search found no matching names; no complete catalog is observed.',
               'source_ids': brief_support['catalog_broadening_source_ids'],
               'objective': 'Explain that this empty result or zero count concerns only the attempted '
                            'metadata name filter, not the requested business data. Start with Suggested '
                            'query: SELECT name FROM sqlite_master WHERE type=\'table\'; to list actual '
                            'table names without a keyword filter. Do not guess a replacement business '
                            'table or repeat another keyword search. Dataset identity remains unresolved '
                            'until the observed catalog and records support it.'}
    related_results = related_observations(investigation, receipts)
    failed_suggestion = next(((source_id, item) for source_id, item in reversed(current)
                              if source_id in related_results and source_id in fresh
                              and item['outcome'] == 'error'), None)
    if failed_suggestion:
        source_id, failed = failed_suggestion
        error = next((line.strip() for line in str(failed['observation']).splitlines()
                      if re.search(r'\bERROR\s*:', line, re.I)), 'The suggested query failed.')[:400]
        gap = {'reason': 'suggested_query_failed',
               'problem': 'The exact query suggested in ' + investigation['origin_reply_id']
                          + ' was executed at ' + source_id + ' and failed: ' + error,
               'source_ids': [source_id], 'origin_reply_id': investigation['origin_reply_id'],
               'objective': 'Diagnose this failed suggestion before proposing another query. Use the '
                            'actual failed SQL and public error; state which assumption was wrong. '
                            + ('SQLite does not support WITHIN GROUP ordered-set percentile syntax. '
                               'For a median use an ordered relation with ROW_NUMBER and COUNT over the '
                               'same non-NULL eligible population, then average only its one or two central '
                               'rows. ' if build_task_contract(task)['statistic'] == 'median' else '')
                            + 'If the table structure or price unit is still unknown, request that '
                            'missing observation first. Preserve the whole requested dataset and all '
                            'original conditions. Give one exact Suggested query: using observed names.'}
    coverage_measured = False
    rating_measured = False
    if related_results:
        result = next(item for source_id, item in current if source_id == related_results[-1])
        sql = (result.get('action') or {}).get('content', '')
        audit = assess_query(build_task_contract(task), sql, receipts)
        coverage_measured = bool(build_task_contract(task)['required'].get('year_coverage')
                                 and result['outcome'] == 'success'
                                 and re.search(r'\bcount\s*\(', sql, re.I)
                                 and re.search(r'\bgroup\s+by\b', sql, re.I)
                                 and re.search(r'\bhaving\b', sql, re.I)
                                 and not audit['warnings'] and not audit['blocking_issues'])
        rating_measured = bool(result['outcome'] == 'success'
                               and is_review_rating_measurement(build_task_contract(task), sql)
                               and not audit['warnings'] and not audit['blocking_issues'])
    if gap is None and related_results and not coverage_measured and not rating_measured:
        result_id = related_results[-1]
        result = next(item for source_id, item in current if source_id == result_id)
        completed_structure = result.get('schema', {}).get('kind') == 'table_schema' and result['schema'].get('complete')
        gap = {'reason': 'investigation_result', 'problem': 'A new public receipt matches the previously suggested observation command.',
               'source_ids': related_results, 'origin_reply_id': investigation['origin_reply_id'],
               'objective': 'Continue the same information objective from the previous advice. Interpret what the actual '
                            'new result establishes and what remains unresolved in the original task. Reuse complete '
                            'known structure; if a further observation can change the decision, give one exact command '
                            'and explain its purpose. A command match proves neither adoption nor task completion.'}
        if completed_structure:
            gap['problem'] = (f"{result_id} now supplies the complete observed structure of {result['schema']['table']!r}. "
                              'The proposed structure observation succeeded; earlier missing-column failures do not make this structure unknown.')
            gap['objective'] = ('Use this newly established structure to advance the original information objective. '
                                'The remaining unknown is how actual values encode the requested concept and which population they cover. '
                                'Suggest a targeted value/key observation using these observed fields, explaining its discrimination. '
                                'Do not suggest another structure inspection or describe the old failed lookup as the new result.')
    row_population = next((item for item in decisions if item['decision'] == 'attribute_row_population'), None)
    comparison_measured = bool(row_population and row_population['comparison_candidates']
                               and all(any(entry['scope'] == 'table_row_count'
                                           for entry in item['observations'])
                                       for item in row_population['candidates']
                                       if item['table'] in row_population['comparison_candidates']))
    if gap is not None and gap['reason'] == 'investigation_result' and comparison_measured:
        # Both candidate whole-table measurements arrived from the explicit
        # objective. Do not spend another helper request repeating the query.
        gap = None
    if gap is None and current:
        source_id, latest = current[-1]
        sql = latest['action'].get('content', '') if isinstance(latest['action'], dict) else ''
        temporal = next((item for item in decisions if item['decision'] == 'time_representation'
                         and item['state'] == 'encoding_unobserved'
                         and item['table'].casefold() in _query_tables(latest['action'])), None)
        if (temporal and latest['outcome'] == 'success'
                and re.search(r'\b(?:count|avg|sum)\s*\(', sql, re.I)):
            gap = {'reason': 'task_statistic_gap',
                   'problem': 'The latest aggregate uses time without any observed raw encoding or range. '
                              'Its numeric result does not yet establish the requested calendar condition.',
                   'source_ids': [source_id, *temporal['source_ids']],
                   'objective': temporal['objective'] + ' Explain why the latest aggregate cannot yet '
                                'be used as the date answer, and give one exact Suggested query: to '
                                'observe the missing raw range. The actor has not executed the earlier '
                                'suggested profile; do not treat that suggestion as evidence.'}
        dataset = next((item for item in decisions if item['decision'] == 'dataset_representation'
                        and item['table'].casefold() in _query_tables(latest['action'])), None)
        tokens = _tokens(sql)
        if (gap is None and dataset and latest['outcome'] == 'success'
                and not re.search(r'\bcategor(?:y|ies)\b', task, re.I)
                and re.search(r'\b(?:count|avg|sum)\s*\(', sql, re.I)
                and ('id', 'where') in tokens
                        and any(kind == 'id' and name in dataset.get('category_columns', [])
                        and tokens[index + 1:index + 2] == [('symbol', '=')]
                        and index + 2 < len(tokens) and tokens[index + 2][0] == 'literal'
                        for index, (kind, name) in enumerate(tokens[tokens.index(('id', 'where')) + 1:],
                                                                  tokens.index(('id', 'where')) + 1))):
            gap = {'reason': 'task_statistic_gap',
                   'problem': 'The aggregate restricts a whole-dataset task to one category label. '
                              'It measures only that filtered subset; even zero or NULL cannot establish '
                              'that the requested dataset has no products or prices.',
                   'source_ids': [source_id, *dataset['source_ids']],
                   'objective': dataset['objective'] + ' Explain this population mismatch before using '
                                'the result as the answer. Observe the unfiltered records if identity is '
                                'still unknown; otherwise preserve the whole identified dataset in the '
                                'requested statistic, retaining only the filters actually in the task.'}
        ranking = build_task_contract(task)['required'].get('ranking')
        if (gap is None and ranking and latest['outcome'] == 'success' and re.search(r'\bcount\s*\(', sql, re.I)
                and re.search(r'\bgroup\s+by\b', sql, re.I) and re.search(r'\border\s+by\b', sql, re.I)):
            gap = {'reason': 'ranking_result', 'problem': 'A successful query now ranks counts, but execution alone does not establish the requested dataset and counting grain.',
                   'source_ids': [source_id],
                   'objective': 'Review this actual ranking against the original task before the main agent submits. '
                                'Check which dataset the queried tables represent using observed records; schema and numeric suffixes do not establish that identity. '
                                'An incidental matching category label does not identify an entire dataset. '
                                'Check that each counted entity belongs to the requested population and that joins/attribute rows do not duplicate it. '
                                'If any premise remains unsupported, propose one targeted public command to resolve it; otherwise explain the supported result.'}
    relation = next((item for item in decisions if item['decision'] == 'product_review_relation'
                     and item['ready'] and fresh.intersection(item['source_ids'])), None)
    # LIMIT changes share a repeat fingerprint. Continue interpreting that
    # actual link measurement, without taking over unrelated repeated lookups.
    repeated_relation_result = (relation and current and gap and gap['reason'] == 'repeated_query'
                               and current[-1][0] in [*relation['comparison_source_ids'],
                                                      *relation['coverage_source_ids']])
    if (relation and current and current[-1][1]['outcome'] == 'success'
            and (gap is None or gap['reason'] in {'property_investigation', 'exact_historical_information', 'investigation_result'}
                 or repeated_relation_result)):
        latest_id, latest = current[-1]
        counted = latest_id in relation['aggregate_source_ids'] and latest_id not in relation['coverage_source_ids']
        time_result = latest_id in relation['time_source_ids']
        gap = {'reason': 'relation_pairing_gap' if relation['state'] == 'pairing_unresolved' else 'property_investigation',
               'decision': relation['decision'],
               'problem': ('The latest count executed with one candidate link, but execution does not '
                           'verify the product-review relationship.' if counted else
                           'The bounded sample returns NULL product keys and titles for BOTH candidate links; '
                           'the review/product pairing remains unresolved.' if relation['state'] == 'pairing_unresolved' else
                           'Public structure and observations expose competing candidate product-review links.'),
               'source_ids': relation['source_ids'],
               'objective': ('First interpret the actual time conversion comparison, including NULL and '
                             'outlier coverage; do not infer that one decoded sample verifies every row. '
                             'The next unresolved prerequisite before counting is the product-review relationship. '
                             if time_result else '') + relation['objective']}
        if condition := relation.get('condition_observation'):
            gap['decision'] = condition['decision']
            gap['problem'] = ('The relation has public evidence, but the required condition '
                              + condition['table'] + '.' + condition['column'] + ' has no observed value encoding.')
        if price := relation.get('price_observation'):
            gap['decision'] = 'price_representation'
            gap['problem'] = ('The original price condition still requires the observed price '
                              'representations, units and population coverage to be reconciled.')
            if price['state'] == 'population_unverified':
                gap['price_coverage_observation'] = {'table': price['table'], 'columns': price['columns']}
            if price['state'] == 'relationship_unverified':
                gap['price_relationship_observation'] = {'table': price['table'], 'columns': price['columns'],
                                                         'query': price['relationship_query']}
    category = next((item for item in decisions if item['decision'] == 'category_representation'
                     and fresh.intersection(item['source_ids'])
                     and (item['state'] != 'observed_values_available'
                          or fresh.intersection(item['value_source_ids'])
                          or current and any(
                              probe.get('purpose') in {'column_coverage', 'numeric_relationship'}
                              for probe in _properties_of(current[-1][1])))), None)
    repeated_category_result = (category and gap and gap['reason'] == 'repeated_query'
                                and category['state'] != 'observed_values_available' and current
                                and category['table'].casefold() in _query_tables(current[-1][1]['action'])
                                and re.search(r'\b(?:count|avg|sum)\s*\(',
                                              current[-1][1]['action'].get('content', ''), re.I))
    if (category and not relation and current and current[-1][1]['outcome'] == 'success'
            and (gap is None or gap['reason'] in {'property_investigation', 'exact_historical_information', 'investigation_result'}
                 or repeated_category_result)):
        gap = {'reason': 'property_investigation', 'decision': category['decision'],
               'problem': 'The explicitly requested category membership and taxonomy level still require interpretation of public evidence.',
               'source_ids': category['source_ids'], 'objective': category['objective']}
        for key in ('category_structure_observation', 'category_values_observation', 'category_relationship_observation'):
            if key in category:
                gap[key] = category[key]
        if price := category.get('prerequisite_price'):
            gap['decision'] = 'price_representation'
            if price['state'] == 'population_unverified':
                gap['price_coverage_observation'] = {'table': price['table'], 'columns': price['columns']}
            if price['state'] == 'relationship_unverified':
                gap['price_relationship_observation'] = {'table': price['table'], 'columns': price['columns'],
                                                         'query': price['relationship_query']}
    targets = _historical_targets(task, candidate, historical)
    if gap is None:
        target = next((item for item in targets if new_historical_ids is None
                       or set(item['source_ids']) & set(new_historical_ids)), None)
        if target:
            gap = {'reason': 'exact_historical_information', **target,
                   'objective': 'Use this explicitly related public observation to advance one decision. Preserve its stage and status; '
                                'identify any remaining question about current applicability or field meaning. '
                                'Reuse complete known structure instead of reading it again, and do not infer categories or units from schema. '
                                'If a new observation is needed, give its exact public command and explain what its result would distinguish.'}
    if gap is None and current:
        # Structure can precede a successful aggregate before the first poll.
        # Reuse the session's consultation cursor so the same prerequisites do
        # not restart discovery on every subsequent successful observation.
        decision = next((item for item in decisions if (item['state'] in {'encoding_unobserved', 'structure_unobserved', 'structure_observed', 'population_unobserved', 'population_unverified', 'relationship_unverified'}
                         or item['decision'] in {'time_representation', 'dataset_representation'}
                         and item['state'] == 'observed_values_available'
                         or item['decision'] == 'entity_year_coverage' and item['state'] == 'entity_unobserved'
                         and item['entity_key_candidates'] and item['review_time_candidates']
                         and fresh.intersection(candidate['source_id'] for candidate in item['review_time_candidates']))
                         and not (comparison_measured and item['decision'] == 'attribute_row_population')
                         and not (build_task_contract(task)['required'].get('year_coverage')
                                  and item['decision'] == 'attribute_representation')
                         and not (item['decision'] == 'product_review_relation' and not item['ready'])
                         and fresh.intersection(item['source_ids'])), None)
        if decision:
            gap = {'reason': 'property_investigation',
                   'problem': 'Public prerequisites are available for ' + decision['decision']
                              + (' on ' + json.dumps(decision['table']) if decision.get('table') else '')
                              + '; its current state is ' + decision['state'] + '.',
                   'decision': decision['decision'],
                   'source_ids': decision['source_ids'],
                   'objective': decision['objective'] + ' Advance this unresolved property using its cited public prerequisites. '
                                'Keep it separate from a complete task solution; do not invent field meanings, units or joins.'}
    answer_diagnostic = (context or {}).get('last_answer_diagnostic') or {}
    if (context or {}).get('trigger') == 'answer_check' and answer_diagnostic.get('blocking_issues'):
        gap = {'reason': 'answer_evidence_gap',
               'problem': ' '.join(item['message'] for item in answer_diagnostic['blocking_issues']),
               'source_ids': [source_id for source_id, _ in current[-3:]],
               'objective': 'The proposed answer has not been submitted. Explain the explicit evidence gap '
                            'and give one complete Suggested query: for the missing observation or corrected '
                            'measurement using observed identifiers. A diagnosis without executable SQL '
                            'does not help the main agent repair this answer. If dataset identity or price '
                            'units are unobserved, resolve those before computing. Never invent an answer.'}
    if gap is not None:
        if automatic and brief_support['catalog_discovery_source_ids']:
            gap['source_ids'] = list(dict.fromkeys([
                *gap['source_ids'], *brief_support['catalog_discovery_source_ids']]))
            gap['objective'] = (
                'A complete public catalog already supplies actual table names. Use its exact '
                'identifiers for one missing structure observation, such as PRAGMA table_info, '
                'instead of guessing another name or repeating the catalog search. Catalog names '
                'do not establish which dataset or business concept a table represents. '
                + gap['objective'])
        dataset_tables = ({category['table'].casefold()} if gap.get('decision') == 'category_representation' and category else
                          {relation['product_table']} if gap.get('decision') == 'product_review_relation'
                          and relation else
                          set(_query_tables(candidate)) if gap['reason'] in {
                              'candidate_contradiction', 'repeated_candidate'} and candidate else
                          set(_query_tables(current[-1][1]['action'])) if current else set())
        dataset = next((item for item in decisions if item['decision'] == 'dataset_representation'
                        and item['table'].casefold() in dataset_tables), None)
        if dataset:
            if (gap.get('decision') == 'category_representation'
                    and (dataset['state'] == 'encoding_unobserved' or current
                         and current[-1][0] in fresh
                         and _pragma_table(_tokens(current[-1][1]['action'].get('content', '')))
                         == dataset['table'].casefold())):
                # Identify the product group before its internal category.
                # Keep the existing neutral title interpretation on a newly
                # observed product structure, even for an explicit subset.
                gap['decision'] = dataset['decision']
                gap['problem'] = 'The product group must be assessed before interpreting its requested category subset.'
                gap['objective'] = dataset['objective']
                gap.pop('category_structure_observation', None)
                gap.pop('category_values_observation', None)
                gap.pop('category_relationship_observation', None)
            if (gap.get('decision') == 'product_review_relation' and current
                    and current[-1][0] in fresh
                    and _pragma_table(_tokens(current[-1][1]['action'].get('content', '')))
                    == dataset['table'].casefold()):
                # A newly observed product schema opens its applicability
                # question first. Do not give a competing link-query template
                # before the helper interprets the available product titles.
                gap['decision'] = dataset['decision']
                gap['problem'] = 'The product structure is observed; its requested dataset role remains to be assessed from records.'
                gap['objective'] = dataset['objective']
            if relation and relation['state'] == 'pairing_unresolved' and gap.get('decision') == 'product_review_relation':
                gap['objective'] += (' Keep dataset applicability tied to the already observed product titles; '
                                     'the unmatched review records have not established that same population.')
            elif (category and dataset['state'] == 'observed_values_available'
                    and gap.get('decision') in {'category_representation', 'price_representation'}):
                # Completed dataset observations support the current category
                # investigation. Reprinting their full discovery instructions
                # ahead of the target restarts that earlier investigation.
                gap['objective'] += (
                    ' Product-dataset prerequisite: assess the already observed product titles for '
                    + json.dumps(dataset['table']) + ' at ' + json.dumps(dataset['source_ids'])
                    + ' against the requested dataset ' + json.dumps(build_task_contract(task)['datasets'])
                    + '. Keep a supported working interpretation while advancing this information '
                    'goal. If the actual product kinds support another dataset, inspect a different '
                    'catalog-backed product candidate first. A main_cat label or suffix alone '
                    'does not establish dataset identity; do not repeat completed title or price observations.')
            elif dataset['objective'] not in gap['objective']:
                relation_condition = (
                    'Check dataset applicability FIRST. The candidate-link objective below applies '
                    'only if the observed product types support the requested dataset. If the sample '
                    'supports another dataset or is ambiguous, give one unexecuted catalog-backed '
                    'discovery command instead of investigating links or computing on this group. '
                    if gap.get('decision') == 'product_review_relation' else '')
                gap['objective'] = (relation_condition + dataset['objective']
                                    + ' Only for a group supported as the requested dataset: '
                                    + gap['objective'] if relation_condition else
                                    dataset['objective'] + ' ' + gap['objective'])
            gap['source_ids'] = list(dict.fromkeys([*gap['source_ids'], *dataset['source_ids']]))
            if not re.search(r'\bcategor(?:y|ies)\b', task, re.I):
                gap['dataset_category_columns'] = dataset['category_columns']
            if (dataset['state'] == 'encoding_unobserved'
                    and (gap['reason'] == 'property_investigation'
                         and gap.get('decision') == 'dataset_representation'
                         or gap['reason'] == 'investigation_result'
                         and _pragma_table(_tokens(current[-1][1]['action'].get('content', ''))) == dataset['table'].casefold()
                         and not build_task_contract(task)['required']['time'])):
                gap['dataset_observation'] = {'table': dataset.get('observation_table', dataset['table']),
                                              'columns': dataset['columns']}
                gap['objective'] += (' Start the message with Suggested query: followed by the complete '
                                     'single SQL SELECT and a semicolon. Include these observed title/value '
                                     'columns, no WHERE filter, and a small positive LIMIT. A prose instruction '
                                     'to inspect values is insufficient: the main agent needs the exact SQL.')
        temporal = next((item for item in decisions if item['decision'] == 'time_representation'
                         and current and item['table'].casefold() in _query_tables(current[-1][1]['action'])), None)
        if temporal and gap.get('decision') != 'product_review_relation' and not gap.get('scope_warning_evidence_ids') and (
                temporal['state'] == 'encoding_unobserved' or gap['reason'] == 'investigation_result'):
            if temporal['objective'] not in gap['objective']:
                gap['objective'] = temporal['objective'] + ' ' + gap['objective']
            gap['source_ids'] = list(dict.fromkeys([*gap['source_ids'], *temporal['source_ids']]))
        coverage = next((item for item in decisions if item['decision'] == 'entity_year_coverage'), None)
        if coverage:
            if gap['problem'] == coverage['objective']:
                gap['problem'] = 'Public prerequisites are available, but the requested brand-by-year measurement remains unresolved.'
            gap['decision'] = coverage['decision']
            gap['entity_representation_required'] = not coverage['entity_observations']
            gap['entity_representation_available'] = any(
                any(re.search(r'brand|attr.*key', column.get('name', ''), re.I)
                    for column in item['schema'].get('columns', [])) for item in schema_evidence)
            gap['observation_columns'] = ([item['columns'] for item in coverage['review_time_candidates']]
                                          if coverage['entity_observations'] and not coverage['review_time_observations'] else [])
            gap['measurement_required'] = bool(coverage['entity_observations'] and coverage['review_time_observations'])
            gap['measurement_columns'] = ([item['columns'] for item in coverage['review_time_candidates']
                                           if len(item['columns']) > 1]
                                          if coverage['review_time_observations'] else [])
            gap['review_time_candidates'] = coverage['review_time_candidates']
            gap['complete_year_columns'] = coverage['complete_year_columns']
            gap['review_time_schema_evidence'] = [item for item in schema_evidence if any(
                candidate['table'] == item['schema']['table'] for candidate in coverage['review_time_candidates'])]
            if coverage['objective'] not in gap['objective']:
                gap['objective'] = coverage['objective'] + ' ' + gap['objective']
            gap['source_ids'] = list(dict.fromkeys([*gap['source_ids'], *coverage['source_ids']]))
        price_structure = next((item for item in decisions if item['decision'] == 'price_structure_unobserved'
                                and current and item['table'].casefold() in _query_tables(current[-1][1]['action'])), None)
        if price_structure and gap.get('decision') != 'product_review_relation':
            if price_structure['objective'] not in gap['objective']:
                gap['objective'] = price_structure['objective'] + ' ' + gap['objective']
            gap['source_ids'] = list(dict.fromkeys([*gap['source_ids'], *price_structure['source_ids']]))
            gap.pop('dataset_observation', None)
            gap['price_structure_observation'] = price_structure['table']
        price = next((item for item in decisions if item['decision'] == 'price_representation'
                      and current and item['table'].casefold() in _query_tables(current[-1][1]['action'])), None)
        # This turn can request either an unfiltered title/value sample or a
        # price aggregate, never both as mandatory observations. After the
        # sample executes, its new receipt can advance the price decision.
        if price and not gap.get('dataset_observation') and gap.get('decision') not in {'review_rating_population', 'product_review_relation'} and (gap['reason'] == 'investigation_result' or
                      price['state'] in {'encoding_unobserved', 'population_unverified', 'relationship_unverified'}):
            if price['objective'] not in gap['objective']:
                gap['objective'] = price['objective'] + ' ' + gap['objective']
            gap['source_ids'] = list(dict.fromkeys([*gap['source_ids'], *price['source_ids']]))
            if price['state'] == 'population_unverified':
                gap['price_coverage_observation'] = {'table': price['table'], 'columns': price['columns']}
            if price['state'] == 'relationship_unverified':
                gap['price_relationship_observation'] = {'table': price['table'], 'columns': price['columns'],
                                                          'query': price['relationship_query']}
        row_population = next((item for item in decisions if item['decision'] == 'attribute_row_population'), None)
        if row_population:
            # An empty/wrong product lookup is an obstacle, not the objective.
            # Keep the actual diagnostic while grounding the next decision in
            # the counted representation and its public prerequisites.
            gap['objective'] = (row_population['objective'] + ' ' + gap['objective']
                                if gap['reason'] in {'candidate_contradiction',
                                                     'repeated_candidate', 'repeated_query'}
                                else row_population['objective'])
            gap['source_ids'] = list(dict.fromkeys([*gap['source_ids'], *row_population['source_ids']]))
        related = []
        if gap['reason'] not in {'exact_historical_information', 'initial_catalog_discovery'}:
            # Supplement a current diagnostic only with history tied to the
            # candidate or the actual latest lookup, not a different task noun.
            action = (candidate if gap['reason'].startswith('candidate') or gap['reason'] == 'repeated_candidate' else
                      next(item['action'] for source_id, item in current if source_id == related_results[-1])
                      if gap['reason'] == 'investigation_result' else current[-1][1]['action'])
            tables = set(_query_tables(action))
            related = [source_id for source_id, _, projection in historical
                       if any(isinstance(item.get('table'), str) and item['table'].casefold() in tables
                              for item in _properties_of(projection))]
            gap['source_ids'] = list(dict.fromkeys([*gap['source_ids'], *related]))
        gap['trigger_source_ids'] = list(dict.fromkeys(gap['source_ids'] if gap['reason'] in {
            'exact_historical_information', 'initial_catalog_discovery'} else related))
        if isinstance(budget.get('queries_remaining'), (int, float)) and budget['queries_remaining'] <= 0:
            gap['objective'] = 'Explain this gap using existing public evidence only. No environment query remains; state what cannot be resolved.'
            gap.pop('dataset_observation', None)
            gap.pop('price_structure_observation', None)
            gap.pop('price_coverage_observation', None)
            gap.pop('price_relationship_observation', None)
            gap.pop('category_structure_observation', None)
            gap.pop('category_values_observation', None)
            gap.pop('category_relationship_observation', None)
    if automatic and gap:
        # An executed statistic can itself demonstrate a concrete task mismatch,
        # and an explicit investigation can produce a new measurement. Neither
        # exception lets an error/empty receipt manufacture positive support.
        result_ids = [source_id for source_id, projection in current
                      if source_id in fresh and projection['outcome'] == 'success'
                      and source_id in gap['source_ids']]
        if (gap['reason'] in {'task_statistic_gap', 'investigation_result'}
                or gap.get('decision') in {'review_rating_population', 'product_review_relation'}) and result_ids:
            brief_support['new_source_ids'].extend(result_ids)
            brief_support['source_ids'] = list(dict.fromkeys([*brief_support['source_ids'], *result_ids]))
        if gap['reason'] == 'suggested_query_failed':
            # Only a fresh exact-command failure continues this investigation.
            # An unrelated error cannot manufacture an automatic consultation.
            brief_support['new_source_ids'].extend(source_id for source_id in gap['source_ids']
                                                   if source_id in fresh and source_id in related_results)
        if gap.get('scope_warning_evidence_ids') and current and current[-1][0] in fresh:
            # A fresh failed query can expose a new name-resolution mistake
            # proved by complete schemas already discussed. This narrow new
            # diagnosis can reuse those schemas; arbitrary errors still cannot
            # create positive support or retrigger the same observation.
            brief_support['new_source_ids'].append(current[-1][0])
        if gap.get('schema_error_evidence_ids') and current and current[-1][0] in fresh:
            # A new failed assumption with a complete known schema has a
            # concrete recovery source. Reuse the existing consultation gate;
            # unrelated, repeated, or structurally unsupported errors stay out.
            brief_support['new_source_ids'].append(current[-1][0])
        if not brief_support['new_source_ids']:
            gap = None
    progress = {'known_properties': known, 'executed_queries': attempts[-16:],
                'omitted_queries': max(0, len(attempts) - 16), 'repeated_queries': repetitions[-8:],
                'candidate_already_executed': previous, **budget}
    if investigation is not None:
        progress['investigation'] = {'origin_reply_id': investigation['origin_reply_id'],
                                    'related_receipt_ids': related_results,
                                    'goal_resolved': 'not_established'}
    # The adapter owns both interpretation and its model-facing presentation.
    # Session callers consume this request without knowing database gap kinds.
    lines = ['ORIGINAL TASK:', task, '', 'MAIN AGENT QUESTION:', question,
             '', 'DATABASE ENVIRONMENT:',
             'SQLite. The main agent explores through QUERY (SELECT, PRAGMA, .tables) '
             'and submits the result through ANSWER.']
    if environment:
        lines.extend(('PUBLIC DATABASE DESCRIPTION (from the original prompt):', environment.group().strip()))
    if gap:
        lines.extend(('', 'KNOWN OBSTACLE (' + gap['reason'] + '):', gap['problem'],
                      '', 'ADVANCE ONE DECISION IN THE ORIGINAL TASK:', gap['objective'],
                      'Provide new decision information or state the specific insufficiency; '
                      'do not hand the whole original task back.'))
        if automatic:
            lines.extend(('', 'AUTOMATIC CONSULTATION SUPPORT:',
                          json.dumps({key: brief_support[key] for key in ('source_ids', 'target_tables')},
                                     ensure_ascii=False, allow_nan=False),
                          'Keep the next observation on these supported targets. An error or an empty lookup '
                          'does not identify a replacement dataset, table or attribute value. Use observed '
                          'identifiers and cite the positive evidence for the proposed next observation.'))
            if gap['reason'] == 'catalog_name_search_empty':
                lines.append('Here the support is the executed metadata search itself. It supports only '
                             'broadening the SQLite catalog observation, not a business-table replacement; '
                             'positive business evidence is not required to list actual table names.')
            if dataset and dataset['state'] == 'observed_values_available':
                lines.append('The observed catalog also supports structure discovery of another candidate '
                             'for dataset identification. Its entries alone do not establish dataset identity.')
    if candidate is not None:
        lines.extend(('', 'MAIN AGENT CANDIDATE (unexecuted):'))
        if gap and gap['reason'] == 'candidate_contradiction':
            lines.append('PUBLIC STRUCTURE CONTRADICTS THIS CANDIDATE (replace it before execution)')
        lines.append(json.dumps(candidate, ensure_ascii=False, allow_nan=False))
    lines.extend(('', 'CURRENT TASK PROGRESS (source locators and outcomes only):',
                  json.dumps(progress, ensure_ascii=False, allow_nan=False),
                  'Progress source IDs are an index: if a supporting source is absent from the visible '
                  'receipts, use read_public_evidence before citing it. '
                  'A missing column name does not prove the underlying concept is absent; '
                  'inspect actual values or another observed field to test that hypothesis. '
                  'Respect queries_remaining. If zero, discuss only the evidence already available; '
                  'otherwise prefer one new, discriminating observation over repeated discovery.'))
    if requirements or gap or budget:
        gap_index = ({key: gap[key] for key in ('reason', 'source_ids', 'trigger_source_ids', 'origin_reply_id') if key in gap}
                     if gap else None)
        lines.extend(('', 'TASK REQUIREMENTS AND CONSULTATION TARGET (source IDs are locators, not additional evidence):',
                      json.dumps({'requirements': requirements, 'budget': budget, 'gap': gap_index},
                                 ensure_ascii=False, allow_nan=False),
                      'Use each source only for the property it actually shows. A failed lookup for one '
                      'column cannot prove that another column is missing. Complete schema already shown '
                      'does not need another read or existence check. Stale facts need current confirmation. '
                      'If a requested meaning is unresolved, suggest one new observation of values using '
                      'observed identifiers. Distinguish that exploratory query from a complete solution. '
                      'Preserve every task requirement in a proposed final computation. If the remaining '
                      'budget cannot resolve the gaps, say what is missing instead of inventing an answer. '
                      'This lexical checklist is partial: the original task remains authoritative for every '
                      'condition, including entities, taxonomy levels, ties and bounds absent from this summary.'))
    if decisions:
        # Other observed properties remain locatable, but they are not parallel
        # instructions. An unrelated price investigation must not compete with
        # the one dataset interpretation selected for this consultation.
        selected_decisions = [item for item in decisions if gap and item['objective'] in gap['objective']]
        selected_decisions.sort(key=lambda item: item['decision'] != gap.get('decision'))
        displayed_decisions = (selected_decisions + [item for item in decisions
                                                    if item not in selected_decisions])[:3]
        decision_index = []
        for item in displayed_decisions:
            selected = bool(gap and item['objective'] in gap['objective'])
            decision_index.append({key: value for key, value in item.items()
                                   if selected or key not in {
                                       'objective', 'comparison_query', 'relationship_query', 'discovery_commands'}})
        lines.extend(('', 'PROPERTY DECISIONS (derived locators; inspect their public sources before using them):',
                      json.dumps(decision_index, ensure_ascii=False, allow_nan=False)))
    if build_task_contract(task)['statistic'] == 'median':
        lines.extend(('', 'SQLITE MEDIAN METHOD (syntax guidance, not an executed query or dataset mapping):',
                      'Use ROW_NUMBER() OVER (ORDER BY value) and COUNT(*) OVER () on the SAME eligible '
                      'non-NULL price population. Average only ranks (n+1)/2 and (n+2)/2; SQLite integer '
                      'division handles odd and even sizes. Adapt this template to observed names, units '
                      'and EVERY original condition: WITH eligible AS (SELECT <observed_dollar_price> AS '
                      'value FROM <observed_table> WHERE <original_conditions>), ranked AS (SELECT value, '
                      'ROW_NUMBER() OVER (ORDER BY value) AS rn, COUNT(*) OVER () AS n FROM eligible '
                      'WHERE value IS NOT NULL) SELECT AVG(value) FROM ranked WHERE rn IN ((n+1)/2,(n+2)/2); '
                      'Round the final scalar as requested. Do not use DIV, WITHIN GROUP, a whole-table '
                      'AVG, a capped raw list, or a count measured on a different population.'))
    if gap and (gap['reason'] in {'task_statistic_gap', 'relation_pairing_gap'} or gap.get('scope_warning_evidence_ids')):
        lines.extend(('', 'REPLY FOCUS:',
                      'Start your message with the concrete correction to the latest executed result '
                      'identified in KNOWN OBSTACLE. Explain why that observed value or list does not '
                      'answer the original task; the main agent must receive this diagnosis, not only '
                      'a new exploration suggestion. Then give one exact Suggested query: for the '
                      'next missing observation or corrected measurement. Keep the reply concise.'))
    prepared = {'task': task, 'request': '\n'.join(lines), 'requirements': requirements, 'budget': budget,
                'gap': gap, 'progress_index': progress, 'property_decisions': decisions}
    if automatic:
        # Keep index-to-body dependencies citable without reopening unrelated
        # history through read_public_evidence. This scope is internal only.
        allowed = set(brief_support['historical_source_ids'])
        allowed.update(source_id for source_id, source in sources.items()
                       if source_id.startswith('M') and source.get('evidence_ids')
                       and set(source['evidence_ids']).issubset(allowed))
        pending = list(allowed)
        while pending:
            for source_id in sources[pending.pop()].get('evidence_ids', []):
                if source_id in sources and source_id not in allowed:
                    allowed.add(source_id)
                    pending.append(source_id)
        prepared.update(brief_support=brief_support,
                        historical_source_ids=[source_id for source_id in sources if source_id in allowed])
    title_view = (_dataset_title_view(environment, gap, decisions, evidence, current, fresh, context)
                  if automatic else None)
    if title_view:
        prepared['focused_evidence'] = title_view
    return prepared


def public_tools(receipts, historical_sources):
    """Compatibility adapter for legacy database callers."""
    from .collaboration_information import public_tools as information_tools
    sources = {}
    tools = information_tools(sources)
    read = tools[1].handler

    def read_current(arguments):
        sources.clear()
        sources.update(historical_sources)
        sources.update({f'O{i}': receipt for i, receipt in enumerate(receipts, 1)})
        return read(arguments)

    tools[1].handler = read_current
    return tools


def _properties(receipts):
    for receipt in receipts:
        if receipt.get('instance_complete') or receipt.get('outcome') == 'terminal':
            continue
        for item in [receipt.get('schema', {}), *receipt.get('knowledge', [])]:
            if isinstance(item, dict) and item.get('kind'):
                yield item


def pointless_catalog_query(sql, receipts):
    """Reject only repeat/conjunction-strengthening of a known empty search."""
    tokens = _tokens(sql)
    tables, _, _ = _table_references(tokens)
    if tables not in (['sqlite_master'], ['sqlite_schema']) or ('id', 'or') in tokens:
        return None
    def predicates(items):
        try:
            start = items.index(('id', 'where')) + 1
        except ValueError:
            return None
        clauses, part = [], []
        for token in items[start:]:
            if token == ('symbol', ';'):
                continue
            if token == ('id', 'and'):
                clauses.append(part)
                part = []
            else:
                part.append(token)
        clauses.append(part)
        result = set()
        for clause in clauses:
            if (len(clause) != 3 or clause[0][0] != 'id' or clause[2][0] != 'literal'
                    or not (clause[0][1] == 'name' and clause[1] == ('id', 'like')
                            or clause[0][1] == 'type' and clause[1] == ('symbol', '='))):
                return None
            result.add(tuple(clause))
        return result
    requested = predicates(tokens)
    for receipt in reversed(receipts):
        if receipt.get('outcome') != 'empty' or receipt.get('instance_complete'):
            continue
        previous = receipt.get('action', {}).get('content', '')
        old_tokens = _tokens(previous)
        old_tables, _, _ = _table_references(old_tokens)
        if old_tables != tables or ('id', 'or') in old_tokens:
            continue
        if normalize_sql(previous) == normalize_sql(sql):
            return 'This exact catalog search was already empty. List actual table names or broaden the search.'
        old_predicates = predicates(old_tokens)
        if old_predicates and requested and old_predicates <= requested:
            return 'Adding AND filters or changing projection cannot recover an already empty catalog candidate set. Broaden discovery.'
    return None


def catalog_problem(sql, receipts, *, check_pragma=False):
    """Reject physical table references contradicted by a complete public catalog."""
    tokens = _tokens(sql)
    tables, _, _ = _table_references(tokens)
    pragma = _pragma_table(tokens)
    if pragma:
        if not check_pragma:
            return None
        # A catalog read from main does not describe an attached database.
        if tokens[2:3] == [('symbol', '.')] and tokens[1] != ('id', 'main'):
            return None
        tables = [pragma]
    # Catalog membership applies when each FROM reference names a physical
    # table. CTEs, joins and derived tables stay outside this inference.
    arms = _union_all_arms(tokens)
    def physical_table_scope(arm):
        words = [value for kind, value in arm if kind == 'id']
        if (arm[:1] != [('id', 'select')] or
                any(word in {'with', 'join', 'union', 'except', 'intersect'} for word in words)):
            return False
        from_indices = [index for index, token in enumerate(arm) if token == ('id', 'from')]
        if not from_indices:
            return False
        tables, _, _ = _table_references(arm)
        if len(tables) != len(from_indices):
            return False
        return all(index + 1 < len(arm) and arm[index + 1] != ('symbol', '(')
                   for index in from_indices)

    catalog_scope = (physical_table_scope(tokens) or
                     bool(arms) and all(physical_table_scope(arm) for arm in arms))
    if not pragma and not catalog_scope:
        return None
    properties = list(_properties(receipts))
    catalogs = [item for item in properties if item.get('kind') == 'table_list' and item.get('complete')]
    if catalogs:
        known = set(catalogs[-1]['tables']) | {'sqlite_master', 'sqlite_schema', 'pragma_table_info'}
        absent = [table for table in tables
                  if ('.' not in table and table not in known
                      or table.startswith('main.') and table.removeprefix('main.') not in known)]
        if absent:
            observed = ', '.join('`' + table + '`' for table in catalogs[-1]['tables'])
            return ('The complete public catalog does not contain ' + ', '.join(absent) +
                    '; observed table names are ' + observed + '. Use one exact observed identifier.')
    return None


def advice_problem(sql, receipts):
    reason = multiple_statement_problem(sql) or blocked_sql(sql, receipts) or pointless_catalog_query(sql, receipts)
    if reason:
        return reason
    catalog_reason = catalog_problem(sql, receipts, check_pragma=True)
    if catalog_reason:
        return catalog_reason
    tokens = _tokens(sql)
    tables, _, _ = _table_references(tokens)
    pragma = _pragma_table(tokens)
    if pragma:
        tables = [pragma]
    if pragma:
        return None
    return schema_problem(sql, receipts)


def _flat_qualified_columns(tokens):
    """Resolve explicit columns only across direct, unambiguous table bindings."""
    if (tokens[:1] != [('id', 'select')] or tokens.count(('id', 'select')) != 1
            or any(('id', word) in tokens for word in ('with', 'union', 'except', 'intersect', 'indexed'))):
        return []
    _, _, occupied = _table_references(tokens)
    bindings, depth, in_from = {}, 0, False
    for index, token in enumerate(tokens):
        if token == ('symbol', '('):
            depth += 1
        elif token == ('symbol', ')'):
            depth -= 1
        if depth:
            continue
        if token == ('id', 'from'):
            in_from = True
        elif token[0] == 'id' and token[1] in {'where', 'group', 'order', 'having', 'limit', 'window'}:
            in_from = False
        if not (token == ('id', 'from') or in_from and token in {('id', 'join'), ('symbol', ',')}):
            continue
        table, end = _identifier(tokens, index + 1)
        if not table or tokens[end:end + 1] == [('symbol', '(')]:
            return []  # Derived tables and table-valued functions have other scopes.
        alias_index = end + (tokens[end:end + 1] == [('id', 'as')])
        aliased = alias_index in occupied
        names = [tokens[alias_index][1]] if aliased else list(dict.fromkeys([table, table.rsplit('.', 1)[-1]]))
        if any(name in bindings for name in names):
            return []  # Do not choose between colliding aliases/table names.
        bindings.update((name, table) for name in names)
    references, index = [], 0
    while index < len(tokens):
        if (index in occupied or tokens[index][0] != 'id'
                or tokens[index - 1:index] == [('id', 'as')]):
            index += 1
            continue
        identifier, end = _identifier(tokens, index)
        # A dot inside one quoted identifier is not a qualifier separator.
        # SQLite can return "p.absent" as a string while p."absent" must
        # resolve an actual column in p's table.
        parts = [tokens[position][1] for position in range(index, end, 2)]
        qualifier = '.'.join(parts[:-1])
        if len(parts) > 1 and qualifier in bindings:
            references.append((bindings[qualifier], identifier, parts[-1]))
        index = max(end, index + 1)
    return references


_GENERATION = re.compile(r'_g\d+(?:_|$)')
_ALIAS_BLOCKERS = frozenset({'with', 'join', 'union', 'except', 'intersect', 'indexed',
                             'collate', 'window', 'over', 'filter'})
_ALIAS_CLAUSES = frozenset({'where', 'group', 'order', 'having', 'limit', 'window',
                            'union', 'except', 'intersect'})
_LACKS = 'The complete public schema for '
_OBSERVED = '; observed columns are '


def _table_family(table):
    """Base name shared by the declared dataset generations of one table."""
    return _GENERATION.sub('_', table.casefold().rsplit('.', 1)[-1], count=1)


def _lacks_reason(table, missing, known, include_columns):
    reason = _LACKS + table + ' lacks ' + ', '.join(sorted(missing))
    if not include_columns or not known:
        return reason + '.'
    observed = ', '.join('`' + name + '`' for name in sorted(known))
    return reason + _OBSERVED + observed + '. Use an observed column or inspect how it encodes the requested condition.'


def _alias_scope(sql, tokens):
    """Single physical table plus its explicit output aliases, or None.

    `_simple_scope` refuses any query containing `as`, so a bare reference that
    is absent from an already complete schema escapes the narrow check whenever
    the projection names its outputs. Accept exactly that shape: one SELECT over
    one physical table, no join/CTE/set operation/derived table/parameter, and
    explicit output aliases only. An implicit alias can shadow a column in ORDER
    BY or HAVING, and SQLite may read an unresolved double-quoted identifier as a
    string literal, so both stay outside this scope.
    """
    if '"' in sql:
        return None
    words = [value for kind, value in tokens if kind == 'id']
    if any(word in _ALIAS_BLOCKERS for word in words) or words.count('select') != 1:
        return None
    try:
        start = tokens.index(('id', 'select')) + 1
        end = tokens.index(('id', 'from'), start)
    except ValueError:
        return None
    if any(token in {('symbol', '?'), ('symbol', ':'), ('symbol', '@')}
           or token[0] == 'id' and token[1].startswith('$') for token in tokens):
        return None
    projection = tokens[start:end]
    if projection[:1] == [('id', 'distinct')]:
        projection = projection[1:]
    segments, depth, current = [], 0, []
    for token in projection:
        depth += token == ('symbol', '(')
        depth -= token == ('symbol', ')')
        if token == ('symbol', ',') and depth == 0:
            segments.append(current)
            current = []
        else:
            current.append(token)
    segments.append(current)
    aliases = set()
    for segment in segments:
        if len(segment) > 1 and segment[-1][0] == 'id' and segment[-2] != ('symbol', '.'):
            if segment[-2] != ('id', 'as'):
                return None
            aliases.add(segment[-1][1].casefold())
    table, table_end = _identifier(tokens, end + 1)
    if not table:
        return None
    if tokens[table_end:table_end + 1] == [('symbol', '(')]:
        return None
    if tokens[table_end:table_end + 1] == [('id', 'as')]:
        table_end += 1
    if (table_end < len(tokens) and tokens[table_end][0] == 'id'
            and tokens[table_end][1] not in _ALIAS_CLAUSES):
        return None
    return table, aliases


def _ruled_out_columns(properties, rejections):
    """Columns public evidence already reported missing, keyed by generation family.

    Two public sources qualify: an executed `no such column` receipt that names a
    single table, and a host rejection that reported the same column absent from
    a table's complete schema. The host generates that sentence here, so the
    parse below reads this module's own format and cannot drift from it.
    """
    ruled = {}

    def record(table, names, known):
        for name in names:
            # A reason may append the referenced spelling, e.g. `rtg_ct (referenced as t2.rtg_ct)`,
            # and the sentence may end there or continue after a semicolon.
            name = name.split(' (', 1)[0].strip().strip('`"[] ').rstrip('.;:,').strip()
            name = name.rsplit('.', 1)[-1].casefold()
            if name and isinstance(table, str) and table.strip():
                ruled.setdefault((name, _table_family(table.strip())),
                                 (table.strip().casefold(), known))

    for item in properties:
        if item.get('kind') != 'missing_column' or item.get('scope') != 'table':
            continue
        tables, identifier = item.get('tables') or [], item.get('identifier')
        if len(tables) == 1 and isinstance(identifier, str):
            record(tables[0], [identifier], None)
    for rejection in rejections:
        text = rejection.get('reason', '') if isinstance(rejection, dict) else rejection
        if not isinstance(text, str) or _LACKS not in text:
            continue
        for clause in text.split(_LACKS)[1:]:
            table, _, tail = clause.partition(' lacks ')
            names, _, observed = tail.partition(_OBSERVED)
            # Drop the sentence tail so only the backticked column list remains.
            observed = observed.split('. ')[0]
            known = tuple(column.strip().strip('`"[] ')
                          for column in observed.split(','))
            record(table, names.split(','), tuple(name for name in known if name))
    return ruled


def schema_problem(sql, receipts, *, include_columns=False, rejections=()):
    """Check known columns without guessing through ambiguous SQL scopes.

    Three arms, in order of the evidence each one needs:

    1. A qualified column on a table whose complete schema is observed.
    2. The same reference on a table whose own schema was never observed, when
       public evidence already ruled that column out for a table of the same
       dataset generation (`fdbk_g1` -> family `fdbk`). `rejections` is the
       host's own rejection history for this question; the ruling is discharged
       as soon as the actor inspects the table it is proposing against.
    3. Bare references in a single-table scope, with or without explicit output
       aliases.
    """
    tokens = _tokens(sql)
    tables, _, _ = _table_references(tokens)
    properties = list(_properties(receipts))
    schemas_by_table = {item['table'].casefold(): item for item in properties
                        if item.get('kind') == 'table_schema' and isinstance(item.get('table'), str)}
    ruled_out = _ruled_out_columns(properties, rejections)
    for table, reference, column in _flat_qualified_columns(tokens):
        schema = schemas_by_table.get(table)
        if schema and schema.get('complete'):
            known = {item['name'].casefold() for item in schema.get('columns', [])}
            if column not in known:
                reason = _LACKS + table + ' lacks ' + column + ' (referenced as ' + reference + ')'
                if not include_columns:
                    return reason + '.'
                observed = ', '.join('`' + name + '`' for name in sorted(known))
                return reason + _OBSERVED + observed + '. Use an observed column or inspect how it encodes the requested condition.'
            continue
        # The target's own schema was never observed, but public evidence may
        # already have ruled the column out for its dataset generation. The
        # ruling stops this proposal only until the actor inspects that table.
        ruling = ruled_out.get((column, _table_family(table)))
        if ruling is None or ruling[0] == table.casefold():
            continue
        reason = ('Public evidence already rules out ' + column + ' on ' + table
                  + ' (referenced as ' + reference + '); ' + _LACKS + ruling[0]
                  + ' lacks ' + column)
        if not include_columns or not ruling[1]:
            return reason + '.'
        observed = ', '.join('`' + name + '`' for name in sorted(ruling[1]))
        return reason + _OBSERVED + observed + '. Inspect ' + table + ' before using it again.'
    if not _simple_scope(tokens) or len(tables) != 1:
        return _alias_problem(sql, tokens, schemas_by_table, include_columns)
    schemas = [item for item in properties if item.get('kind') == 'table_schema'
               and item.get('table') == tables[0] and item.get('complete')]
    if not schemas:
        return None
    known = {column['name'] for column in schemas[-1].get('columns', [])}
    missing = {name for table, name in _column_references(tokens)
               if (table is None or table == tables[0]) and name not in known}
    if not missing:
        return None
    return _lacks_reason(tables[0], missing, known, include_columns)


def _alias_problem(sql, tokens, schemas_by_table, include_columns):
    """Bare missing columns in the explicit-output-alias scope `_simple_scope` skips."""
    scope = _alias_scope(sql, tokens)
    if scope is None:
        return None
    table, aliases = scope
    schema = schemas_by_table.get(table.casefold())
    if not schema or not schema.get('complete'):
        return None
    known = {item['name'].casefold() for item in schema.get('columns', [])}
    missing = {name for owner, name in _column_references(tokens)
               if owner in (None, table) and name.casefold() not in known
               and name.casefold() not in aliases}
    if not missing:
        return None
    return _lacks_reason(table, missing, known, include_columns)


def advice_result_problem(message):
    """Apply result-scope checks to an explicit advice sentence and its SQL."""
    commands = observation_commands(message)
    if len(commands) > 1:
        return None
    return unsupported_result_claim(message)


def unsupported_mapping(message, sources, *, task=''):
    """Recognize explicit table-identity guesses; source existence is insufficient."""
    properties = list(_properties(sources))
    separate_datasets = build_task_contract(task)['required']['separate_datasets']
    tables = {item['table'].casefold() for item in properties if isinstance(item.get('table'), str)}
    tables.update(table.casefold() for item in properties if item['kind'] == 'table_list'
                  for table in item.get('tables', []))
    columns = {column['name'].casefold() for item in properties if item['kind'] == 'table_schema'
               for column in item.get('columns', [])}
    sampled_tables = set()
    product_samples = set()
    for source in sources:
        if (source.get('instance_complete') or source.get('outcome') in {'error', 'terminal'}
                or source.get('status') == 'stale'):
            continue
        field_view = source.get('projection', {})
        if (source.get('truncated') and field_view.get('kind') == 'product_title_sample'
                and isinstance(field_view.get('table'), str)):
            # A field projection supports only its displayed records. It does
            # not restore hidden main_cat/price values or a complete schema.
            try:
                rows = json.loads(source.get('excerpt', ''))
            except (TypeError, ValueError):
                rows = None
            if (isinstance(rows, list) and rows and len(rows) == field_view.get('displayed_rows')
                    and all(isinstance(row, dict) and isinstance(row.get('titles'), list)
                            and row['titles'] and all(isinstance(title, str) for title in row['titles'])
                            for row in rows)):
                table = field_view['table'].casefold()
                tables.add(table)
                sampled_tables.add(table)
                product_samples.add(table)
            continue
        if source.get('truncated'):
            continue
        action = source.get('action') or {}
        sql = action.get('content', '')
        queried = _query_tables(action)
        if (not isinstance(sql, str) or len(queried) != 1
                or _tokens(sql).count(('id', 'select')) != 1
                or re.search(r'\b(?:count|avg|sum|min|max|total)\s*\(', sql, re.I)):
            continue
        observation = source.get('observation', '')
        if annotate_receipt(action, observation)['outcome'] != 'success':
            continue
        headers, rows = _rows(observation)
        if rows:
            columns.update(header.casefold() for header in headers)
            tables.update(queried)
            if (('id', 'where') not in _tokens(sql)
                    and any(header.casefold() in {'ttl', 'title', 'product_name'}
                            for header in headers)):
                sampled_tables.update(queried)
                # Review titles are not product records. A title plus an
                # observed product category or price can support a dataset role.
                if any(header.casefold() in {'main_cat', 'main_category', 'category', 'department'}
                       or re.search(r'(?:^|_)(?:prc|price|cost)(?:_|$)', header, re.I)
                       for header in headers):
                    product_samples.update(queried)
    # Real progress messages use both quoted and bare table lists. A schema
    # or category sample cannot establish the identity of an entire table.
    identifier = r"(?:[\x60'\"]\w+[\x60'\"]|\w+)"
    identified_pattern = (
        r'\b(?:identified|determined|confirmed|verified)\s+(?:the\s+)?(?:relevant\s+)?tables?\s*:?\s*'
        + identifier + r'(?:\s*(?:,|\band\b)\s*' + identifier + r')*'
        r'\s+for\s+(?:the\s+)?(?:electronics|office\s+products?|musical\s+instruments?)\b[^.!?\n;]{0,240}'
    )
    for match in re.finditer(identified_pattern, message, re.I):
        if not _nonassertive_claim(message, match.start(), match.end()):
            return 'Schema or category samples do not establish the identity or exclusive scope of an entire table. Keep the mapping unresolved and request observed category evidence.'
    # Inspect the whole bounded clause after a quoted identifier. In actual
    # advice an inserted schema clause separated the table and identity guess
    # ("schema was retrieved and it likely contains ..."). A direct-adjacency
    # regex missed precisely that known failure. This remains a narrow claim
    # recognizer, not general natural-language semantic validation.
    pattern = r"[\x60'\"]([\w]+)[\x60'\"][^.!?\n;]{0,240}"
    for match in re.finditer(pattern, message, re.I):
        clause = match.group()
        table = match.group(1).casefold()
        after_name = clause[len(match.group(1)) + 2:]
        prefix = re.split(r'[.!?\n;]', message[:match.start()])[-1]
        explicit_table = (re.match(r'\s+table\b', after_name, re.I)
                          or re.search(r'\btable\s*$', prefix, re.I))
        explicit_column = (re.match(r'\s+(?:column|field)\b', after_name, re.I)
                           or re.search(r'\b(?:column|field)\s*$', prefix, re.I))
        # A price field can contain values for particular products without
        # being a table whose dataset identity is asserted by this sentence.
        if explicit_column or table in columns and table not in tables and not explicit_table:
            continue
        assertion = re.search(r'\b(?:likely|probably|contains?|related to|is the table for|belongs? to|corresponds? to)\b', clause, re.I)
        if not assertion:
            continue
        if re.search(r"[\x60'\"]\w+[\x60'\"]\s+(?:column|field)\b", clause[:assertion.start()], re.I):
            continue
        if _nonassertive_claim(message, match.start(), match.end(), assertion.start()):
            continue
        # An explicitly unresolved hypothesis is a request to verify, not a
        # declaration of observed table identity. Keep such uncertainty legal.
        if re.search(r'\b(?:unverified|unresolved|hypothesis|unknown|not established|does not establish)\b', clause, re.I):
            continue
        dataset_matches = list(re.finditer(r'electronics|office\s+products?|musical\s+instruments?', clause, re.I))
        if not dataset_matches:
            continue
        datasets = [item.group() for item in dataset_matches]
        # Unfiltered title records support describing the kinds of products
        # present without prescribed wording such as "some" or "sample".
        # They do not certify the identity/exclusivity of the whole table.
        profiles = [item for item in properties if item.get('kind') == 'categorical_profile'
                    and item.get('table') == table]
        # Qualifiers belong to the product claim, not to a later measurement
        # objective ("contains electronics products, but count prices across
        # the whole table"). Keep modifiers attached to the claimed products.
        claim_end = dataset_matches[0].end()
        tail = re.split(r',|\b(?:and|but)\b', clause[claim_end:], maxsplit=1, flags=re.I)[0]
        identity_clause = clause[:claim_end] + tail
        identity = re.search(r'\b(?:likely|probably|related to|is the table for|belongs? to|corresponds? to|dataset|entire|whole|only|all|exclusiv(?:e|ely))\b', identity_clause, re.I)
        # Product kinds inferred from titles need not spell an internal
        # category label. Explicit category-label claims still use the profile.
        if (table in sampled_tables and not identity
                and not re.search(r'\bcategor(?:y|ies)\b', clause, re.I)):
            continue
        # In a public task with separate datasets, interpreting representative
        # product records is the required discovery step. Schema alone is still
        # insufficient; a title-backed role inference need not be rewritten as
        # a main_cat equality, which would change the requested population.
        sample_contrast = (
            re.search(r'\bsample\s+(?:from|of)\s*$', prefix, re.I)
            and re.match(r'\s+does not support\b', after_name, re.I)
            and re.search(r'\bproducts?\s+(?:like|such as)\b', clause, re.I)
            and re.search(r'\baligns?\s+with\s+(?:the\s+)?[\x60\'\"]?'
                          + re.escape(datasets[0]) + r'[\x60\'\"]?\s+(?:category|dataset)\s*$',
                          clause, re.I)
            and not re.search(r'\b(?:entire|whole|only|all|exclusiv(?:e|ely))\b', clause, re.I))
        if (separate_datasets and table in product_samples and len(set(datasets)) == 1
                and (sample_contrast or not re.search(r'\bcategor(?:y|ies)\b', identity_clause, re.I))
                and not re.search(r'\b(?:entire|whole|only|all|exclusiv(?:e|ely))\b', identity_clause, re.I)):
            continue
        observed = ' '.join(str(value) for item in profiles for value in item.get('values', [])).casefold()
        if not all(dataset.casefold() in observed for dataset in datasets):
            return 'Schema alone does not establish a dataset/category identity. Keep it unresolved and request an observed categorical profile.'
        if re.search(r'\b(?:likely|probably|related to|is the table for|belongs? to|corresponds? to)\b', clause, re.I):
            return 'An observed category sample proves membership only, not the identity or exclusive scope of the entire table. State the observed labels and retain the category filter; keep broader mappings unresolved.'
    return None


def _nonassertive_claim(message, start, end, assertion_start=0):
    """Recognize a bounded question/request/hypothesis, not truth of a claim.

    Sentence scope matters: a question in one sentence must not exempt a
    declarative assertion in the next. ``likely``/``probably`` alone remain
    identity claims and intentionally do not discharge the evidence obligation.
    """
    separators = list(re.finditer(r'[.!?\n;]', message[:start]))
    sentence_start = separators[-1].end() if separators else 0
    prefix = message[sentence_start:start]
    clause = message[start:end]
    scope_before_assertion = prefix + clause[:assertion_start]
    sentence = prefix + clause
    if end < len(message) and message[end] == '?':
        return True
    if re.match(r'\s*(?:what|which|where|when|why|how|whether|can|could|does|do|is|are|has|have|would|should)\b', sentence, re.I):
        return True
    if re.search(r'\b(?:if|unless|assuming|supposing|hypothesiz(?:e|ing)|hypothesis|hypothetical|potential candidate|possible candidate|unverified|unresolved|unknown|not established|does not establish)\b', sentence, re.I):
        return True
    if re.search(r'\b(?:verify|check|confirm|determine|test|establish|investigate|inspect|find out)\b[^.!?;]{0,140}\b(?:whether|if|that)\b', scope_before_assertion, re.I):
        return True
    if re.search(r'\b(?:show|reveal|clarify)\b[^.!?;]{0,80}\b(?:whether|if)\b', scope_before_assertion, re.I):
        return True
    if re.search(r'\b(?:may|might|could|would|possibly|potentially)\b', scope_before_assertion, re.I):
        return True
    return False


def contradicted_schema_claim(message, sources):
    """Flag narrow column-existence claims contradicted by cited public data.

    Call with the actual cited public sources, preferably just the relevant
    progress.completed or message string. A missing-column receipt establishes
    only that negative claim in its recorded table/scope. Later current schema
    may supersede it. A complete current schema also contradicts an explicit
    absence claim about one of its columns; a query error does not erase that
    schema. This recognizer does not infer meanings from column names.
    """
    negative = {}
    for source in sources:
        if source.get('instance_complete') or source.get('outcome') == 'terminal' or source.get('status') == 'stale':
            continue
        for item in [source.get('schema', {}), *source.get('knowledge', [])]:
            if not isinstance(item, dict):
                continue
            if item.get('kind') == 'missing_column' and item.get('scope') == 'table' and len(item.get('tables', [])) == 1:
                table = item['tables'][0].casefold()
                column = item.get('identifier', '').rsplit('.', 1)[-1].casefold()
                if column:
                    negative[table, column] = True
            elif item.get('kind') == 'table_schema':
                table = item.get('table', '').casefold()
                for column in item.get('columns', []):
                    negative.pop((table, column.get('name', '').casefold()), None)
        # Existing typed receipts may expose the negative projection directly.
        if (source.get('error_kind') == 'missing_column' and len(source.get('tables', [])) == 1
                and source.get('missing_identifier') and not source.get('knowledge')):
            negative[source['tables'][0].casefold(), source['missing_identifier'].rsplit('.', 1)[-1].casefold()] = True
    for (table, column) in negative:
        quoted_table = r"[\x60'\"]?" + re.escape(table) + r"[\x60'\"]?"
        quoted_column = r"[\x60'\"]?" + re.escape(column) + r"[\x60'\"]?"
        patterns = [
            r'\b(?:table\s+)?' + quoted_table + r'\s+(?:table\s+)?(?:has|contains?|includes?|provides?)\s+(?:a\s+|an\s+|the\s+)?(?:column\s+)?' + quoted_column + r'\b',
            r'\b(?:column\s+)?' + quoted_column + r'\s+(?:column\s+)?(?:exists?|is (?:present|available))\s+(?:in|on)\s+(?:the\s+)?(?:table\s+)?' + quoted_table + r'\b',
        ]
        # The actual helper failure named only a column ("Schema and data
        # confirm the presence of ..."). An omitted table is unambiguous
        # only when every relevant cited missing-column source names one table.
        if len({name for name, field in negative if field == column}) == 1:
            patterns.extend([
                r'\b(?:confirm(?:s|ed)?|establish(?:es|ed)?|show(?:s|ed)?|demonstrate(?:s|d)?)\s+(?:the\s+)?(?:presence|existence)\s+of\s+(?:the\s+)?' + quoted_column + r'\s+(?:column\b)?',
                r'\b(?:column\s+)?' + quoted_column + r'\s+column\s+(?:exists?|is (?:present|available))\b(?!\s+(?:in|on)\b)',
            ])
        for pattern in patterns:
            for match in re.finditer(pattern, message, re.I):
                if _nonassertive_claim(message, match.start(), match.end()):
                    continue
                before = message[max(0, match.start() - 25):match.start()]
                if re.search(r'\b(?:not|no|missing|without|lacks?)\s*$', before, re.I):
                    continue
                return ('The cited public negative evidence reports no such column ' + column + ' for ' + table +
                        '. Do not state that this column exists without a later confirming schema observation.')
    # Absence claims require an explicit table and column. Only agreeing,
    # complete, successful current schemas establish their contradiction; an
    # error, capped projection, or incomplete schema is not presence proof.
    schemas, conflicting = {}, set()
    for source in sources:
        if (source.get('instance_complete') or source.get('status') == 'stale'
                or source.get('truncated') or source.get('outcome') != 'success'):
            continue
        for item in _properties_of(source):
            if item.get('kind') != 'table_schema' or item.get('complete') is not True:
                continue
            table, columns = item.get('table'), item.get('columns')
            if (not isinstance(table, str) or not isinstance(columns, list)
                    or any(not isinstance(column, dict) or not isinstance(column.get('name'), str)
                           for column in columns)):
                continue
            table = table.casefold()
            names = {column['name'].casefold() for column in columns}
            if table in schemas and schemas[table] != names:
                conflicting.add(table)
            schemas[table] = names
    for table, columns in schemas.items():
        if table in conflicting:
            continue
        quoted_table = r"[\x60'\"]?" + re.escape(table) + r"[\x60'\"]?"
        for column in sorted(columns):
            quoted_column = r"[\x60'\"]?" + re.escape(column) + r"[\x60'\"]?"
            patterns = [
                r'(?<![\w.])' + quoted_table + r'\s+(?:table\s+)?'
                r"(?:does(?:\s+not|n['’]t)\s+(?:have|contain|include)|has\s+no|lacks?|is\s+missing)\s+"
                r'(?:(?:a|an|the)\s+)?(?:(?:column|field)\s+)?' + quoted_column + r'(?!\w)',
                r'(?<![\w.])(?:(?:column|field)\s+)?' + quoted_column + r'\s+(?:(?:column|field)\s+)?'
                r"(?:does(?:\s+not|n['’]t)\s+exist|is\s+(?:missing|absent|not\s+(?:present|available)))\s+"
                r'(?:in|on|from)\s+(?:the\s+)?(?:table\s+)?' + quoted_table + r'(?!\w)',
            ]
            for pattern in patterns:
                for match in re.finditer(pattern, message, re.I):
                    if _nonassertive_claim(message, match.start(), match.end()):
                        continue
                    return ('The cited complete public schema for ' + table + ' includes ' + column +
                            '. Do not state that this column is absent; distinguish base-table schema '
                            'from query scope and aliases before replacing a column.')
    return None
