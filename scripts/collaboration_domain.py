"""Internal interpretation of public receipts for existing EGAB callers.

Database extraction is deliberately narrow. Other environments retain their
public action/observation JSON without treating SQLite rules as general learning.
The session owns receipt identities and storage; adapters interpret that data
and prepare the complete domain view for the helper.
"""

from __future__ import annotations

from copy import deepcopy
import json
import re

from .database_evidence import (_column_references, _identifier, _pragma_table, _probe_projections,
                                _rows, _table_references, _tokens, annotate_receipt)
from .database_assistance import (_properties_of, advice_result_problem, prepare_turn,
                                  price_coverage_profile, price_relationship_profile, price_population_problem)
from .database_task_contract import (assess_query, build_task_contract, is_review_rating_measurement,
                                     mixed_review_year_types, top_level_grouped)
from .database_investigation import (_command_key, multiple_statement_problem, observation_commands, proposed_observation,
                                     unsupported_result_claim)
from .experience_memory import ExperienceBank, RetrievalIntent


def _repeated_observation_problem(message, receipts, sources, *, answer_review=False):
    """Reject one explicit next query only when its complete result is visible."""
    commands = observation_commands(message)
    labels = list(re.finditer(r'\bsuggested\s+query\s*:', message, re.I))

    def key(sql):
        exact = _command_key(sql)
        if exact is not None and _pragma_table(_tokens(sql)):
            # PRAGMA's table argument is an identifier. Quoting it does not
            # create a new schema observation; keep the method and all tokens.
            tokens = _tokens(sql)
            return (tokens[:-1] if tokens[-1:] == [('symbol', ';')] else tokens, [])
        return exact

    for position, label in enumerate(labels):
        end = labels[position + 1].start() if position + 1 < len(labels) else len(message)
        action = proposed_observation(message[label.start():end])
        if action is None or action['content'] not in commands:
            continue
        proposed_key = key(action['content'])
        for index, receipt in enumerate(receipts, 1):
            source_id = f'O{index}'
            source = (sources or {}).get(source_id)
            if (not source or source.get('source') != 'main_observation'
                    or any(item.get('truncated') or item.get('instance_complete')
                           or item.get('outcome') in {'error', 'terminal', 'empty'}
                           or item.get('status') == 'stale' for item in (receipt, source))):
                continue
            actual = receipt.get('action') or {}
            if (actual.get('action') == 'QUERY' and key(actual.get('content')) == proposed_key
                    and annotate_receipt(actual, receipt.get('observation'))['outcome'] == 'success'):
                if answer_review:
                    headers, rows = _rows(receipt['observation'])
                    # The answer-check caller already treats an observed final
                    # scalar as idempotent, without executing it or reopening a
                    # missing-observation request. This shape is not proof that
                    # the result is semantically correct.
                    explicit = (len(headers) == len(rows) == 1 and len(rows[0]) == 1
                                and (headers[0].casefold() in {
                                    'answer', 'final_answer', 'result', 'percentage', 'ratio', 'difference', 'gap'}
                                     or re.match(r'\s*select\s+round\s*\(', actual['content'], re.I)))
                    if explicit:
                        continue
                return ('This Suggested query has already succeeded in the current task; its complete '
                        'result is already visible at ' + source_id + '. Interpret that result against '
                        'the current information goal. If another observation is needed, give one '
                        'different Suggested query: that can resolve the remaining gap, rather than '
                        'repeating this command. A successful execution alone does not verify a '
                        'dataset identity, field meaning or table relationship.')
    return None


def _required_conjuncts(tokens):
    """Recognize required AND terms; leave other boolean expressions unknown."""
    while tokens[:1] == [('symbol', '(')] and tokens[-1:] == [('symbol', ')')]:
        depth = 0
        for index, token in enumerate(tokens):
            depth += (token == ('symbol', '(')) - (token == ('symbol', ')'))
            if depth == 0:
                break
        if index != len(tokens) - 1:
            break
        tokens = tokens[1:-1]
    depth, cuts = 0, []
    for index, token in enumerate(tokens):
        depth += (token == ('symbol', '(')) - (token == ('symbol', ')'))
        if depth == 0:
            if token == ('id', 'or'):
                return []
            if token == ('id', 'and'):
                cuts.append(index)
    if not cuts:
        return [tokens]
    edges = [-1, *cuts, len(tokens)]
    return [term for left, right in zip(edges, edges[1:])
            for term in _required_conjuncts(tokens[left + 1:right])]


