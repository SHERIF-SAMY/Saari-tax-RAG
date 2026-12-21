"""Render the benchmark pages and build ground truth for the clean ones.

Clean pages are digital, so they get a mild scan effect (tilt, blur, noise) to be a fairer test.
"""
import random, re, subprocess
from concurrent.futures import ProcessPoolExecutor
import pymupdf
from PIL import Image, ImageFilter
from common import HERE, PAGES, TRUTH, WORK, clean

RAW = HERE.parent / "data" / "raw"


def build(p):
    page = pymupdf.open(RAW / p["file"])[int(p["page"]) - 1]
    rect = page.rect
    dpi = 72 * (2.4e6 / (rect.width * rect.height)) ** 0.5      # about 2.4 megapixels for every engine
    pix = page.get_pixmap(dpi=int(dpi))
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    if p["set"] == "clean":
        rnd = random.Random(p["id"])
        img = img.convert("L").rotate(rnd.uniform(-0.6, 0.6), Image.BICUBIC, fillcolor=255).filter(ImageFilter.GaussianBlur(0.7))
        noise = Image.effect_noise(img.size, 18)
        img = Image.blend(img, noise, 0.08).convert("RGB")
        out = subprocess.run(["pdftotext", "-enc", "UTF-8", "-f", p["page"], "-l", p["page"], str(RAW / p["file"]), "-"], capture_output=True)
        (TRUTH / f"{p['id']}.txt").write_text(re.sub(r".*لايعتدبها.*\n", "", clean(out.stdout.decode("utf-8"))).strip() + "\n", encoding="utf-8", newline="\n")
    img.save(WORK / "images" / f"{p['id']}.png")
    return p["id"], img.size


if __name__ == "__main__":
    (WORK / "images").mkdir(parents=True, exist_ok=True); TRUTH.mkdir(exist_ok=True)
    with ProcessPoolExecutor(4) as ex:
        for r in ex.map(build, PAGES): print(*r)
