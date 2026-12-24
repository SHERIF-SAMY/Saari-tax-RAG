"""Compare engine outputs with the ground truth. Usage: python ocr_benchmark/score.py

CER ignores spaces, punctuation and diacritics, and is skipped on table pages where cell order is ambiguous. Number scores compare every number on the page as a multiset:
recall drops when a number is lost or misread, precision drops when a number is invented or misread.
"""
import csv, json, re, statistics as st, sys
from collections import Counter
from rapidfuzz.distance import Levenshtein
from common import DIGITS, HERE, PAGES, TRUTH, WORK, clean

sys.stdout.reconfigure(encoding="utf-8")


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


rows = []
for eng in sorted(d.name for d in (WORK / "out").iterdir()):
    for p in PAGES:
        o, g = WORK / "out" / eng / f"{p['id']}.txt", TRUTH / f"{p['id']}.txt"
        if not (o.exists() and g.exists()): continue
        ot, gt = o.read_text(encoding="utf-8"), g.read_text(encoding="utf-8")
        a, b, no, ng = letters(ot), letters(gt), numbers(ot), numbers(gt); hit = sum((no & ng).values())
        rows.append(dict(engine=eng, page=p["id"], set=p["set"], cer=round(Levenshtein.distance(a, b) / len(b), 4) if p["cer"] == "yes" else "",
                         num_recall=round(hit / max(1, sum(ng.values())), 4), num_precision=round(hit / max(1, sum(no.values())), 4),
                         numbers=sum(ng.values()), missed=" ".join((ng - no).elements()), extra=" ".join((no - ng).elements()),
                         seconds=json.loads(o.with_suffix(".json").read_text())["seconds"] if o.with_suffix(".json").exists() else ""))   # batch pages have no time
with open(HERE / "results.csv", "w", newline="", encoding="utf-8-sig") as h:
    w = csv.DictWriter(h, rows[0].keys()); w.writeheader(); w.writerows(rows)
print(f"{'engine':12}{'set':7}{'pages':>6}{'CER mean':>10}{'median':>8}{'num rec':>9}{'num prec':>9}{'sec':>7}")
for eng in dict.fromkeys(r["engine"] for r in rows):
    for s in ("clean", "hard", "text", "tables"):       # tables = pages without a CER
        x = [r for r in rows if r["engine"] == eng and s in (r["set"], "tables" if r["cer"] == "" else "text")]
        if not x: continue
        c = [r["cer"] for r in x if r["cer"] != ""] or [float("nan")]
        print(f"{eng:12}{s:7}{len(x):6}{st.mean(c):10.3f}{st.median(c):8.3f}{sum(r['num_recall']*r['numbers'] for r in x)/sum(r['numbers'] for r in x):9.3f}{st.mean(r['num_precision'] for r in x):9.3f}{st.mean([r['seconds'] for r in x if r['seconds'] != ''] or [float('nan')]):7.1f}")
