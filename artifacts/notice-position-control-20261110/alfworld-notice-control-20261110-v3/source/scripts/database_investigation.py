"""Track an explicit observation command without inferring adoption or its truth.

JSON/code or a labeled, terminated command can open this optional investigation. Matching
uses actual subsequent receipts; no SQL is executed or supplied by this module.
"""
from __future__ import annotations

import json
import re

from .database_evidence import _tokens, annotate_receipt


_CODE = re.compile(r"```(?:sql|sqlite|json)?[ \t]*\n?(.*?)```|(?<!`)`([^`\n]+)`(?!`)", re.I | re.S)
_LABELED = re.compile(
    r"\b(?:(?:suggested|exact|next|corrected)\s+(?:query|command|observation)"
    r"(?:\s+(?:structure|statement))?\s*:|execute\s*:|"
    r"(?:use\s+)?(?:the\s+)?following\s+(?:query|sql)(?:\s+to\s+[^:;\n]{1,100})?\s*:|"
    r"follow\s+this\s+with\s*:|then\s+compute\s*:|suggest\s+the\s+next\s+step\s*:)"
    r"\s*(?:QUERY\s+)?(?=(?:SELECT|WITH|PRAGMA|EXPLAIN)\b)", re.I)
_ANOTHER_COMMAND = re.compile(
    r"(?:\s+|--[^\n]*(?:\n|$)|/\*.*?\*/)*"
    r"(?:(?:and|or)\s+)?(?:QUERY\s+)?((?:SELECT|WITH|PRAGMA|EXPLAIN)\b)", re.I | re.S)
_NEGATIVE = re.compile(
    r"\b(?:do\s+not|don't|never|avoid|must\s+not|should\s+not|cannot|can't|"
    r"instead\s+of|rather\s+than|previous(?:ly)?|already\s+(?:ran|executed)|"
    r"failed\s+(?:query|command)|rejected\s+(?:query|command))\b", re.I)
_ROUNDING_CLAIM = re.compile(r"\bround(?:ed|ing)?\s+to\s+(\d+)\s+decimal\s+places?\b", re.I)
_SCHEMA_CLAIM = re.compile(
    r"\b(?:show(?:ing|s)?|display(?:ing|s)?|reveal(?:ing|s)?|establish(?:ing|es)?|"
    r"confirm(?:ing|s)?)\b[^.!?\n]{0,120}\b(?:columns?|fields?|schema|structure|data\s+types?)\b", re.I)
_NEGATED_RESULT_CLAIM = re.compile(
    r"\b(?:not|never|cannot|can't|won't|wouldn't|doesn't|don't|without)\b", re.I)


def _command_key(sql):
    if not isinstance(sql, str):
        return None
    tokens = _tokens(sql, quoted_kinds=True)
    if tokens and tokens[-1] == ('symbol', ';'):
        tokens = tokens[:-1]
    if not tokens or ('symbol', ';') in tokens:
        return None
    if tokens[0] not in {('id', name) for name in ('select', 'with', 'pragma', 'explain')}:
        if tokens not in [[('symbol', '.'), ('id', 'tables')], [('symbol', '.'), ('id', 'schema')]]:
            return None
    # Unlike the repeat guard, retain LIMIT/OFFSET and literal values. SQLite
    # may treat double-quoted strings as values, so preserve their case too.
    return tokens, re.findall(r'"(?:[^"]|"")*"', sql)


def _action(value):
    if (not isinstance(value, dict) or set(value) != {'action', 'content'}
            or value.get('action') != 'QUERY' or _command_key(value.get('content')) is None):
        return None
    return {'action': 'QUERY', 'content': value['content']}


def _query_content(value):
    if (isinstance(value, dict) and set(value) == {'action', 'content'}
            and value.get('action') == 'QUERY' and isinstance(value.get('content'), str)):
        return value['content']
    return None


def _starts_command(sql):
    tokens = _tokens(sql)
    return (tokens[:1] in [[('id', name)] for name in ('select', 'with', 'pragma', 'explain')]
            or tokens[:2] in [[('symbol', '.'), ('id', name)] for name in ('tables', 'schema')])


def _terminated_end(text):
    # Reuse the SQL tokenizer so semicolons in literals/comments are not ends.
    for terminator in re.finditer(';', text):
        sql = text[:terminator.end()]
        if _tokens(sql)[-1:] == [('symbol', ';')] and _command_key(sql) is not None:
            return terminator.end()
    return None


def _labeled_command(text):
    end = _terminated_end(text)
    if end is None:
        return None
    while continuation := _ANOTHER_COMMAND.match(text, end):
        start = continuation.start(1)
        next_end = _terminated_end(text[start:])
        if next_end is None:
            # A second command is already explicit, even if unfinished. Retain
            # its start so neither validation nor tracking sees only the first.
            return text[:continuation.end(1)]
        end = start + next_end
    return text[:end]


def _negative_context(message, start):
    # Skip directly quoted rejected/previous examples. This is deliberately
    # not an interpretation of arbitrary prose or of the command's semantics.
    prefix = re.split(r'[.!?;\n]', message[max(0, start - 200):start])[-1]
    return bool(_NEGATIVE.search(prefix))


