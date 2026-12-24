"""Run one OCR engine over the benchmark pages.

Usage: python ocr_benchmark/run.py {tesseract|nuqta-0.8b|nuqta-4b|qari-2b|qari-4b|gemini} [page ids...]
Finished pages are skipped, so a stopped run can be resumed.
SAARI_LLAMA_ARGS adds llama-server options, for example "--device Vulkan1" to pick a GPU.
Set SAARI_TOOLS to the folder holding models/, llama/, tess/ and tessdata/ (default D:/saari).
"""
import base64, json, os, re, subprocess, sys, time, urllib.error, urllib.request
from functools import partial
from pathlib import Path
from common import HERE, PAGES, WORK

TOOLS = Path(os.environ.get("SAARI_TOOLS", "D:/saari"))
PORT = 8099
NUQTA_PROMPT = ("Transcribe the Arabic text in this image exactly as written. "
                "Include only the diacritics (tashkeel) that are visible in the image.")
# Prompts from the QARI model cards. 2b is Qari-OCR 0.2.2.1 (Qwen2-VL), 4b is 0.4.0 (Qwen3-VL).
QARI_2B_PROMPT = ("Below is the image of one page of a document, as well as some raw textual content that was previously extracted "
                  "for it. Just return the plain text representation of this document as if you were reading it naturally. Do not hallucinate.")
LOCAL = {   # engine: (file prefix, quantisation, prompt)
    "nuqta-0.8b": ("nuqta-ocr-0.8b", "Q8_0", NUQTA_PROMPT), "nuqta-4b": ("nuqta-ocr-4b", "Q4_K_M", NUQTA_PROMPT),
    "qari-2b": ("qari-ocr-2b", "Q8_0", QARI_2B_PROMPT), "qari-4b": ("qari-ocr-4b", "Q4_K_M", "Free OCR.")}
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
GEMINI_PROMPT = ("Transcribe all printed text on this page exactly as written, in reading order. Keep Arabic-Indic digits "
                 "as printed. Do not translate, correct, summarise or complete anything. If a word is unreadable write [?]. "
                 "Write tables row by row, right to left, with cells separated by |. Return only the transcription.")


def post(url, body, headers=None, timeout=900):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", **(headers or {})})
    return json.load(urllib.request.urlopen(req, timeout=timeout))


def b64(path): return base64.b64encode(path.read_bytes()).decode()


def tesseract(img):
    exe = TOOLS / "tess" / "Library" / "bin" / "tesseract.exe"
    r = subprocess.run([str(exe), str(img), "-", "-l", "ara", "--tessdata-dir", str(TOOLS / "tessdata"), "--psm", "3"], capture_output=True)
    if r.returncode: raise RuntimeError(r.stderr.decode("utf-8", "replace")[-400:])
    return r.stdout.decode("utf-8"), {}


def local(img, engine):
    d = post(f"http://127.0.0.1:{PORT}/v1/chat/completions", {
        "temperature": 0, "max_tokens": 4096, "messages": [{"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + b64(img)}},
            {"type": "text", "text": LOCAL[engine][2]}]}]})
    c = d["choices"][0]
    return re.sub(r"<think>.*?</think>", "", c["message"]["content"], flags=re.S).strip(), {"finish": c["finish_reason"], **d.get("usage", {})}


def start_server(engine):
    name, q, _ = LOCAL[engine]
    log = open(WORK / f"server-{engine}.log", "w")
    p = subprocess.Popen([str(TOOLS / "llama" / "llama-server.exe"), "-m", str(TOOLS / "models" / f"{name}-{q}.gguf"),
                          "--mmproj", str(TOOLS / "models" / f"{name}-mmproj-f16.gguf"), "-c", "8192", "-np", "1",
                          "--image-max-tokens", "4096", "--temp", "0",
                          "--no-mmproj-offload",    # vision encoder on Vulkan + RTX 3050 gave garbled text (CER 0.003 on CPU)
                          "--host", "127.0.0.1", "--port", str(PORT), *os.environ.get("SAARI_LLAMA_ARGS", "").split()], stdout=log, stderr=log)
    for _ in range(180):
        if p.poll() is not None: raise RuntimeError(f"server stopped, see {log.name}")
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=2); return p
        except OSError: time.sleep(1)
    p.terminate(); raise RuntimeError("server did not become ready")


def gemini(img):
    env = dict(l.split("=", 1) for l in (HERE.parent / ".env").read_text(encoding="utf-8-sig").splitlines() if "=" in l and not l.startswith("#"))
    key = env.get("GEMINI_API_KEY", "").strip().strip("\"'")
    if not key: sys.exit("GEMINI_API_KEY is empty in .env")
    body = {"contents": [{"parts": [{"inline_data": {"mime_type": "image/png", "data": b64(img)}}, {"text": GEMINI_PROMPT}]}]}
    for attempt in range(6):
        try:
            d = post(f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent", body, {"x-goog-api-key": key}, 180)
            c = d["candidates"][0]
            time.sleep(8)       # stay under the free tier's requests per minute
            return "".join(p.get("text", "") for p in c.get("content", {}).get("parts", [])), {"finish": c.get("finishReason"), "model": GEMINI_MODEL, **d.get("usageMetadata", {})}
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "replace")
            if e.code not in (429, 500, 503) or "PerDay" in msg: sys.exit(f"Gemini {e.code}: {msg[:600]}")
            print("retry after Gemini", e.code, flush=True)
            time.sleep(20 * (attempt + 1))
    sys.exit("Gemini kept failing, try again later")


if __name__ == "__main__":
    engine, only = sys.argv[1], set(sys.argv[2:])
    fn = {"tesseract": tesseract, "gemini": gemini}.get(engine) or partial(local, engine=engine)
    out = WORK / "out" / engine; out.mkdir(parents=True, exist_ok=True)
    todo = [p["id"] for p in PAGES if (not only or p["id"] in only) and not (out / f"{p['id']}.txt").exists()]
    server = start_server(engine) if engine in LOCAL and todo else None
    try:
        for i in todo:
            t = time.time(); text, meta = fn(WORK / "images" / f"{i}.png")
            sec = round(time.time() - t - (8 if fn is gemini else 0), 1)
            (out / f"{i}.txt").write_text(text, encoding="utf-8", newline="\n")
            (out / f"{i}.json").write_text(json.dumps({"seconds": sec, **meta}), encoding="utf-8")
            print(engine, i, sec, "s", len(text.split()), "words", meta.get("finish", ""), flush=True)
    finally:
        if server: server.terminate()
