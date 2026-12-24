"""彙整全台賽事，產生 docs/index.html。執行：python -m marathon.listing"""
import json
import re
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

from . import dates, web
from .main import KEYWORDS, informative

ROOT = Path(__file__).resolve().parent.parent
SOURCES = {
    "跑者廣場": "http://www.taipeimarathon.org.tw/contest.aspx",
    "RaceLink": "https://racelink.info/races",
}
COUNTIES = "臺北 新北 基隆 桃園 新竹 苗栗 臺中 彰化 南投 雲林 嘉義 臺南 高雄 屏東 宜蘭 花蓮 臺東 澎湖 金門 連江".split()
REGIONS = {"北部": "臺北 新北 基隆 桃園 新竹 宜蘭", "中部": "苗栗 臺中 彰化 南投 雲林",
           "南部": "嘉義 臺南 高雄 屏東", "東部": "花蓮 臺東", "離島": "澎湖 金門 連江"}


class Table(HTMLParser):
    """每一列是 cells；每格保留文字、按鈕文字與第一個連結。"""

    def __init__(self):
        super().__init__()
        self.rows, self.row, self.cell, self.button = [], None, None, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "tr":
            self.row = []
        elif tag == "td" and self.row is not None:
            self.cell = {"text": "", "buttons": [], "href": None}
            self.row.append(self.cell)
        elif self.cell is not None:
            if tag == "a" and not self.cell["href"]:
                self.cell["href"] = a.get("href")
            elif tag == "button":
                self.button = []
            elif tag == "br":
                self.cell["text"] += " "

    def handle_endtag(self, tag):
        if tag == "td":
            self.cell = None
        elif tag == "button" and self.cell is not None and self.button is not None:
            self.cell["buttons"].append("".join(self.button).strip())
            self.button = None
        elif tag == "tr" and self.row:
            self.rows.append(self.row)
            self.row = None

    def handle_data(self, data):
        if self.cell is not None:
            self.cell["text"] += data
            if self.button is not None:
                self.button.append(data)


def rows(html):
    t = Table()
    t.feed(html)
    for r in t.rows:
        for c in r:
            c["text"] = " ".join(c["text"].split())
        yield r


def to_date(text, today):
    """'02/27 六' → 日期。有星期就用星期判斷年份。"""
    m = re.search(r"(\d\d)/(\d\d)\s*([一二三四五六日])?", text)
    if not m:
        return None
    options = []
    for year in (today.year, today.year + 1, today.year + 2):
        try:
            d = date(year, int(m[1]), int(m[2]))
        except ValueError:
            continue
        if d >= today - timedelta(days=1) and (not m[3] or "一二三四五六日"[d.weekday()] == m[3]):
            options.append(d)
    return options[0] if options else None


def county(place):
    place = place.replace("台", "臺")
    found = [(place.find(c), c) for c in COUNTIES if c in place]
    return min(found)[1] if found else ""


def safe_url(href, base):
    url = urljoin(base, href or "")
    return url if url.startswith(("http://", "https://")) else base


def parse_runner(html, today):
    base = SOURCES["跑者廣場"]
    for r in rows(html):
        for i, c in enumerate(r):
            if "datecell" in c.get("class", "") or re.match(r"\d\d/\d\d [一二三四五六日]", c["text"]):
                named = [x for x in r[:i] if x["text"] and not re.fullmatch(r"\d{1,2}月", x["text"])]
                name = next((x for x in named if x["href"]), named[-1] if named else None)
                day = to_date(c["text"], today)
                if name and day and len(r) >= i + 5:
                    yield {"date": day.isoformat(), "name": name["text"], "url": safe_url(name["href"], base),
                           "place": r[i + 1]["text"], "distances": r[i + 2]["buttons"],
                           "signup": r[i + 4]["text"], "source": "跑者廣場"}
                break


def parse_racelink(html, today):
    base = SOURCES["RaceLink"]
    for r in rows(html):
        if len(r) >= 7:
            day = to_date(r[0]["text"], today)
            if day and r[1]["text"]:
                yield {"date": day.isoformat(), "name": r[1]["text"].replace("樂活報名網 - ", ""),
                       "url": safe_url(r[7]["href"] if len(r) > 7 else r[1]["href"], base),
                       "place": r[2]["text"], "distances": [x.strip() for x in r[3]["text"].split("/") if x.strip()],
                       "signup": r[6]["text"], "source": "RaceLink"}


