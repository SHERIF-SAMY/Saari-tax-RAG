"""Check an answer from the model, and do its arithmetic. 

The model returns JSON: action, answer, calculations [{expression}], missing. In the answer, [2.3] points to sentence 3
of source 2, and [2.0] to our own facts about its deadlines: the model never copies the law, the code fetches the sentence. {calc1} stands for the result of
calculation 1: the model never writes a result. Any other number must come from the user or from a cited source.
Code can prove that a sentence exists and that a sum is right. It cannot prove that the sentence supports the answer:
that is measured on the evaluation set.
"""
import ast
import operator
import re

from saari.text import DIGITS, numbers, said, written

ACTIONS = ('answer', 'partial', 'clarify', 'decline')
OPERATIONS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}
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
