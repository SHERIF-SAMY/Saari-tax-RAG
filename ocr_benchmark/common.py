import csv, os, re, unicodedata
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
