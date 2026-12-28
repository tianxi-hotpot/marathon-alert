"""歷年賽事：用來推估還沒公布的賽事大概什麼時候辦。

過去年份只需抓一次：python -m marathon.history 2023 2024 2025 2026
之後每天的更新會把看到的新賽事併進 data/history.json。
"""
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

from . import listing, web

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "history.json"
URL = "http://www.taipeimarathon.org.tw/contest.aspx"


class Hidden(HTMLParser):
    def __init__(self):
        super().__init__()
        self.fields = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "input" and a.get("type") == "hidden" and a.get("name"):
            self.fields[a["name"]] = a.get("value") or ""


def fetch_year(year, form_page):
    """送出網站自己的「歷史賽事」年份表單。"""
    p = Hidden()
    p.feed(form_page)
    data = {**p.fields, "__EVENTTARGET": "Year", "__EVENTARGUMENT": "",
            "Year": str(year), "DropDownList1": "all", "type": "public"}
    req = urllib.request.Request(URL, urllib.parse.urlencode(data).encode(),
                                 {"User-Agent": "marathon-alert/1.0 (personal use)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", "replace")


def load():
    return json.loads(DATA.read_text(encoding="utf-8")) if DATA.exists() else []


def series(name):
    """去掉年份、屆次與標點，讓不同年的同一場能排在一起。"""
    s = re.sub(r"(19|20)\d\d\s*年?|第\s*[0-9一二三四五六七八九十百]+\s*[屆回]|[（(].*?[）)]", "", name)
    return re.sub(r"[\W_]+", "", s).replace("台", "臺").upper()


def add(history, races, today):
    """過去的紀錄保留；今天以後的以最新清單為準（改期、取消才不會殘留）。"""
    fresh = [r for r in races if r.get("date") and r.get("category") not in ("major", "japan")]
    by_key = {(series(r["name"]), r["date"]): r for r in history
              if not fresh or today == date.min or r["date"] < today.isoformat()}
    for r in fresh:
        by_key[(series(r["name"]), r["date"])] = {
            k: r.get(k) for k in ("date", "name", "place", "distances", "url", "category")}
    return sorted(by_key.values(), key=lambda r: (r["date"], r["name"]))


def save(history):
    DATA.parent.mkdir(exist_ok=True)
    DATA.write_text(json.dumps(history, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


PAGE = """<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>歷年賽事</title>
<style>
:root{color-scheme:light dark}
body{font-family:system-ui,"Noto Sans TC",sans-serif;max-width:860px;margin:auto;padding:16px;line-height:1.5}
h1{font-size:1.5rem;margin:.2em 0}
input,select,button{font:inherit;padding:6px 8px;border:1px solid #8888;border-radius:6px;background:transparent;color:inherit}
option{color:initial}
.bar{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}input{flex:1;min-width:180px}
.pager{display:flex;justify-content:center;align-items:center;gap:12px;margin:16px 0}button:disabled{opacity:.35}
.race{padding:10px 0;border-bottom:1px solid #8883}.meta,small{opacity:.75;font-size:.88rem}
</style></head><body>
<p><a href="index.html">← 賽事</a></p>
<h1>歷年賽事</h1>
<small>查往年什麼時候辦。「往年多在」只是依過去日期推估，不代表今年確定舉辦，請以主辦公告為準。資料可能有缺漏；賽事改名會被當成不同場。</small>
<div class="bar">
<input type="search" id="q" placeholder="搜尋賽事名稱或地點，例如：太魯閣">
<select id="month"><option value="">全部月份</option></select>
<select id="cat"><option value="">全部類型</option><option value="run">路跑</option><option value="trail">越野跑</option><option value="tri">鐵人三項</option><option value="bike">自行車</option><option value="swim">長泳</option></select>
</div>
<div id="count" class="meta"></div><div id="list"></div>
<div class="pager"><button id="prev">← 上一頁</button><span id="page"></span><button id="next">下一頁 →</button></div>
<script>
const groups=__DATA__,$=id=>document.getElementById(id);
const el=(t,text,cls)=>{const e=document.createElement(t);if(text)e.textContent=text;if(cls)e.className=cls;return e};
for(let m=1;m<=12;m++)$("month").add(new Option(m+" 月",m));
const SIZE=50;let page=0;
function draw(){
  const q=$("q").value.trim().replace(/台/g,"臺").toUpperCase(),m=+$("month").value,c=$("cat").value;
  const hit=groups.filter(g=>(!q||g.text.includes(q))&&(!m||g.months.includes(m))&&(!c||g.category===c));
  const pages=Math.max(1,Math.ceil(hit.length/SIZE));
  page=Math.min(Math.max(page,0),pages-1);
  $("count").textContent=`共 ${hit.length} 個賽事`;
  $("page").textContent=`第 ${page+1} / ${pages} 頁`;
  $("prev").disabled=page===0;$("next").disabled=page===pages-1;
  $("list").replaceChildren();
  for(const g of hit.slice(page*SIZE,(page+1)*SIZE)){
    const d=el("div","","race"),a=el("a",g.name);
    a.href=/^https?:/.test(g.url)?g.url:"#";a.target="_blank";a.rel="noopener";
    d.append(a,el("div",g.guess),el("div",g.dates.join("、"),"meta"),el("div",g.place,"meta"));
    $("list").append(d);
  }
}
for(const id of ["q","month","cat"])$(id).addEventListener("input",()=>{page=0;draw()});
for(const [id,step] of [["prev",-1],["next",1]])$(id).onclick=()=>{page+=step;draw();$("count").scrollIntoView()};
draw();
</script></body></html>
"""


def group(history, today):
    groups = {}
    for r in history:
        groups.setdefault(series(r["name"]), []).append(r)
    out = []
    for items in groups.values():
        items.sort(key=lambda r: r["date"], reverse=True)
        days = [date.fromisoformat(r["date"]) for r in items]
        latest = items[0]
        past = [d for d in days if d < today]
        months = sorted({d.month for d in (past or days)})
        years = {d.year for d in past}
        if not past:
            guess = "還沒有往年紀錄"
        elif len(years) < 2:
            guess = f"只有 {past[0].year} 年的紀錄（{'、'.join(f'{m} 月' for m in months)}）"
        elif len(months) == 1:
            guess = f"往年多在 {months[0]} 月"
        else:
            guess = "往年月份：" + "、".join(f"{m} 月" for m in months)
        out.append({"name": latest["name"], "url": latest["url"], "place": latest["place"] or "",
                    "category": latest["category"], "months": months, "guess": guess,
                    "dates": [f"{d:%Y/%m/%d}（{'一二三四五六日'[d.weekday()]}）{'已公告' if d >= today else ''}" for d in days[:8]],
                    "text": " ".join(f"{r['name']} {r['place']}" for r in items).replace("台", "臺").upper()})
    return sorted(out, key=lambda g: (g["months"][0], g["name"]))


def build(history, today):
    data = json.dumps(group(history, today), ensure_ascii=False).replace("<", "\\u003c")
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "history.html").write_text(PAGE.replace("__DATA__", data), encoding="utf-8")


def main():
    history = load()
    page = web.fetch(URL)  # 順便檢查 robots.txt
    for year in map(int, sys.argv[1:]):
        # 用 parse_runner 解析，日期的年份以查詢年份為準
        found = listing.merge([list(listing.parse_runner(fetch_year(year, page), date(year, 1, 1)))])
        found = [r for r in found if r["date"].startswith(str(year))]
        print(year, len(found), "場", found[0]["date"] if found else "", found[-1]["date"] if found else "")
        history = add(history, found, date.min)  # 補抓時全部保留
        time.sleep(3)
    save(history)
    build(history, date.today())
    print("歷年共", len(history), "筆")


if __name__ == "__main__":
    main()
