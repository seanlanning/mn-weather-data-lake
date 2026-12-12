"""Renders docs/architecture.png, the project card used in the README and on LinkedIn."""
import html
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path("docs")
OUT.mkdir(parents=True, exist_ok=True)

PROJECTS = [
    {
        "file": "architecture.png",
        "accent": "#38bdf8",
        "kicker": "DATA ENGINEERING · AWS SERVERLESS",
        "title": "Minnesota Weather Data Lake on AWS",
        "sub": "Hourly weather for 10 Minnesota cities + NWS alerts, queryable with SQL.",
        "sources": ["Open-Meteo", "NWS Alerts"],
        "flow": [("Lambda", "hourly ingest"), ("S3 raw", "JSON by day"), ("Athena", "daily compaction"), ("S3 curated", "Parquet")],
        "answers": ["39 AWS resources, all Terraform", "Deduplicated, timezone-safe Parquet", "Failure alerts + budget alarm"],
        "stack": ["Terraform", "AWS Lambda", "Amazon S3", "Glue", "Athena", "GitHub Actions"],
        "repo": "github.com/seanlanning/mn-weather-data-lake",
    },
]

CSS = """
*{box-sizing:border-box;margin:0;padding:0}
body{width:1200px;height:627px;background:#0b1020;font-family:'Inter','Segoe UI','Helvetica Neue',Arial,sans-serif;color:#e5e7eb;overflow:hidden}
.card{position:relative;width:1200px;height:627px;padding:46px 56px;
  background:radial-gradient(900px 420px at 100% 0%, var(--a)22 0%, transparent 60%),
             radial-gradient(700px 400px at 0% 100%, #6366f11a 0%, transparent 60%), #0b1020}
.grid{position:absolute;inset:0;background-image:linear-gradient(#ffffff08 1px,transparent 1px),linear-gradient(90deg,#ffffff08 1px,transparent 1px);background-size:40px 40px}
.kicker{position:relative;font-size:15px;font-weight:700;letter-spacing:.14em;color:var(--a)}
h1{position:relative;font-size:46px;line-height:1.08;font-weight:800;margin-top:10px;color:#fff;letter-spacing:-.01em}
.sub{position:relative;font-size:20px;color:#9ca3af;margin-top:12px}
.row{position:relative;display:flex;align-items:center;margin-top:38px;gap:0}
.src{display:flex;flex-direction:column;gap:8px;margin-right:14px}
.src span{font-size:14px;font-weight:600;color:#cbd5e1;background:#111833;border:1px solid #26304f;border-radius:8px;padding:7px 12px;white-space:nowrap}
.box{background:#121a35;border:1.5px solid #2a3560;border-radius:14px;padding:14px 18px;min-width:168px;text-align:center}
.box b{display:block;font-size:20px;color:#fff}
.box i{display:block;font-style:normal;font-size:14px;color:#94a3b8;margin-top:4px}
.box.last{border-color:var(--a);box-shadow:0 0 0 3px var(--a)22}
.arr{width:46px;height:2px;background:linear-gradient(90deg,#3b4775,var(--a));position:relative;flex:none}
.arr:after{content:'';position:absolute;right:-1px;top:-5px;border-left:9px solid var(--a);border-top:6px solid transparent;border-bottom:6px solid transparent}
.answers{position:relative;display:flex;gap:12px;margin-top:34px}
.answers div{flex:1;font-size:16px;color:#e5e7eb;background:#0f1630;border-left:3px solid var(--a);border-radius:6px;padding:12px 14px}
.foot{position:absolute;left:56px;right:56px;bottom:38px;display:flex;justify-content:space-between;align-items:center}
.stack{display:flex;gap:8px;flex-wrap:wrap}
.stack span{font-size:14px;color:#cbd5e1;border:1px solid #2a3560;border-radius:999px;padding:6px 12px}
.repo{font-size:15px;color:#94a3b8;font-family:Consolas,'SFMono-Regular',monospace}
"""


def card_html(p):
    e = html.escape
    flow = ""
    for i, (name, note) in enumerate(p["flow"]):
        last = " last" if i == len(p["flow"]) - 1 else ""
        flow += f'<div class="box{last}"><b>{e(name)}</b><i>{e(note)}</i></div>'
        if i < len(p["flow"]) - 1:
            flow += '<div class="arr"></div>'
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>{CSS}</style></head>
<body><div class="card" style="--a:{p['accent']}"><div class="grid"></div>
<div class="kicker">{e(p['kicker'])}</div>
<h1>{e(p['title'])}</h1>
<div class="sub">{e(p['sub'])}</div>
<div class="row"><div class="src">{''.join(f'<span>{e(s)}</span>' for s in p['sources'])}</div>
<div class="arr"></div>{flow}</div>
<div class="answers">{''.join(f'<div>{e(a)}</div>' for a in p['answers'])}</div>
<div class="foot"><div class="stack">{''.join(f'<span>{e(s)}</span>' for s in p['stack'])}</div>
<div class="repo">{e(p['repo'])}</div></div>
</div></body></html>"""


with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page(viewport={"width": 1200, "height": 627}, device_scale_factor=2)
    for p in PROJECTS:
        page.set_content(card_html(p))
        page.wait_for_timeout(200)
        page.screenshot(path=str(OUT / p["file"]), full_page=False)
        print("wrote", p["file"])
    browser.close()