def key(name):
    name = re.sub(r"20\d\d|第.{1,3}屆|\d{3}年|[\W_]", "", name.replace("台", "臺"))
    return name.replace("馬拉松", "")


TRI = re.compile(r"鐵人|三項|IRONMAN|IRONKIDS|Challenge Taiwan", re.I)


def same(a, b):
    """同一天，名稱互相包含或大部分字相同。"""
    x, y = key(a["name"]), key(b["name"])
    if a["date"] != b["date"] or not x or not y:
        return False
    return x in y or y in x or len(set(x) & set(y)) / len(set(x) | set(y)) >= 0.7


OVERSEAS = re.compile(r"大阪|愛媛|靜岡|東京|京都|名古屋|沖繩|北海道|神戶|首爾|曼谷")


def merge(lists):
    out = []
    for items in lists:
        for item in items:
            if OVERSEAS.search(item["name"]):
                continue
            match = next((o for o in out if same(item, o) or (
                o["source"] == "人工整理" and TRI.search(item["name"]) and item["date"] == o["date"]
                and county(item["place"]) == county(o["place"]) and "KIDS" not in item["name"].upper())), None)
            if match is None:
                out.append(item)
            elif match["source"] != item["source"]:
                match["other"] = f"{item['source']}：{item['signup']}"
    for o in out:
        o["county"] = county(o["place"]) or county(o["name"])
        o["region"] = next((r for r, cs in REGIONS.items() if o["county"] and o["county"] in cs.split()), "其他")
        o["tri"] = bool(TRI.search(o["name"]))
        nums = []
        for d in [] if o["tri"] else o["distances"]:
            if "全馬" in d:
                nums.append(42.195)
            elif "半馬" in d:
                nums.append(21.1)
            elif "超" in d:
                nums.append(50)
            else:
                m = re.match(r"(\d+(?:\.\d+)?)\s*[kK]", d)
                if m:
                    nums.append(float(m[1]))
        o["full"] = any(42 <= n < 43 for n in nums)
        o["half"] = any(20 <= n <= 23 for n in nums)
        o["ultra"] = any(n >= 43 for n in nums)
    return sorted(out, key=lambda o: (o["date"], o["name"]))


PAGE = """<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>台灣路跑與鐵人賽事</title>
<style>
:root{color-scheme:light dark}
body{font-family:system-ui,"Noto Sans TC",sans-serif;max-width:860px;margin:auto;padding:16px;line-height:1.5}
h1{font-size:1.5rem;margin:.2em 0}h2{font-size:1.1rem;border-bottom:2px solid #8886;margin:1.4em 0 .2em}
.bar{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}
input,select{font:inherit;padding:6px 8px;border:1px solid #8888;border-radius:6px}
input[type=search]{flex:1;min-width:180px}
.race{display:grid;grid-template-columns:76px 1fr;gap:8px;padding:10px 0;border-bottom:1px solid #8883}
.day{font-weight:700}.meta,small{opacity:.75;font-size:.88rem}
</style></head><body>
<h1>台灣路跑與鐵人賽事</h1>
<small>__NOTE__</small>
<h2>口袋名單：官網公告</h2>
<small>直接讀官網文字，可能含舊公告；「新」表示 7 天內才出現。讀不到或沒公告時請點進去看。</small>
<div id="sites"></div>
<h2>全部賽事</h2>
<small>報名狀態來自彙整網站，常有延遲。即使沒顯示「報名中」，也請點進報名頁確認。</small>
<div class="bar">
<input type="search" id="q" placeholder="搜尋名稱或地點">
<select id="region"><option value="">全部地區</option></select>
<select id="dist"><option value="">全部距離</option><option value="full">全馬</option><option value="half">半馬</option><option value="ultra">超馬</option><option value="tri">鐵人三項</option></select>
<select id="month"><option value="">全部月份</option></select>
</div>
<div id="count"></div><div id="list"></div>
<script>
const races=__DATA__, $=id=>document.getElementById(id);
const el=(tag,text,cls)=>{const e=document.createElement(tag);if(text)e.textContent=text;if(cls)e.className=cls;return e};
for(const s of __SITES__){
  const d=el("details"),sum=el("summary",""),a=el("a","前往官網");
  const fresh=s.lines.some(l=>l.new);
  sum.textContent=`${fresh?"🆕 ":""}${s.name}${s.error?"（讀不到）":s.lines.length?"":"（沒抓到公告）"}`;
  a.href=s.url;a.target="_blank";a.rel="noopener";
  d.open=fresh;d.append(sum);
  for(const l of s.lines) d.append(el("div",(l.new?"【新】":"・")+l.text,"meta"));
  d.append(a);$("sites").append(d);
}
for(const r of ["北部","中部","南部","東部","離島","其他"]) $("region").add(new Option(r,r));
for(const m of [...new Set(races.map(r=>r.date.slice(0,7)))]) $("month").add(new Option(m,m));
function draw(){
  const q=$("q").value.trim().replace(/台/g,"臺"),g=$("region").value,d=$("dist").value,m=$("month").value;
  const hit=races.filter(r=>(!q||(r.name+r.place).replace(/台/g,"臺").includes(q))&&(!g||r.region===g)&&(!d||r[d])&&(!m||r.date.startsWith(m)));
  $("count").textContent=`共 ${hit.length} 場`;
  $("list").replaceChildren();
  let last="";
  for(const r of hit){
    const mon=r.date.slice(0,7);
    if(mon!==last){$("list").append(el("h2",mon));last=mon}
    const row=el("div","","race"),body=el("div"),a=el("a",r.name);
    a.href=r.url;a.target="_blank";a.rel="noopener";
    const wd="日一二三四五六"[new Date(r.date+"T00:00:00Z").getUTCDay()];
    row.append(el("div",`${r.date.slice(5).replace("-","/")}（${wd}）`,"day"),body);
    body.append(a,el("div",[r.place,r.distances.join(" / ")].filter(Boolean).join("｜"),"meta"),
      el("div",`報名（${r.source}）：${r.signup||"未註明"}${r.other?"｜"+r.other:""}`,"meta"));
    $("list").append(row);
  }
}
for(const id of ["q","region","dist","month"]) $(id).addEventListener("input",draw);
draw();
</script></body></html>
"""


