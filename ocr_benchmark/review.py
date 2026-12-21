"""Side-by-side review of the hand-made ground truth.

python ocr_benchmark/review.py                 builds work/review.html
python ocr_benchmark/review.py fixes.json      writes the downloaded corrections back to truth/
"""
import base64, html, json, sys
from pathlib import Path
from common import PAGES, TRUTH, WORK

if len(sys.argv) > 1:
    ids = {p["id"] for p in PAGES if p["set"] == "hard"}
    for i, t in json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")).items():
        if i in ids: (TRUTH / f"{i}.txt").write_text(t.strip() + "\n", encoding="utf-8", newline="\n"); print("updated", i)
    sys.exit()

parts = []
for p in PAGES:
    if p["set"] != "hard": continue
    img = base64.b64encode((WORK / "images" / f"{p['id']}.png").read_bytes()).decode()
    txt = html.escape((TRUTH / f"{p['id']}.txt").read_text(encoding="utf-8"))
    parts.append(f'<section><h2>{p["id"]} <label><input type="checkbox" data-id="{p["id"]}"> راجعتها</label></h2>'
                 f'<div class="row"><textarea id="{p["id"]}" spellcheck="false">{txt}</textarea><div class="img"><img alt="{p["id"]}" src="data:image/png;base64,{img}"></div></div></section>')
page = """<!DOCTYPE html><html lang="ar" dir="rtl"><meta charset="utf-8"><title>مراجعة النص</title><style>
body{font:16px/1.6 "Segoe UI",Tahoma,sans-serif;margin:0;background:#f4f4f2;color:#1b1b1b}
header{position:sticky;top:0;background:#fff;border-bottom:1px solid #ccc;padding:10px 20px;display:flex;gap:20px;align-items:center;z-index:1}
section{padding:10px 20px 30px}h2{font-size:18px}label{font-weight:400;margin-inline-start:16px}
.row{display:grid;grid-template-columns:1fr 1fr;gap:16px;height:85vh}
textarea{font:19px/1.9 "Sakkal Majalla","Segoe UI",serif;font-size:21px;padding:14px;border:1px solid #bbb;resize:none}
.img{overflow:auto;border:1px solid #bbb;background:#fff}img{width:135%;display:block}button{font:inherit;padding:6px 16px;cursor:pointer}
</style><header><b>قارن كل كلمة وكل رقم بالصورة</b><span id="n"></span><button id="dl">نزّل التصحيحات</button></header>""" + "".join(parts) + """<script>
const T=[...document.querySelectorAll('textarea')],C=[...document.querySelectorAll('input')],K='saari-review-';
const count=()=>n.textContent='تمت مراجعة '+C.filter(c=>c.checked).length+' من '+C.length;
T.forEach(t=>{const s=localStorage.getItem(K+t.id);if(s!==null)t.value=s;t.oninput=()=>localStorage.setItem(K+t.id,t.value)});
C.forEach(c=>{c.checked=localStorage.getItem(K+'ok-'+c.dataset.id)==='1';c.onchange=()=>{localStorage.setItem(K+'ok-'+c.dataset.id,c.checked?'1':'0');count()}});count();
document.getElementById('dl').onclick=()=>{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(Object.fromEntries(C.filter(c=>c.checked).map(c=>[c.dataset.id,document.getElementById(c.dataset.id).value])))]));a.download='fixes.json';a.click()};
</script></html>"""
(WORK / "review.html").write_text(page, encoding="utf-8"); print(WORK / "review.html")
