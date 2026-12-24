"""List every core page that has no usable text layer. Usage: python scripts/ocr_pages.py

Writes data/ocr_pages.csv, facilitation laws first. The text test is the same one as in inventory.py.
"""
import csv, re, subprocess, unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pymupdf

DATA = Path(__file__).resolve().parent.parent / "data"
COMMON = set("من في فى على علي أو التي التى هذا القانون الضريبة المادة مادة إلى عن أن رقم لسنة أى كل ما لا".split())


def has_text(t):
    t = unicodedata.normalize("NFKC", t).replace("\u0640", "")
    t = re.sub(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069]", "", t)
    w = re.findall(r"[\u0621-\u064A]{2,}", t)
    return len(w) >= 25 and sum(x in COMMON for x in w) / len(w) >= .07


def scan(p):
    raw = subprocess.run(["pdftotext", "-enc", "UTF-8", str(p), "-"], capture_output=True).stdout.decode("utf-8", "replace").split("\f")
    n = len(pymupdf.open(p)); raw += [""] * n
    return [(p.parent.name, p.name, i + 1) for i in range(n) if not has_text(raw[i])]


if __name__ == "__main__":
    files = [f for c in ("1_facilitation", "2_base_laws", "3_amendments") for f in sorted((DATA / "raw" / c).glob("*.pdf"))]
    with ThreadPoolExecutor(4) as ex: rows = [r for x in ex.map(scan, files) for r in x]
    with open(DATA / "ocr_pages.csv", "w", newline="", encoding="utf-8") as h:
        w = csv.writer(h, lineterminator="\n"); w.writerow(("category", "file", "page")); w.writerows(rows)
    print(len(rows), "pages need OCR")
