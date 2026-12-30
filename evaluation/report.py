"""Work out every table of EVALUATION.md and EVALUATION.ar.md from the saved measurements. Usage: python -m evaluation.report [--check]

It replaces the text between <!-- table:NAME --> and <!-- end --> and asks no model. --check only says if a table is out of date.
"""
import csv
import re
import sys

from evaluation import arabic
from evaluation import metrics as m
from evaluation.ask_model import score
from evaluation.questions import load_questions, questions
from evaluation.run_models import RUNS, read
from saari.config import EVAL, ROOT
from saari.corpus.store import load

DOCS = {ROOT / 'EVALUATION.md': str, ROOT / 'EVALUATION.ar.md': arabic.table}
BY_ID = load_questions()
GOLD = {q['id']: units for q, units, _ in questions(load())}
SEARCHES = ['BM25: words as written', 'BM25: one spelling', 'BM25: light stemming', 'BM25: context line', 'BM25: turn before', 'e5-small: text',
            'e5-small: context line', 'e5-small: hybrid', 'bge-m3: context line', 'bge-m3: hybrid', 'hybrid + mminilm', 'bge-m3 + mminilm']
OLD = 'gemini-3.5-flash-lite.run'
MODELS = {'lite-high-1': '**3.5 Flash-Lite, high (in use)**, run 1', 'lite-high-2': '**3.5 Flash-Lite, high (in use)**, run 2', 'lite-low': '3.5 Flash-Lite, low',
          'lite31-low': '3.1 Flash-Lite, low', 'flash38-low': '3.8 Flash, low'}
STEPS = {1: 'First version: the model copies its quotes', 2: 'The model gives sentence numbers, code fetches the quote', 3: 'Run 2, with 3 rejected questions asked again after a fix',
         4: 'Everyday and follow-up questions are rewritten for the search', 5: 'Run 4, with 2 questions asked again after a fix', 6: 'Units and language are checked by code',
         7: 'Units are asked for in the language of the answer', 8: 'High thinking', 9: 'Run 8, with 5 questions asked again: all parts of a service come together',
         10: 'Formal Arabic, dates, suggestions (live)'}


def table(head, lines):
    return '\n'.join(['| ' + ' | '.join(head) + ' |', '|' + '---|' * len(head)] + ['| ' + ' | '.join(map(str, l)) + ' |' for l in lines])


def rows(name):
    return list(csv.DictReader((EVAL / name).open(encoding='utf-8')))


def pct(x):
    return f'{100 * x:.1f}%'


def of(good, n):
    low, high = m.wilson(good, n)
    return f'{good}/{n} ({100 * low:.0f} to {100 * high:.0f}%)'


def ocr(test):
    by = {}
    for r in rows('ocr.csv'):
        if r['test'] == test:
            by.setdefault(r['engine'], []).append(r)
    total = lambda rs, k: sum(int(r[k]) for r in rs if r[k] != '')
    names = {'gemini': 'Gemini 3.8 Flash', 'gemini-batch': 'Gemini 3.8 Flash, batch', 'gemini-low': 'Gemini 3.8 Flash, batch, low thinking',
             'nuqta-0.8b': 'Nuqta OCR 0.8B (local)', 'nuqta-4b': 'Nuqta OCR 4B (local)', 'tesseract': 'Tesseract'}
    out = []
    for engine, rs in by.items():
        right, true, got = (total(rs, k) for k in ('numbers_right', 'numbers_true', 'numbers_read'))
        exact = sum(r['numbers_right'] == r['numbers_true'] == r['numbers_read'] for r in rs)
        out.append([names[engine], len(rs), pct(total(rs, 'char_errors') / total(rs, 'chars')), pct(total(rs, 'word_errors') / total(rs, 'words')),
                    *([pct(total(kind, 'numbers_right') / total(kind, 'numbers_true')) for kind in ([r for r in rs if r['chars']], [r for r in rs if not r['chars']])] if test == 'benchmark' else []),
                    pct(right / true), pct(right / got), pct(m.f1(right / got, right / true)), f'{exact}/{len(rs)}'])
    out.sort(key=lambda r: -float(r[-2][:-1]))
    return table(['Engine', 'Pages', 'CER', 'WER', *(['Numbers found, text pages', 'Numbers found, tables'] if test == 'benchmark' else []), 'Number recall', 'Number precision', 'Number F1', 'Pages with every number right'], out)


