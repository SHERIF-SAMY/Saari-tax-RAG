"""Keyword search over the chunks. Usage: python scripts/bm25.py "question"

BM25 gives a chunk points for every question word that it contains:
  rare words count more         idf
  repeating a word helps less   K1
  long chunks are held back     B
K1 and B are the usual defaults. They are not tuned: 61 questions are too few for that.
"""
import json
import math
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
K1, B = 1.5, 0.75
DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789')
LETTERS = str.maketrans('أإآٱىةؤئ٠١٢٣٤٥٦٧٨٩', 'اااايهوي0123456789')
PREFIXES = ('وال', 'بال', 'كال', 'فال', 'لل', 'ال', 'و')
SUFFIXES = ('ها', 'ان', 'ات', 'ون', 'ين', 'يه', 'ه', 'ي')


def raw(text):
    return re.findall(r'\w+', text.lower())


def normal(text):
    """One spelling for each word: no vowel marks, one alef, one ya, Western digits."""
    text = ''.join(ch for ch in unicodedata.normalize('NFKC', text) if not unicodedata.combining(ch))
    text = re.sub(r'(?<=\d)[,٬،](?=\d{3})', '', text.translate(LETTERS))
    return re.findall(r'\w+', text.lower())


def stem(word):
    """Light stemming: drop one prefix and the endings, and keep at least three letters (two after a prefix)."""
    if not re.fullmatch(r'[\u0621-\u064a]+', word):
        return word
    for p in PREFIXES:
        if word.startswith(p) and len(word) - len(p) >= (3 if p == 'و' else 2):
            word = word[len(p):]
            break
    for s in SUFFIXES:
        if word.endswith(s) and len(word) - len(s) >= 3:
            word = word[:-len(s)]
    return word


def stemmed(text):
    return [stem(w) for w in normal(text)]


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


def load():
    return [json.loads(l) for l in (ROOT / 'data/chunks.jsonl').read_text(encoding='utf-8').splitlines()]


def with_context(chunk):
    return f"{chunk['context']}\n{chunk['text']}"


def best_units(chunks, scores):
    """Units from best to worst, each with the score of its best part. Units without points are left out."""
    best = {}
    for c, s in zip(chunks, scores):
        if s > 0:
            best[c['unit']] = max(s, best.get(c['unit'], 0))
    return sorted(best, key=best.get, reverse=True)


if __name__ == '__main__':
    chunks, query = load(), ' '.join(sys.argv[1:])
    index = BM25([c['text'] for c in chunks])
    scores = index.scores(query)
    for unit in best_units(chunks, scores)[:5]:
        i = max((i for i, c in enumerate(chunks) if c['unit'] == unit), key=scores.__getitem__)
        why = sorted(index.points(i, query).items(), key=lambda x: -x[1])[:5]
        print(f"{scores[i]:5.1f}  {chunks[i]['cite']}\n       {'، '.join(f'{w} {p:.1f}' for w, p in why)}")
