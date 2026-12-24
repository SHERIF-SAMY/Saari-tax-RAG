import csv, os, re, unicodedata
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
WORK = HERE / "work"            # images and raw outputs, not committed
TRUTH = HERE / "truth"
PAGES = list(csv.DictReader(open(HERE / "pages.csv", encoding="utf-8")))
DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def clean(text):
    """Presentation forms to plain letters, without direction marks or tatweel."""
    text = unicodedata.normalize("NFKC", text)
    return re.sub(r"[\u0640\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]", "", text)


def base(t):
    t = re.sub(r"<[^>]+>", " ", clean(t)).translate(DIGITS)
    t = re.sub(r"[\u0610-\u061a\u064b-\u065f\u0670]", "", t)
    return t.translate(str.maketrans("ىیک", "ييك"))


def letters(t): return re.sub(r"[^\w]|_", "", base(t))
def numbers(t):
    """All numbers on a page. 666,000 and 666000 are the same number, 2,5 stays a decimal."""
    out = Counter()
    for n in re.findall(r"\d+(?:[.,٫٬]\d+)*", base(t)):
        n = re.sub(r"[.,٫٬](?=\d{3}(?!\d))", "", n)
        out[re.sub(r"[,٫٬]", ".", n)] += 1
    return out