def _requires_both_candidate_matches(sql, relation):
    """Recognize a flat probe that only observes the candidates' intersection.

    This is not a general join validator. Independent subqueries, unions,
    different tables/keys and unsupported scopes remain available for discovery.
    """
    tokens = _tokens(sql)
    if tokens[-1:] == [('symbol', ';')]:
        tokens = tokens[:-1]
    review, product = (relation.get(name, '').casefold() for name in ('table', 'product_table'))
    candidates = {name.casefold() for name in relation.get('candidate_columns', [])}
    if (tokens[:1] != [('id', 'select')] or tokens.count(('id', 'select')) != 1
            or len(candidates) != 2 or not review or not product
            or any(('id', name) in tokens for name in ('with', 'union', 'except', 'intersect'))):
        return False
    comparison = _tokens(relation.get('comparison_query', ''))
    _, comparison_aliases, _ = _table_references(comparison)
    _, _, fields = _probe_projections(comparison)
    key = fields.get('product_key_1', [])
    if (len(key) != 3 or not key[0][0] == key[2][0] == 'id'
            or key[1] != ('symbol', '.') or comparison_aliases.get(key[0][1]) != product):
        return False
    product_key = key[2][1]
    tables, aliases, occupied = _table_references(tokens)
    if set(tables) != {review, product}:
        return False
    markers, depth = [], 0
    for index, token in enumerate(tokens):
        depth += (token == ('symbol', '(')) - (token == ('symbol', ')'))
        if depth == 0 and token[0] == 'id' and token[1] in {
                'from', 'join', 'where', 'group', 'having', 'order', 'limit'}:
            markers.append((index, token[1]))
    bindings, conditions = [], []
    for position, (index, kind) in enumerate(markers):
        end = markers[position + 1][0] if position + 1 < len(markers) else len(tokens)
        if position + 1 < len(markers) and markers[position + 1][1] == 'join':
            while tokens[end - 1] in [('id', name) for name in
                                          ('inner', 'left', 'right', 'full', 'outer', 'cross', 'natural')]:
                end -= 1
        if kind not in {'from', 'join'}:
            if kind == 'where':
                conditions = _required_conjuncts(tokens[index + 1:end])
            continue
        table, stop = _identifier(tokens, index + 1)
        if table not in {review, product} or tokens[stop:stop + 1] == [('symbol', '(')]:
            return False
        if tokens[stop:stop + 1] == [('id', 'as')]:
            stop += 1
        alias = tokens[stop][1] if stop in occupied and stop < len(tokens) else table
        mode = 'inner'
        if kind == 'join':
            modifiers = [value for _, value in tokens[max(0, index - 2):index]]
            if any(name in modifiers for name in ('right', 'full', 'cross', 'natural')):
                return False
            mode = 'left' if 'left' in modifiers else 'inner'
        on = next((i for i in range(stop, end) if tokens[i] == ('id', 'on')), None)
        bindings.append((table, alias, mode,
                         _required_conjuncts(tokens[on + 1:end]) if on is not None else []))
    if (not bindings or bindings[0][0] != review
            or any(table != product for table, *_ in bindings[1:])
            or len({alias for _, alias, _, _ in bindings}) != len(bindings)
            or any(aliases.get(alias) != table for table, alias, _, _ in bindings)):
        return False
    review_alias, required = bindings[0][1], set()
    for _, alias, mode, terms in bindings[1:]:
        nonnull = [('id', alias), ('symbol', '.'), ('id', product_key),
                   ('id', 'is'), ('id', 'not'), ('id', 'null')]
        if mode == 'left' and nonnull not in conditions:
            continue
        product_reference = [('id', alias), ('symbol', '.'), ('id', product_key)]
        for candidate in candidates:
            review_reference = [('id', review_alias), ('symbol', '.'), ('id', candidate)]
            if any(term in [review_reference + [('symbol', '=')] + product_reference,
                            product_reference + [('symbol', '=')] + review_reference]
                   for term in terms):
                required.add(candidate)
    return required == candidates


