"""彙整全台賽事，產生 docs/index.html。執行：python -m marathon.listing"""
import json
import re
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

from . import dates, verify, web
from .main import KEYWORDS, informative

ROOT = Path(__file__).resolve().parent.parent
SOURCES = {
    "跑者廣場": "http://www.taipeimarathon.org.tw/contest.aspx",
    "RaceLink": "https://racelink.info/races",
    "ensage 自行車行事曆": "https://www.ensage.tours/zh-TW/blogs/cycling-event-calendar-2027",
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


def parse_cycling(html, today):
    """表格欄位：日期、主辦、名稱。該頁是 2027 年行事曆。"""
    base = SOURCES["ensage 自行車行事曆"]
    for r in rows(html):
        if len(r) < 3:
            continue
        m = re.match(r"(\d{1,2})/(\d{1,2})", r[0]["text"])
        name = r[2]["text"]
        if not m or r[1]["text"].lower() == "ensage" or re.search(r"滑雪|健行|鐵人三項（|鐵人三項\(", name):
            continue
        try:
            day = date(2027, int(m[1]), int(m[2]))
        except ValueError:
            continue
        if day >= today:
            yield {"date": day.isoformat(), "name": name, "url": safe_url(r[2]["href"], base),
                   "place": "", "distances": [], "signup": "請點連結確認",
                   "source": "ensage 自行車行事曆", "category": "bike"}


def category(item):
    if item.get("category"):
        return item["category"]
    name = item["name"]
    if TRI.search(name):
        return "tri"
    if re.search(r"長泳|泳渡|游泳", name):
        return "swim"
    if re.search(r"自行車|單車|公路車", name) or (
            re.search(r"雙塔|三塔|四塔|北高|四極|一騎|騎福|KOM|BIKE", name, re.I)
            and not re.search(r"馬拉松|超馬|路跑", name)):
        return "bike"
    if re.search(r"越野|山徑|天空跑|trail", name, re.I):
        return "trail"
    return "run"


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


JAPAN_URL = "https://marathon.sports-shirabe.com/dist-full/"


def parse_japan(html, today):
    """日本全馬清單；日期尚未公布（只寫上旬等）的不收。"""
    seen = set()
    for r in rows(html):
        if len(r) != 6:
            continue
        name, day, place, dist, deadline, link = (c["text"] for c in r)
        m = re.match(r"(\d{4})年(\d{1,2})月(\d{1,2})日", day)
        if not m:
            continue
        when = date(int(m[1]), int(m[2]), int(m[3]))
        if when < today or (name, when) in seen:
            continue
        seen.add((name, when))
        d = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日", deadline)
        closes = date(int(d[1]), int(d[2]), int(d[3])) if d else None
        if "受付終了" in deadline or (closes and closes < today):
            signup = f"已截止（{closes}）" if closes else "已截止"
        elif closes:
            signup = f"{'報名中，' if '受付中' in deadline else ''}截止 {closes}"
        elif "発表前" in deadline:
            signup = "簡章未公布"
        else:
            signup = "請看官網"
        url = r[5]["href"] or r[0]["href"] or JAPAN_URL
        yield {"date": when.isoformat(), "name": name, "url": urljoin(JAPAN_URL, url), "place": place,
               "distances": [x for x in dist.split("・") if x], "signup": signup,
               "source": "マラソン大会のしらべ帳", "category": "japan"}


def abroad(items):
    """國外賽事不走台灣的合併與過濾。"""
    return [{**o, "county": "", "region": "", "tri": False, "full": False, "half": False, "ultra": False}
            for o in items]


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
        o["category"] = category(o)
        o["tri"] = o["category"] == "tri"
        nums = []
        for d in o["distances"] if o["category"] in ("run", "trail") else []:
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
    return sorted(out, key=lambda o: (o["date"] or "9999", o["name"]))


PAGE = """<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>台灣運動賽事</title>
<style>
:root{color-scheme:light dark;--bg:#fbf6ef;--card:#fff;--text:#1d2433;--sub:#667089;--line:#efe2d2;--c:#c2570c}
@media(prefers-color-scheme:dark){:root{--bg:#10141d;--card:#1a2030;--text:#f5ece0;--sub:#9aa5bd;--line:#2b3448}}
*{box-sizing:border-box}[hidden]{display:none!important}
body{font-family:system-ui,"Noto Sans TC",sans-serif;max-width:860px;margin:auto;padding:12px 14px 40px;line-height:1.5;background:var(--bg);color:var(--text)}
a{color:var(--text);text-decoration:underline;text-decoration-color:#d9691c80;text-underline-offset:3px}.hero a,.links a,.links button,a.pic,a.pbtn{text-decoration:none}a:hover{text-decoration:underline}
.hero{position:relative;overflow:hidden;background:linear-gradient(120deg,#9a3412,#c2570c 55%,#f2ab3c);background-size:220% 220%;animation:flow 12s ease-in-out infinite alternate;color:#fff;border-radius:22px;padding:18px 18px 0}
.hero::before{content:"";position:absolute;inset:0;background:repeating-linear-gradient(115deg,transparent 0 26px,#ffffff14 26px 34px);pointer-events:none}
.hero>*{position:relative}
.track{height:44px;margin:10px -18px 0;background:#00000038;border-top:3px solid #fff8}
.track::after{content:"";position:absolute;left:0;right:0;top:50%;border-top:2px dashed #ffffff80}
.track span{position:absolute;z-index:1;top:6px;left:100%;font-size:1.5rem;animation:run 9s linear infinite}
.track span:nth-child(2){animation-duration:7s;animation-delay:-3s}.track span:nth-child(3){animation-duration:11s;animation-delay:-6s}
@keyframes run{to{left:-12%}}@keyframes flow{to{background-position:100% 100%}}
@keyframes in{from{opacity:0;transform:translateY(10px)}}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin:5px 0}
.chip{font-size:.75rem;font-weight:700;border-radius:999px;padding:1px 9px;background:#8892a826;color:var(--sub)}
.chip.go{background:#16a34a;color:#fff}.chip.soon{background:linear-gradient(90deg,#c2570c,#d9691c);color:#fff}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}.track span{display:none}}
.hero h1{font-size:1.85rem;font-weight:900;font-style:italic;letter-spacing:.02em;margin:0 0 4px;text-shadow:0 2px 8px #0004}.hero small{color:#fffc;display:block}
.links{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}
.links a,.links button{font:inherit;font-size:.9rem;color:#fff;background:#ffffff26;border:1px solid #ffffff55;border-radius:999px;padding:5px 13px;cursor:pointer}
.links button[aria-expanded=true]{background:#fff;color:#9a3412}
#pocket{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:4px 14px 12px;margin-top:10px}
h2{font-size:1.05rem;margin:1.3em 0 .5em}
.tabs{display:flex;flex-wrap:wrap;gap:6px;margin:14px 0 8px}
.tabs button{font:inherit;font-size:.92rem;padding:6px 13px;border:1px solid var(--line);border-radius:999px;background:var(--card);color:inherit;cursor:pointer}
.tabs button.on{background:var(--c);border-color:var(--c);color:#fff;font-weight:700}
.bar{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0}
input,select{font:inherit;padding:7px 10px;border:1px solid var(--line);border-radius:10px;background:var(--card);color:inherit}
input[type=search]{flex:1;min-width:180px}
.race{display:grid;grid-template-columns:62px 1fr;gap:12px;background:var(--card);border:1px solid var(--line);border-left:5px solid var(--c);border-radius:14px;padding:12px;margin:8px 0;box-shadow:0 1px 3px #0000000f;animation:in .35s ease both;transition:transform .15s,box-shadow .15s}
.race:hover{transform:translateY(-3px);box-shadow:0 8px 20px #00000022}.tabs button:active{transform:scale(.95)}
.race a{font-weight:700}
.day{align-self:start;text-align:center;background:var(--c);color:#fff;border-radius:10px;padding:6px 2px;font-weight:700;line-height:1.25;font-size:1.02rem}
.day span{display:block;font-size:.75rem;font-weight:500}
.meta,small{color:var(--sub);font-size:.86rem}
details summary{cursor:pointer;color:var(--text)}
</style></head><body>
<header class="hero">
<h1>🏃 台灣運動賽事</h1>
<small>__NOTE__</small>
<div class="links"><button id="pbtn" type="button" aria-expanded="false">⭐ 口袋名單公告</button><a href="history.html">📅 歷年賽事</a><a href="gear.html">👟 跑鞋與手錶</a></div>
<div class="track" aria-hidden="true"><span>🏃</span><span>🚴</span><span>🏃‍♀️</span></div>
</header>
<div id="pocket" hidden>
<h2>口袋名單：官網公告</h2>
<small>直接讀官網文字，可能含舊公告；「新」表示 7 天內才出現。讀不到或沒公告時請點進去看。</small>
<div id="sites"></div>
</div>
<div class="tabs" id="tabs"></div>
<small>報名狀態來自彙整網站，常有延遲。即使沒顯示「報名中」，也請點進報名頁確認。</small>
<div class="bar">
<input type="search" id="q" placeholder="搜尋名稱或地點">
<select id="region"><option value="">全部地區</option></select>
<select id="dist"><option value="">全部距離</option><option value="full">全馬</option><option value="half">半馬</option><option value="ultra">超馬</option></select>
<select id="month"><option value="">全部月份</option></select>
<label><input type="checkbox" id="open"> 隱藏已截止</label>
</div>
<div id="count"></div><div id="list"></div>
<script>
const races=__DATA__, $=id=>document.getElementById(id);
const el=(tag,text,cls)=>{const e=document.createElement(tag);if(text)e.textContent=text;if(cls)e.className=cls;return e};
const sites=__SITES__, reviews=__REVIEWS__;
const nnew=sites.filter(s=>s.lines.some(l=>l.new)).length;
if(nnew)$("pbtn").textContent+=`（🆕 ${nnew}）`;
$("pbtn").onclick=()=>{const p=$("pocket");p.hidden=!p.hidden;$("pbtn").setAttribute("aria-expanded",!p.hidden)};
const link=(text,url)=>{const a=el("a",text);a.href=url;a.target="_blank";a.rel="noopener";return a};
const search=q=>"https://www.google.com/search?q="+encodeURIComponent(q);
function review(r){
  const x=el("details","","meta"),v=reviews.find(v=>v.match.some(k=>r.name.startsWith(k)));
  const name=r.name.replace(/[（(].*$/,"").replace(/20\\d\\d/,"").trim();
  x.append(el("summary",v?"💬 跑者心得":"💬 找心得"));
  if(v){
    if(v.warn)x.append(el("div","⚠️ "+v.warn));
    for(const p of v.points)x.append(el("div","・"+p));
    const src=el("div","來源：");
    v.sources.forEach((s,i)=>src.append(i?"、":"",link(s.name,s.url)));
    x.append(src);
  }
  const more=el("div","更多：");
  more.append(link("中文心得",search(name+" 心得")));
  if(r.category==="japan")more.append("、",link("日文完走記",search(name+" 感想 完走記")));
  x.append(more);return x;
}
for(const s of sites){
  const d=el("details"),sum=el("summary",""),a=el("a","前往官網");
  const fresh=s.lines.some(l=>l.new);
  sum.textContent=`${fresh?"🆕 ":""}${s.name}${s.error?"（讀不到）":s.lines.length?"":"（沒抓到公告）"}`;
  a.href=s.url;a.target="_blank";a.rel="noopener";
  d.open=fresh;d.append(sum);
  for(const l of s.lines) d.append(el("div",(l.new?"【新】":"・")+l.text,"meta"));
  d.append(a);$("sites").append(d);
}
for(const r of ["北部","中部","南部","東部","離島","其他"]) $("region").add(new Option(r,r));
for(const m of [...new Set(races.filter(r=>r.date).map(r=>r.date.slice(0,7)))].sort()) $("month").add(new Option(m,m));
let tab="run";
const LOOK={run:["🏃","#c2570c"],trail:["⛰️","#2f8f4e"],tri:["🏊","#0f8f8a"],bike:["🚴","#7c3aed"],swim:["🌊","#0891b2"],major:["🏆","#b45309"],japan:["🌸","#d6457a"]};
const paint=()=>document.documentElement.style.setProperty("--c",LOOK[tab][1]);
paint();
for(const [id,label] of [["run","路跑"],["trail","越野跑"],["tri","鐵人三項"],["bike","自行車"],["swim","長泳"],["major","世界大滿貫"],["japan","日本全馬"]]){
  const b=el("button",`${LOOK[id][0]} ${label}（${races.filter(r=>r.category===id).length}）`,id===tab?"on":"");
  b.onclick=()=>{tab=id;paint();for(const x of $("tabs").children)x.className=x===b?"on":"";$("dist").value="";$("dist").hidden=id!=="run"&&id!=="trail";$("region").value="";$("region").hidden=id==="major"||id==="japan";draw()};
  $("tabs").append(b);
}
function draw(){
  const q=$("q").value.trim().replace(/台/g,"臺"),g=$("region").value,d=$("dist").value,m=$("month").value;
  const hit=races.filter(r=>r.category===tab&&(!q||(r.name+r.place).replace(/台/g,"臺").includes(q))&&(!g||r.region===g)&&(!d||r[d])&&(!m||r.date.startsWith(m))&&(!$("open").checked||!(r.verified?r.verified.status==="closed":/已截止|已額滿|已結束/.test(r.signup||""))));
  $("count").textContent=`共 ${hit.length} 場`;
  $("list").replaceChildren();
  let last="";
  for(const r of hit){
    const mon=r.date?r.date.slice(0,7):"日期待公告";
    if(mon!==last){$("list").append(el("h2",mon));last=mon}
    const row=el("div","","race"),body=el("div"),a=el("a",r.name);
    a.href=r.official===false?"https://www.google.com/search?q="+encodeURIComponent(r.name+" 報名 簡章 主辦"):r.url;a.target="_blank";a.rel="noopener";
    const when=r.date?`${r.date.slice(5).replace("-","/")}（${"日一二三四五六"[new Date(r.date+"T00:00:00Z").getUTCDay()]}）`:"待公告";
    const day=el("div",r.date?r.date.slice(5).replace("-","/"):"待公告","day");
    if(r.date)day.append(el("span","週"+when.slice(-2,-1)));
    row.append(day,body);
    const chips=el("div","","chips");
    if(r.date){const n=Math.round((Date.parse(r.date)-Date.parse(new Date().toLocaleDateString("en-CA",{timeZone:"Asia/Taipei"})))/864e5);
      chips.append(el("span",n<0?"已結束":n===0?"🔥 就是今天":`⏱️ 倒數 ${n} 天`,n>=0&&n<=30?"chip soon":"chip"))}
    const st=r.signup||"";
    const v=r.verified;
    if(v)chips.append(el("span",{open:"✅ 報名中（報名頁確認）",soon:"尚未開放（報名頁確認）",closed:"報名截止（報名頁確認）"}[v.status],v.status==="open"?"chip go":"chip"));
    else chips.append(el("span","❓ 報名狀態未核對","chip"));
    body.append(a,el("div",[r.place&&"📍 "+r.place,r.distances.join(" / ")].filter(Boolean).join("｜"),"meta"),chips,
      el("div",v?`依據（${v.date} 查）：${v.line}`:r.source==="人工整理"?`人工整理：${r.signup||"未註明"}，請以官網為準`:`${r.source}轉載（未向主辦核對，可能過時）：${r.signup||"未註明"}${r.other?"｜"+r.other:""}`,"meta"));
    if(r.official===false)body.append(el("div","⚠️ 沒有主辦或報名網址，點名稱會用 Google 搜尋","meta"));
    const more=(t,u)=>{const x=el("a",t);x.href=u;x.target="_blank";x.rel="noopener";body.append(x,"　")};
    if(!v&&r.found)body.append(el("div","🔎 "+r.found+"（未開啟原頁核對，請點進去確認）","meta"));
    if(r.reg_page&&r.reg_page!==r.url)more("📝 報名頁",r.reg_page);
    if(!v&&!r.reg_page&&r.category!=="major"&&r.category!=="japan")more("🔎 在伊貝特找","https://www.google.com/search?q="+encodeURIComponent("site:bao-ming.com "+r.name));
    if(r.category==="major"||r.category==="japan")body.append(review(r));
    $("list").append(row);
  }
}
for(const id of ["q","region","dist","month","open"]) $(id).addEventListener("input",draw);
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


def render(races, note, sites=(), reviews=None):
    if reviews is None:
        path = ROOT / "reviews.json"
        reviews = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    reviews = json.dumps(reviews, ensure_ascii=False).replace("<", "\\u003c")
    data = json.dumps(races, ensure_ascii=False).replace("<", "\\u003c")
    sites = json.dumps(list(sites), ensure_ascii=False).replace("<", "\\u003c")
    return PAGE.replace("__NOTE__", note).replace("__SITES__", sites).replace("__REVIEWS__", reviews).replace("__DATA__", data)


def main():
    today = datetime.now(ZoneInfo("Asia/Taipei")).date()
    lists, status = [], []
    for name, parser in (("跑者廣場", parse_runner), ("RaceLink", parse_racelink),
                         ("ensage 自行車行事曆", parse_cycling)):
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
    manual = [x for x in manual if not x["date"] or x["date"] >= today.isoformat()]
    foreign = ("major", "japan")
    races = merge([[x for x in manual if x.get("category") not in foreign], *lists])
    extra = [x for x in manual if x.get("category") in foreign]
    try:
        found = list(parse_japan(web.fetch(JAPAN_URL), today))
        if not found:
            raise RuntimeError("解析不到賽事")
        extra += found
        status.append(f"日本全馬 {len(found)} 場")
    except Exception as e:
        status.append("日本全馬讀取失敗")
        print("日本全馬失敗", e)
    races = sorted(races + abroad(extra), key=lambda o: (o["date"] or "9999", o["name"]))
    verify.apply(races, today)
    note = (f"更新於 {today}｜{'、'.join(status)}，共 {len(races)} 場｜"
            "不保證完整，日期與報名狀態請以主辦單位公告為準")
    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    path = ROOT / "data" / "official.json"
    seen = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    sites = official(config, seen, today)
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(seen, ensure_ascii=False, indent=1), encoding="utf-8")
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "index.html").write_text(render(races, note, sites), encoding="utf-8")
    from . import history
    past = history.add(history.load(), races, today)
    history.save(past)
    history.build(past, today)
    print("合併後", len(races))


if __name__ == "__main__":
    main()
