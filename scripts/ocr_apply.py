"""Build the checked text of the facilitation pages from data/ocr_fixes.csv.

python scripts/ocr_apply.py

Each page starts from one reading (base) and gets the listed replacements, all checked against the scan. An empty old
value means the reading needed no change. A replacement that does not match exactly once stops the script.
Writes data/ocr/final/FILE/PAGE.txt.
"""
import csv, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OCR = ROOT / "data" / "ocr"
PERSIAN = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "٠١٢٣٤٥٦٧٨٩")


def tidy(t):
    t = re.sub(r"</?u>|\*\*|^#+ |^\*+$", "", t.replace("<br>", " "), flags=re.M).translate(PERSIAN)
    return re.sub(r"\.{4,}", "...", t).strip() + "\n"


pages = {}
for r in csv.DictReader(open(ROOT / "data" / "ocr_fixes.csv", encoding="utf-8")):
    k = r["file"], int(r["page"])
    if k not in pages: pages[k] = r["base"], tidy((OCR / r["base"] / Path(r["file"]).stem / f"{k[1]:03}.txt").read_text(encoding="utf-8"))
    base, t = pages[k]
    if base != r["base"]: sys.exit(f"two bases for {k}")
    if not r["old"]: continue
    if t.count(r["old"]) != 1: sys.exit(f"{k}: found {t.count(r['old'])} times: {r['old']}")
    pages[k] = base, t.replace(r["old"], r["new"])
for (file, page), (_, t) in pages.items():
    dest = OCR / "final" / Path(file).stem / f"{page:03}.txt"
    dest.parent.mkdir(parents=True, exist_ok=True); dest.write_text(re.sub(r" {2,}", " ", t), encoding="utf-8", newline="\n")
print(len(pages), "pages written")
