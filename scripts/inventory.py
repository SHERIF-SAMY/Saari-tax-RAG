"""Classify every page as usable text or OCR-needed. Usage: python scripts/inventory.py data/raw
Uses pdftotext + NFKC because PyMuPDF reverses Arabic-Indic numbers (2.5% becomes 5.2%)."""
import csv, re, subprocess, sys, unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pymupdf
sys.stdout.reconfigure(encoding="utf-8")
COMMON = set("من في فى على علي أو التي التى هذا القانون الضريبة المادة مادة إلى عن أن رقم لسنة أى كل ما لا".split())

def scan(p):
    raw = subprocess.run(["pdftotext", "-enc", "UTF-8", str(p), "-"], capture_output=True).stdout.decode("utf-8", "replace")
    pages = raw.split("\f"); n = len(pymupdf.open(p)); good = words = 0; kept = []
    for t in pages[:n]:
        t = unicodedata.normalize("NFKC", t).replace("\u0640", "")
        t = re.sub(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069]", "", t)
        w = re.findall(r"[\u0621-\u064A]{2,}", t)
        if len(w) >= 25 and sum(x in COMMON for x in w) / len(w) >= .07: good += 1; words += len(w); kept.append(t)
    return dict(category=p.parent.name, file=p.name, pages=n, text_pages=good, ocr_pages=n - good, words=words,
                broken_chars=sum(t.count("\ufffd") for t in kept), mb=round(p.stat().st_size / 1e6, 2))

root = Path(sys.argv[1])
with ThreadPoolExecutor(4) as ex: rows = list(ex.map(scan, sorted(root.rglob("*.pdf"))))
with open(root.parent / "inventory.csv", "w", newline="", encoding="utf-8-sig") as h:
    w = csv.DictWriter(h, rows[0].keys()); w.writeheader(); w.writerows(rows)
for r in rows: print(r["category"][0], r["file"][:48], r["pages"], "text", r["text_pages"], "ocr", r["ocr_pages"], "w", r["words"], "broken", r["broken_chars"])
for c in sorted({r["category"] for r in rows}):
    x = [r for r in rows if r["category"] == c]; print(c, len(x), {k: sum(r[k] for r in x) for k in ("pages", "text_pages", "ocr_pages", "words")})