def observation_commands(message):
    """Extract explicit command blocks, including invalid multi-statement SQL.

    Separate alternatives stay separate. A contiguous SQL script stays intact
    for advice validation; extraction does not approve or execute a command.
    """
    if not isinstance(message, str):
        return []
    candidates, covered = [], []
    for match in _CODE.finditer(message):
        covered.append(match.span())
        if _negative_context(message, match.start()):
            continue
        text = (match[1] if match[1] is not None else match[2]).strip()
        try:
            value = json.loads(text)
        except ValueError:
            value = {'action': 'QUERY', 'content': text}
        sql = _query_content(value)
        if sql is not None and _starts_command(sql):
            candidates.append(sql)
    decoder, cursor = json.JSONDecoder(), 0
    while True:
        start = message.find('{', cursor)
        if start < 0:
            break
        cursor = start + 1
        if any(left <= start < right for left, right in covered):
            continue
        try:
            value, end = decoder.raw_decode(message, start)
        except ValueError:
            continue
        cursor = end
        covered.append((start, end))
        sql = _query_content(value)
        if sql is not None and _starts_command(sql) and not _negative_context(message, start):
            candidates.append(sql)
    for match in _LABELED.finditer(message):
        if any(left <= match.start() < right for left, right in covered) or _negative_context(message, match.start()):
            continue
        sql = _labeled_command(message[match.end():])
        if sql is not None:
            candidates.append(sql)
            covered.append((match.start(), match.end() + len(sql)))
    return list(dict.fromkeys(candidates))


def multiple_statement_problem(sql):
    """Check the known single-statement QUERY capability without running SQL."""
    tokens = _tokens(sql)
    statement = tokens[:-1] if tokens[-1:] == [('symbol', ';')] else tokens
    if ('symbol', ';') in statement:
        return ('Each QUERY accepts one SQL statement. This command contains multiple statements; '
                'return one statement for this observation goal, combining the needed measurements with '
                'scalar subqueries or a CTE. Include the requested arithmetic and rounding in that statement.')
    return None


def _zero_row_limit(sql):
    tokens = _tokens(sql)
    depth = 0
    for index, token in enumerate(tokens):
        if token == ('symbol', '('):
            depth += 1
        elif token == ('symbol', ')'):
            depth = max(0, depth - 1)
        elif depth == 0 and token == ('id', 'limit') and tokens[index + 1:index + 2] == [('number', '0')]:
            following = tokens[index + 2:index + 3]
            if not following or following[0] in {('id', 'offset'), ('symbol', ';')}:
                return True
    return False


def _rounds_to(sql, places):
    tokens = _tokens(sql)
    depth, select_index, from_index = 0, None, None
    for index, token in enumerate(tokens):
        if token == ('symbol', '('):
            depth += 1
        elif token == ('symbol', ')'):
            depth = max(0, depth - 1)
        elif depth == 0 and token == ('id', 'select'):
            select_index = index
        elif depth == 0 and token == ('id', 'from') and select_index is not None:
            from_index = index
            break
    if select_index is None:
        return False
    projection = tokens[select_index + 1:from_index if from_index is not None else len(tokens)]
    for index, token in enumerate(projection[:-1]):
        if token != ('id', 'round') or projection[index + 1] != ('symbol', '('):
            continue
        depth, args, part = 1, [], []
        for item in projection[index + 2:]:
            if item == ('symbol', '('):
                depth += 1
            elif item == ('symbol', ')'):
                depth -= 1
                if depth == 0:
                    args.append(part)
                    break
            if item == ('symbol', ',') and depth == 1:
                args.append(part)
                part = []
            else:
                part.append(item)
        if places == 0 and len(args) == 1:
            return True
        if len(args) == 2 and args[1] == [('number', str(places))]:
            return True
    return False


def unsupported_result_claim(message):
    """Catch two explicit claims contradicted by the proposed SQL/result contract."""
    commands = observation_commands(message)
    if len(commands) != 1:
        return None
    sql = commands[0]
    if _zero_row_limit(sql):
        for sentence in re.split(r"[.!?\n]+", message):
            if (not sentence.strip() or sentence.strip().endswith('?')
                    or _NEGATED_RESULT_CLAIM.search(sentence)):
                continue
            if _SCHEMA_CLAIM.search(sentence):
                return ('LIMIT 0 returns no displayed rows in this QUERY interface, so it cannot establish '
                        'the table structure or column types. Use PRAGMA table_info(table) for observed '
                        'column names and declared types.')
    rounding = _ROUNDING_CLAIM.search(message)
    if rounding and not _rounds_to(sql, int(rounding.group(1))):
        return ('The suggested SQL does not perform the claimed decimal rounding. Put ROUND(expression, '
                + rounding.group(1) + ') in the query, or describe the returned value as unrounded.')
    return None


def proposed_observation(message):
    """Return one explicit, single-statement QUERY, or None if ambiguous.

    Prose commands require a suggestion/execute label and final semicolon.
    Other replies, including separate alternatives, remain valid without
    opening automatic follow-up; no extra output fields are required.
    """
    unique = {}
    for sql in observation_commands(message):
        action = _action({'action': 'QUERY', 'content': sql})
        if action is None:
            return None
        unique.setdefault(json.dumps(_command_key(action['content'])), action)
    return next(iter(unique.values())) if len(unique) == 1 else None


def related_observations(investigation, receipts):
    """Locate subsequent same-stage receipts for the exact proposed command.

    These are related attempts, not proof that the suggestion was adopted or
    that its information goal has been satisfied. Errors remain errors.
    """
    if not isinstance(investigation, dict):
        return []
    action = _action(investigation.get('proposed_action'))
    created = investigation.get('created_after_observation_count')
    if action is None or type(created) is not int or created < 0:
        return []
    key = _command_key(action['content'])
    related = []
    for index, receipt in enumerate(receipts, 1):
        if (index <= created or receipt.get('stage') != investigation.get('stage')
                or receipt.get('truncated') or receipt.get('instance_complete')
                or receipt.get('outcome') == 'terminal'):
            continue
        actual = _action(receipt.get('action'))
        if actual is None or _command_key(actual['content']) != key:
            continue
        annotation = annotate_receipt(actual, receipt.get('observation'))
        if annotation['outcome'] in {'success', 'empty', 'error'}:
            related.append(f'O{index}')
    return related
