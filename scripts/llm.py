"""The only place that talks to the language model."""
import os
import time

from bm25 import ROOT

MODEL = os.environ.get('SAARI_MODEL', '')
GAP = 0  # seconds between calls. Long runs set it, because the free tier limits requests per minute.
WAITS = [2]  # seconds before each new try when the model is busy
last = 0.0


def gemini(text, schema):
    global last
    from google import genai
    env = dict(l.split('=', 1) for l in (ROOT / '.env').read_text(encoding='utf-8-sig').splitlines() if '=' in l and l[0] != '#')
    client = genai.Client(api_key=env['GEMINI_API_KEY'].strip().strip('"\''))
    for wait in [*WAITS, None]:
        time.sleep(max(0, last + GAP - time.time()))
        last = time.time()
        try:
            return client.models.generate_content(model=MODEL, contents=text, config={
                'temperature': 0, 'response_mime_type': 'application/json', 'response_schema': schema}).text
        except Exception as e:
            if getattr(e, 'code', 0) not in (429, 500, 503) or wait is None:
                raise
            print('  waiting:', e.code, flush=True)
            time.sleep(wait)
