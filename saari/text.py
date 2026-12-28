"""Arabic text: one spelling for letters and digits, light stemming, and the numbers in a sentence."""
import re
import unicodedata
from datetime import datetime, timezone

DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789')
LETTERS = str.maketrans('أإآٱىةؤئ٠١٢٣٤٥٦٧٨٩', 'اااايهوي0123456789')
PREFIXES = ('وال', 'بال', 'كال', 'فال', 'لل', 'ال', 'و')
SUFFIXES = ('ها', 'ان', 'ات', 'ون', 'ين', 'يه', 'ه', 'ي')
SCALES = {'ألف': 1e3, 'الف': 1e3, 'آلاف': 1e3, 'thousand': 1e3, 'k': 1e3, 'مليون': 1e6, 'ملايين': 1e6, 'million': 1e6, 'm': 1e6,
          'مليار': 1e9, 'مليارات': 1e9, 'billion': 1e9}

# The laws often write a number as a word: ستين يوما, عشرين مليون جنيه, ثلاثة أشهر.
WORDS = {}
for value, names in {1: 'واحد واحدة', 2: 'اثنين اثنان اثنتين اتنين', 3: 'ثلاث ثلاثة تلات', 4: 'أربع أربعة', 5: 'خمس خمسة', 6: 'ست ستة',
                     7: 'سبع سبعة', 8: 'ثمان ثماني ثمانية', 9: 'تسع تسعة', 10: 'عشر عشرة', 20: 'عشرين عشرون', 30: 'ثلاثين ثلاثون',
                     40: 'أربعين أربعون', 50: 'خمسين خمسون', 60: 'ستين ستون', 70: 'سبعين سبعون', 80: 'ثمانين ثمانون',
                     90: 'تسعين تسعون', 100: 'مائة مئة', 200: 'مائتين مائتي مائتان', 300: 'ثلاثمائة', 400: 'أربعمائة', 500: 'خمسمائة',
                     600: 'ستمائة', 700: 'سبعمائة', 800: 'ثمانمائة', 900: 'تسعمائة', 2000: 'ألفين ألفي ألفان ألفا', 2000000: 'مليونين مليوني مليونان مليونا', 0.5: 'نصف', 0.25: 'ربع'}.items():
    WORDS.update({name.translate(LETTERS): value for name in names.split()})


def raw(text):
    return re.findall(r'\w+', text.lower())


def normal(text):
    """One spelling for each word: no vowel marks, one alef, one ya, Western digits."""
    text = ''.join(ch for ch in unicodedata.normalize('NFKC', text) if not unicodedata.combining(ch))
    text = re.sub(r'(?<=\d)[,٬،](?=\d{3})', '', text.translate(LETTERS))
    return re.findall(r'\w+', text.lower())


def stem(word):
    """Light stemming: drop one prefix and the endings, and keep at least three letters (two after a prefix)."""
    if not re.fullmatch(r'[\u0621-\u064a]+', word):
        return word
    for p in PREFIXES:
        if word.startswith(p) and len(word) - len(p) >= (3 if p == 'و' else 2):
            word = word[len(p):]
            break
    for s in SUFFIXES:
        if word.endswith(s) and len(word) - len(s) >= 3:
            word = word[:-len(s)]
    return word


def stemmed(text):
    return [stem(w) for w in normal(text)]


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
    out, before = [], None  # before: the number that the last word gave
    for word in text.split():
        core = re.sub(r'^\W+|\W+$', '', word).translate(LETTERS)
        joined = core.startswith('و') and core[1:] in WORDS
        value = WORDS.get(core[1:] if joined else core)
        if value is None:
            out.append(word)
        elif joined and out and re.fullmatch(r'\d', out[-1]) and value >= 20:
            out[-1] = f'{float(out[-1]) + value:.10g}'
        elif joined and value >= 1 and before and before > value and before % 10 ** len(f'{value:.10g}') == 0:  # ألفان وخمسمائة: 2500
            out[-1] = value = f'{before + value:.10g}'
            value = float(value)
        else:
            out.append(f'{value:.10g}')
        before = value
    return ' '.join(out)


def said(text):
    return numbers(text) | numbers(spelled(text))


def written(text):
    """The numbers that an answer states. A small number written as a word, as in ثلاثة شروط, is not checked."""
    return ({n for n in numbers(text, parts=False)} | {n for n in numbers(spelled(text), parts=False) if n >= 1000}) - set(SCALES.values())


def now():
    return datetime.now(timezone.utc)