def _unmatched_pair_advice_problem(commands, gap, decisions):
    if gap is None:
        return None
    for relation in decisions:
        if (relation.get('decision') != 'product_review_relation'
                or relation.get('state') != 'pairing_unresolved'
                or not relation.get('unmatched_comparison_source_ids')):
            continue
        if any(_requires_both_candidate_matches(sql, relation) for sql in commands):
            discovery = relation.get('pairing_discovery_query') or "SELECT name FROM sqlite_master WHERE type='table';"
            return ('The all-NULL candidate comparison at '
                    + json.dumps(relation['unmatched_comparison_source_ids'])
                    + ' is a bounded sample, not proof of whole-table zero coverage or a wrong dataset. '
                    'This query requires BOTH candidate links to match the same review; an empty '
                    'intersection cannot distinguish which candidate independently matches. Give one '
                    'next observation that can resolve the pairing, for example Suggested query: '
                    + discovery + ' You may instead inspect a declared foreign key or another '
                    'candidate structure/sample, measure BOTH candidates independently across the '
                    'whole table, or observe one candidate\'s actual non-NULL matched product records. '
                    'Keep the observed product-group interpretation separate from this unresolved pairing.')
    return None


def _year_advice_sources_problem(sql, cited_ids, sources, receipts):
    """Keep reused historical columns and attribute keys visible to the actor.

    This checks only observed dependencies of an exact year-coverage suggestion.
    New discoveries and PRAGMA requests need no invented historical support.
    """
    tokens = _tokens(sql)
    if tokens[:1] not in [[('id', 'select')], [('id', 'with')]]:
        return None
    tables, _, _ = _table_references(tokens)
    references = _column_references(tokens)
    literals = {value for kind, value in tokens if kind == 'literal'}

    def facts(projection):
        for property_ in _properties_of(projection):
            table = property_.get('table', '').casefold()
            if property_['kind'] == 'table_schema':
                for column in property_.get('columns', []):
                    yield ('column', table, column['name'].casefold())
            elif (property_['kind'] == 'categorical_profile'
                  and property_.get('column') in {'attr_key', 'attribute_key'}):
                for value in property_.get('values', []):
                    yield ('attribute_key', table, property_['column'], value)

    local = set()
    for receipt in receipts:
        if receipt.get('instance_complete') or receipt.get('outcome') == 'terminal':
            continue
        action = receipt.get('action') or {}
        projection = annotate_receipt(action, receipt.get('observation'))
        local.update(facts(projection))
        current_tokens = _tokens(action.get('content', ''))
        # A successful direct query also establishes its referenced columns;
        # it need not repeat their PRAGMA before the helper can use them.
        if (projection['outcome'] == 'success' and current_tokens.count(('id', 'select')) == 1
                and ('id', 'with') not in current_tokens):
            current_tables, _, _ = _table_references(current_tokens)
            for table, column in _column_references(current_tokens):
                table = table or (current_tables[0] if len(current_tables) == 1 else None)
                if table is not None:
                    local.add(('column', table, column))
    historical = {}
    for source_id, source in sources.items():
        if (not source_id.startswith(('M', 'Q')) or source.get('source') == 'main_observation'
                or source.get('status') == 'stale' or source.get('truncated')
                or source.get('instance_complete') or source.get('outcome') == 'terminal'):
            continue
        historical[source_id] = {fact for projection in source.get('projections', [source])
                                 if not projection.get('truncated')
                                 for fact in facts(projection)}
    cited, pending = set(), list(cited_ids)
    while pending:
        source_id = pending.pop()
        if source_id in cited:
            continue
        cited.add(source_id)
        if source_id.startswith('M'):
            pending.extend(sources.get(source_id, {}).get('evidence_ids', []))
    supported = local | {fact for source_id in cited for fact in historical.get(source_id, ())}
    missing = {}
    for source_id, known in historical.items():
        for fact in known - supported:
            _, table, column, *value = fact
            if (table in tables and any(name == column and qualifier in {None, table}
                                        for qualifier, name in references)
                    and (not value or value[0] in literals)):
                missing.setdefault(source_id, []).append(table + '.' + column +
                                                        (('=' + repr(value[0])) if value else ''))
    if missing:
        return ('This suggestion reuses historical structure or attribute-key observations. '
                'Cite the corresponding visible public source IDs in '
                'sources so their bodies are delivered with the SQL: '
                + json.dumps(missing, ensure_ascii=False)
                + '. A new discovery or PRAGMA may instead use sources=[] when it does not rely on these observations.')
    return None


