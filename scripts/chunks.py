"""Split the Markdown documents into chunks for retrieval. Usage: python scripts/chunks.py

One chunk is one legal unit, not a fixed number of words:
  laws and decisions   one article
  instructions         one numbered or bulleted item
  errata               one correction (a table row)
  package guide        one question
  services guide       neighbouring sections of one service, up to MAX_WORDS
A unit longer than MAX_WORDS is cut between paragraphs. Its parts share "unit", so the whole article
can be given to the model when one part is found. Tables are never cut, except the errata.

The run fails if a word is lost or repeated, or if a quote in eval/questions.jsonl is not inside one chunk.
Official corrections (data/errata.csv) are applied last, and the published text is kept in "original".
Writes data/chunks.jsonl. Document facts (type, rank, dates) come from data/documents.csv.
"""
import json
import re
import statistics
from collections import Counter
from pathlib import Path

from versions import rows

ROOT = Path(__file__).resolve().parent.parent
MD, OUT = ROOT / 'data/md', ROOT / 'data/chunks.jsonl'
MAX_WORDS = 250
PAGE = re.compile(r'<!-- page (\d+) -->')
DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789')
SKIP_PAGES = {'guide-package-1': {1, 2, 3, 4, 12, 25, 31, 47, 48}}  # cover, foreword, contents, divider pages, closing words
ITEM = {'instructions-17-2025': r'- في |- تسري |- يجوز |- بالنسبة ', 'instructions-25-2025': r'[٠-٩]+- '}


def count(text):
    return len(text.split())


def blocks(text):
    """Paragraphs, tables and headings with the pages they are on."""
    page = 1
    for part in re.split(r'\n\s*\n', text):
        first = page
        if found := PAGE.findall(part):
            if PAGE.match(part.strip()):
                first = int(found[0])
            page = int(found[-1])
        body = re.sub(r'\s*<!-- page \d+ -->\s*', ' ', part).strip()
        if body:
            yield body, list(range(first, page + 1))


def units(key, text):
    """Yield (section, heading, blocks). Blocks before the first article have heading None."""
    section, heading, group, page, item = None, None, [], None, 0
    for body, pages in blocks(text):
        new_page = key == 'guide-package-1' and pages[0] != page
        page = pages[0]
        if m := re.match(r'(#+) (.*)', body):
            yield section, heading, group
            group = []
            if m[1] == '#':
                section, heading = (m[2] if key == 'guide-services' else None), (m[2] if key.startswith('form-') else None)
            elif m[1] == '##':
                section, heading = m[2], m[2]
            else:
                heading = m[2]
            continue
        if key in ITEM and re.match(ITEM[key], body) or new_page and group:
            yield section, heading, group
            item += 1  # the items of instructions 17 have no printed number, so this is their order
            group, heading = [], (section if new_page else str(item))
        group.append((body, pages))
    yield section, heading, group


def split(group):
    """Cut between paragraphs into parts of at most MAX_WORDS. A line ending with ':' stays with what follows."""
    parts, size = [[]], 0
    for block in group:
        if parts[-1] and size + count(block[0]) > MAX_WORDS:
            carry = []
            while len(parts[-1]) > 1 and parts[-1][-1][0].endswith(':'):
                carry.insert(0, parts[-1].pop())
            parts.append(carry)
            size = sum(count(b) for b, _ in carry)
        parts[-1].append(block)
        size += count(block[0])
    return parts


def services(found):
    """Join neighbouring sections of one service while they fit."""
    out = []
    for section, heading, group in found:
        if not group:
            continue
        titled = heading and heading != section
        group = [(f'{heading}:', group[0][1])] * bool(titled) + group
        size = sum(count(b) for b, _ in group)
        if out and out[-1][0] == section and sum(count(b) for b, _ in out[-1][2]) + size <= MAX_WORDS:
            out[-1][1].append(heading)
            out[-1][2].extend(group)
        else:
            out.append((section, [heading] if titled else [], list(group)))
    return [(s, '، '.join(dict.fromkeys(h for h in hs if h)) or s, g) for s, hs, g in out]


def errata(text):
    """One unit per table row, under the law that the row corrects."""
    law = None
    for body, pages in blocks(text):
        if m := re.match(r'(?:أولاً|ثانياً|ثالثاً): القانون رقم ([٠-٩]+) لسنة ([٠-٩]+)', body):
            law = f'قانون {m[1]}/{m[2]}'.translate(DIGITS)
        if body.startswith('|'):
            for row in body.split('\n')[2:]:
                wrong, right = (c.strip().replace('<br>', '\n') for c in row.strip('| ').split(' | '))
                yield law, right.split(':')[0].strip('" '), [(f'الخطأ: {wrong}', pages), (f'الصواب: {right}', pages)]


