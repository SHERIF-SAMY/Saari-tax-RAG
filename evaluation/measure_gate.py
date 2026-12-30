"""Does the gate keep greetings away from the search, and let every question through? Usage: python -m evaluation.measure_gate

It asks the small talk step about eval/small_talk.jsonl, and the free first check of the gate about the 61 evaluation questions.
"""
import csv
import json
from concurrent.futures import ThreadPoolExecutor

from evaluation.questions import load_questions
from saari.answering.graph import gate
from saari.answering.model import chat_model
from saari.answering.prompts import SmallTalk, small_talk_prompt
from saari.answering.rewrite import is_greeting
from saari.config import EVAL

if __name__ == '__main__':
    talker = chat_model().with_structured_output(SmallTalk).with_retry(stop_after_attempt=4)

    def road(text):
        if gate({'question': text, 'before': ''}) != 'small_talk':
            return 'tax', 'code'
        out = talker.invoke(small_talk_prompt(text, None))
        return ('small_talk' if out.kind == 'small_talk' or is_greeting(text) else 'tax'), 'model'

    messages = [json.loads(l) for l in (EVAL / 'small_talk.jsonl').read_text(encoding='utf-8').splitlines()]
    with ThreadPoolExecutor(5) as pool:
        got = list(pool.map(road, [m['text'] for m in messages]))
    with (EVAL / 'gate.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(['text', 'kind', 'got', 'decided_by'])
        w.writerows([m['text'], m['kind'], *g] for m, g in zip(messages, got))
    for m, g in zip(messages, got):
        if g[0] != m['kind']:
            print('WRONG', m['text'], 'is', m['kind'], 'got', g)
    for kind in ('small_talk', 'tax'):
        right = [g[0] == kind for m, g in zip(messages, got) if m['kind'] == kind]
        print(kind, sum(right), 'of', len(right))
    questions = [q for q in load_questions().values() if not q.get('after')]
    print('evaluation questions that go to the search without asking the model:',
          sum(gate({'question': q['question'], 'before': ''}) != 'small_talk' for q in questions), 'of', len(questions))
