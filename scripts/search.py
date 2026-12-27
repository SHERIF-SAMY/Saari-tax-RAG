"""The whole search for one question, which may have two queries: vectors, then the reranker, then the linked sources."""
import re
from functools import lru_cache

from bm25 import best_units, load, with_context
from embed import vectors
from links import Links
from rerank import rerank
from versions import status

TOP = 5


@lru_cache(maxsize=1)
def corpus():
    chunks, units, parts = load(), {}, {}
    for c in chunks:
        units.setdefault(c['unit'], []).append(c)
        parts.setdefault(c['unit'], []).append(with_context(c))
    return chunks, units, parts, Links(chunks)


def search(queries, as_of):
    """Return the units for the answer step, best first: the top results, then the units linked to them."""
    chunks, _, parts, links = corpus()
    scores = vectors('bge-m3', queries, question=True) @ vectors('bge-m3', [with_context(c) for c in chunks]).T
    orders = rerank('mminilm', queries, [best_units(chunks, s) for s in scores], parts)
    order = list(dict.fromkeys(u for same_place in zip(*orders) for u in same_place))  # queries take turns
    return order[:TOP] + links.expand(order[:TOP], as_of, order)


def sentences(text):
    """Split at new lines, and after a full stop or ؛ that does not belong to a number. A very short piece joins the next."""
    out = []
    for line in filter(None, map(str.strip, text.split('\n'))):
        for part in re.split(r'(?<=[^\d\s][.؛])\s+', line):
            if out and len(out[-1].split()) < 4:
                out[-1] += ' ' + part
            else:
                out.append(part)
    return out


def sources(units, as_of):
    """What the model reads about each unit. Dates are compared here, so the model is told the state of a deadline."""
    _, by_unit, _, links = corpus()
    kinds = {1: 'law', 2: 'ministerial decision', 3: 'tax authority instructions', 4: 'guide or form (lowest authority)'}
    out = []
    for n, unit in enumerate(units, 1):
        first, facts = by_unit[unit][0], []
        now = status(first, as_of, links.windows)
        if now['in_force'] is False:
            facts.append(f'NOT IN FORCE YET on {as_of}')
        for w in now['windows']:
            facts.append(f"DEADLINE {w['state'].upper()}: {w['action']}, from {w['opens']} to {w['closes']}. {w['note']}".strip())
        if any('corrected_by' in c for c in by_unit[unit]):
            facts.append('This text already includes the official correction.')
        out.append({'n': n, 'unit': unit, 'cite': first['cite'], 'pages': sorted({p for c in by_unit[unit] for p in c['pages']}),
                    'doc': first['doc'], 'authority': kinds[first['rank']], 'facts': facts,
                    'sentences': [s for c in by_unit[unit] for s in sentences(c['text'])]})
    return out