def build(doc, text):
    """Return (chunks, words left out on purpose)."""
    key, left, chunks = doc['key'], [], []
    title = ' '.join(re.search(r'(?m)^# (.*)$', text)[1].split())
    found = errata(text) if key == 'errata-2026' else units(key, text)
    if key == 'guide-services':
        found = services(found)
    number = 0
    for section, heading, group in found:
        if not group:
            continue
        pages = {p for _, ps in group for p in ps}
        preamble = heading is None and doc['type'] != 'guide'
        divider = key == 'guide-services' and all(re.match(r'\(\d+\) نشاط ', b) for b, _ in group)
        if preamble or divider or key != 'errata-2026' and pages <= SKIP_PAGES.get(key, set()):
            left.append(' '.join(b for b, _ in group))
            continue
        number += 1
        amended = doc['amends'] and heading and heading.startswith('مادة (')
        law = section if key == 'errata-2026' else doc['amends'] if amended else doc['title']
        place = f'بند {heading}' if key in ITEM else f'خدمة {section}' if key == 'guide-services' else heading
        cite = '، '.join(x for x in (law, place) if x)
        if amended or key == 'errata-2026':
            cite += f" ({doc['title']})"
        parts = split(group)
        for i, part in enumerate(parts, 1):
            above = [title, section if section != heading else None]
            chunks.append({
                'id': f'{key}#{number}' + (f'.{i}' if len(parts) > 1 else ''), 'unit': f'{key}#{number}',
                'doc': doc['file'], 'type': doc['type'], 'rank': int(doc['rank']),
                'cite': cite.translate(DIGITS), 'law': law, 'heading': heading,
                'pages': sorted({p for _, ps in part for p in ps}),
                'issued': doc['issued'] or None, 'published': doc['published'] or None, 'effective': doc['effective'] or None,
                'context': ' > '.join(x for x in above + [cite.translate(DIGITS)] if x and x != cite),
                'text': '\n\n'.join(b for b, _ in part)})
    return chunks, left


def plain(text):
    """One spelling for text of the errata and of the laws: no marks, no difference between ى and ي."""
    text = re.sub(r'[\u064b-\u0652"]', '', text).replace('ى', 'ي').replace('%', '٪')
    return ' '.join(re.sub(r'\s*([-/])\s*', r' \1 ', text).split())


def apply_errata(chunks):
    """Correct the published text. Each edit must match the errata itself, and every errata row must be used."""
    tables = {c['id']: [plain(x) for x in c['text'].split('الصواب:')] for c in chunks if c['type'] == 'errata'}
    edits = rows('errata.csv')
    for e in edits:
        wrong, right = tables[e['source']]
        assert plain(e['old']) in wrong and plain(e['new']) in right, f"not what the errata says: {e['old']} -> {e['new']}"
        hits = [c for c in chunks if c['unit'] == e['unit'] and e['old'] in c[e['field']]]
        assert e['field'] == 'heading' or len(hits) == 1 and hits[0]['text'].count(e['old']) == 1, f"must match once: {e['old']}"
        assert hits, f"not found: {e['old']}"
        for c in hits:
            c.setdefault('original', {}).setdefault(e['field'], c[e['field']])
            c['corrected_by'] = e['source']
            c[e['field']] = c[e['field']].replace(e['old'], e['new'])
            if e['field'] == 'heading':
                for field in ('cite', 'context'):
                    c[field] = c[field].replace(e['old'].translate(DIGITS), e['new'].translate(DIGITS))
    assert {e['source'] for e in edits} == set(tables), 'an errata row was not applied'
    return len(edits)


def words(text):
    return Counter(re.findall(r'[^\W_]+', text))


def check_words(doc, text, chunks, left):
    """Everything in the body of the document is in exactly one chunk, or was left out on purpose."""
    body = re.sub(r'(?m)^#+ .*$|<!-- page \d+ -->', ' ', text).replace('<br>', ' ')
    if doc['key'] == 'errata-2026':
        body = ' '.join(l for l in body.split('\n') if l.startswith('|') and 'الخطأ |' not in l and ':---' not in l)
    got = '\n'.join(c['text'] for c in chunks)
    got = re.sub(r'(?m)^(?:الخطأ|الصواب): ', '', got)
    if doc['key'] == 'guide-services':  # section names were added to the text
        names = {l[4:] + ':' for l in text.split('\n') if l.startswith('### ')}
        got = '\n'.join(l for l in got.replace(' ' * 2, ' ').split('\n') if l.strip() not in names)
    a, b = words(body), words(got) + words(' '.join(left))
    assert a == b, f"{doc['key']}: lost {a - b}, added {b - a}"


def check_quotes(chunks):
    squash = lambda s: re.sub(r'\s+', ' ', s)
    questions = {q['id']: q for q in map(json.loads, (ROOT / 'eval/questions.jsonl').read_text(encoding='utf-8').splitlines())}
    n = 0
    for q in questions.values():
        for s in q['sources'] if isinstance(q['sources'], list) else []:
            hits = [c for c in chunks if c['doc'] == s['doc'] and s['page'] in c['pages'] and squash(s['quote']) in squash(c.get('original', {}).get('text', c['text']))]
            assert hits, f"{q['id']}: quote is not inside one chunk: {s['quote']}"
            n += 1
    return n


if __name__ == '__main__':
    every, dropped = [], 0
    for doc in rows('documents.csv'):
        text = next(MD.glob(f"*/{doc['file']}.md")).read_text(encoding='utf-8')
        chunks, left = build(doc, text)
        check_words(doc, text, chunks, left)
        dropped += count(' '.join(left))
        print(f"{doc['key']:22}{len(chunks):4} chunks, left out {count(' '.join(left))} words")
        every += chunks
    corrections = apply_errata(every)
    quotes = check_quotes(every)
    OUT.write_text('\n'.join(json.dumps(c, ensure_ascii=False) for c in every) + '\n', encoding='utf-8', newline='\n')
    sizes = sorted(count(c['text']) for c in every)
    print(f'{len(every)} chunks, words: median {statistics.median(sizes)}, max {sizes[-1]}, under 15: {sum(s < 15 for s in sizes)}')
    print(f'{dropped} words left out, {quotes} evaluation quotes found, {corrections} official corrections applied')
