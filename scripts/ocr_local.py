"""Read the pages in data/ocr_pages.csv with a local Nuqta model.

python scripts/ocr_local.py {0.8b|4b} [category or part of a file name] [max pages]

Text goes to data/ocr/nuqta-SIZE/FILE/PAGE.txt and one line per page to log.jsonl. Finished pages are skipped,
so it can be stopped at any time (Ctrl+C) and started again. SAARI_TOOLS and SAARI_LLAMA_ARGS work as in ocr_benchmark/run.py.
"""
import csv, io, json, os, sys, time
from pathlib import Path
from types import SimpleNamespace
import pymupdf
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ocr_benchmark"))
import run as engine
from common import WORK


def render(file, page):
    p = pymupdf.open(file)[page - 1]
    pix = p.get_pixmap(dpi=int(72 * (2.4e6 / (p.rect.width * p.rect.height)) ** 0.5))      # same size as the benchmark
    buf = io.BytesIO(); Image.frombytes("RGB", (pix.width, pix.height), pix.samples).save(buf, "PNG")
    return SimpleNamespace(read_bytes=buf.getvalue)


def main(size, match="", limit=None):
    out = ROOT / "data" / "ocr" / f"nuqta-{size}"; out.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(exist_ok=True)
    todo = []
    for r in csv.DictReader(open(ROOT / "data" / "ocr_pages.csv", encoding="utf-8")):
        dest = out / Path(r["file"]).stem / f"{int(r['page']):03}.txt"
        if (match == r["category"] or match in r["file"]) and not dest.exists(): todo.append((r, dest))
    todo = todo[:limit]
    print(len(todo), "pages to read", flush=True)
    if not todo: return
    start, fails = time.time(), 0
    server = engine.start_server(f"nuqta-{size}")
    try:
        for n, (r, dest) in enumerate(todo, 1):
            t = time.time()
            try: text, meta = engine.nuqta(render(ROOT / "data" / "raw" / r["category"] / r["file"], int(r["page"])), f"nuqta-{size}")
            except Exception as e:              # leave the page for the next run, but stop if the server is gone
                fails += 1; print("failed", r["file"], r["page"], type(e).__name__, e, flush=True)
                if server.poll() is not None or fails >= 5: sys.exit("stopping, run again to continue")
                continue
            fails = 0; dest.parent.mkdir(exist_ok=True)
            tmp = dest.with_suffix(".tmp"); tmp.write_text(text, encoding="utf-8", newline="\n"); os.replace(tmp, dest)
            with open(out / "log.jsonl", "a", encoding="utf-8") as h:
                h.write(json.dumps({"file": r["file"], "page": int(r["page"]), "seconds": round(time.time() - t, 1), "words": len(text.split()), "finish": meta.get("finish")}) + "\n")
            if n % 10 == 0 or n == len(todo) or meta.get("finish") != "stop":
                left = (time.time() - start) / n * (len(todo) - n) / 60
                print(f"{n}/{len(todo)} {r['file']} p{r['page']} {meta.get('finish')} about {left:.0f} min left", flush=True)
    finally: server.terminate()


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] not in ("0.8b", "4b"): sys.exit(__doc__)
    limit = int(a.pop()) if len(a) > 1 and a[-1].isdigit() else None
    main(a[0], a[1] if len(a) > 1 else "", limit)