def pairs():
    """If two engines read each page and a person looks only where their numbers differ, which pages with an error does nobody see?"""
    sys.path.insert(0, str(ROOT / 'ocr_benchmark'))
    from common import WORK, numbers
    good = {(r['engine'], r['page']): r['numbers_right'] == r['numbers_true'] == r['numbers_read'] for r in rows('ocr.csv') if r['test'] == 'benchmark'}
    out = []
    for a, b in (('gemini-low', 'nuqta-0.8b'), ('nuqta-0.8b', 'nuqta-4b')):
        pages = [p for e, p in good if e == a and (b, p) in good]
        differ = {p for p in pages if numbers((WORK / 'out' / a / f'{p}.txt').read_text(encoding='utf-8')) != numbers((WORK / 'out' / b / f'{p}.txt').read_text(encoding='utf-8'))}
        bad = {p for p in pages if not (good[a, p] and good[b, p])}
        out.append([f'{a} and {b}', len(pages), len(bad), f'{len(bad & differ)}/{len(bad)}', len(differ)])
    return table(['Two readings', 'Pages', 'Pages with an error in one of them', 'Errors found by comparing', 'Pages a person must open'], out)


def places():
    """method -> question -> the place of each needed source."""
    out = {}
    for r in rows('ranks.csv'):
        out.setdefault(r['method'], {}).setdefault(r['id'], []).append(int(r['rank']) if r['rank'] else None)
    return out


def search():
    out = []
    for name in SEARCHES:
        q = list(places()[name].values())
        avg = lambda f, *k: m.mean(f(r, *k) for r in q)
        out.append([name, *(pct(avg(m.hit_at, k)) for k in (1, 3, 5, 10)), pct(avg(m.recall_at, 5)), pct(avg(m.recall_at, 20)), pct(avg(m.precision_at, 5)),
                    f'{avg(m.reciprocal_rank):.2f}', f'{avg(m.ndcg_at, 10):.2f}'])
    return table(['Method', 'Hit@1', 'Hit@3', 'Hit@5', 'Hit@10', 'Recall@5', 'Recall@20', 'Precision@5', 'MRR', 'nDCG@10'], out)


def groups():
    group = {r['id']: r['group'] for r in rows('ranks.csv')}
    names = ['formal Arabic', 'everyday Arabic', 'English', 'follow-up']
    out = []
    for name in ('BM25: turn before', 'bge-m3: context line', 'bge-m3: hybrid', 'bge-m3 + mminilm'):
        p = places()[name]
        cells = [[m.hit_at(r, 5) for i, r in p.items() if group[i] == g] for g in names]
        out.append([name, *(f'{sum(c):.0f}/{len(c)}' for c in cells)])
    return table(['Hit@5', *names], out)


def compared():
    p, out = places(), []
    for a, b in (('BM25: turn before', 'bge-m3: context line'), ('bge-m3: context line', 'bge-m3: hybrid'), ('bge-m3: context line', 'bge-m3 + mminilm'), ('bge-m3 + mminilm', 'hybrid + mminilm')):
        for name, f in (('Hit@5', m.hit_at), ('Recall@5', m.recall_at)):
            x, y = ([f(p[s][i], 5) for i in p[a]] for s in (a, b))
            low, high = m.paired_interval(x, y)
            gain, loss = sum(v > u for u, v in zip(x, y)), sum(v < u for u, v in zip(x, y))
            out.append([f'{a} → {b}', name, f'{100 * (m.mean(y) - m.mean(x)):+.1f}', f'{100 * low:+.1f} to {100 * high:+.1f}', f'{gain} / {loss}', 'yes' if low > 0 or high < 0 else 'no'])
    return table(['Change', 'Metric', 'Points', '95% interval', 'Questions better / worse', 'Clear difference'], out)


def context(run):
    """The sources that reached the model: (any, all, needed ones per question, precision, how many)."""
    seen = [(sum(bool(u & set(r['given'])) for u in GOLD[r['id']]) / len(GOLD[r['id']]),
             len(set().union(*GOLD[r['id']]) & set(r['given'])) / len(r['given']), len(r['given'])) for r in run if r['id'] in GOLD]
    return seen


def contexts():
    out = []
    p = places()['bge-m3 + mminilm']
    q = list(p.values())
    out.append(['Search and reranker, first 5', len(q), pct(m.mean(m.hit_at(r, 5) for r in q)), pct(m.mean(m.recall_at(r, 5) for r in q)), f'{sum(m.all_at(r, 5) for r in q):.0f}', pct(m.mean(m.precision_at(r, 5) for r in q)), 5])
    for n, name in ((3, '+ linked sources'), (4, '+ rewriting'), (9, '+ parts of a service together'), (10, 'Live version')):
        c = context(saved(n))
        out.append([name, len(c), pct(m.mean(r > 0 for r, _, _ in c)), pct(m.mean(r for r, _, _ in c)), sum(r == 1 for r, _, _ in c), pct(m.mean(x for _, x, _ in c)), f'{m.mean(k for _, _, k in c):.1f}'])
    return table(['Step', 'Questions', 'Some needed source', 'Context recall', 'Every needed source (questions)', 'Context precision', 'Sources sent'], out)


