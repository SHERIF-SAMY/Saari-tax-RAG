"""Bring the sources that belong together, even when the search missed them.

For each result, in this order, up to EXTRA units in total:
  1. what changes the answer    the decision that extended a deadline (data/windows.csv), an official correction and its article,
                                and when a deadline has closed, another way that is still open on that date
  2. based_on                   guide -> the article that it puts in simple words: the answer must rest on the law
  3. explains, steps            in both directions between an article and the instructions or services about it
  4. the same service        a service of the guide is cut into parts: documents, steps, time. One part brings the others
Within one kind, the unit that the search itself ranked higher comes first. One step only: links of links are not followed.
Each row of data/links.csv was checked by hand and has its evidence, a phrase from the source.
"""
import re
from collections import Counter

from saari.corpus.versions import status
from saari.text import DIGITS

EXTRA = 5
SERVICES = 'دليل خدمات مصلحة الضرائب'
RELATIONS = {'based_on', 'explains', 'steps', 'alternative'}


class Links:
    def __init__(self, chunks, windows, links):
        self.first = {}  # one chunk of each unit is enough: its parts share dates and links
        self.corrections = {}
        for c in chunks:
            self.first.setdefault(c['unit'], c)
            if 'corrected_by' in c:
                self.corrections.setdefault(c['unit'], c['corrected_by'])
        self.services = {}
        for unit, c in self.first.items():
            if c['cite'].startswith(SERVICES):
                self.services.setdefault(c['context'], []).append(unit)
        self.windows, self.links = windows, links

    def related(self, unit, as_of):
        """Yield (kind, unit) for one result. A lower kind is more important."""
        for w in status(self.first[unit], as_of, self.windows)['windows']:
            for source in w['sources']:
                yield 0, source
            for other in self.alternatives(w, as_of):
                yield 0, other['unit']
        for corrected, errata in self.corrections.items():
            if unit == corrected:
                yield 0, errata
            elif unit == errata:
                yield 0, corrected
        for link in self.links:
            if link['relation'] == 'alternative':
                continue
            if link['source'] == unit:
                yield (1 if link['relation'] == 'based_on' else 2), link['target']
            elif link['target'] == unit and link['relation'] != 'based_on':
                yield 2, link['source']
        for part in self.services.get(self.first[unit]['context'], []):
            if part != unit:
                yield 3, part

    def alternatives(self, window, as_of):
        """What is still open on that date for someone who missed this window."""
        if window['state'] != 'closed':
            return []
        targets = dict.fromkeys(l['target'] for l in self.links if l['relation'] == 'alternative' and l['source'] in window['sources'])
        return [{'unit': unit, 'cite': self.first[unit]['cite'], 'action': w['action'], 'closes': w['closes']}
                for unit in targets for w in status(self.first[unit], as_of, self.windows)['windows'] if w['state'] == 'open']

    def expand(self, results, as_of, order, extra=EXTRA):
        """The units to add to the results. order: the whole search list, best first."""
        place = {u: i for i, u in enumerate(order)}
        kinds = {}
        for unit in results:
            for kind, other in self.related(unit, as_of):
                if other not in results:
                    kinds[other] = min(kind, kinds.get(other, kind))
        return sorted(kinds, key=lambda u: (kinds[u], place.get(u, len(place))))[:extra]


def check(links, chunks):
    text, heading = {}, {}
    for c in chunks:
        text[c['unit']] = ' '.join(f"{text.get(c['unit'], '')} {c['text']}".split())
        heading[c['unit']] = c['heading'] or ''
    seen = Counter((l['source'], l['relation'], l['target']) for l in links)
    assert max(seen.values()) == 1, 'a link is repeated'
    for l in links:
        assert l['relation'] in RELATIONS and l['source'] in text and l['target'] in text, l
        assert l['evidence'] in text[l['source']], f'evidence is not in the source: {l}'
        cited = re.search(r'(?:ال)?(?:ماد|مواد).*', l['evidence'])
        if l['relation'] == 'explains' and cited and re.search(r'\d', cited[0].translate(DIGITS)):
            article = re.search(r'\d+', heading[l['target']].translate(DIGITS))[0]
            assert article in re.findall(r'\d+', cited[0].translate(DIGITS)), f'the evidence cites another article: {l}'
