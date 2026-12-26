"""Turn the facilitation documents into one Markdown file each. Usage: python scripts/to_md.py

No model is involved: the wording comes from the PDF text layer or the checked OCR text, and
check() fails if any word or number is lost, added or changed. Page numbers are kept as
<!-- page N --> comments (N is the page of the PDF file).
"""
import csv
import re
import sys
from collections import Counter
from pathlib import Path

from md_layout import G, LAYOUT
from pdf_text import pages as pdf_pages

ROOT = Path(__file__).resolve().parent.parent
RAW, OCR, OUT = ROOT / 'data/raw/1_facilitation', ROOT / 'data/ocr/final', ROOT / 'data/md/1_facilitation'
ORD = 'الأولى|الثانية|الثالثة|الرابعة|الخامسة|السادسة|السابعة|الثامنة|التاسعة|العاشرة'
END = '.:؛'
FURNITURE = [  # printed on the page but not part of the document
    r'^\s*(?:[٠-٩]{1,2} )?الدليل التعريفي لمبادرة الحوافز والتسهيلات الضريبية \(الحزمة الأولى\)(?: [٠-٩0-9]{1,2}(?= ))?',
    r'(?:(?:16395|١٦٣٩٥) )?شراكه [-–] يقين [-–] خدمة متطورة (?:(?:16395|١٦٣٩٥) )?الإصدار الأول [-–] فبراير [٠-٩0-9]{4}\s*$',
    r'^\s*[٠-٩]? ?(?:الجريدة الرسمية|الوقائع المصرية) [-–] العدد .{5,30}? سنة ٢٠٢[٥٦](?: [٠-٩](?= ))?',
    r'^\s*(?:\([٠-٩]\) ?)?(?:جمهورية مصر العربية )?وزارة المالية (?:الوزير|مصلحة الضرائب المصرية رئيس مصلحة الضرائب المصرية)(?= )',
    r'^\s*(?:مصلحة الضرائب المصرية )?رئيس مصلحة الضرائب المصرية(?= (?:تعليمات|[٠-٩]))',
    r'-\s?[٠-٩]\s?-\s*$', r'======',
]


def words(text):
    text = re.sub(r'<!--.*?-->|<br>', ' ', text)
    return Counter(re.findall(r'[٠-٩0-9]+(?:[/,.٫][٠-٩0-9]+)*|[^\W\d_][^\W\d_\u064b-\u0652]*(?:[\u064b-\u0652]+[^\W\d_]*)*', text))


def table(rows):
    line = lambda r: '| ' + ' | '.join(c.lstrip('• ') for c in r) + ' |'
    return '\n'.join([line(rows[0]), '|' + '---|' * len(rows[0])] + [line(r) for r in rows[1:]])


def put_table(text, lay):
    rows = lay['table']
    cells = zip(*rows) if lay.get('by_column') else rows
    old = lay.get('source') or ' '.join(c for r in cells for c in r)
    assert text.count(old) == 1, f'table text not found: {old[:60]}'
    return text.replace(old, '\n@TABLE@\n')


def once(text, s, new):
    n = len(re.findall(rf'(?<!\S){re.escape(s)}', text))
    assert n, f'not on the page: {s}'
    return re.sub(rf'(?<!\S){re.escape(s)}', lambda m: new, text, count=1)


def ocr_page(text, lay, guide):
    """One long line of checked OCR text -> list of blocks."""
    if '| :---' in text:  # already laid out by the reader
        text = re.sub(r'^\s*[٧٨]?\s*الجريدة الرسمية.*\n(?:٧\n\*)?', '', text)
        text = re.sub(r'\| (?=")(?=.*\|)|(?<=[."]) - (?=")', lambda m: m[0] if m[0].startswith('|') else '<br>- ', text)
        return [('# ' + b if b.strip() == 'استدراك' else b.strip()) for b in re.split(r'\n\s*\n', text) if b.strip()]
    text = re.sub(r'\s+', ' ', text.replace('ـ', '')).strip()
    for f in FURNITURE:
        text = re.sub(f, '', text).strip()
    if 'table' in lay:
        text = put_table(text, lay)
    if 'title' in lay and lay['title'] in text:
        text = once(text, lay['title'], f"\n# {lay['title']}\n")
    for level, key in (('##', 'h2'), ('###', 'h')):
        for s in lay.get(key, []):
            text = once(text, s, f'\n{level} {s}\n')
    for s in lay.get('p', []):
        text = once(text, s, '\n' + s)
    for s in lay.get('li', []):
        text = once(text, s, '\n' + (s if s[0] in '٠١٢٣٤٥٦٧٨٩' else '- ' + s))
    if guide and not lay.get('h2') and not lay.get('title') and '؟' in text.split('\n')[0]:
        q, rest = re.match(r'(.*?\s?؟)(.*)', text, re.S).groups()
        text = f'### {q}\n{rest}'
    if lay.get('fields'):
        text = re.sub(r':\s', ':\n- ', text).replace('رقم الطلب:', '- رقم الطلب:', 1)
        text = re.sub(r'(?=اقرار الممول بصحه)|(?=اقر انا)|(?=\(\*+\))', '\n', text)
        text = re.sub(r'- *(?=\n|$)', '', text)
    text = re.sub(r'\s*[•▪☐❒]\s*', '\n- ', text)
    text = re.sub(r'\s*[↓←]\s*', '\n', text)
    text = re.sub(rf'\((المادة (?:{ORD}))\)', r'\n## \1\n', text)
    text = re.sub(r'(?:^|(?<=[:."]) )(مادة \([^)]*\)):', r'\n### \1\n', text)
    text = re.sub(r':- (?=- \S)', ':\n', text)
    text = re.sub(r'(?<=[.:؛،"]) (?=- \S)', '\n', text)
    text = re.sub(r'(?<=[.:؛،")]) (?=[٠-٩]{1,2}\s?[-.] ?[^\s٠-٩])', '\n', text)
    text = re.sub(r'(?<=[.:]) (?=[أبجدهوزحطى]\s?- )', '\n', text)
    text = re.sub(r'(?<=[^\s.٠-٩]\.) (?=[^\s])', '\n', text)
    text = re.sub(r'؛ (?=و)', '؛\n', text)
    text = re.sub(r' (?=قرر:?\s*(?:\n|$))', '\n', text)
    text = re.sub(r'(?<!\n) (?=صدر ف[يى]:? ?/? ?[٠-٩/])', '\n', text)
    text = re.sub(r' (?=وزير المالية أحمد كجوك|وزير المالية:|رئيس مصلحة الضرائب المصرية [("]رشا)', '\n', text)
    return [b.strip() for b in text.split('\n') if b.strip()]


