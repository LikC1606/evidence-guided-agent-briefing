"""Read already-retrieved public pages for an exposed-error source audit.

No model generation, benchmark verdicts, new query planning, or relabeling.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import time

PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT / 'artifacts/fire-joint-error-review-20261015'
SOURCES = {
    'abacus': ('https://www.ebsco.com/research-starters/computer-science/computers-and-energy-use/', ['abacus', 'negligible']),
    'quasar': ('https://science.nasa.gov/mission/hubble/science/science-behind-the-discoveries/hubble-quasars/', ['matter', 'accretion']),
    'magnetic': ('https://www.astronomy.com/science/ask-astro-do-black-holes-have-stronger-magnetic-fields-than-neutron-stars/', ['neutron', 'magnetic field']),
    'space': ('https://pmc.ncbi.nlm.nih.gov/articles/PMC11591694/', ['spaceflight', 'protect']),
    'peach_quantity': ('https://extension.uga.edu/topic-areas/fruit-vegetable-ornamentals-production/peaches.html', ['million pounds', '130']),
    'peach_history': ('https://www.georgiaencyclopedia.org/articles/arts-culture/peaches/', ['1800', 'nineteenth', 'industry']),
    'bpe': ('https://huggingface.co/learn/llm-course/en/chapter6/5', ['merge', 'frequency']),
    'bpe_repository': ('https://raw.githubusercontent.com/huggingface/course/main/chapters/en/chapter6/5.mdx', ['merge', 'frequency']),
    'peach_history_tourism': ('https://exploregeorgia.org/things-to-do/blog/10-things-you-probably-didnt-know-about-georgia-peaches', ['1800', 'commercial', '1850']),
    'appointment': ('https://www.parliament.uk/mps-lords-and-offices/standards-and-financial-interests/parliamentary-commissioner-for-standards/parliamentary-commissioner-for-standards/faqs/', ['appointed', 'resolution']),
    'appointment_context': ('https://www.instituteforgovernment.org.uk/explainer/mps-standards-behaviour-regulate', ['appointed', 'nomination']),
    'recruiter': ('https://resources.workable.com/stories-and-insights/recruiter-vs-hiring-manager-responsibilities', ['manages the process', 'final decision']),
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source', choices=SOURCES)
    args = parser.parse_args()
    folder = ROOT / 'sources' / args.source
    saved = folder / 'read.json'
    if saved.exists():
        record = json.loads(saved.read_text())
    else:
        helper = PROJECT.parent / '.codex/skills/deep-research/scripts/search_candidate.py'
        spec = importlib.util.spec_from_file_location('joint_error_reader', helper)
        reader = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(reader)
        url, terms = SOURCES[args.source]
        record = {'requested_url': url, 'reader': str(helper), 'reader_sha256': hashlib.sha256(helper.read_bytes()).hexdigest(),
                  'purpose': 'Exposed-case source audit; no model or benchmark experiment', 'fetched_at': time.time()}
        try:
            payload = reader.read_page(url, terms, window=700, include_body=True)
            record.update(status='read', payload=payload)
        except Exception as exc:
            record.update(status='unread', error_type=type(exc).__name__, error=str(exc)[:1800])
        folder.mkdir(parents=True, exist_ok=True)
        saved.write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n')
    payload = record.get('payload', {})
    print(json.dumps({'source': args.source, 'status': record['status'],
          'title': payload.get('title'), 'characters': payload.get('extracted_chars'),
          'keys': list(payload), 'error_type': record.get('error_type')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
