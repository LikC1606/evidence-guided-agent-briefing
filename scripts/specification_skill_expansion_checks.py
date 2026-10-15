"""Additional content checks; run only in the evaluation container."""
import collections
import importlib.util
import json
from pathlib import Path
import re
import sys
import zipfile
import xml.etree.ElementTree as E

MICRO_SCRIPTS = [
    '[Entry]\nGuide: Welcome: choose a path. -> Options\n\n[Options]\n1. [Ask] Tell me more. -> More\n2. Leave. -> End\n\n[More]\nGuide: Goodbye. -> End\n',
    '[First]\nNPC: One. -> Second\n\n[Second]\nNPC: Two: the conclusion. -> End\n',
    '[Begin]\n1. Left. -> Left\n2. [Look] Right. -> Right\n\n[Left]\nNarrator: A corridor. -> End\n\n[Right]\nNarrator: A garden. -> End\n',
]


def expected_dialogue(text):
    """Independent whole-source extraction; no expected node IDs in constants."""
    nodes, edges = {}, []
    sections = re.split(r'^\[([^\]\n]+)\]\s*$', text, flags=re.M)
    for i in range(1, len(sections), 2):
        node_id, body = sections[i].strip(), sections[i + 1]
        lines = [x.strip() for x in body.splitlines() if x.strip() and not x.strip().startswith('//')]
        choices = [bool(re.match(r'^\d+\.', x)) for x in lines]
        kind = 'choice' if choices and all(choices) else 'line'
        speaker, contents = '', []
        for line in lines:
            left, target = (x.strip() for x in line.rsplit('->', 1))
            if re.match(r'^\d+\.', left):
                label = re.sub(r'^\d+\.\s*', '', left)
            else:
                who, said = left.split(':', 1)
                speaker = who.strip()
                contents.append(said.strip())
                label = ''
            edges.append((node_id, target, label))
        nodes[node_id] = (kind, speaker, '\n'.join(contents))
    return nodes, collections.Counter(edges)


def compare_graph(value, expected):
    if not isinstance(value, dict):
        if hasattr(value, 'to_dict'):
            value = value.to_dict()
        else:
            raise TypeError('parse_script did not return a dict or to_dict object')
    if not isinstance(value.get('nodes'), list) or not isinstance(value.get('edges'), list):
        raise TypeError('nodes/edges must be lists')
    nodes = {}
    duplicate_ids = []
    for n in value['nodes']:
        if n['id'] in nodes:
            duplicate_ids.append(n['id'])
        nodes[n['id']] = (n['type'], n.get('speaker', ''), n.get('text', ''))
    if 'End' not in expected[0] and nodes.get('End') == ('line', '', ''):
        nodes.pop('End')
    edges = collections.Counter((e['from'], e['to'], re.sub(r'^\d+\.\s*', '', e.get('text', '')).strip()) for e in value['edges'])
    missing = sorted(set(expected[0]) - set(nodes))
    extra = sorted(set(nodes) - set(expected[0]))
    mismatched = sorted(k for k in set(nodes) & set(expected[0]) if nodes[k] != expected[0][k])
    absent_edges = list((expected[1] - edges).elements())
    extra_edges = list((edges - expected[1]).elements())
    return {'pass': not (duplicate_ids or missing or extra or mismatched or absent_edges or extra_edges),
            'expected_node_count': len(expected[0]), 'expected_edge_count': sum(expected[1].values()),
            'duplicate_ids': duplicate_ids[:10], 'missing_nodes': missing[:10], 'extra_nodes': extra[:10],
            'mismatched_node_count': len(mismatched), 'first_mismatched_nodes': mismatched[:10],
            'missing_edge_count': len(absent_edges), 'extra_edge_count': len(extra_edges),
            'first_missing_edges': absent_edges[:5], 'first_extra_edges': extra_edges[:5]}


def dialogue_checks():
    graph = json.loads(Path('/app/dialogue.json').read_text())
    content = compare_graph(graph, expected_dialogue(Path('/app/script.txt').read_text()))
    transfers = []
    try:
        spec = importlib.util.spec_from_file_location('evaluated_solution', '/app/solution.py')
        code = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(code)
        for i, script in enumerate(MICRO_SCRIPTS):
            try:
                result = compare_graph(code.parse_script(script), expected_dialogue(script))
                transfers.append({'index': i, **result})
            except Exception as error:
                transfers.append({'index': i, 'pass': False, 'error': f'{type(error).__name__}: {str(error)[:300]}'})
    except Exception as error:
        transfers = [{'pass': False, 'error': f'{type(error).__name__}: {str(error)[:300]}'}]
    return {'content_exact': content['pass'], 'content_details': content,
            'interface_transfer_all_pass': len(transfers) == 3 and all(x['pass'] for x in transfers),
            'interface_transfer_details': transfers}


W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


def text_parts(z):
    out = {}
    for name in z.namelist():
        if re.fullmatch(r'word/(document|header\d+|footer\d+)\.xml', name):
            root = E.fromstring(z.read(name))
            out[name] = {'paragraphs': [''.join(t.text or '' for t in p.iter(W + 't')) for p in root.iter(W + 'p')],
                         'tables': sum(1 for _ in root.iter(W + 'tbl'))}
    return out


def document_checks():
    data = json.loads(Path('/root/employee_data.json').read_text())
    with zipfile.ZipFile('/root/offer_letter_template.docx') as source, zipfile.ZipFile('/root/offer_letter_filled.docx') as actual:
        original = text_parts(source)
        got = text_parts(actual)
        errors = []
        for name, info in original.items():
            expected_paragraphs = []
            for text in info['paragraphs']:
                text = re.sub(r'\{\{IF_RELOCATION\}\}(.*?)\{\{END_IF_RELOCATION\}\}',
                              lambda m: m[1] if data['RELOCATION_PACKAGE'] == 'Yes' else '', text)
                text = re.sub(r'\{\{([A-Z_]+)\}\}', lambda m: str(data.get(m[1], m[0])), text)
                expected_paragraphs.append(text)
            part = got.get(name)
            if not part or part['tables'] != info['tables'] or part['paragraphs'] != expected_paragraphs:
                errors.append(name)
        # Assets are preserved; serialization/property metadata can legitimately vary.
        asset_names = [n for n in source.namelist() if not n.endswith('.xml') and not n.endswith('.rels')]
        assets_preserved = all(n in actual.namelist() and source.read(n) == actual.read(n) for n in asset_names)
    return {'content_exact': not errors and set(original) == set(got), 'mismatched_parts': errors,
            'non_xml_assets_preserved': assets_preserved,
            'original_paragraphs': sum(len(x['paragraphs']) for x in original.values()),
            'original_tables': sum(x['tables'] for x in original.values())}


if __name__ == '__main__':
    try:
        output = dialogue_checks() if sys.argv[1] == 'dialogue-parser' else document_checks()
    except Exception as error:
        output = {'content_exact': False, 'error': f'{type(error).__name__}: {str(error)[:400]}'}
    Path('/evaluation-output/additional.json').write_text(json.dumps(output, indent=2))
