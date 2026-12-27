"""Ask every evaluation question and score the replies. Usage: python -m evaluation.ask_model MODEL [--search-of MODEL] [id ...]

--search-of takes the search queries that another model's run saved, so both models read exactly the same sources.
Replies are kept in eval/answers/MODEL.jsonl, so a run that stops carries on where it was. Scores that code can give:
the action, a gold source among the citations, the result of a calculation. A person must still judge the meaning.
"""
import argparse
import json
import time

from evaluation.questions import load_questions, questions
from saari.answering import graph
from saari.config import EVAL, settings
from saari.corpus.store import load
from saari.text import numbers


def score(q, gold, done):
    cited = {c['unit'] for c in done['citations']}
    shown = numbers(done['answer'])
    return {'action': done['action'] == q['expect'],
            'source': any(units & cited for units in gold) if gold else None,
            'result': any(abs(r - n) < 0.01 for _, r in q['calc'] for n in shown) if q.get('calc') else None}


def replies_of(model):
    file = EVAL / f'answers/{model}.jsonl'
    return {r['id']: r for r in map(json.loads, file.read_text(encoding='utf-8').splitlines())} if file.exists() else {}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('model')
    parser.add_argument('--search-of', default='')
    parser.add_argument('ids', nargs='*')
    args = parser.parse_args()
    # A busy model is tried again for some minutes. Still busy after that: stop, and never score it.
    settings.timeout, settings.keep_questions, settings.attempts, settings.calls_per_minute = 180, True, 6, 12 if 'lite' in args.model else 4.5
    by_id = load_questions()
    gold = {q['id']: g for q, g, _ in questions(load())}
    kept, saved = replies_of(args.model), replies_of(args.search_of)
    if args.search_of:
        graph.gate = lambda state: 'search'
        begin = graph.begin
        graph.begin = lambda state: {**begin(state), 'queries': saved[current]['searched']}
    ask = graph.build(graph.chat_model(args.model))
    (EVAL / 'answers').mkdir(exist_ok=True)
    for current, q in by_id.items():
        if current in kept or args.ids and current not in args.ids:
            continue
        start = time.time()
        before = [{'question': by_id[q['after']]['question'], 'answer': ''}] if q.get('after') else []
        out = ask.invoke({'question': q['question'], 'as_of': q['as_of'], 'history': before})
        kept[current] = {'id': current, **out['result'], 'failures': out['failures'], 'searched': out['queries'],
                         'given': [s['unit'] for s in out['sources']], 'replies': out['replies'], 'seconds': round(time.time() - start, 1)}
        with (EVAL / f'answers/{args.model}.jsonl').open('a', encoding='utf-8', newline='\n') as f:
            f.write(json.dumps(kept[current], ensure_ascii=False) + '\n')
        print(current, out['result']['action'], len(out['failures']), flush=True)

    scores = [(by_id[i], score(by_id[i], gold.get(i), r), r) for i, r in kept.items()]
    print(f'{args.model}: {len(scores)} questions')
    for key in ('action', 'source', 'result'):
        values = [(q['id'], s[key]) for q, s, _ in scores if s[key] is not None]
        print(f"  {key:7}{sum(v for _, v in values)}/{len(values)}  wrong: {' '.join(i for i, v in values if not v)}")
    print('  rejected once:', ' '.join(q['id'] for q, _, r in scores if len(r['failures']) == 1),
          '| rejected twice:', ' '.join(q['id'] for q, _, r in scores if len(r['failures']) == 2))
