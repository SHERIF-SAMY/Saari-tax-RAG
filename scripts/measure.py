"""Measure retrieval on the evaluation set. Usage: python scripts/measure.py [model ...]

A question counts only if it has sources: questions to decline are for the answer step.
  first   one of its sources is in the top 5 units (top20: in the top 20)
  all     every one of its sources is in the top 5 units
  MRR     1 / rank of the first source, on average
Writes eval/results.csv, and the rank of every source to eval/ranks.csv.
"""
import csv
import json
import re
import sys

from bm25 import BM25, ROOT, best_units, load, normal, raw, stemmed, with_context
from embed import MODELS, vectors
from links import Links
from rerank import RERANKERS, rerank

TOP = 5
GROUPS = ('all questions', 'formal Arabic', 'everyday Arabic', 'English', 'follow-up')


def questions(chunks):
    """Each question with the units that hold each of its sources, and the turn before it."""
    squash = lambda s: re.sub(r'\s+', ' ', s)
    published = [squash(c.get('original', {}).get('text', c['text'])) for c in chunks]
    every = {q['id']: q for q in map(json.loads, (ROOT / 'eval/questions.jsonl').read_text(encoding='utf-8').splitlines())}
    for q in every.values():
        sources = q['sources'] if isinstance(q['sources'], list) else every[q['sources']]['sources']
        gold = {frozenset(c['unit'] for c, text in zip(chunks, published)
                          if c['doc'] == s['doc'] and s['page'] in c['pages'] and squash(s['quote']) in text) for s in sources}
        assert all(gold), q['id']
        if gold:
            yield q, sorted(gold, key=sorted), every[q['after']]['question'] if q.get('after') else ''


def ranks(order, gold):
    """The place of each source, or None when it was not found at all."""
    place = {u: i for i, u in enumerate(order, 1)}
    return [min((place[u] for u in units if u in place), default=None) for units in gold]


def group(q):
    return 'follow-up' if q['type'] == 'followup' else 'English' if q['lang'] == 'en' else \
        'everyday Arabic' if q['type'] in ('dialect', 'scenario') or q['id'] == 'c05' else 'formal Arabic'


def summary(found):
    n, inside = len(found), lambda r, top=TOP: r is not None and r <= top
    return {'questions': n, 'first': sum(any(map(inside, r)) for r in found), 'all': sum(all(map(inside, r)) for r in found),
            'top20': sum(any(inside(x, 20) for x in r) for r in found),
            'MRR': round(sum(1 / min((x for x in r if x), default=float('inf')) for r in found) / n, 2)}


def fuse(*orders):
    """Hybrid search: a unit gets 1 / (60 + rank) from each list (reciprocal rank fusion, with its usual 60)."""
    points = {}
    for order in orders:
        for rank, unit in enumerate(order, 1):
            points[unit] = points.get(unit, 0) + 1 / (60 + rank)
    return sorted(points, key=points.get, reverse=True)


if __name__ == '__main__':
    chunks = load()
    asked = list(questions(chunks))
    texts, contexts = [c['text'] for c in chunks], [with_context(c) for c in chunks]
    alone = [q['question'] for q, _, _ in asked]
    joined = [f"{before} {q['question']}".strip() for q, _, before in asked]  # a follow-up needs the turn before it

    def words(indexed, tokens, queries):
        index = BM25(indexed, tokens)
        return [best_units(chunks, index.scores(query)) for query in queries]

    def meaning(model, indexed, queries):
        return [best_units(chunks, s) for s in vectors(model, queries, question=True) @ vectors(model, indexed).T]

    methods = {
        'BM25: words as written': words(texts, raw, alone),
        'BM25: one spelling': words(texts, normal, alone),
        'BM25: light stemming': words(texts, stemmed, alone),
        'BM25: context line': words(contexts, stemmed, alone),  # no gain, so it is not kept
        'BM25: turn before': words(texts, stemmed, joined),
    }
    for model in sys.argv[1:] or MODELS:
        if model == 'e5-small':  # the context line helped here, so the slower model reads only that version
            methods[f'{model}: text'] = meaning(model, texts, joined)
        methods[f'{model}: context line'] = meaning(model, contexts, joined)
        methods[f'{model}: hybrid'] = [fuse(a, b) for a, b in zip(methods['BM25: turn before'], methods[f'{model}: context line'])]

    if 'bge-m3: context line' in methods:
        parts = {}
        for c, text in zip(chunks, contexts):
            parts.setdefault(c['unit'], []).append(text)
        for name in RERANKERS:
            methods[f'bge-m3 + {name}'] = rerank(name, joined, methods['bge-m3: context line'], parts)
            methods[f'hybrid + {name}'] = rerank(name, joined, methods['bge-m3: hybrid'], parts)

    table, detail = [], []
    for name, orders in methods.items():
        found = [(q, gold, ranks(order, gold)) for (q, gold, _), order in zip(asked, orders)]
        for g in GROUPS:
            table.append({'method': name, 'group': g, **summary([r for q, _, r in found if g in ('all questions', group(q))])})
        detail += [{'method': name, 'id': q['id'], 'group': group(q), 'source': '/'.join(sorted(u)), 'rank': r}
                   for q, gold, rs in found for u, r in zip(gold, rs)]
    best = methods.get('bge-m3 + mminilm')
    if best:  # what the answer step will get: the top 5 and the units linked to them
        links, size = Links(chunks), {}
        for c in chunks:
            size[c['unit']] = size.get(c['unit'], 0) + len(c['text'].split())
        linked, extra = [], []
        for (q, gold, _), order in zip(asked, best):
            more = links.expand(order[:TOP], q['as_of'], order)
            extra.append(more)
            linked.append((q, [1 if units & {*order[:TOP], *more} else None for units in gold]))
        for g in GROUPS:
            r = summary([r for q, r in linked if g in ('all questions', group(q))])
            table.append({'method': 'bge-m3 + mminilm + links', 'group': g, **r, 'top20': '', 'MRR': ''})
        methods['bge-m3 + mminilm + links'] = None
    for file, lines in (('results.csv', table), ('ranks.csv', detail)):
        with (ROOT / 'eval' / file).open('w', encoding='utf-8', newline='') as f:
            w = csv.DictWriter(f, lines[0], lineterminator='\n')
            w.writeheader()
            w.writerows(lines)
    print(f"{'first / all in the top 5':26}{'all 53':>9}{'formal':>9}{'everyday':>9}{'English':>9}{'follow-up':>10}  top20  MRR")
    for name in methods:
        r = [x for x in table if x['method'] == name]
        print(f'{name:26}' + ''.join(f"{str(x['first']) + '/' + str(x['all']):>9}" for x in r) + f"{r[0]['top20']:6}  {r[0]['MRR']}")
    if best:
        print(f"links add {sum(map(len, extra)) / len(extra):.1f} units and {sum(size[u] for e in extra for u in e) / len(extra):.0f} words "
              f"to {sum(size[u] for order in best for u in order[:TOP]) / len(best):.0f} words, on average")
