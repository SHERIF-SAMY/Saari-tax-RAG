"""Check an answer from the model, and do its arithmetic. Usage: python scripts/verify.py  (runs the tests)

The model returns JSON: action, answer, calculations [{expression}], missing. In the answer, [2.3] points to sentence 3
of source 2, and [2.0] to our own facts about its deadlines: the model never copies the law, the code fetches the sentence. {calc1} stands for the result of
calculation 1: the model never writes a result. Any other number must come from the user or from a cited source.
Code can prove that a sentence exists and that a sum is right. It cannot prove that the sentence supports the answer:
that is measured on the evaluation set.
"""
import ast
import operator
import re

from bm25 import DIGITS, LETTERS

ACTIONS = ('answer', 'partial', 'clarify', 'decline')
OPERATIONS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}
SCALES = {'ألف': 1e3, 'الف': 1e3, 'آلاف': 1e3, 'thousand': 1e3, 'k': 1e3, 'مليون': 1e6, 'ملايين': 1e6, 'million': 1e6, 'm': 1e6,
          'مليار': 1e9, 'مليارات': 1e9, 'billion': 1e9}


# The laws often write a number as a word: ستين يوما, عشرين مليون جنيه, ثلاثة أشهر.
WORDS = {}
for value, names in {1: 'واحد واحدة', 2: 'اثنين اثنان اثنتين اتنين', 3: 'ثلاث ثلاثة تلات', 4: 'أربع أربعة', 5: 'خمس خمسة', 6: 'ست ستة',
                     7: 'سبع سبعة', 8: 'ثمان ثماني ثمانية', 9: 'تسع تسعة', 10: 'عشر عشرة', 20: 'عشرين عشرون', 30: 'ثلاثين ثلاثون',
                     40: 'أربعين أربعون', 50: 'خمسين خمسون', 60: 'ستين ستون', 70: 'سبعين سبعون', 80: 'ثمانين ثمانون',
                     90: 'تسعين تسعون', 100: 'مائة مئة', 200: 'مائتين مائتي', 300: 'ثلاثمائة', 400: 'أربعمائة', 500: 'خمسمائة',
                     600: 'ستمائة', 700: 'سبعمائة', 800: 'ثمانمائة', 900: 'تسعمائة', 2000: 'ألفين ألفي', 2000000: 'مليونين مليوني', 0.5: 'نصف', 0.25: 'ربع'}.items():
    WORDS.update({name.translate(LETTERS): value for name in names.split()})


class Rejected(Exception):
    pass


def numbers(text, parts=True):
    """Every amount in the text, also when it is written as 3 مليون or مليون و200 ألف.
    parts: 3 مليون counts as 3 too, because a law may be quoted either way."""
    text = re.sub(r'(?<=\d)[,٬](?=\d{3})', '', text.translate(DIGITS)).replace('٫', '.')
    text = re.sub(r'(?<=\d)[,،](?=\d)', '.', text)
    words = '|'.join(sorted(SCALES, key=len, reverse=True))
    scaled = [(m.start(), m.end(), float(m[1] or 1) * SCALES[m[2].lower()])
              for m in re.finditer(rf'(?:(\d+(?:\.\d+)?)\s*)?(?<![^\W\d])({words})\b', text, re.I)]
    rest = text
    if not parts:
        for start, end, _ in scaled:
            rest = rest[:start] + ' ' * (end - start) + rest[end:]
    found = {float(n) for n in re.findall(r'\d+(?:\.\d+)?', rest)} | {v for _, _, v in scaled}
    found |= {a + b for (_, end, a), (start, _, b) in zip(scaled, scaled[1:]) if text[end:start].strip() in ('و', 'and', '')}
    return found


def spelled(text):
    """Replace number words with digits: خمسة وعشرين مليون becomes 25 مليون. Used on sources and questions only."""
    out = []
    for word in text.split():
        core = re.sub(r'^\W+|\W+$', '', word).translate(LETTERS)
        joined = core.startswith('و') and core[1:] in WORDS
        value = WORDS.get(core[1:] if joined else core)
        if value is None:
            out.append(word)
        elif joined and out and re.fullmatch(r'\d', out[-1]) and value >= 20:
            out[-1] = f'{float(out[-1]) + value:.10g}'
        else:
            out.append(f'{value:.10g}')
    return ' '.join(out)


def said(text):
    return numbers(text) | numbers(spelled(text))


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