def saved(n):
    return read(EVAL / f'answers/{OLD}{n}.jsonl') if n < 10 else read(EVAL / 'answers/gemini-3.5-flash-lite.jsonl')


def refusals(run):
    must = {i for i, q in BY_ID.items() if q['expect'] == 'decline'}
    did = {r['id'] for r in run if r['action'] == 'decline'}
    return must, did


def history():
    out = []
    for n, step in STEPS.items():
        run = saved(n)
        s = [score(BY_ID[r['id']], GOLD.get(r['id']), r) for r in run]
        must, did = refusals(run)
        seconds = [r['seconds'] for r in run]
        out.append([n, step, f"{sum(x['action'] for x in s)}/61", f"{sum(bool(x['source']) for x in s)}/53", f"{sum(bool(x['result']) for x in s)}/8", f'{len(must & did)}/8', len(did - must),
                    sum(bool(r['failures']) for r in run), f'{m.percentile(seconds, 50):.0f} / {m.percentile(seconds, 95):.0f}'])
    return table(['Run', 'What changed', 'Right action', 'A needed source is cited', 'Sum right', 'Refused when it must', 'Refused for nothing', 'Replies rejected by the checks', 'Seconds P50 / P95'], out)


def marks():
    return {(x['run'], x['id']): x for x in read(RUNS / 'judge.jsonl')}


def right(run):
    """id -> 1 when the answer is right as a whole: the judge says correct, or the question must be refused and was."""
    judge, name = marks(), run
    return {r['id']: float(r['action'] == 'decline' if BY_ID[r['id']]['expect'] == 'decline' else judge.get((name, r['id']), {}).get('verdict') == 'correct') for r in replies(run)}


def replies(run):
    return read(RUNS / f'{run}.jsonl') or read(EVAL / f'answers/{run}.jsonl')


def models():
    out = []
    for run, name in MODELS.items():
        rs = replies(run)
        s = [score(BY_ID[r['id']], GOLD.get(r['id']), r) for r in rs]
        must, did = refusals(rs)
        seconds = [r['seconds'] for r in rs]
        out.append([name, f"{sum(x['action'] for x in s)}/{len(rs)}", f"{sum(bool(x['source']) for x in s)}/53", f"{sum(bool(x['result']) for x in s)}/8", f'{len(must & did)}/8', len(did - must),
                    sum(bool(r['failures']) for r in rs), f'{m.percentile(seconds, 50):.0f} / {m.percentile(seconds, 95):.0f}', f"${1000 * m.mean(r['cost'] for r in rs):.2f}"])
    return table(['Model and thinking', 'Right action', 'A needed source is cited', 'Sum right', 'Refused when it must', 'Refused for nothing', 'Replies rejected by the checks', 'Seconds P50 / P95', 'Cost of 1,000 questions'], out)


def versions():
    out = []
    for run, name in ((f'{OLD}1', 'First version (run 1)'), (f'{OLD}9', 'With high thinking (run 9)'), ('lite-high-1', 'Live rules, paid key, run 1'), ('lite-high-2', 'Live rules, paid key, run 2')):
        j = [x for (n, _), x in marks().items() if n == run]
        out.append([name, of(int(sum(right(run).values())), len(replies(run))), sum(x['verdict'] == 'incomplete' for x in j), sum(x['verdict'] == 'wrong' for x in j),
                    pct(sum(x['supported'] for x in j) / sum(x['claims'] for x in j)), pct(m.mean(x['relevant'] for x in j))])
    return table(['Version', 'Right answers (95% interval)', 'Incomplete', 'Wrong', 'Faithfulness', 'Relevant'], out)


def types():
    names = {'direct': 'Direct', 'dialect': 'Everyday Arabic', 'time': 'Dates and versions', 'conflict': 'Sources that disagree', 'investor': 'Foreign investors', 'scenario': 'A user tells their case', 'followup': 'Follow-up', 'decline': 'Must be refused'}
    a, b = right('lite-high-1'), right('lite-high-2')
    out = []
    for t, name in names.items():
        ids = [i for i, q in BY_ID.items() if q['type'] == t]
        out.append([name, len(ids), *(f'{sum(x[i] for i in ids if i in x):.0f}' for x in (a, b)), ' '.join(i for i in ids if not (a.get(i) and b.get(i))) or '-'])
    return table(['Kind of question', 'Questions', 'Right, run 1', 'Right, run 2', 'Not right in one or both'], out)