class DatabaseEvidenceAdapter:
    """Keep SQLite interpretation and its run-local experience together."""

    domain = "database"
    automatic_extraction_supported = True

    def __init__(self, *, experience, config, bank=None):
        self.experience_enabled = experience
        self.config = config
        self.bank = bank if experience else None
        self._reply_context = None

    def start(self, stage):
        if self.experience_enabled:
            if self.bank is None or not self.config.retain_experience:
                self.bank = ExperienceBank(self.config.memory_max_facts, self.config.memory_max_chars)
            self.bank.advance_stage(stage)

    def annotate(self, action, observation):
        return annotate_receipt(action, observation)

    def prepare_turn(self, task, question, *, receipts, sources, candidate=None, context=None,
                     new_historical_ids=None, investigation=None, new_receipt_ids=None, automatic=False):
        prepared = prepare_turn(task, question, receipts=receipts, sources=sources, candidate=candidate,
                                context=context, new_historical_ids=new_historical_ids,
                                investigation=investigation, new_receipt_ids=new_receipt_ids, automatic=automatic)
        self._reply_context = (build_task_contract(task), deepcopy(receipts),
                               None if prepared.get('focused_evidence') else prepared['gap'],
                               prepared['property_decisions'],
                               (context or {}).get('trigger') == 'answer_check' and prepared['gap'] is None)
        return prepared

    def proposed_observation(self, message):
        return proposed_observation(message)

    def validate_reply(self, arguments, *, sources=None):
        progress = arguments.get('progress') or {}
        text = '\n'.join([arguments.get('message', ''), progress.get('completed', ''),
                          progress.get('remaining', '')])
        commands = observation_commands(text)
        for sql in commands:
            if reason := multiple_statement_problem(sql):
                return reason
        if self._reply_context is not None:
            contract, receipts, gap, decisions, answer_review = self._reply_context
            if contract['required'].get('product_review_conditions'):
                for sql in commands:
                    table = _pragma_table(_tokens(sql), ('table_info', 'table_xinfo'))
                    if not table:
                        continue
                    known = []
                    for source_id, source in (sources or {}).items():
                        if (source.get('status') == 'stale' or source.get('truncated')
                                or source.get('instance_complete') or source.get('outcome') == 'terminal'):
                            continue
                        projections = source.get('projections', [source])
                        for projection in projections:
                            if projection.get('truncated'):
                                continue
                            properties = _properties_of(projection)
                            if (not any(item['kind'] == 'table_schema' for item in properties)
                                    and projection.get('action')):
                                properties = _properties_of(annotate_receipt(
                                    projection['action'], projection.get('observation')))
                            for item in properties:
                                if (item['kind'] != 'table_schema' or not item.get('complete')
                                        or item['table'].casefold() != table):
                                    continue
                                names = {column['name'].casefold() for column in item.get('columns', [])}
                                if (names.intersection({'ttl', 'title', 'product_name'})
                                        and any(re.search(r'(?:^|_)(?:prc|price|cost)(?:_|$)', name)
                                                for name in names)):
                                    known.append(source_id)
                    if known:
                        return ('The complete product schema for ' + json.dumps(table)
                                + ' is already visible at ' + json.dumps(list(dict.fromkeys(known))[:4])
                                + '. Repeating its PRAGMA cannot reveal a missing review-count field. '
                                'Reuse that schema. Per-product review counts and actual review means '
                                'require review-side records and their product relationship; stored '
                                'product rating summaries do not establish them. Give one Suggested query: '
                                'for missing review structure from the public catalog, or a new measurement '
                                'using already observed review columns. Preserve all original conditions.')
            if reason := _repeated_observation_problem(arguments.get('message', ''), receipts, sources,
                                                       answer_review=answer_review):
                return reason
            if reason := _unmatched_pair_advice_problem(commands, gap, decisions):
                return reason
            for sql in commands:
                if problem := price_population_problem(sql, decisions):
                    return problem
            if gap and gap.get('price_structure_observation'):
                table = gap['price_structure_observation']
                if not any(_pragma_table(_tokens(sql), ('table_info', 'table_xinfo')) == table.casefold()
                           for sql in commands):
                    return ('The price sample is a partial projection. Give one Suggested query: '
                            'PRAGMA table_info("' + table.replace('"', '""') + '"); '
                            'Observe all price representations before assuming dollar units or calculating.')
            if gap and gap.get('price_coverage_observation'):
                target = gap['price_coverage_observation']
                if not any(price_coverage_profile(sql, target['table'], target['columns']) for sql in commands):
                    return ('A price sample does not establish population coverage. Give one Suggested query: '
                            'with COUNT(*) and COUNT of each observed price field '
                            + json.dumps(target['columns']) + ' across ' + json.dumps(target['table'])
                            + ', without WHERE/GROUP/LIMIT. A dollar-named field may omit eligible original prices; '
                            'measure this before proposing the final statistic.')
            if gap and gap.get('price_relationship_observation'):
                target = gap['price_relationship_observation']
                if not any(price_relationship_profile(sql, target['table'], target['columns']) for sql in commands):
                    return ('The observed price counts differ. Before choosing a representation, compare '
                            'whole-table scale and missingness; the less populated field alone loses prices. '
                            'Give one Suggested query: ' + target['query']
                            + ' Interpret the returned scale and missing direction before the final statistic.')
            category_discovery = bool(commands and any(
                _command_key(sql) == _command_key(discovery)
                for sql in commands for decision in decisions
                if decision['decision'] == 'dataset_representation'
                for discovery in decision.get('discovery_commands', [])))
            if gap and (gap.get('category_structure_observation') or gap.get('category_values_observation')
                        or gap.get('category_relationship_observation')):
                # A default taxonomy candidate is an investigation aid, not a
                # certified dataset mapping. Any actual catalog entry may be
                # inspected before choosing its representation or relationship.
                catalog_tables = set()
                for source in (sources or {}).values():
                    if (source.get('truncated') or source.get('status') == 'stale'
                            or source.get('instance_complete') or source.get('outcome') in {'error', 'terminal'}):
                        continue
                    for projection in source.get('projections', [source]):
                        if projection.get('truncated') or projection.get('instance_complete'):
                            continue
                        for item in _properties_of(projection):
                            if item['kind'] == 'table_list':
                                catalog_tables.update(table.casefold() for table in item.get('tables', []))
                category_discovery = category_discovery or bool(commands and all(
                    _pragma_table(_tokens(sql), ('table_info', 'table_xinfo')) in catalog_tables
                    for sql in commands))
            if gap and gap.get('category_relationship_observation') and not category_discovery:
                target = gap['category_relationship_observation']
                if not any(_command_key(sql) == _command_key(target['query']) for sql in commands):
                    return ('The category labels are observed, but this candidate relationship to the '
                            'current product group has not been observed. Give one Suggested query: '
                            + target['query'] + ' Interpret its product keys and titles alongside the '
                            'category labels before computing membership. A main_cat equality or LIKE '
                            'does not replace that evidence. Another structure discovery from the '
                            'visible public catalog is also valid; names alone establish no relationship.')
            if gap and gap.get('category_structure_observation') and not category_discovery:
                table = gap['category_structure_observation']
                if not any(_pragma_table(_tokens(sql), ('table_info', 'table_xinfo')) == table.casefold()
                           for sql in commands):
                    return ('The requested category representation has not been observed. Give one '
                            'Suggested query: PRAGMA table_info("' + table.replace('"', '""') + '"); '
                            'Inspect its actual columns before guessing category membership or taxonomy '
                            'level. Another structure discovery from the visible public catalog is '
                            'also valid; its name does not establish a dataset or relationship.')
            if gap and gap.get('dataset_category_columns'):
                for sql in commands:
                    tokens = _tokens(sql)
                    if ('id', 'where') not in tokens:
                        continue
                    start = tokens.index(('id', 'where')) + 1
                    if any(kind == 'id' and name in gap['dataset_category_columns']
                           and tokens[index + 1:index + 2] == [('symbol', '=')]
                           and index + 2 < len(tokens) and tokens[index + 2][0] == 'literal'
                           for index, (kind, name) in enumerate(tokens[start:], start)):
                        return ('The task requests a whole separate dataset, without a category subset. '
                                'A matching main_cat label does not identify that dataset. Use the '
                                'representative product titles to assess the table population; if it '
                                'belongs to another dataset or remains unclear, give one Suggested query: '
                                'to inspect another candidate from the public catalog. Do not add this '
                                'guessed category equality to the next probe or computation.')
            value_target = ((gap.get('dataset_observation') or
                             (gap.get('category_values_observation') if not category_discovery else None))
                            if gap else None)
            if value_target:
                target = value_target
                observed = False
                for sql in commands:
                    tokens = _tokens(sql)
                    names = {value for kind, value in tokens if kind == 'id'}
                    tables, _, _ = _table_references(tokens)
                    if (tokens[:1] == [('id', 'select')] and tokens.count(('id', 'select')) == 1
                            and tables == [target['table'].casefold()]
                            and {name.casefold() for name in target['columns']}.issubset(names)
                            and not names.intersection({'where', 'group', 'having', 'count', 'avg', 'sum', 'min', 'max'})
                            and any(tokens[index] == ('id', 'limit') and index + 1 < len(tokens)
                                    and tokens[index + 1][0] == 'number' and tokens[index + 1][1].isdigit()
                                    and 0 < int(tokens[index + 1][1]) <= 100
                                    for index in range(len(tokens)))):
                        observed = True
                if not observed:
                    if gap.get('category_values_observation'):
                        return ('The category structure is known, but its actual values and link keys '
                                'remain unobserved. Give one Suggested query: with a bounded SELECT of '
                                + json.dumps(target['columns']) + ' FROM ' + json.dumps(target['table'])
                                + ', retaining NULLs with no WHERE filter or aggregate and a positive '
                                'LIMIT of at most 100. A guessed main_cat equality or title keyword '
                                'does not establish the requested taxonomy level or product membership.')
                    return ('Dataset identity is still unobserved. Start with Suggested query: and one '
                            'complete SQL SELECT from ' + json.dumps(target['table']) + ' including '
                            + json.dumps(target['columns']) + ', with no WHERE or aggregate and a '
                            'positive LIMIT of at most 100. Include candidate price fields when relevant. '
                            'General prose about inspecting fields or another guessed category filter '
                            'does not supply the requested unfiltered observation.')
            if gap and gap.get('decision') == 'review_rating_population':
                for sql in commands:
                    if not is_review_rating_measurement(contract, sql):
                        continue
                    audit = assess_query(contract, sql, receipts)
                    tokens = _tokens(sql)
                    # Separate conditional means can include the same edge
                    # twice. One ordered CASE assigns each row only once.
                    independent_bands = sum(tokens[index:index + 3] == [
                        ('id', 'avg'), ('symbol', '('), ('id', 'case')]
                        for index in range(len(tokens))) > 1
                    issues = [item for item in [*audit['warnings'], *audit['blocking_issues']]
                              if item['code'] in {'review_rating_grain_unresolved',
                                                 'missing_active_status_predicate',
                                                 'missing_verification_predicate'}
                              or item['code'] == 'overlapping_inclusive_bands' and independent_bands]
                    if issues:
                        return ' '.join(item['message'] for item in issues)
            if gap and gap.get('decision') == 'entity_year_coverage':
                if (not commands and gap.get('entity_representation_required')
                        and gap.get('entity_representation_available')):
                    return ('The actual brands and their product links are still unobserved; product IDs '
                            'cannot substitute for brands. The public attribute structure is available. '
                            'Explain the current gap, then give one Suggested query: with a bounded SELECT using the observed '
                            'brand/key/value representation and product-link keys from one entity table. '
                            'Include LIMIT; resolve the review link and times after observing that representation. '
                            'A generic request to wrap the existing per-product count does not resolve this gap.')
                if not commands and gap.get('observation_columns'):
                    return ('The cited public schema already provides review time candidates. Explain the '
                            'current gap, then give one Suggested query: with an exact SQL observation of those populated time '
                            'fields and product-link keys, or the brand/year measurement if established. '
                            'A general instruction to inspect reviews does not advance this known target.')
                for sql in commands:
                    if reason := _year_advice_sources_problem(sql, arguments.get('sources', []),
                                                             sources or {}, receipts):
                        return reason
                    tokens = _tokens(sql)
                    names = {value for kind, value in tokens if kind == 'id'}
                    tables, _, _ = _table_references(tokens)
                    time_candidates = [item for item in gap.get('review_time_candidates', [])
                                       if item['table'].casefold() in tables]
                    # NULL-population and link probes can justify a simpler
                    # measurement; they need not themselves be final coverage.
                    if (tokens[:1] == [('id', 'pragma')]
                            or {'count', 'is', 'null'}.issubset(names)):
                        continue
                    if (gap.get('observation_columns') and not any(
                            {name.casefold() for name in item['columns']}.issubset(names)
                            for item in time_candidates)):
                        return ('Brand values are already observed. Explain the current gap, then give one Suggested query: to '
                                'observe the populated review time fields together: '
                                + json.dumps(gap['observation_columns'])
                                + ', plus the product-link key, using a bounded SELECT. '
                                'Another brand lookup does not resolve the current information target.')
                    coverage_aggregate = ({'count', 'group'}.issubset(names)
                                          and all(year in {value for _, value in tokens}
                                                  for year in contract['required']['year_coverage']))
                    if gap.get('measurement_required') and coverage_aggregate:
                        if mismatch := mixed_review_year_types(sql, gap.get('review_time_schema_evidence', [])):
                            return (mismatch['message']
                                    + ' Return one Suggested query: with the year type normalized, retaining '
                                    'the brand-key filter, requested-year filter and per-brand HAVING. '
                                    'Wrap qualifying brand groups in SELECT COUNT(*) FROM (...) to return '
                                    'one scalar brand count, rather than a list or a product count.')
                        references = _column_references(tokens)
                        complete_year_used = any(
                            item['table'].casefold() in tables and any(
                                column == item['column'].casefold() and (
                                    table == item['table'].casefold() or table is None and len(tables) == 1)
                                for table, column in references)
                            for item in gap.get('complete_year_columns', []))
                        if (gap.get('measurement_columns') and not complete_year_used and not any(
                                {name.casefold() for name in item['columns']}.issubset(names)
                                for item in time_candidates)):
                            return ('The review samples expose several time fields: '
                                    + json.dumps(gap['measurement_columns'])
                                    + '. A small sample does not establish that one field covers every review. '
                                    'Derive one year ONCE in a CTE using COALESCE/CASE across populated '
                                    'fields and the observed date format. JOIN that CTE to brands, WHERE '
                                    'the derived year is IN (' + ', '.join(contract['required']['year_coverage'])
                                    + ') BEFORE GROUP BY brand, HAVING COUNT(DISTINCT derived_year) = '
                                    + str(len(contract['required']['year_coverage']))
                                    + ', then wrap in SELECT COUNT(*) FROM (...). Use the SAME derived year '
                                    'throughout, normalize it and the comparison literals to the same SQL '
                                    'type, and retain the observed entity-key filter so other attribute values '
                                    'are not counted as brands. No separate predicates on original time fields and no '
                                    'count of years outside the requested set.')
                        if top_level_grouped(tokens):
                            return ('The task requests the number of qualifying brands. This query returns '
                                    'a per-brand list that may be capped. Wrap the qualifying brand/year '
                                    'groups in SELECT COUNT(*) FROM (...) and return one scalar count. '
                                    'Explain the current gap, then give one Suggested query: followed by this SQL statement.')
                    audit = assess_query(contract, sql, receipts)
                    mismatch = next((item for item in audit['warnings']
                                     if item['code'] == 'entity_year_coverage_unresolved'), None)
                    if mismatch:
                        return mismatch['message']
        return advice_result_problem(text)

    def snapshot(self, query, stage):
        return self.bank.snapshot(query, stage) if self.bank is not None else {}

    def prepare_experience(self, task, question, candidate, receipts, stage, *, investigation=None):
        """Retrieve from public request fields without exposing query assembly."""
        if self.bank is None:
            return {}
        public, known = [], []
        for item in receipts:
            if item.get("instance_complete") is True or item.get("outcome") == "terminal":
                continue
            action, observation = item["action"], item["observation"]
            annotation = self.annotate(action, observation)
            if annotation.get("outcome") == "terminal":
                continue
            public.append({"action": action, "observation": observation})
            # Use actual public action/outcome projections, never an arbitrary
            # caller-provided knowledge or evaluator field on the receipt.
            known.extend(annotation["knowledge"])
        retrieval_candidate = candidate
        if candidate is None and investigation is not None and investigation.get('stage') == stage:
            retrieval_candidate = investigation.get('proposed_action')
        intent = RetrievalIntent(task, question, retrieval_candidate, tuple(public[-3:]), tuple(known))
        return self.snapshot(intent, stage)

    @property
    def retrieval_diagnostics(self):
        """Detached accounting for the most recent retrieval, outside its budget."""
        return self.bank.retrieval_diagnostics if self.bank is not None else {}

    def observe_receipts(self, receipts, *, question_index, stage):
        if self.bank is None:
            return None
        # Arbitrary JSON still belongs to the session registry. Only the actual
        # database input shapes are candidates for narrow automatic extraction.
        database_receipts = [receipt for receipt in receipts
                             if isinstance(receipt.get("action"), dict)
                             and isinstance(receipt.get("observation"), str)]
        return self.bank.observe_receipts(database_receipts, question_index=question_index, stage=stage)


