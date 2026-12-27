"""Does the last turn of a longer chat find its source? Usage: python -m evaluation.measure_chats [remembered ...]

Give several numbers, such as 1 3, to compare how many earlier questions the model sees. It rewrites and searches only, and writes no answers.
"""
import json
import sys

from saari.answering.graph import begin
from saari.answering.model import chat_model
from saari.answering.prompts import Queries, rewrite_prompt
from saari.answering.rewrite import safe
from saari.config import EVAL, settings
from saari.corpus.store import load
from saari.retrieval.search import search

if __name__ == '__main__':
    settings.keep_questions, settings.calls_per_minute = True, 12
    model = chat_model().with_structured_output(Queries).with_retry(stop_after_attempt=4)
    chats = [json.loads(l) for l in (EVAL / 'chats.jsonl').read_text(encoding='utf-8').splitlines()]
    known = {c['unit'] for c in load()}
    for remembered in map(int, sys.argv[1:] or [settings.remembered]):
        settings.remembered, found = remembered, 0
        for chat in chats:
            assert set(chat['units']) <= known, chat['id']
            *earlier, last = chat['turns']
            before = begin({'question': last, 'history': [{'question': t} for t in earlier]})['before']
            queries = safe(model.invoke(rewrite_prompt(last, before)).queries, last, before)
            hit = bool(set(chat['units']) & set(search(queries, '2026-12-27')))
            found += hit
            print(remembered, chat['id'], 'found' if hit else 'MISSED', queries, flush=True)
        print(f'{remembered} earlier questions: {found}/{len(chats)}')
