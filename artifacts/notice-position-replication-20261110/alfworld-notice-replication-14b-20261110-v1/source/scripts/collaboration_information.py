"""Information tools over a session's stable public source registry.

No environment executor is accepted. The caller owns which public receipts may
be registered; the reader excludes terminal entries and evaluator-only metadata.
"""

from __future__ import annotations

import ast
from copy import deepcopy
from decimal import Decimal, DivisionByZero, InvalidOperation, ROUND_HALF_UP, localcontext
import json

from .agent_tools import Tool


def calculate(arguments):
    expression = arguments['expression']
    if len(expression) > 240:
        raise ValueError('Use an explicit arithmetic expression of at most 240 characters')
    tree = ast.parse(expression, mode='eval')
    if sum(1 for _ in ast.walk(tree)) > 64:
        raise ValueError('Expression is too complex')

    def evaluate(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            literal = ast.get_source_segment(expression, node)
            value = Decimal(literal)
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = evaluate(node.operand) * (-1 if isinstance(node.op, ast.USub) else 1)
        elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            left, right = evaluate(node.left), evaluate(node.right)
            if isinstance(node.op, ast.Add): value = left + right
            elif isinstance(node.op, ast.Sub): value = left - right
            elif isinstance(node.op, ast.Mult): value = left * right
            elif right == 0: raise ValueError('Undefined arithmetic: zero denominator; do not invent a ratio')
            else: value = left / right
        else:
            raise ValueError('Only numeric constants, parentheses and + - * / are permitted')
        if not value.is_finite() or abs(value) > Decimal('1e40'):
            raise ValueError('Result exceeds the bounded finite arithmetic range')
        return value

    try:
        with localcontext() as context:
            context.prec = 50
            value = evaluate(tree.body)
            places = arguments.get('decimal_places')
            rounded = value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP) if places is not None else value
    except (InvalidOperation, DivisionByZero, OverflowError, RecursionError) as exc:
        raise ValueError('Invalid or unbounded decimal arithmetic') from exc
    return {'expression': expression, 'value': str(value), 'rounded': str(rounded),
            'decimal_places': places, 'rounding': 'ROUND_HALF_UP',
            'qualification': 'Arithmetic only: operands, formula, population and units still require public evidence.'}


def public_tools(source_registry):
    """Read stable registered IDs, independent of receipt ordering or domain.

    The session updates this dictionary in place. Each invocation reads a
    detached public projection; registry insertion order never defines identity.
    """
    def read_source(arguments):
        identifier = arguments['evidence_id']
        source = source_registry.get(identifier)
        if (source is None or source.get('instance_complete')
                or source.get('outcome') == 'terminal'):
            raise ValueError('Unknown public source; use an O/M/Q/T identifier registered for this session')
        allowed = ('evidence_id', 'receipt_id', 'stage', 'status', 'question_index', 'source', 'outcome',
                   'tool', 'arguments',
                   'action', 'observation', 'error_kind', 'tables', 'schema', 'knowledge',
                   'missing_identifier', 'semantically_verified', 'property_verification',
                   'evidence_ids', 'public_text', 'projections')
        view = {key: deepcopy(source[key]) for key in allowed if key in source}
        # Registry keys grant source identity, not a payload's self-description.
        view['evidence_id'] = identifier
        encoded = json.dumps(view, ensure_ascii=False)
        if len(encoded) > 6000:
            return {'evidence_id': identifier, 'truncated': True,
                    'excerpt': encoded[:4500] + '\n[public source excerpt truncated]\n' + encoded[-1000:]}
        return {'evidence_id': identifier, 'truncated': False, 'source': view}

    return [
        Tool('calculate', 'Compute explicit arithmetic with decimal rounding. Never guesses formula, units or evidence.',
             {'type': 'object', 'properties': {
                 'expression': {'type': 'string', 'minLength': 1, 'maxLength': 240},
                 'decimal_places': {'type': 'integer', 'minimum': 0, 'maximum': 8}},
              'required': ['expression'], 'additionalProperties': False}, calculate),
        Tool('read_public_evidence', 'Read one registered public O/M/Q/T source; no environment execution.',
             {'type': 'object', 'properties': {'evidence_id': {'type': 'string', 'minLength': 1, 'maxLength': 80}},
              'required': ['evidence_id'], 'additionalProperties': False}, read_source),
    ]
