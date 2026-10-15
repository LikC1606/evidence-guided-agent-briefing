#!/usr/bin/env python3
"""Conservative syntactic checks of public NumPy-style docs against Python AST.

Findings are local evidence, not scientific validation. Nested helpers are not
treated as returns of the inspected function. Inferred field renames stay candidates.
"""
import ast
import difflib
import re
import textwrap


def function_node(entry):
    tree = ast.parse(textwrap.dedent(entry['source']))
    return next(n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)))


def implementation(entry):
    node = function_node(entry)
    if node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant) and isinstance(node.body[0].value.value, str):
        node.body = node.body[1:]
    return ast.unparse(node)


def local_nodes(node):
    yield node
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            continue
        yield from local_nodes(child)


def section(doc, title):
    match = re.search(r'(?m)^' + re.escape(title) + r'\n-+\n', doc)
    if not match:
        return ''
    remaining = doc[match.end():]
    end = re.search(r'(?m)^[A-Za-z][A-Za-z ]*\n-+\n', remaining)
    return remaining[:end.start()] if end else remaining


def audit(name, entry):
    node = function_node(entry)
    nodes = list(local_nodes(node)); findings = []
    literal_returns = [n.value for n in nodes if isinstance(n, ast.Return) and isinstance(n.value, ast.Dict)]
    keysets = [set(k.value for k in d.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)) for d in literal_returns]
    if keysets and all(keys == keysets[0] for keys in keysets):
        actual = keysets[0]
        documented = re.findall(r'(?m)^\s*\*\s+``([A-Za-z_]\w*)``\s*:', entry['doc'])
        for field in documented:
            if field in actual:
                continue
            matches = difflib.get_close_matches(field, sorted(actual), n=2, cutoff=.65)
            if len(matches) == 1:
                replacement = matches[0]
                statement = next(ast.unparse(r) for r in nodes if isinstance(r, ast.Return)
                                 and isinstance(r.value, ast.Dict) and any(isinstance(k, ast.Constant)
                                 and k.value == replacement for k in r.value.keys))
                findings.append({'function': name, 'kind': 'return_key_candidate',
                                 'documented': field, 'implemented': replacement,
                                 'doc_quote': '``' + field + '``', 'source_quote': statement,
                                 'limitation': 'Similarity proposes a rename; matching meanings need independent review.'})
    args = node.args.posonlyargs + node.args.args
    defaults = {a.arg: d for a, d in zip(args[-len(node.args.defaults):], node.args.defaults)} if node.args.defaults else {}
    defaults.update({a.arg: d for a, d in zip(node.args.kwonlyargs, node.args.kw_defaults) if d is not None})
    params = section(entry['doc'], 'Parameters')
    param_blocks = re.findall(r'(?m)^([A-Za-z_]\w*)\s*:[^\n]*\n((?:[ \t]+[^\n]*(?:\n|$)|\n)*)', params)
    for parameter, block in param_blocks:
        value = defaults.get(parameter)
        if not isinstance(value, ast.Constant):
            continue
        match = re.search(r'Default:\s*(?:``)?(None|True|False|"[^"\n]*"|\x27[^\x27\n]*\x27|[-+]?\d+(?:\.\d+)?)(?:``)?', block)
        if not match:
            continue
        try:
            documented = ast.literal_eval(match.group(1))
        except (ValueError, SyntaxError):
            continue
        if documented != value.value or type(documented) != type(value.value):
            findings.append({'function': name, 'kind': 'default_value', 'parameter': parameter,
                             'documented': documented, 'implemented': value.value,
                             'doc_quote': match.group(0),
                             'source_quote': parameter + '=' + ast.unparse(value)})
    returned = [n.value for n in nodes if isinstance(n, ast.Return) and isinstance(n.value, ast.Tuple)]
    orders = [[x.id for x in value.elts] for value in returned if all(isinstance(x, ast.Name) for x in value.elts)]
    documented_order = re.findall(r'(?m)^([A-Za-z_]\w*)\s*:', section(entry['doc'], 'Returns'))
    if orders and all(order == orders[0] for order in orders):
        actual_order = orders[0]
        if set(actual_order) == set(documented_order) and actual_order != documented_order:
            findings.append({'function': name, 'kind': 'return_order', 'documented': documented_order,
                             'implemented': actual_order, 'doc_quote': ', '.join(documented_order),
                             'source_quote': 'return ' + ', '.join(actual_order)})
    return findings


def corrected_doc(entry, findings):
    doc = entry['doc']; notes = []
    for finding in findings:
        if finding['kind'] == 'return_key_candidate':
            old = '``' + finding['documented'] + '``'
            new = '``' + finding['implemented'] + '``'
            doc = doc.replace(old, new)
            notes.append('Return-field correction candidate: ' + old + ' -> ' + new + '. '
                         'Actual public return: ' + finding['source_quote'])
        elif finding['kind'] == 'default_value':
            old = finding['doc_quote']; new = 'Default: ' + repr(finding['implemented'])
            # Limit substitution to the named parameter block.
            start = re.search(r'(?m)^' + re.escape(finding['parameter']) + r'\s*:[^\n]*\n', doc)
            assert start
            suffix = doc[start.end():]
            assert old in suffix
            doc = doc[:start.end()] + suffix.replace(old, new, 1)
            notes.append('Default correction: ' + finding['parameter'] + '; signature '
                         + finding['source_quote'] + '.')
        else:
            notes.append('Return-order conflict: documentation lists ' + finding['doc_quote']
                         + '; actual statement is ' + finding['source_quote'] + '.')
    if notes:
        doc += '\n\nAutomatic local source-audit notes:\n' + '\n'.join('- ' + n for n in notes)
    return doc