def official(config, seen, today, fetch=web.fetch):
    """直接讀口袋名單官網；7 天內才出現的句子標成新消息。"""
    out = []
    for race in config["races"]:
        url = race["urls"][0]
        item = {"name": race["name"], "url": url, "lines": [], "error": False}
        try:
            lines, _ = web.parse(fetch(url), url)
            hits = list(dict.fromkeys(x[:160] for x in lines if KEYWORDS.search(x) and informative(x) and not dates.expired(x, today)))
            first = url not in seen
            record = seen.setdefault(url, {})
            for line in hits:
                record.setdefault(line, "" if first else today.isoformat())
                new = bool(record[line]) and (today - date.fromisoformat(record[line])).days < 7
                item["lines"].append({"text": line, "new": new})
            item["lines"].sort(key=lambda x: not x["new"])
            del item["lines"][6:]
        except Exception:
            item["error"] = True
        out.append(item)
    return sorted(out, key=lambda x: not any(l["new"] for l in x["lines"]))


def render(races, note, sites=()):
    data = json.dumps(races, ensure_ascii=False).replace("<", "\\u003c")
    sites = json.dumps(list(sites), ensure_ascii=False).replace("<", "\\u003c")
    return PAGE.replace("__NOTE__", note).replace("__SITES__", sites).replace("__DATA__", data)


def main():
    today = datetime.now(ZoneInfo("Asia/Taipei")).date()
    lists, status = [], []
    for name, parser in (("跑者廣場", parse_runner), ("RaceLink", parse_racelink)):
        try:
            found = list(parser(web.fetch(SOURCES[name]), today))
            if not found:
                raise RuntimeError("解析不到賽事")
            lists.append(found)
            status.append(f"{name} {len(found)} 場")
            print(name, len(found), found[0]["date"], "~", max(x["date"] for x in found))
        except Exception as e:
            status.append(f"{name} 讀取失敗")
            print(name, "失敗", e)
    if not lists:
        raise SystemExit("所有來源都讀不到，保留舊網頁")
    manual = json.loads((ROOT / "extra.json").read_text(encoding="utf-8"))
    races = merge([[x for x in manual if x["date"] >= today.isoformat()], *lists])
    note = (f"更新於 {today}｜{'、'.join(status)}，合併後 {len(races)} 場｜"
            "不保證完整，日期與報名狀態請以主辦單位公告為準")
    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    path = ROOT / "data" / "official.json"
    seen = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    sites = official(config, seen, today)
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(seen, ensure_ascii=False, indent=1), encoding="utf-8")
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "index.html").write_text(render(races, note, sites), encoding="utf-8")
    print("合併後", len(races))


if __name__ == "__main__":
    main()
