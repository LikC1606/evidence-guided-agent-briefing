"""Pure public-evidence tools and conservative database advice checks.

No database handle, filesystem, benchmark answers or query executor is accepted.
The calculator operates on explicit expressions; it never selects operands from
receipts or supplies a task-specific formula on the main agent's behalf.
"""
from __future__ import annotations

import re

from .collaboration_information import calculate
from .database_evidence import (_column_references, _pragma_table, _simple_scope, _table_references,
                                _tokens, blocked_sql, normalize_sql)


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


def advice_problem(sql, receipts):
    reason = blocked_sql(sql, receipts) or pointless_catalog_query(sql, receipts)
    if reason:
        return reason
    tokens = _tokens(sql)
    tables, _, _ = _table_references(tokens)
    pragma = _pragma_table(tokens)
    if pragma:
        tables = [pragma]
    # Only complete observed catalogs contradict an invented table. Recognized
    # unqualified PRAGMA targets are metadata, not SELECT column references.
    if not pragma and not _simple_scope(tokens):
        return None
    properties = list(_properties(receipts))
    catalogs = [item for item in properties if item.get('kind') == 'table_list' and item.get('complete')]
    if catalogs:
        known = set(catalogs[-1]['tables']) | {'sqlite_master', 'sqlite_schema', 'pragma_table_info'}
        absent = [table for table in tables if table not in known and '.' not in table]
        if absent:
            return 'The complete public catalog does not contain ' + ', '.join(absent) + '; use observed identifiers.'
    if pragma:
        return None
    if len(tables) == 1:
        schemas = [item for item in properties if item.get('kind') == 'table_schema'
                   and item.get('table') == tables[0] and item.get('complete')]
        if schemas:
            known = {column['name'] for column in schemas[-1].get('columns', [])}
            missing = {name for table, name in _column_references(tokens)
                       if (table is None or table == tables[0]) and name not in known}
            if missing:
                return 'The complete public schema for ' + tables[0] + ' lacks ' + ', '.join(sorted(missing)) + '; inspect the correct table role.'
    return None


def unsupported_mapping(message, sources):
    """Recognize explicit table-identity guesses; source existence is insufficient."""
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
        assertion = re.search(r'\b(?:likely|probably|contains?|related to|is the table for|belongs? to|corresponds? to)\b', clause, re.I)
        if not assertion:
            continue
        if _nonassertive_claim(message, match.start(), match.end(), assertion.start()):
            continue
        # An explicitly unresolved hypothesis is a request to verify, not a
        # declaration of observed table identity. Keep such uncertainty legal.
        if re.search(r'\b(?:unverified|unresolved|hypothesis|unknown|not established|does not establish)\b', clause, re.I):
            continue
        datasets = re.findall(r'electronics|office\s+products?|musical\s+instruments?', clause, re.I)
        if not datasets:
            continue
        table = match.group(1).casefold()
        profiles = [item for item in _properties(sources) if item.get('kind') == 'categorical_profile'
                    and item.get('table') == table]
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
    if re.search(r'\b(?:may|might|could|would|possibly|potentially)\b', scope_before_assertion, re.I):
        return True
    return False


def contradicted_schema_claim(message, sources):
    """Flag narrow positive column-existence claims contradicted by citations.

    Call with the actual cited public sources, preferably just the relevant
    progress.completed or message string. A missing-column receipt establishes
    only that negative claim in its recorded table/scope. Later current schema
    may supersede it. This recognizer does not infer meanings from column names.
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
    return None
