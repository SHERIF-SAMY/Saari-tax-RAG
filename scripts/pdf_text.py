"""Read the text layer of an Arabic PDF in reading order.

pdftotext keeps numbers and brackets in visual (left to right) order and breaks words around
diacritics. This puts them back in reading order, one list of lines per page.
"""
import re
import subprocess
import unicodedata

LRE, RLE, PDF = '\u202a', '\u202b', '\u202c'
MARKS = '\u064b-\u0652'
TOKEN = re.compile(r'[٠-٩0-9]+(?:[/,.][٠-٩0-9]+)*|[A-Za-z][A-Za-z.@/:_-]*|\s+|.')
DIGITS = str.maketrans('۰۱۲۳۴۵۶۷۸۹یک', '٠١٢٣٤٥٦٧٨٩يك')
WHOLE = ('كما', 'بناء', 'استثناء')  # words that end where a diacritic was lost
SWAP = str.maketrans('()[]', ')(][')


def rejoin(m):
    before = m.string[:m.start()].split()
    return ' ' if not before or before[-1] in WHOLE or before[-1][-1] in '،؛:.' else ''


def clean(line):
    line = re.sub(f'[{RLE}\u200e\u200f]', '', line)
    line = re.sub(rf'\s*{LRE}[^\w{PDF}()،؛:./٪-]*{PDF}\s*', rejoin, line)
    line = re.sub(rf'\s*[{MARKS}]+(?=[^\s{PDF}])', '', line)
    line = re.sub(rf'[{MARKS}ـ]', '', line)
    line = re.sub(rf'{LRE}([^{PDF}]*){PDF}',
                  lambda m: ' ' + ''.join(reversed(TOKEN.findall(m[1]))).strip() + ' ', line)
    line = re.sub(f'[{LRE}{RLE}{PDF}\u200e\u200f\ue000-\uf8ff]', '', line).translate(SWAP)
    line = re.sub(r'\s+', ' ', line)
    line = re.sub(r'،(?=\S)', '، ', line)
    line = re.sub(r'\s+([،؛:.)])', r'\1', line)
    return re.sub(r'\(\s+', '(', line).strip()


def pages(path):
    out = subprocess.run(['pdftotext', '-enc', 'UTF-8', str(path), '-'], capture_output=True, check=True)
    text = unicodedata.normalize('NFKC', out.stdout.decode('utf-8')).translate(DIGITS)
    for page in text.split('\f')[:-1]:
        lines = re.split(rf'\n|(?<={PDF}) (?={RLE})', page)
        yield [c for c in map(clean, lines) if c]
