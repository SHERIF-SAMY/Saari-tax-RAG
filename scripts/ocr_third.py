"""Read the pages where the two local models disagree with Gemini, one page per request (free tier: 20 a day).

python scripts/ocr_third.py [max pages]

Takes the pages from data/ocr/compare.csv and writes data/ocr/gemini/FILE/PAGE.txt. Finished pages are skipped. It
stops at the first busy or quota error, so run it again later for the rest. Pages that differ only in the page number or in how a number is written are left out.
"""
import csv, json, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "ocr_benchmark"), str(ROOT / "scripts")]
import run as engine
from ocr_batch import PROMPT
from ocr_local import render

OUT = ROOT / "data" / "ocr" / "gemini"


def disputed(r):
    ignore = {r["page"], r["page"].zfill(2), "16395", "2025"} if "guide" in r["file"] else {r["page"]}       # guide footer: hotline and year
    plain = lambda s: {n.replace(".", "") for n in s.split()} - ignore
    gap = max((abs(len(a.split()) - len(b.split())) for a, _, b in (p.partition(" > ") for p in r["word_pairs"].split(" | "))), default=0)
    return bool(plain(r["only_small"]) ^ plain(r["only_large"])) or gap >= 8 or bool(r["repeated"])


def main(limit=None):
    engine.GEMINI_PROMPT = PROMPT
    folder = {r["file"]: r["category"] for r in csv.DictReader(open(ROOT / "data" / "ocr_pages.csv", encoding="utf-8"))}
    todo = [(r, OUT / Path(r["file"]).stem / f"{int(r['page']):03}.txt") for r in csv.DictReader(open(ROOT / "data" / "ocr" / "compare.csv", encoding="utf-8-sig")) if disputed(r)]
    print(len(todo), "disputed pages", flush=True)
    for r, dest in [t for t in todo if not t[1].exists()][:limit]:
        t = time.time(); text, meta = engine.gemini(render(ROOT / "data" / "raw" / folder[r["file"]] / r["file"], int(r["page"])), tries=1)       # failed requests count towards the daily quota
        if meta["finish"] != "STOP" or not text: print("not saved", r["file"], r["page"], meta["finish"], flush=True); continue
        dest.parent.mkdir(parents=True, exist_ok=True); dest.write_text(text, encoding="utf-8", newline="\n")
        with open(OUT / "log.jsonl", "a", encoding="utf-8") as h: h.write(json.dumps({"file": r["file"], "page": int(r["page"]), "seconds": round(time.time() - t - 8, 1), "words": len(text.split()), **meta}) + "\n")
        print(r["file"], r["page"], len(text.split()), "words", flush=True)


if __name__ == "__main__": main(int(sys.argv[1]) if len(sys.argv) > 1 else None)