class GenericEvidenceAdapter:
    """Preserve public JSON without claiming unsupported automatic learning."""

    domain = "generic"
    automatic_extraction_supported = False
    bank = None

    def __init__(self, *, experience, config, bank=None):
        self.experience_enabled = experience

    def start(self, stage):
        pass

    def annotate(self, action, observation):
        # These detached values fit the same receipt merge used for database
        # annotations. Do not infer a domain, success or terminal state from text.
        return {"action": deepcopy(action), "observation": deepcopy(observation)}

    def prepare_turn(self, task, question, *, receipts, sources, candidate=None, context=None,
                     new_historical_ids=None, investigation=None, new_receipt_ids=None, automatic=False):
        """Keep generic public observations useful without applying SQLite rules."""
        budget = {key: deepcopy(context[key]) for key in ('queries_remaining', 'actor_calls_remaining')
                  if context is not None and key in context}
        gap = None
        if receipts and not receipts[-1].get('instance_complete') and receipts[-1].get('outcome') != 'terminal':
            gap = {'reason': 'new_public_observation', 'problem': 'A new public observation is available.',
                   'source_ids': [f'O{len(receipts)}'], 'trigger_source_ids': [],
                   'objective': 'Use the observed change to advance one decision or identify one specific missing observation.'}
        else:
            historical_id = next((source_id for source_id, source in sources.items()
                                  if source.get('source') != 'main_observation'
                                  and not source.get('instance_complete') and source.get('outcome') != 'terminal'
                                  and (new_historical_ids is None or source_id in new_historical_ids)), None)
            if historical_id:
                gap = {'reason': 'new_historical_information', 'problem': 'A public historical source is available for discussion.',
                       'source_ids': [historical_id], 'trigger_source_ids': [historical_id],
                       'objective': 'Use this source only within its stated qualifications to advance one decision; state any missing context.'}
        lines = ['ORIGINAL TASK:', task, '', 'MAIN AGENT QUESTION:', question]
        if gap:
            lines.extend(('', 'This consultation has one target (' + gap['reason'] + '):',
                          gap['problem'], gap['objective'],
                          json.dumps({'source_ids': gap['source_ids']}, ensure_ascii=False)))
        if candidate is not None:
            lines.extend(('', 'MAIN AGENT CANDIDATE (unexecuted):',
                          json.dumps(candidate, ensure_ascii=False, allow_nan=False)))
        if budget:
            lines.extend(('', 'REMAINING BUDGET:', json.dumps(budget, ensure_ascii=False, allow_nan=False)))
        return {'task': task, 'request': '\n'.join(lines), 'requirements': [], 'budget': budget, 'gap': gap,
                'progress_index': {}}

    def snapshot(self, query, stage):
        return {"stage": stage, "facts": [], "stale_facts": [],
                "automatic_extraction_supported": False,
                "experience_enabled": self.experience_enabled}

    def proposed_observation(self, message):
        return None

    def validate_reply(self, arguments, *, sources=None):
        return None

    def prepare_experience(self, task, question, candidate, receipts, stage, *, investigation=None):
        return self.snapshot("", stage)

    @property
    def retrieval_diagnostics(self):
        return {}

    def observe_receipts(self, receipts, *, question_index, stage):
        return {"added_count": 0, "rejected_count": 0, "errors": [],
                "automatic_extraction_supported": False,
                "experience_enabled": self.experience_enabled}


def make_evidence_adapter(environment_id, experience, config, bank=None):
    """Select only existing domains; never guess from SQL-like task content.

    ``collaboration-v1`` plus experience preserves the original Python/stdio
    SQLite behavior. A different explicit environment gets generic evidence.
    """
    database = environment_id == "clbench-database" or (
        environment_id == "collaboration-v1" and experience)
    adapter = DatabaseEvidenceAdapter if database else GenericEvidenceAdapter
    return adapter(experience=experience, config=config, bank=bank)
