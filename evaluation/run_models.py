"""Ask models the same questions with exactly the same sources, and record tokens, cost and time.

python -m evaluation.run_models NAME MODEL [--thinking high] [--budget 1.5] [id ...]

The sources are the ones that the last full run of ask_model gave (its "given"), so only the model differs: no search runs here.
Replies go to eval/runs/NAME.jsonl and a run that stops carries on. It stops at the budget, in US dollars.
"""
import argparse
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from langchain_core.callbacks import UsageMetadataCallbackHandler

from evaluation.questions import load_questions
from saari.answering import graph
from saari.config import EVAL, settings
from saari.retrieval.search import corpus, sources

RUNS = EVAL / 'runs'
SAME_SOURCES = EVAL / 'answers/gemini-3.5-flash-lite.jsonl'
# US dollars for a million tokens, standard paid tier, read from the official price page on 2026-12-30. Thinking counts as output.
# 3.7 and 3.8 Flash have this price until 2026-12-31.
PRICES = {'gemini-3.1-flash-lite': (0.25, 1.50), 'gemini-3.5-flash-lite': (0.30, 2.50), 'gemini-3.5-flash': (1.50, 9.00),
          'gemini-3.6-flash': (1.50, 7.50), 'gemini-3.7-flash': (0.75, 3.75), 'gemini-3.8-flash': (0.75, 3.75)}


def read(file):
    return [json.loads(l) for l in file.read_text(encoding='utf-8').splitlines()] if file.exists() else []


def cost(model, tokens_in, tokens_out):
    return (tokens_in * PRICES[model][0] + tokens_out * PRICES[model][1]) / 1e6


def spent():
    """Every run so far, the judge too."""
    return sum(r.get('cost', 0) for f in RUNS.glob('*.jsonl') for r in read(f))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('name')
    parser.add_argument('model')
    parser.add_argument('--thinking', default='high')
    parser.add_argument('--budget', type=float, default=1.5)
    parser.add_argument('ids', nargs='*')
    args = parser.parse_args()
    settings.thinking, settings.timeout, settings.attempts = args.thinking, 120, 4
    RUNS.mkdir(exist_ok=True)
    file, by_id, laws = RUNS / f'{args.name}.jsonl', load_questions(), corpus()
    given = {r['id']: r['given'] for r in read(SAME_SOURCES)}
    of_question = {(q['question'], q['as_of']): given[i] for i, q in by_id.items()}
    assert len(of_question) == len(by_id), 'two questions have the same words and date'
    done, lock = {r['id'] for r in read(file)}, threading.Lock()
    total = sum(r['cost'] for r in read(file))

    graph.gate = lambda state: 'search'
    graph.retrieve = lambda state: {'sources': sources(of_question[state['question'], state['as_of']], state['as_of'], laws)}
    flow = graph.build(graph.chat_model(args.model))

    def ask(q):
        global total
        if q['id'] in done or args.ids and q['id'] not in args.ids or total >= args.budget:
            return
        usage, start = UsageMetadataCallbackHandler(), time.time()
        before = [{'question': by_id[q['after']]['question'], 'answer': ''}] if q.get('after') else []
        try:
            out = flow.invoke({'question': q['question'], 'as_of': q['as_of'], 'history': before}, {'callbacks': [usage]})
        except Exception as error:  # left out of the file, so the next start tries it again
            return print(q['id'], 'not answered:', type(error).__name__, flush=True)
        t_in, t_out = (sum(u[k] for u in usage.usage_metadata.values()) for k in ('input_tokens', 'output_tokens'))
        row = {'id': q['id'], **out['result'], 'failures': out['failures'], 'given': given[q['id']], 'seconds': round(time.time() - start, 1),
               'tokens_in': t_in, 'tokens_out': t_out, 'cost': round(cost(args.model, t_in, t_out), 6)}
        with lock:
            total += row['cost']
            with file.open('a', encoding='utf-8', newline='\n') as f:
                f.write(json.dumps(row, ensure_ascii=False) + '\n')

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(ask, by_id.values()))
    print(args.name, len(read(file)), 'questions,', f'${total:.3f}')
