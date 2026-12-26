"""Check the evaluation questions and build the review sheet. Usage: python scripts/check_eval.py

Fails if a quote is not found word for word under the stated heading and page, or if a recorded
calculation does not give its result. This proves the
source exists, not that the answer is right: that needs a person, using eval/review.md.
"""
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MD, EVAL = ROOT / 'data/md', ROOT / 'eval'


def squash(text):
    return re.sub(r'\s+', ' ', text).strip()


def find(doc):
    return next(MD.glob(f'*/{doc}.md'))


def passage(doc, heading, page):
    """Text of one page, limited to one heading when it is given."""
    here, now, out = heading is None, 1, []
    for part in re.split(r'(<!-- page \d+ -->|^#+ .*$)', find(doc).read_text(encoding='utf-8'), flags=re.M):
        if m := re.fullmatch(r'<!-- page (\d+) -->', part):
            now = int(m[1])
        elif part.startswith('#') and heading is not None:
            here = part.lstrip('# ') == heading
        elif here and now == page:
            out.append(part)
    return squash(' '.join(out))


def load():
    items = [json.loads(l) for l in (EVAL / 'questions.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]
    by_id = {q['id']: q for q in items}
    assert len(by_id) == len(items), 'duplicate id'
    for q in items:  # a translated question shares the sources of its Arabic pair
        if isinstance(q['sources'], str):
            q['sources'] = by_id[q['sources']]['sources']
    return items


if __name__ == '__main__':
    items, bad = load(), []
    by_id = {q['id']: q for q in items}
    sheet = ['# مراجعة أسئلة التقييم', 'اكتب قدام كل سؤال: صح، أو غلط، أو مش واضح.']
    for q in items:
        assert bool(q['sources']) != (q['expect'] == 'decline'), f"{q['id']}: only declined questions have no source"
        for expr, result in q.get('calc', []):
            assert abs(eval(expr) - result) < 0.01, f"{q['id']}: {expr} is not {result}"
        before = f"بعد {q['after']}: {by_id[q['after']]['question']}\n\n" if 'after' in q else ''
        sheet.append(f"## {q['id']} ({q['type']})\n\n{before}**{q['question']}**\n\n{q['answer']}\n\nالتاريخ: {q['as_of']}")
        for expr, result in q.get('calc', []):
            sheet.append(f'الحسبة: `{expr} = {result}`')
        for s in q['sources']:
            if squash(s['quote']) not in passage(s['doc'], s['heading'], s['page']):
                bad.append(f"{q['id']}: {s['doc']} page {s['page']}: {s['quote']}")
            sheet.append(f"- [{s['cite']}، صفحة {s['page']}](../data/raw/{find(s['doc']).parent.name}/{s['doc']}.pdf)\n\n> {s['quote']}")
        sheet.append('المراجعة: ')
    if bad:
        raise SystemExit('quote not found:\n' + '\n'.join(bad))
    target = EVAL / 'review.md'
    if target.exists():
        print('eval/review.md exists, left as it is: delete it to rebuild')
    else:
        target.write_text('\n\n'.join(sheet) + '\n', encoding='utf-8', newline='\n')
    print(len(items), 'questions,', sum(len(q['sources']) for q in items), 'quotes found')
    print(dict(Counter(q['type'] for q in items)), dict(Counter(q['lang'] for q in items)))
