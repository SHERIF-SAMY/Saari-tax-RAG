"""The files in data/ where a release is prepared. Answers read the database: see releases.py."""
import csv
import json

from saari.config import DATA


def rows(name):
    return list(csv.DictReader((DATA / name).open(encoding='utf-8')))


def load():
    return [json.loads(l) for l in (DATA / 'chunks.jsonl').read_text(encoding='utf-8').splitlines()]


def with_context(chunk):
    return f"{chunk['context']}\n{chunk['text']}"


def best_units(chunks, scores):
    """Units from best to worst, each with the score of its best part. Units without points are left out."""
    best = {}
    for c, s in zip(chunks, scores):
        if s > 0:
            best[c['unit']] = max(s, best.get(c['unit'], 0))
    return sorted(best, key=best.get, reverse=True)
