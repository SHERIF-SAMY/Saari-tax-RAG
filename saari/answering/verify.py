"""Check an answer from the model, and do its arithmetic.

The model returns JSON: action, answer, calculations [{expression}], missing, suggestions. In the answer, [2.3] points to sentence 3
of source 2, and [2.0] to our own facts about its deadlines: the model never copies the law, the code fetches the sentence. {calc1} stands for the result of
calculation 1, always an amount of money: the model never writes a result. Any other number must come from the user or from a cited source.
Code can prove that a sentence exists and that a sum is right. It cannot prove that the sentence supports the answer:
that is measured on the evaluation set.
"""
import ast
import operator
import re

from saari.text import DIGITS, numbers, said, written

ACTIONS = ('answer', 'partial', 'clarify', 'decline')
OPERATIONS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}

# A right number with the wrong unit, or none, still misleads: "a rate of 75,000", "within 60 of the sale".
NUMBER = r'[\d٠-٩][\d٠-٩.,٫٬/-]*'
LEAD = r'(?:\s+(?:هي|هو|قدرها|قدره|تبلغ|حوالي|نحو|تقريبا|لا تتجاوز|لا تزيد عن|لا تزيد على|لا تقل عن|of|about|approximately|up to))*[\s(*]+'
RATE = rf'(?<!\w)(?:[وب]?(?:ال)?نسبة|[وب]?نسبته|[وب]?نسبتها|[وب]سعر|rate of)(?!\w){LEAD}'
PERCENT = r'[\s)*]*(?:[%٪]|ب?ف[يى] (?:المائة|المئة|المية|الألف)|بال(?:مائة|مئة|مية|ألف)|per ?cent|per (?:thousand|mille))'
MONEY = r'[\s)*]*(?:ال)?(?:جنيه|ج\.م|EGP|L\.?E|(?:Egyptian )?pounds?)'
PERIOD = rf'(?<!\w)(?:خلال|within){LEAD}{NUMBER}(?=[\s)*]*(?:$|[.,،؛;:](?!\d)|(?:من|بعد|على|اعتبار\w*|of|from|after)(?!\w)))'


# The profile of the user is not a source. A model sometimes writes it beside a real mark: [1.3, profile].
PROFILE = re.compile(r'\s*(?:the |saved |user )*profile\s*|\s*(?:ال)?ملف(?:ك|ه)?(?: (?:ال)?(?:شخصي|محفوظ|ضريبي))*\s*', re.I)


def without_profile(m):
    parts = [p for p in re.split('[,،;]', m[1]) if not PROFILE.fullmatch(p)]
    return f"[{','.join(parts)}]" if parts else ''


class Rejected(Exception):
    pass


