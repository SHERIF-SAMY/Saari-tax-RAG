"""Compare the two Nuqta readings page by page and list the pages that need another look.

python scripts/ocr_compare.py [category or part of a file name]

Writes data/ocr/compare.csv. Numbers are compared as a multiset, words in order, and repeated text is flagged.
"""
import csv, re, sys
from difflib import SequenceMatcher
from itertools import groupby
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ocr_benchmark"))
from common import base, numbers

sys.stdout.reconfigure(encoding="utf-8")
OCR = ROOT / "data" / "ocr"


def words(t): return re.findall(r"[^\W\d_]+", base(t).replace("image here", ""))
def repeats(t): return max((len(list(g)) for _, g in groupby(base(t).split())), default=0) >= 10


def main(match=""):
    rows = []
    for r in csv.DictReader(open(ROOT / "data" / "ocr_pages.csv", encoding="utf-8")):
        a, b = (OCR / f"nuqta-{s}" / Path(r["file"]).stem / f"{int(r['page']):03}.txt" for s in ("0.8b", "4b"))
        if not (match == r["category"] or match in r["file"]) or not (a.exists() and b.exists()): continue
        a, b = a.read_text(encoding="utf-8"), b.read_text(encoding="utf-8")
        na, nb, wa, wb = numbers(a), numbers(b), words(a), words(b)
        diff = [(" ".join(wa[i:j]), " ".join(wb[k:l])) for op, i, j, k, l in SequenceMatcher(None, wa, wb, False).get_opcodes() if op != "equal"]
        rows.append(dict(file=r["file"], page=r["page"], numbers=max(sum(na.values()), sum(nb.values())),
                         only_small=" ".join((na - nb).elements()), only_large=" ".join((nb - na).elements()),
                         words=max(len(wa), len(wb)), word_diffs=len(diff), word_pairs=" | ".join(f"{x or '-'} > {y or '-'}" for x, y in diff),
                         repeated=" ".join(n for n, t in (("0.8b", a), ("4b", b)) if repeats(t)), table="yes" if "<t" in a + b else ""))
    if not rows: sys.exit("no pages read by both models")
    with open(OCR / "compare.csv", "w", newline="", encoding="utf-8-sig") as h:
        w = csv.DictWriter(h, rows[0].keys()); w.writeheader(); w.writerows(rows)
    num = [r for r in rows if r["only_small"] or r["only_large"]]
    print(len(rows), "pages |", len(num), "with different numbers |", sum(r["word_diffs"] > 0 for r in rows), "with different words |", sum(bool(r["repeated"]) for r in rows), "with repeated text")


if __name__ == "__main__": main(*sys.argv[1:2])
