"""Score the saved OCR readings. Usage: python -m evaluation.measure_ocr

benchmark: 20 pages against a text typed and checked by hand (ocr_benchmark/truth).
corpus: the 71 scanned pages of the facilitation documents against their final text, for the two local models that read all of them.
The images and readings are not in Git, so this needs the working folder. It writes eval/ocr.csv, one line for each engine and page.
"""
import csv
import re
import sys

from rapidfuzz.distance import Levenshtein

from saari.config import DATA, EVAL, ROOT

sys.path.insert(0, str(ROOT / 'ocr_benchmark'))
from common import PAGES, TRUTH, WORK, base, letters, numbers  # noqa: E402


def words(text):
    return re.findall(r'\w+', base(text))


def score(read, truth, in_order=True):
    """in_order: tables have no single right order, so characters and words are not scored there. Numbers always are."""
    a, b, x, y = letters(read), letters(truth), numbers(read), numbers(truth)
    wa, wb = words(read), words(truth)
    return {'char_errors': Levenshtein.distance(a, b) if in_order else '', 'chars': len(b) if in_order else '',
            'word_errors': Levenshtein.distance(wa, wb) if in_order else '', 'words': len(wb) if in_order else '',
            'numbers_right': sum((x & y).values()), 'numbers_true': sum(y.values()), 'numbers_read': sum(x.values())}


if __name__ == '__main__':
    lines, text = [], lambda f: f.read_text(encoding='utf-8')
    for folder in sorted((WORK / 'out').iterdir()):
        for p in PAGES:
            file = folder / f"{p['id']}.txt"
            if file.exists():
                lines.append({'test': 'benchmark', 'engine': folder.name, 'page': p['id'], **score(text(file), text(TRUTH / f"{p['id']}.txt"), p['cer'] == 'yes')})
    final = DATA / 'ocr/final'
    for engine in ('nuqta-0.8b', 'nuqta-4b'):
        for file in sorted(final.rglob('*.txt')):
            page = file.relative_to(final)
            lines.append({'test': 'corpus', 'engine': engine, 'page': page.with_suffix('').as_posix(), **score(text(DATA / 'ocr' / engine / page), text(file))})
    with (EVAL / 'ocr.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, lines[0], lineterminator='\n')
        w.writeheader()
        w.writerows(lines)
    print(len(lines), 'pages scored')
