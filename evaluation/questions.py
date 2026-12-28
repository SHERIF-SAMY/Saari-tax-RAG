"""The evaluation questions, and the units of the corpus that hold their sources."""
import json
import re

from saari.config import EVAL


def load_questions():
    """All questions by id. A translated question shares the sources of its Arabic pair."""
    lines = [l for l in (EVAL / 'questions.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]
    every = {q['id']: q for q in map(json.loads, lines)}
    assert len(every) == len(lines), 'duplicate id'
    for q in every.values():
        if isinstance(q['sources'], str):
            q['sources'] = every[q['sources']]['sources']
    return every


def questions(chunks):
    """Each question with the units that hold each of its sources, and the turn before it."""
    squash = lambda s: re.sub(r'\s+', ' ', s)
    published = [squash(c.get('original', {}).get('text', c['text'])) for c in chunks]
    every = load_questions()
    for q in every.values():
        gold = {frozenset(c['unit'] for c, text in zip(chunks, published)
                          if c['doc'] == s['doc'] and s['page'] in c['pages'] and squash(s['quote']) in text) for s in q['sources']}
        assert all(gold), q['id']
        if gold:
            yield q, sorted(gold, key=sorted), every[q['after']]['question'] if q.get('after') else ''


def group(q):
    return 'follow-up' if q['type'] == 'followup' else 'English' if q['lang'] == 'en' else \
        'everyday Arabic' if q['type'] in ('dialect', 'scenario') or q['id'] == 'c05' else 'formal Arabic'
