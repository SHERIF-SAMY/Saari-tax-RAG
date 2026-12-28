"""Build the interactive map of the laws, docs/index.html. Usage: python -m scripts.law_map

Every arrow comes from the data that the search uses, so the map shows what Saari knows and nothing else:
  amends      data/documents.csv, with the articles whose new text is in the chunks
  extends     data/windows.csv, a deadline that has a second source
  corrects    the official errata
  the others  data/links.csv
data/law_map.csv has the names on the map. A new document needs a row there. Its column is its authority: 0 is a base law.
"""
import json
import re

from saari.config import ROOT
from saari.corpus.store import load, rows
from saari.text import DIGITS

RENEWALS = {'law-152-2026'}  # it puts an older law back to work and changes none of its articles


def document(unit):
    return unit.split('#')[0]


def day(iso):
    return '/'.join(str(int(part)) for part in reversed(iso.split('-')))


def build():
    chunks = {}
    for c in load():
        chunks.setdefault(c['unit'], c)
    documents = {d['key']: d for d in rows('documents.csv')}
    nodes = {n['key']: {'id': n['key'], 'col': int(n['column']), 'name': n['name'], 'topic': n['topic'], 'about': n['about'], 'windows': [],
                        'out': n['key'] not in documents, 'start': documents.get(n['key'], {}).get('effective', '')} for n in rows('law_map.csv')}
    base = {n['law']: n['key'] for n in rows('law_map.csv') if n['law']}
    assert set(documents) <= set(nodes), f'add to data/law_map.csv: {set(documents) - set(nodes)}'
    edges = {}  # (from, relation, to) -> {article: [where the other document speaks about it]}

    def add(source, relation, target, article, place=''):
        places = edges.setdefault((source, relation, target), {}).setdefault(article, [])
        if place and place not in places:
            places.append(place)

    def heading(unit):
        return ' '.join((chunks[unit]['heading'] or chunks[unit]['cite'].split('، ')[-1]).split())

    def place(unit):
        text = heading(unit)
        if unit.startswith('guide-package'):
            return 'سؤال: ' + (text if len(text) <= 95 else text[:95].rsplit(' ', 1)[0] + '…')
        if unit.startswith('guide-services'):
            return re.sub(r'^خدمة [\d/]+ ', 'خدمة: ', chunks[unit]['cite'].split('، ', 1)[1]).rstrip('.')
        return f'بند {text}' if unit.startswith('instructions') else text

    for key, d in documents.items():
        if d['amends'] in base:
            articles = [heading(u) for u, c in chunks.items() if document(u) == key and c['law'] == d['amends']]
            for article in articles or ['المادة الأولى']:
                add(key, 'extends' if key in RENEWALS else 'amends', base[d['amends']], article)
    for unit, c in chunks.items():
        if 'corrected_by' in c:
            add(document(c['corrected_by']), 'corrects', document(unit), heading(unit))
    for w in rows('windows.csv'):
        law, *others = w['sources'].split()
        action, _, articles = w['action'].partition(' طبقا')
        for other in others:
            add(document(other), 'extends', document(law), heading(law), f"آخر يوم بعد المد: {day(w['closes'])}")
        for unit in w['units'].split():
            if unit.startswith('form-'):
                add(document(unit), 'steps', document(law), action, articles.partition('(')[2].rstrip(')'))
        known = nodes[document(law)]['windows']
        known[:] = [x for x in known if x[0] != action] + [[action, w['closes']]]  # a later row is the extended deadline
    for link in rows('links.csv'):
        source, target = document(link['source']), document(link['target'])
        if source != target:
            add(source, link['relation'], target, heading(link['target']), place(link['source']))

    def number(item):
        found = re.search(r'\d+', item[0].translate(DIGITS))
        return int(found[0]) if found else 0

    return {'nodes': list(nodes.values()), 'edges': [{'from': a, 'rel': r, 'to': b, 'items': sorted(map(list, items.items()), key=number)}
                                                     for (a, r, b), items in edges.items()]}


if __name__ == '__main__':
    data = build()
    page = (ROOT / 'scripts/law_map.html').read_text(encoding='utf-8')
    text = json.dumps(data, ensure_ascii=False).replace('</', '<\\/')
    (ROOT / 'docs/index.html').write_text(page.replace('/*DATA*/', text), encoding='utf-8', newline='\n')
    print(f"docs/index.html: {len(data['nodes'])} documents, {len(data['edges'])} relations")
