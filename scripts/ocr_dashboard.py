"""Live local page for the OCR run: progress, speed, GPU, temperatures. Usage: python scripts/ocr_dashboard.py [port]

Read-only and only reachable from this computer. Needs psutil; the laptop temperature sensor is read on Windows only.
"""
import csv, json, os, shutil, subprocess, sys, threading, time
from collections import Counter, deque
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import groupby
from pathlib import Path
import psutil

ROOT = Path(__file__).resolve().parent.parent
OCR = ROOT / "data" / "ocr"
PAGES = [(r["category"], r["file"], int(r["page"])) for r in csv.DictReader(open(ROOT / "data" / "ocr_pages.csv", encoding="utf-8"))]
HIDE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
now, history = {}, deque(maxlen=360)        # one point every 5 s, 30 minutes


def read_zone():
    """ACPI thermal zone in Celsius, from one long-lived PowerShell instead of a new one per reading."""
    cmd = ("while($true){$z=(Get-CimInstance Win32_PerfFormattedData_Counters_ThermalZoneInformation -EA SilentlyContinue|"
           "Measure-Object HighPrecisionTemperature -Maximum).Maximum;[Console]::Out.WriteLine($z);Start-Sleep 5}")
    try:
        p = subprocess.Popen(["powershell", "-NoProfile", "-Command", cmd], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, creationflags=HIDE)
        now["_ps"] = p
        for line in p.stdout:
            v = line.strip()
            now["zone"], now["zone_at"] = (round(float(v) / 10 - 273.15, 1) if v and float(v) > 0 else None), time.time()
    except (OSError, ValueError): pass
    now["zone"] = None


def gpu():
    q = "name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw"
    try: v = subprocess.run(["nvidia-smi", f"--query-gpu={q}", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=8, creationflags=HIDE).stdout.splitlines()[0].split(", ")
    except (OSError, IndexError, subprocess.TimeoutExpired): return None
    f = lambda s: float(s) if s.replace(".", "", 1).isdigit() else None
    return dict(name=v[0], util=f(v[1]), mem=f(v[2]), total=f(v[3]), temp=f(v[4]), power=f(v[5]))


def runner():
    """Model size of the OCR process, or None when nothing is running."""
    for p in psutil.process_iter(["name", "cmdline"]):
        c = p.info["cmdline"] or []
        if "python" in (p.info["name"] or "").lower():
            for i, a in enumerate(c[:-1]):
                if a.endswith("ocr_local.py"): return c[i + 1]


def sample():
    while True:
        try:
            g = gpu(); b = psutil.sensors_battery(); m = psutil.virtual_memory()
            zone = now.get("zone") if time.time() - now.get("zone_at", 0) < 40 else None
            now.update(gpu=g, cpu=psutil.cpu_percent(), ram=m.percent, ram_total=round(m.total / 2**30), running=runner(),
                       battery=b and dict(percent=b.percent, plugged=b.power_plugged), zone_now=zone,
                       disks={d: round(shutil.disk_usage(d + ":/").free / 1e9, 1) for d in "CD" if os.path.exists(d + ":/")})
            history.append((round(time.time()), zone, g and g["temp"]))
        except Exception as e: print("sample failed:", e, flush=True)
        time.sleep(5)


@lru_cache(maxsize=None)
def longest_run(path):
    """Most times in a row the same word appears; finished pages never change."""
    words = path.read_text(encoding="utf-8").replace("image here", "").split()
    return max((len(list(g)) for _, g in groupby(words)), default=0)


def problem(size, d):
    page = OCR / f"nuqta-{size}" / Path(d["file"]).stem / f"{d['page']:03}.txt"
    if d["finish"] != "stop" or (page.exists() and longest_run(page) >= 10): return "تكرار أو نص مقطوع"
    if d["words"] < 15: return "نص قليل جدًا"


def state():
    engines = {}
    for size in ("0.8b", "4b"):
        f = OCR / f"nuqta-{size}" / "log.jsonl"; log = {}
        if f.exists():
            for l in f.read_text(encoding="utf-8").splitlines():
                try: d = json.loads(l); log[d["file"], d["page"]] = d
                except ValueError: pass         # a line that is being written
        engines[size] = (log, f.stat().st_mtime if f.exists() else 0)
    run = now.get("running")
    size = run if run in engines else max(engines, key=lambda s: engines[s][1])
    log, last = engines[size]
    recent = [d["seconds"] for d in list(log.values())[-30:]]; avg = sum(recent) / len(recent) if recent else None
    total, done = Counter(), Counter(); cat = {}
    for c, f, p in PAGES: total[f] += 1; done[f] += (f, p) in log; cat[f] = c
    left = len(PAGES) - sum(done.values())
    current = next((dict(file=f, page=p) for c, f, p in PAGES if (f, p) not in log), None)
    bad = [dict(file=d["file"], page=d["page"], why=why) for d in log.values() if (why := problem(size, d))]
    return dict(size=size, running=bool(run), age=round(time.time() - last) if last else None, avg=avg, left=left, total=len(PAGES),
                eta=left * avg if avg else None, current=current if run else None, bad=bad,
                engines={s: len(e[0]) for s, e in engines.items()},
                files=[dict(file=f, cat=cat[f], done=done[f], total=total[f]) for f in total],
                hw={k: v for k, v in now.items() if not k.startswith("_")}, history=list(history), time=time.time())


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/api": body, kind = json.dumps(state(), ensure_ascii=False).encode(), "application/json"
        elif self.path == "/": body, kind = (Path(__file__).with_name("ocr_dashboard.html")).read_bytes(), "text/html"
        else: return self.send_error(404)
        self.send_response(200); self.send_header("Content-Type", kind + "; charset=utf-8"); self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def log_message(self, *a): pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8770
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    if os.name == "nt": threading.Thread(target=read_zone, daemon=True).start()
    threading.Thread(target=sample, daemon=True).start()
    print(f"http://127.0.0.1:{port}", flush=True)
    try: server.serve_forever()
    finally:
        if now.get("_ps"): now["_ps"].kill()