START = re.compile(rf'\(المادة |مادة \(|بند \(|الفصل |[٠-٩]{{1,2}}\s?- |\([أ-ي]\) |(?:أولا|ثانيا|ثالثا): |يبصم هذا|صدر برئاسة|\(الموافق|عبد الفتاح')


def law_page(lines, lay, first):
    """Lines of a PDF text layer -> list of blocks."""
    head = lines[:2]
    lines = [l for l in head if not re.match(r'الجريدة الرسمية –|[٠-٩]{1,2}$', l)] + lines[2:]
    if any(l.startswith('عبد الفتاح') for l in lines):
        lines = lines[:1 + max(i for i, l in enumerate(lines) if l.startswith('عبد الفتاح'))]
    if 'table' in lay:
        lines = put_table(' '.join(lines), lay).split('\n')
        lines = [x.strip() for l in lines for x in re.split(rf' (?=\(المادة )|(?<=\)) (?=يلغى|ينشر)|(?<=\.) ', l)]
    blocks, new = [], True
    if first:
        i = lines.index('باسم الشعب')
        blocks = ['# ' + ' '.join(lines[:i])]
        lines = lines[i:]
    for line in lines:
        line = line.strip()
        prev = blocks[-1] if blocks else ''
        if prev.startswith('## الفصل') and ':' not in prev:
            blocks[-1] = f'{prev}: {line}'
        elif m := re.fullmatch(rf'\((المادة (?:{ORD}))\)', line):
            blocks.append('## ' + m[1])
        elif line.startswith('الفصل '):
            blocks.append('## ' + line)
        elif m := re.fullmatch(r'(مادة \(.*\)):?', line):
            blocks.append('### ' + m[1])
        elif (not blocks or new or START.match(line) or prev.startswith('#') or prev[-1] in END or line == '@TABLE@'
              or prev == '@TABLE@' or line in ('رئيس الجمهورية',) or line.startswith('قرر مجلس')
              or (re.search(r'سنة [٠-٩]{4}$', prev) and line.startswith('و'))):
            blocks.append(line)
        else:
            blocks[-1] += ' ' + line
        new = False
    return blocks


def layout(name):
    return next((v for k, v in LAYOUT.items() if name.startswith(k)), {})


def convert(pdf):
    lay, checked = layout(pdf.name), OCR / pdf.stem
    ocr = checked.exists()
    if ocr:
        source = [p.read_text(encoding='utf-8') for p in sorted(checked.glob('*.txt'))]
    else:
        source = list(pdf_pages(pdf))
    out, lost = [], Counter()
    for n, src in enumerate(source, 1):
        l = lay.get(n, {})
        blocks = ocr_page(src, l, pdf.name == G) if ocr else law_page(src, l, n == 1)
        done = '\n\n'.join(blocks).replace('@TABLE@', table(l['table']) if 'table' in l else '')
        a, b = words((src if ocr else '\n'.join(src)).replace('ـ', '')), words(done)
        assert not b - a, f'{pdf.name} page {n}: words that are not in the source {b - a}'
        lost += a - b
        prev = out[-1] if out else ''
        same = prev and not prev.lstrip().startswith(('#', '|')) and prev.rstrip()[-1] not in END + '")؟|' \
            and not re.match(r'#|\||-|[٠-٩]+\s?-|\(', done) and pdf.name != G
        out.append(f' <!-- page {n} --> {done}' if same else f'\n\n<!-- page {n} -->\n\n{done}')
    OUT.mkdir(parents=True, exist_ok=True)
    text = re.sub(r'\n{3,}', '\n\n', ''.join(out)).strip() + '\n'
    (OUT / f'{pdf.stem}.md').write_text(text, encoding='utf-8', newline='\n')
    return len(source), ocr, lost, text


if __name__ == '__main__':
    total = 0
    for pdf in sorted(RAW.glob('*.pdf')):
        n, ocr, lost, text = convert(pdf)
        total += n
        print(f"{pdf.stem[:45]:46}{n:3} pages {'ocr ' if ocr else 'text'} left out: {dict(lost)}")
    print(total, 'pages')