def judge_test():
    j, out = marks(), []
    for kind, name, want in (('right', 'The confirmed answer in other words', 'correct'), ('changed', 'The same with one fact changed', 'wrong')):
        got = [x['verdict'] for (n, _), x in j.items() if n == f'test-{kind}']
        out.append([name, len(got), *(got.count(v) for v in ('correct', 'incomplete', 'wrong')), f'{got.count(want)}/{len(got)}'])
    return table(['Answer given to the judge', 'Number', 'Marked correct', 'Marked incomplete', 'Marked wrong', 'Mark as it should be'], out)


def chunking():
    return table(['Way to split', 'Chunks', 'Words in a chunk', 'Quotes that stay whole', 'Chunks with one article only'],
                 [[r['way'], r['chunks'], r['mean_words'], f"{r['quotes_whole']}/{r['quotes']}", pct(float(r['one_article']))] for r in rows('chunks.csv')])


def gate():
    r = rows('gate.csv')
    return table(['Message', 'Number', 'Sent the right way', 'Decided by code alone'],
                 [[name, len(x), sum(i['got'] == i['kind'] for i in x), sum(i['decided_by'] == 'code' for i in x)]
                  for kind, name in (('small_talk', 'Greeting, thanks or another subject'), ('tax', 'Short tax question')) for x in [[i for i in r if i['kind'] == kind]]])


def summary():
    p, live, o = places()['bge-m3 + mminilm'].values(), context(saved(10)), {r[0]: r for r in ([c.strip() for c in l.split('|')[1:-1]] for l in ocr('corpus').split('\n')[2:])}
    a, b = ([r for r in replies(n)] for n in ('lite-high-1', 'lite-high-2'))
    both = lambda f: ' and '.join(str(f(r)) for r in (a, b))
    j = [x for (n, _), x in marks().items() if n in ('lite-high-1', 'lite-high-2')]
    seconds = [r['seconds'] for r in a + b]
    return table(['Part', 'Measure', 'Result'], [
        ['Reading scans', 'numbers read right by the local 4B model alone, before the corrections', o['Nuqta OCR 4B (local)'][4]],
        ['Search', 'a needed source is in the first 5', pct(m.mean(m.hit_at(r, 5) for r in p))],
        ['Search, links and rewriting', 'needed sources that reach the model (context recall)', pct(m.mean(r for r, _, _ in live))],
        ['Answers', 'right as a whole, marked by a stronger model, two runs', f"{sum(right('lite-high-1').values()):.0f} and {sum(right('lite-high-2').values()):.0f} of 61"],
        ['Answers', 'wrong (the others are incomplete)', both(lambda r: sum(marks()[n, x['id']]['verdict'] == 'wrong' for n in ['lite-high-1' if r is a else 'lite-high-2'] for x in r if (n, x['id']) in marks()))],
        ['Answers', 'claims that the cited sources support (faithfulness)', pct(sum(x['supported'] for x in j) / sum(x['claims'] for x in j))],
        ['Refusals', 'refused when it must', both(lambda r: len(refusals(r)[0] & refusals(r)[1])) + ' of 8'],
        ['Time', 'answer step, half of the questions / 95% of them', f'{m.percentile(seconds, 50):.0f} / {m.percentile(seconds, 95):.0f} seconds'],
        ['Cost', 'model cost of 1,000 questions, answer step', f"${1000 * m.mean(r['cost'] for r in a + b):.2f}"]])


TABLES = {'summary': summary, 'ocr-benchmark': lambda: ocr('benchmark'), 'ocr-corpus': lambda: ocr('corpus'), 'ocr-pairs': pairs, 'chunks': chunking, 'search': search, 'search-groups': groups,
          'search-compared': compared, 'context': contexts, 'history': history, 'versions': versions, 'models': models,
          'types': types, 'judge-test': judge_test, 'gate': gate}

if __name__ == '__main__':
    if '--print' in sys.argv:
        for name, f in TABLES.items():
            print(f'\n## {name}\n{f()}')
        raise SystemExit
    tables, stale = {name: f() for name, f in TABLES.items()}, []
    for doc, words in DOCS.items():
        old = doc.read_text(encoding='utf-8')
        new = re.sub(r'(<!-- table:([\w-]+) -->\n).*?(<!-- end -->)', lambda x: f'{x[1]}{words(tables[x[2]])}\n{x[3]}', old, flags=re.S)
        if new != old:
            stale.append(doc.name)
            if '--check' not in sys.argv:
                doc.write_text(new, encoding='utf-8', newline='\n')
    print(('out of date: ' if '--check' in sys.argv else 'written: ') + (' '.join(stale) or 'none'))
    raise SystemExit(bool(stale) and '--check' in sys.argv)
