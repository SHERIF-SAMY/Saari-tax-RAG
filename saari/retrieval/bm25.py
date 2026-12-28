"""Keyword search over the chunks. Usage: python -m saari.retrieval.bm25 "question"

BM25 gives a chunk points for every question word that it contains:
  rare words count more         idf
  repeating a word helps less   K1
  long chunks are held back     B
K1 and B are the usual defaults. They are not tuned: 61 questions are too few for that.
"""
import math
import sys
from collections import Counter

from saari.corpus.store import best_units, load
from saari.text import stemmed

K1, B = 1.5, 0.75


class BM25:
    def __init__(self, texts, tokens=stemmed):
        self.tokens = tokens
        self.docs = [Counter(tokens(t)) for t in texts]
        self.sizes = [sum(d.values()) for d in self.docs]
        self.mean = sum(self.sizes) / len(texts)
        seen = Counter(w for d in self.docs for w in d)
        self.idf = {w: math.log(1 + (len(texts) - n + 0.5) / (n + 0.5)) for w, n in seen.items()}

    def points(self, i, query):
        """The points of each question word in chunk i."""
        d, room = self.docs[i], K1 * (1 - B + B * self.sizes[i] / self.mean)
        return {w: self.idf[w] * d[w] * (K1 + 1) / (d[w] + room) for w in set(self.tokens(query)) if d[w]}

    def scores(self, query):
        return [sum(self.points(i, query).values()) for i in range(len(self.docs))]


if __name__ == '__main__':
    chunks, query = load(), ' '.join(sys.argv[1:])
    index = BM25([c['text'] for c in chunks])
    scores = index.scores(query)
    for unit in best_units(chunks, scores)[:5]:
        i = max((i for i, c in enumerate(chunks) if c['unit'] == unit), key=scores.__getitem__)
        why = sorted(index.points(i, query).items(), key=lambda x: -x[1])[:5]
        print(f"{scores[i]:5.1f}  {chunks[i]['cite']}\n       {'، '.join(f'{w} {p:.1f}' for w, p in why)}")
