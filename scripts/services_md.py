"""Turn the needed sections of the tax services guide into Markdown. Usage: python scripts/services_md.py

The guide has 257 pages; only the sections in PAGES are used. Section 13 (settling disputes) is left
out on purpose: it follows law 160/2024, which ran out on 30 June 2025. Diagram pages repeat the text.
The wording comes from the PDF text layer. The run fails if any letter or digit changes.
"""
import re
from pathlib import Path

from pdf_text import pages

ROOT = Path(__file__).resolve().parent.parent
NAME = 'guide.of_.the_.egyptian.tax_.authority.services.second_edition'
PDF, OUT = ROOT / f'data/raw/4_optional/{NAME}.pdf', ROOT / f'data/md/4_optional/{NAME}.md'
PAGES = {  # section title -> pages of the PDF file
    'خدمات التسجيل': range(11, 35),
    'خدمات الإقرارات': range(37, 43),
    'خدمة العملاء': range(153, 161),
    'خدمات البحوث الضريبية: الاستفسارات المتعلقة بالبحوث الفنية': range(167, 170),
    'خدمات التصرفات العقارية': range(222, 226),
    'الحوافز والتيسيرات الضريبية بالقانون رقم 6 لسنة 2025': range(247, 253),
}
HEADINGS = ['وصف الخدمة', 'فئات المتعاملين المستهدفة', 'رسوم الخدمة', 'المستندات المطلوبة', 'قنوات تقديم الخدمة',
            'إجراءات وخطوات تقديم طلب الخدمة', 'الشروط والأحكام', 'التوقيت المتوقع لتقديم الخدمة',
            'أدلة صادرة بخصوص تقديم الخدمة', 'ملاحظات']
HEADINGS += ['تابع ' + h for h in HEADINGS]
SPACED = HEADINGS + [  # words that the PDF text layer runs together
    'الدليل التعريفي لمبادرة الحوافز والتسهيلات الضريبية', 'الحزمة الأولي من التسهيلات الضريبية', 'من المعلومات عن',
    'طلب المحاسبة الضريبية وفقا لنظام المحاسبة المبسط', 'للمشروعات التي لا يتجاوز حجم أعمالها السنوي',
    'الحوافز والتيسيرات الضريبية بالقانون رقم', 'بالنسبة لشركات الأشخاص', 'بالنسبة لشركات الأموال',
    'بالنسبة للشخص الطبيعي', 'تعديل بيانات التسجيل', 'إصدار بطاقة ضريبية', 'البطاقة الضريبية', 'عشرين مليون جنيه',
    'شهادة التسجيل', 'نشاط التسجيل', 'توقيع مصدره', 'استخراج بدل', 'تفويض مصدق', 'لا توجد رسوم', 'صفة مصدر']
ORDER = {14: (6, [8, 10, 9, 6, 12, 11, 7]), 24: (6, [9, 6, 7, 8])}  # lines the PDF stores out of reading order: first line, then the right order
FOOTER = re.compile(r'\d{1,3}(?: رجوع ل.*)?|رجوع ل.*')


def letters(text):
    return sorted(re.sub(r'\s', '', text))


def fix(line):
    """Undo swapped brackets and missing spaces."""
    line = line.translate(str.maketrans('()', ')('))
    for s in sorted(SPACED, key=len, reverse=True):
        line = line.replace(s.replace(' ', ''), s)
    return tidy(line)


def tidy(text):
    text = re.sub(r'\(\s*', ' (', re.sub(r'\s*\)', ') ', text))
    return re.sub(r' +([.،:)]|$)', r'\1', re.sub(r'\s+', ' ', text)).strip()


def convert(lines, number):
    if number in ORDER:
        start, order = ORDER[number]
        lines = lines[:start] + [lines[i] for i in order] + lines[start + len(order):]
    out, used = [], []
    for raw in lines:
        if FOOTER.fullmatch(raw):
            continue
        used.append(raw)
        line = fix(raw)
        if line in HEADINGS:
            out.append('### ' + line)
        elif re.match(r'\d{1,2}/\d{1,2}(?:/\d{1,2})? (?=[^\W\d])', line) and len(out) < 2:
            out.append('## ' + line)
        elif out and out[-1].startswith('## ') and not re.match(r'\(', line):
            out[-1] += ' ' + line  # a title on two lines
        elif out and not out[-1].startswith('#') and out[-1][-1] not in '.:؛' and not re.match(r'-|\d{1,2}[-.] |الطلب (?:غير )?مستوفي', line):
            out[-1] += ' ' + line
        else:
            out.append(line)
    out = [b for block in out for b in re.sub(r'(?<=\.) - (?=\S)', '\n- ', tidy(block)).split('\n')]  # two list items on one line
    assert letters(''.join(used).translate(str.maketrans('()', ')('))) == letters(re.sub(r'(?m)^#+ ', '', '\n'.join(out))), out[:3]
    empty = {b for b, after in zip(out, out[1:] + ['#']) if b.startswith('### ') and after.startswith('#')}
    assert empty <= {'### أدلة صادرة بخصوص تقديم الخدمة', '### ملاحظات'}, f'page {number}: text under the wrong heading? {empty}'
    return '\n\n'.join(b for b in out if b not in empty)


if __name__ == '__main__':
    source = list(pages(PDF))
    parts = ['# دليل خدمات مصلحة الضرائب المصرية (الإصدار الثاني)']
    for title, numbers in PAGES.items():
        parts.append('# ' + title)
        parts += [f'<!-- page {n} -->\n\n{convert(source[n - 1], n)}' for n in numbers]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text('\n\n'.join(parts) + '\n', encoding='utf-8', newline='\n')
    print(sum(len(r) for r in PAGES.values()), 'pages ->', OUT.relative_to(ROOT))