def written(text):
    """The numbers that an answer states. A small number written as a word, as in ثلاثة شروط, is not checked."""
    return ({n for n in numbers(text, parts=False)} | {n for n in numbers(spelled(text), parts=False) if n >= 1000}) - set(SCALES.values())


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
    for name, result in results.items():
        text = text.replace(f'{{{name}}}', f'{result:,.2f}'.rstrip('0').rstrip('.'))
    return {'action': action, 'answer': text, 'missing': reply.get('missing', ''),
            'calculations': [{**c, 'result': r} for c, r in zip(reply.get('calculations', []), results.values())],
            'citations': [{'n': n, 'unit': by_number[n]['unit'], 'cite': by_number[n]['cite'], 'doc': by_number[n]['doc'],
                           'pages': by_number[n]['pages'], 'facts': by_number[n]['facts'] if 0 in which else [],
                           'quotes': [by_number[n]['sentences'][i - 1] for i in sorted(which) if i]}
                          for n, which in sorted(cited.items())]}


if __name__ == '__main__':
    law = [{'n': 1, 'unit': 'a', 'cite': 'مادة 42', 'doc': 'x', 'pages': [2], 'facts': [], 'sentences': [
               'تفرض ضريبة بسعر ٢,٥٪ وبغير أى تخفيض على إجمالى قيمة التصرف', 'ويلتزم المتصرف بسداد الضريبة خلال ستين يوما']},
           {'n': 2, 'unit': 'b', 'cite': 'مادة 10', 'doc': 'y', 'pages': [1], 'facts': [], 'sentences': [
               'للمشروعات التى يبلغ حجم أعمالها خمسمائة ألف جنيه ويقل عن مليوني جنيه']}]
    asked = 'بعت شقة بـ 3 مليون جنيه'
    good = {'action': 'answer', 'answer': 'حوالي {calc1} جنيه [1.1]، خلال 60 يوم [1.2].', 'calculations': [{'expression': '3000000 * 2.5 / 100'}]}
    done = check(good, law, asked)
    assert done['answer'] == 'حوالي 75,000 جنيه [1]، خلال 60 يوم [1].' and done['calculations'][0]['result'] == 75000
    assert done['citations'][0]['quotes'] == law[0]['sentences'], 'the quote is our own text'
    assert check({**good, 'calculations': [{'expression': '3000000*0.025'}]}, law, asked)['answer'] == done['answer']
    assert check({'action': 'answer', 'answer': 'نعم [1.1, 2.1].'}, law, asked)['answer'] == 'نعم [1][2].'
    assert check({'action': 'answer', 'answer': 'من 500 ألف لـ 2 مليون، والشروط ثلاثة [٢.١].'}, law, asked)['citations'][0]['n'] == 2
    assert check({'action': 'decline', 'answer': 'مش موجود في المصادر.'}, law, asked)['citations'] == []
    assert 1200000 in numbers('ببيع بحوالي مليون و200 ألف') and 2500000 in numbers('about EGP 2.5 million')
    assert numbers('(٠,٢٥) فى الألف') >= {0.25} and 40000 in numbers('عليا 40 ألف جنيه')
    assert said('لا يجاوز عشرين مليون جنيه') >= {20, 20e6} and 25 in said('خمسة وعشرين يوما')
    assert 50e9 in numbers('عن ٥٠ مليار جنيه') and 10e9 in numbers('at least 10 billion')
    assert calculate('40000 + min(65000, 40000)') == 80000 and calculate('1200000 * 0.5%') == 6000
    late = [{**law[0], 'facts': ['DEADLINE CLOSED: from 2025-02-13 to 2025-08-12']}]
    assert check({'action': 'answer', 'answer': 'لا، قفل في 12/8/2025 [1.0].'}, late, asked)['citations'][0]['facts'] == late[0]['facts']
    wrong = {
        'invented source': {'answer': 'حوالي {calc1} جنيه [7.1].'},
        'invented sentence': {'answer': 'حوالي {calc1} جنيه [1.9].'},
        'fact that was not given': {'answer': 'حوالي {calc1} جنيه [1.0].'},
        'mark without a sentence': {'answer': 'حوالي {calc1} جنيه [1].'},
        'answer without a source': {'answer': 'حوالي {calc1} جنيه.'},
        'wrong rate in the words': {'answer': 'بنسبة 10%، حوالي {calc1} جنيه [1.1].'},
        'wrong number of days': {'answer': 'حوالي {calc1} جنيه خلال 90 يوم [1.2].'},
        'wrong amount in words': {'answer': 'حوالي {calc1} جنيه، يعني تسعين ألف [1.1].'},
        'number from a source that is not cited': {'answer': 'حوالي {calc1} جنيه لو أقل من 500 ألف [1.1].'},
        'rate from nowhere': {'calculations': [{'expression': '3000000 * 0.14'}]},
        'amount from nowhere': {'calculations': [{'expression': '4000000 * 0.025'}]},
        'code in a calculation': {'calculations': [{'expression': '__import__("os").getcwd()'}]},
        'result not shown': {'answer': 'عليك ضريبة [1.1].'},
    }
    for name, change in wrong.items():
        try:
            check({**good, **change}, law, asked)
        except Rejected:
            continue
        raise SystemExit(f'not caught: {name}')
    print(f'verify: tests passed, {len(wrong)} wrong answers caught')
