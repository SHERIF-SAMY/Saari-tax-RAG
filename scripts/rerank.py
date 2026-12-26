"""Second look at the best results: a cross-encoder reads the question and one chunk together and gives a score.

It is more careful than comparing two vectors, but too slow for the whole corpus, so it only sees the top 20.
Scores are kept in data/vectors/, one file for each model, so a pair goes through the model only once.
"""
import hashlib
import os
import sys

import numpy as np

from bm25 import ROOT

RERANKERS = {'mminilm': 'cross-encoder/mmarco-mMiniLMv2-L12-H384-v1'}
DEPTH = 20


def pair_scores(name, pairs):
    """One score for each (question, text). Only pairs that are not in the cache go through the model."""
    file = ROOT / 'data/vectors' / f'rerank-{name}.npz'
    saved = np.load(file) if file.exists() else {'keys': [], 'scores': []}
    known = dict(zip(saved['keys'], saved['scores']))
    keys = [hashlib.sha256('\0'.join(p).encode()).hexdigest() for p in pairs]
    new = {k: p for k, p in zip(keys, pairs) if k not in known}
    if new:
        os.environ.setdefault('HF_HUB_OFFLINE', '1')
        from sentence_transformers import CrossEncoder
        model = CrossEncoder(RERANKERS[name], device='cpu', max_length=512)
        print(f'{name}: {len(new)} new pairs', file=sys.stderr)
        known.update(zip(new, model.predict(list(new.values()), batch_size=16)))
        file.parent.mkdir(exist_ok=True)
        np.savez(file, keys=list(known), scores=list(known.values()))
    return [float(known[k]) for k in keys]


def rerank(name, queries, orders, texts):
    """Put the first DEPTH units of each list in a new order. texts: unit -> its parts; the best part counts."""
    asked = [(i, unit, part) for i, order in enumerate(orders) for unit in order[:DEPTH] for part in texts[unit]]
    best = [{} for _ in orders]
    for (i, unit, _), s in zip(asked, pair_scores(name, [(queries[i], part) for i, _, part in asked])):
        best[i][unit] = max(s, best[i].get(unit, float('-inf')))
    return [sorted(b, key=b.get, reverse=True) + order[DEPTH:] for b, order in zip(best, orders)]