def calculate(expression):
    """Numbers, + - * /, brackets, min and max. Anything else is refused, so this is safe on text from a model."""
    def value(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in OPERATIONS:
            return OPERATIONS[type(node.op)](value(node.left), value(node.right))
        if isinstance(node, ast.Call) and getattr(node.func, 'id', '') in ('min', 'max') and node.args and not node.keywords:
            return {'min': min, 'max': max}[node.func.id](*map(value, node.args))
        raise Rejected(f'not allowed in a calculation: {expression}')
    try:
        percent = re.sub(r'(\d+(?:\.\d+)?)\s*%', r'(\1/100)', expression)
        return value(ast.parse(percent, mode='eval').body)
    except (SyntaxError, ZeroDivisionError) as e:
        raise Rejected(f'the calculation does not work: {expression}') from e


def check_units(text):
    """text: the answer without its [2.3] marks, and with {calc1} still in place."""
    for m in re.finditer(r'\{calc\d+\}', text):
        if re.search(RATE + '$', text[:m.start()]) or not (re.match(MONEY, text[m.end():]) or re.search(r'(?:EGP|L\.?E\.?)[\s(*]*$', text[:m.start()])):
            raise Rejected(f'{m[0]} may only stand for an amount of money, followed by جنيه or EGP. '
                           'Write a rate, a period or a number that the source states directly in the text with its unit, such as 2.5% or 60 days')
    for m in re.finditer(RATE + rf'({NUMBER})', text):
        if not re.match(PERCENT, text[m.end():]) and not ('سعر' in m[0] and re.match(MONEY, text[m.end():])):
            raise Rejected(f'the rate "{m[0].strip()}" has no unit: write it as in the source, for example 2.5% or 0.5 في الألف')
    if m := re.search(PERIOD, text):
        raise Rejected(f'the period "{m[0].strip()}" has no unit: write days, months or years after the number')


def check_language(text):
    """One language in one answer. Short names in the other language, such as the title of a form, are fine."""
    if m := re.search(r'\w*[\u0370-\u052f\u3040-\u9fff\uac00-\ud7af]\w*', text):  # Greek, Cyrillic, East Asian
        raise Rejected(f'"{m[0]}" has letters of another alphabet')
    arabic, latin = len(re.findall('[\u0621-\u064a]', text)), len(re.findall('[A-Za-z]', text))
    if latin > arabic and (m := re.search(NUMBER + r'[%٪)]*\s*(?:ألف |مليون |مليار )?(?:جنيه|يوم|أيام|شهر|أشهر|شهور|سنة|سنوات|مليون|مليار)', text)):
        raise Rejected(f'"{m[0]}" is Arabic in an English answer: write EGP, days, months, million')
    if arabic > latin and (m := re.search(r"(?:[A-Za-z']+[ ,]+){5,}", text)):
        raise Rejected(f'"{m[0].strip()}" is English in an Arabic answer: write the whole answer in Arabic')


def next_questions(suggestions, known):
    """At most three. One with a number that nobody gave is dropped: it is not worth rejecting a good answer."""
    clean = dict.fromkeys(re.sub(r'\[[\d.,،; ]+\]', '', s).strip() for s in suggestions)
    return [s for s in clean if s and len(s) <= 200 and '{' not in s and not written(s) - known][:3]


def check(reply, sources, asked):
    """Return the finished answer, or raise Rejected with the reason. asked: everything that the user wrote."""
    action, text = reply.get('action'), reply.get('answer', '').strip()
    if action not in ACTIONS or not text:
        raise Rejected('action or answer is missing')
    by_number, cited = {s['n']: s for s in sources}, {}

    def mark(m):
        found = []
        for part in re.split(r'[,،;]', m[1].translate(DIGITS)):
            n, _, sentence = part.strip().partition('.')
            if not sentence:
                raise Rejected(f'[{m[1]}] names no sentence: write it as [source.sentence], for example [2.3]')
            source = by_number.get(int(n))
            if not source or not (1 <= int(sentence) <= len(source['sentences']) or int(sentence) == 0 and source.get('facts')):
                raise Rejected(f'sentence {part.strip()} was not given')
            cited.setdefault(int(n), set()).add(int(sentence))
            found.append(int(n))
        return ''.join(f'[{n}]' for n in dict.fromkeys(found))

    text = re.sub(r'\[([^\[\]]+)\]', without_profile, text)
    text = re.sub(r'\[([\d.,،; ]+)\]', mark, text)
    if action in ('answer', 'partial') and not cited:
        raise Rejected('an answer needs at least one mark such as [2.3]')

    # When nothing is answered, a number may come from any source that was given.
    used = [by_number[n] for n in cited] if action in ('answer', 'partial') else sources
    known = said(asked).union(*(said(' '.join([*s['sentences'], s['cite'], *s.get('facts', [])])) for s in used)) | {1, 12, 100, 1000}
    results = {}
    for i, c in enumerate(reply.get('calculations', []), 1):
        results[f'calc{i}'] = calculate(c['expression'])
        for n in map(float, re.findall(r'\d+(?:\.\d+)?', c['expression'])):  # 0.5% may be written 0.5/100 or 0.005
            if not any(abs(n * scale - k) < 1e-9 * max(1, k) for scale in (1, 100, 1000) for k in known):
                raise Rejected(f"{n:g} in {c['expression']} is not from the user or a cited source")
    if set(re.findall(r'\{(\w+)\}', text)) != set(results):
        raise Rejected('every calculation must appear in the answer once it is done, and nothing else in braces')
    prose = re.sub(r'\[\d+\]|\{\w+\}|(?m:^\s*\d+[.)-]\s)', ' ', text)  # without marks, results and list numbers
    if unknown := sorted(n for n in written(prose) if n not in known):
        raise Rejected(f"numbers in the answer that are not from the user or a cited source: {', '.join(f'{n:.10g}' for n in unknown)}")
    if m := re.search(r'\[(?!\d+\])[^\]]*\]', text):
        raise Rejected(f'{m[0]} is not a mark: only [source.sentence] may stand in square brackets')
    plain = re.sub(r'\s*\[\d+\]', '', text)
    check_units(plain)
    check_language(plain)
    for name, result in results.items():
        text = text.replace(f'{{{name}}}', f'{result:,.2f}'.rstrip('0').rstrip('.'))
    everything = known.union(*(said(' '.join([*s['sentences'], s['cite'], *s.get('facts', [])])) for s in sources))
    return {'action': action, 'answer': text, 'missing': reply.get('missing', ''),
            'suggestions': next_questions(reply.get('suggestions', []), everything) if action in ('answer', 'partial') else [],
            'calculations': [{**c, 'result': r} for c, r in zip(reply.get('calculations', []), results.values())],
            'citations': [{'n': n, 'unit': by_number[n]['unit'], 'cite': by_number[n]['cite'], 'doc': by_number[n]['doc'],
                           'pages': by_number[n]['pages'],
                           **{k: by_number[n].get(k) for k in ('effective', 'issued')}, 'deadlines': by_number[n].get('deadlines', []), 'facts': by_number[n]['facts'] if 0 in which else [],
                           'quotes': [by_number[n]['sentences'][i - 1] for i in sorted(which) if i]}
                          for n, which in sorted(cited.items())]}
