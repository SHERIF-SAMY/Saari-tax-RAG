"""The whole search for one question, which may have two queries: vectors, then the reranker, then the linked sources."""
import re
import threading
from functools import lru_cache

from saari.config import settings
from saari.corpus import releases
from saari.corpus.links import Links
from saari.corpus.store import with_context
from saari.corpus.versions import status
from saari.database import main
from saari.retrieval.bm25 import BM25
from saari.retrieval.embeddings import vectors
from saari.retrieval.reranker import rerank

# The models here are not made for two threads at once, and one question already uses all cores: the next one waits.
ONE_AT_A_TIME = threading.Lock()


def corpus():
    """The published laws. A new release is read at the next question, without a restart."""
    return of_release(releases.current(main()))


@lru_cache(maxsize=2)  # questions that began before a new release still need the last one
def of_release(release):
    chunks, _, windows, links = releases.read(main(), release)
    units, parts = {}, {}
    for c in chunks:
        units.setdefault(c['unit'], []).append(c)
        parts.setdefault(c['unit'], []).append(with_context(c))
    return chunks, units, parts, Links(chunks, windows, links), release


def search(queries, as_of, laws=None):
    """Return the units for the answer step, best first: the top results, then the units linked to them. laws: from corpus()."""
    _, _, parts, links, release = laws or corpus()
    with ONE_AT_A_TIME:
        found = [releases.nearest(main(), release, v) for v in vectors(settings.embedder, queries, question=True)]
        orders = rerank(settings.reranker, queries, found, parts)
    order = list(dict.fromkeys(u for same_place in zip(*orders) for u in same_place))  # queries take turns
    best = order[:settings.top]
    return best + links.expand(best, as_of, order, settings.linked)


@lru_cache(maxsize=2)
def words_of_release(release):
    chunks = of_release(release)[0]
    return chunks, BM25([f"{c['cite']}\n{with_context(c)}" for c in chunks])


def lookup(query, laws=None, limit=6):
    """The laws for an employee who types words or an article number. Keywords only: it is instant, and no user waits behind it for the models."""
    chunks, index = words_of_release((laws or corpus())[4])
    scores = index.scores(query)
    best = sorted((i for i, s in enumerate(scores) if s > 0), key=scores.__getitem__, reverse=True)
    first = {}
    for i in best:
        first.setdefault(chunks[i]['unit'], chunks[i])
    return [{k: c[k] for k in ('cite', 'pages', 'effective', 'text')} for c in list(first.values())[:limit]]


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


def sources(units, as_of, laws=None):
    """What the model reads about each unit. Dates are compared here, so the model is told the state of a deadline."""
    _, by_unit, _, links, _ = laws or corpus()
    kinds = {1: 'law', 2: 'ministerial decision', 3: 'tax authority instructions', 4: 'guide or form (lowest authority)'}
    out = []
    for n, unit in enumerate(units, 1):
        first, facts, deadlines = by_unit[unit][0], [], []
        now = status(first, as_of, links.windows)
        if now['in_force'] is False:
            facts.append(f'NOT IN FORCE YET on {as_of}')
        for w in now['windows']:
            alternatives = []
            facts.append(f"DEADLINE {w['state'].upper()}: {w['action']}, from {w['opens']} to {w['closes']}. {w['note']}".strip())
            for other in links.alternatives(w, as_of):
                until = f"{other['action']}, until {other['closes']}"
                if other['unit'] in units:
                    facts.append(f"ALTERNATIVE STILL OPEN, only for someone who missed '{w['action']}': {until}. See source {units.index(other['unit']) + 1}. Its conditions may differ.")
                alternatives.append(other)
            deadlines.append({k: w[k] for k in ('action', 'opens', 'closes', 'state')} | {'alternatives': alternatives})
        if any('corrected_by' in c for c in by_unit[unit]):
            facts.append('This text already includes the official correction.')
        out.append({'n': n, 'unit': unit, 'cite': first['cite'], 'pages': sorted({p for c in by_unit[unit] for p in c['pages']}),
                    'doc': first['doc'], 'authority': kinds[first['rank']], 'facts': facts, 'deadlines': deadlines,
                    'effective': first['effective'], 'issued': first['issued'] or first['published'],
                    'sentences': [s for c in by_unit[unit] for s in sentences(c['text'])]})
    return out
