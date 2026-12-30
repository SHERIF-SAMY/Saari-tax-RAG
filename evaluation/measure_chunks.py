"""Compare our chunks (one article, one chunk) with windows of a fixed number of words. Usage: python -m evaluation.measure_chunks

whole: the quotes of the evaluation set that are complete inside one chunk. A quote that is cut in two cannot be found or cited well.
one article: the chunks with text of only one article or item. With two, a citation does not know which one it is.
Writes eval/chunks.csv.
"""
import csv
import re

from evaluation.questions import load_questions
from saari.config import EVAL
from saari.corpus.store import load


def squash(text):
    return re.sub(r'\s+', ' ', text).strip()


def windows(words, size, overlap):
    step = size - overlap
    return [words[i:i + size] for i in range(0, max(1, len(words) - overlap), step)]


if __name__ == '__main__':
    docs = {}
    for c in load():
        for word in squash(c.get('original', {}).get('text', c['text'])).split():
            docs.setdefault(c['doc'], []).append((word, c['unit']))
    chunks, quotes = load(), {(s['doc'], squash(s['quote'])) for q in load_questions().values() for s in q['sources']}
    ways = {'one article, one chunk (ours)': {}}
    for c in chunks:
        ways['one article, one chunk (ours)'].setdefault(c['doc'], []).append([(w, c['unit']) for w in squash(c.get('original', {}).get('text', c['text'])).split()])
    for size, overlap in ((100, 0), (100, 20), (200, 0), (200, 40), (400, 0), (400, 80)):
        ways[f'{size} words, {overlap} shared'] = {d: windows(w, size, overlap) for d, w in docs.items()}
    out = []
    for name, by_doc in ways.items():
        every = [c for cs in by_doc.values() for c in cs]
        whole = sum(any(q in ' '.join(w for w, _ in c) for c in by_doc[d]) for d, q in quotes)
        out.append({'way': name, 'chunks': len(every), 'mean_words': round(sum(map(len, every)) / len(every)), 'quotes_whole': whole, 'quotes': len(quotes),
                    'one_article': round(sum(len({u for _, u in c}) == 1 for c in every) / len(every), 3)})
        print(out[-1])
    with (EVAL / 'chunks.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, out[0], lineterminator='\n')
        w.writeheader()
        w.writerows(out)
