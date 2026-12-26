"""Ask every evaluation question and score the replies. Usage: python scripts/ask_all.py MODEL [id ...]

Replies are kept in eval/answers/MODEL.jsonl, so a run that stops carries on where it was. Scores that code can give:
the action, a gold source among the citations, the result of a calculation. A person must still judge the meaning.
"""
import json
import sys
import time

import answer as step
from bm25 import ROOT, load
from measure import questions
from verify import numbers

GAP = 5  # seconds between calls: the free tier limits requests per minute


def score(q, gold, done):
    cited = {c['unit'] for c in done['citations']}
    shown = numbers(done['answer'])
    return {'action': done['action'] == q['expect'],
            'source': any(units & cited for units in gold) if gold else None,
            'result': any(abs(r - n) < 0.01 for _, r in q['calc'] for n in shown) if q.get('calc') else None}


if __name__ == '__main__':
    step.MODEL, only = sys.argv[1], set(sys.argv[2:])
    asked = [json.loads(l) for l in (ROOT / 'eval/questions.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]
    by_id = {q['id']: q for q in asked}
    gold = {q['id']: g for q, g, _ in questions(load())}
    file = ROOT / f'eval/answers/{step.MODEL}.jsonl'
    file.parent.mkdir(exist_ok=True)
    kept = {r['id']: r for r in map(json.loads, file.read_text(encoding='utf-8').splitlines())} if file.exists() else {}
    last = 0

    def ask(text):
        global last
        for wait in (15, 30, 60, 120, 240, None):
            time.sleep(max(0, last + GAP - time.time()))
            last = time.time()
            try:
                reply = step.gemini(text)
                replies.append(reply)
                return reply
            except Exception as e:  # busy or too many requests: wait. Anything else, or still busy at the end: stop, never score it.
                if getattr(e, 'code', 0) not in (429, 500, 503) or wait is None:
                    raise
                print('  waiting:', getattr(e, 'code', ''), str(e)[:160], flush=True)
                time.sleep(wait)

    for q in asked:
        if q['id'] in kept or only and q['id'] not in only:
            continue
        before, replies, start = by_id[q['after']]['question'] if q.get('after') else '', [], time.time()
        done = step.answer(q['question'], q['as_of'], before, ask)
        kept[q['id']] = {'id': q['id'], **done, 'replies': replies, 'seconds': round(time.time() - start, 1)}
        with file.open('a', encoding='utf-8', newline='\n') as f:
            f.write(json.dumps(kept[q['id']], ensure_ascii=False) + '\n')
        print(q['id'], done['action'], len(done['failures']), flush=True)

    scores = [(by_id[i], score(by_id[i], gold.get(i), r), r) for i, r in kept.items()]
    print(f'{step.MODEL}: {len(scores)} questions')
    for key in ('action', 'source', 'result'):
        values = [(q['id'], s[key]) for q, s, _ in scores if s[key] is not None]
        print(f"  {key:7}{sum(v for _, v in values)}/{len(values)}  wrong: {' '.join(i for i, v in values if not v)}")
    print('  rejected once:', ' '.join(q['id'] for q, _, r in scores if len(r['failures']) == 1),
          '| rejected twice:', ' '.join(q['id'] for q, _, r in scores if len(r['failures']) == 2))
