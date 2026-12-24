"""OCR a folder of page images with the Gemini Batch API (half price, not on the free tier).

python scripts/ocr_batch.py submit RUN IMAGES_DIR   upload the pages and start one job
python scripts/ocr_batch.py wait RUN                poll until the job ends, then save the results
python scripts/ocr_batch.py status RUN              print the state once

Each run lives in data/ocr_runs/RUN: job.json (job name), raw.jsonl (raw answer), pages/*.txt and failed.txt.
The job runs on Google's side, so the computer can be off between submit and wait.
"""
import base64, json, os, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS = Path(os.environ.get("SAARI_OCR_RUNS", ROOT / "data" / "ocr_runs"))
MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
THINKING = os.environ.get("GEMINI_THINKING", "low")      # billed as output: 87% of the output tokens at the default level
PRICE_IN, PRICE_OUT = 0.375, 1.875      # USD per million tokens, batch, until 31 Dec 2026 (then double)
DONE = {"JOB_STATE_SUCCEEDED", "JOB_STATE_FAILED", "JOB_STATE_CANCELLED", "JOB_STATE_EXPIRED"}
PROMPT = ("Transcribe all printed text on this page exactly as written, in reading order. Keep Arabic-Indic digits "
          "as printed. Do not translate, correct, summarise or complete anything. The page may contain or quote mistakes "
          "on purpose, for example an errata table: copy every mistake as printed. Small or raised digits after a word, "
          "as in article numbers like ٤٦ مكرراً ٣, are part of the number: never drop them. "
          "If a word is unreadable write [?]. Write tables row by row, right to left, with cells separated by |. "
          "Return only the transcription.")


def client():
    from google import genai
    env = dict(l.split("=", 1) for l in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines() if "=" in l and not l.startswith("#"))
    key = env.get("GEMINI_API_KEY", "").strip().strip("\"'")
    if not key: sys.exit("GEMINI_API_KEY is empty in .env")
    return genai.Client(api_key=key)


def write_requests(images, path):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for img in images:
            f.write(json.dumps({"key": img.stem, "request": {"contents": [{"role": "user", "parts": [
                {"inline_data": {"mime_type": "image/png", "data": base64.b64encode(img.read_bytes()).decode()}},
                {"text": PROMPT}]}],
                "generationConfig": {"thinkingConfig": {"thinkingLevel": THINKING}}}}, ensure_ascii=False) + "\n")


def submit(run, folder):
    images = sorted(Path(folder).glob("*.png"))
    if not images: sys.exit(f"no png files in {folder}")
    if (run / "job.json").exists(): sys.exit(f"{run.name} was already submitted; a second submit would be billed again. Use wait.")
    run.mkdir(parents=True, exist_ok=True)
    c = client(); up = None
    if (run / "upload.txt").exists():           # an earlier submit uploaded the pages but got no job
        try:
            f = c.files.get(name=(run / "upload.txt").read_text().strip())      # uploads expire after two days
            if f.display_name == f"saari-{run.name}": up = f.name; print("using the earlier upload", up, flush=True)
        except Exception: pass
    if not up:
        write_requests(images, run / "requests.jsonl")
        print(len(images), "pages,", round((run / "requests.jsonl").stat().st_size / 1e6, 1), "MB to upload", flush=True)
        up = c.files.upload(file=str(run / "requests.jsonl"), config={"display_name": f"saari-{run.name}", "mime_type": "jsonl"}).name
        (run / "upload.txt").write_text(up); print("uploaded", up, flush=True)
    try: job = c.batches.create(model=MODEL, src=up, config={"display_name": f"saari-{run.name}"})
    except Exception as e:
        if "FAILED_PRECONDITION" in str(e): sys.exit("Google refused the job (FAILED_PRECONDITION). The Batch API needs a key from a project with billing enabled.")
        raise
    (run / "job.json").write_text(json.dumps({"job": job.name, "model": MODEL, "pages": [i.stem for i in images],
                                              "submitted": time.strftime("%Y-%m-%d %H:%M:%S")}, indent=1), encoding="utf-8")
    print("job", job.name, job.state.name)


def save(run, info, raw):
    """Split the raw answer into one text file per page. A finished job can still have failed pages."""
    pages = run / "pages"; pages.mkdir(exist_ok=True)
    ok, bad, tokens = set(), {}, [0, 0]
    for line in raw.decode("utf-8").splitlines():
        if not line.strip(): continue
        d = json.loads(line); key = d.get("key"); r = d.get("response") or {}
        u = r.get("usageMetadata", {})
        tokens[0] += u.get("promptTokenCount", 0); tokens[1] += u.get("candidatesTokenCount", 0) + u.get("thoughtsTokenCount", 0)
        c = (r.get("candidates") or [{}])[0]
        text = "".join(p.get("text", "") for p in c.get("content", {}).get("parts", []) if not p.get("thought"))
        if c.get("finishReason") == "STOP" and text.strip():
            (pages / f"{key}.txt").write_text(text, encoding="utf-8", newline="\n"); ok.add(key)
        else: bad[key] = str(d.get("error") or c.get("finishReason") or r.get("promptFeedback") or "empty answer")[:300]
    for k in info["pages"]:
        if k not in ok: bad.setdefault(k, "missing from the results")
    (run / "failed.txt").write_text("".join(f"{k}\t{v}\n" for k, v in sorted(bad.items(), key=str)), encoding="utf-8")
    print(f"sent {len(info['pages'])}, saved {len(ok)}, failed {len(bad)}")
    print(f"tokens in {tokens[0]}, out {tokens[1]}, about ${(tokens[0] * PRICE_IN + tokens[1] * PRICE_OUT) / 1e6:.3f}")
    return not bad


def wait(run, once=False):
    info = json.loads((run / "job.json").read_text(encoding="utf-8")); c = client(); start = time.time(); last = None
    while True:
        try: job = c.batches.get(name=info["job"])
        except Exception as e:                  # a dropped connection should not end the wait
            if once or getattr(e, "code", None) in (400, 401, 403, 404): raise
            print("could not check, trying again:", type(e).__name__, flush=True); time.sleep(60); continue
        state = job.state.name
        if state != last: print(time.strftime("%H:%M:%S"), state, flush=True); last = state
        if once: return
        if state in DONE: break
        time.sleep(30 if time.time() - start < 1800 else 300)
    if state != "JOB_STATE_SUCCEEDED": sys.exit(f"{state}: {job.error}")
    raw = c.files.download(file=job.dest.file_name)
    (run / "raw.jsonl").write_bytes(raw)
    if not save(run, info, raw): sys.exit("some pages failed, see failed.txt")


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("submit", "wait", "status") or (sys.argv[1] == "submit") != (len(sys.argv) == 4): sys.exit(__doc__)
    run = RUNS / sys.argv[2]
    if sys.argv[1] == "submit": submit(run, sys.argv[3])
    else: wait(run, once=sys.argv[1] == "status")
