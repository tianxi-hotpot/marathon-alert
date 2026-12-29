"""跑鞋與運動手錶比較頁，以及從國外評測網站的 RSS 抓新品消息。"""
import json
import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FEEDS = {
    "Believe in the Run": "https://believeintherun.com/feed/",
    "Doctors of Running": "https://www.doctorsofrunning.com/feed/",
    "RoadTrailRun": "https://www.roadtrailrun.com/feeds/posts/default?alt=rss",
    "DC Rainmaker": "https://www.dcrainmaker.com/feed",
    "the5krunner": "https://the5krunner.com/feed/",
}
WATCH_FEEDS = ("DC Rainmaker", "the5krunner")
WATCH = re.compile(r"\b(garmin|coros|suunto|polar|apple watch|amazfit)\b", re.I)
WATCH_NEWS = re.compile(r"review|launch|announc|releas", re.I)
NOT_WATCH = re.compile(r"deal|sale|black friday|cyber|£|\$|% off|podcast|edge \d|varia|radar|ring\b|bike computer", re.I)
BRANDS = re.compile(r"\b(nike|adidas|asics|new balance|saucony|hoka|brooks|mizuno|puma|on cloud\w*|salomon|altra|"
                    r"la sportiva|nnormal|topo|merrell|norda|diadora|mount to coast)\b", re.I)
NOT_SHOE = re.compile(r"\b(vest|jacket|pant|short|shirt|sock|bag|pack|watch|headlamp|glass|sunglass|pole|bike|saddle|"
                      r"apparel|podcast|awards?|of the year)", re.I)
TRAIL = re.compile(r"trail|越野|speedgoat|peregrine|cascadia|trabuco|lone peak|speedcross|zegama|agravic|prodigio", re.I)


def pub_date(item):
    try:
        return parsedate_to_datetime(item.findtext("pubDate")).date().isoformat()
    except (TypeError, ValueError):
        return ""


TAGS = {"road": "路跑鞋", "trail": "越野鞋", "watch": "手錶"}


def parse_feed(xml, source):
    for item in ET.fromstring(xml.lstrip("\ufeff \r\n\t")).iter("item"):
        title = " ".join((item.findtext("title") or "").split())
        cats = [c.text or "" for c in item.findall("category")]
        link = (item.findtext("link") or "").strip()
        if not (title and link):
            continue
        if source in WATCH_FEEDS:
            if not (WATCH.search(title) and WATCH_NEWS.search(title)) or NOT_WATCH.search(title):
                continue
            yield {"title": title, "url": link, "date": pub_date(item), "source": source, "kind": "watch"}
            continue
        if source == "Believe in the Run":
            wanted = any("Running Shoes" in c for c in cats)
        else:
            wanted = "review" in title.lower() and bool(BRANDS.search(title))
        if not wanted or NOT_SHOE.search(title):
            continue
        yield {"title": title, "url": link, "date": pub_date(item), "source": source,
               "kind": "trail" if TRAIL.search(title + " " + " ".join(cats)) else "road"}


def news(state, fetch):
    """回傳要發送的訊息；第一次只記錄現有文章，不洗版。"""
    found, ok = [], []
    for source, url in FEEDS.items():
        try:
            found += parse_feed(fetch(url), source)
            ok.append(source)
        except Exception as e:
            print(f"裝備消息來源 {source} 讀取失敗：{e}")
    if not ok:
        return []
    old = state.get("gear_news", [])
    known = {x["url"] for x in old}
    started = state.setdefault("gear_sources", [])
    new = [x for x in found if x["url"] not in known]
    send = [x for x in new if x["source"] in started]  # 每個來源第一次讀到時只建檔
    state["gear_news"] = sorted(new + old, key=lambda x: x["date"], reverse=True)[:200]
    first = not started
    started.extend(s for s in ok if s not in started)
    if first:
        return ["✅ 跑鞋與手錶消息追蹤啟用，之後有新品評測會通知（英文，來自國外網站）"]
    if not send:
        return []
    lines = [f"・[{TAGS[x['kind']]}] {x['title']}\n　{x['url']}" for x in send[:10]]
    more = f"\n另有 {len(send) - 10} 篇，請看網頁" if len(send) > 10 else ""
    return ["🆕 跑鞋／手錶新品消息（海外資訊，台灣上市時間可能不同）\n" + "\n".join(lines) + more]


PAGE = """<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>跑鞋與手錶比較</title>
<style>
:root{color-scheme:light dark;--bg:#fbf6ef;--card:#fff;--text:#1d2433;--sub:#667089;--line:#efe2d2;--c:#c2570c}
@media(prefers-color-scheme:dark){:root{--bg:#10141d;--card:#1a2030;--text:#f5ece0;--sub:#9aa5bd;--line:#2b3448}}
*{box-sizing:border-box}[hidden]{display:none!important}
body{font-family:system-ui,"Noto Sans TC",sans-serif;max-width:860px;margin:auto;padding:12px 14px 40px;line-height:1.5;background:var(--bg);color:var(--text)}
a{color:var(--text);text-decoration:underline;text-decoration-color:#d9691c80;text-underline-offset:3px}.hero a,.links a,.links button,a.pic,a.pbtn{text-decoration:none}a:hover{text-decoration:underline}
.hero{position:relative;overflow:hidden;background:linear-gradient(120deg,#9a3412,#c2570c 55%,#f2ab3c);color:#fff;border-radius:22px;padding:16px 18px}
.hero::before{content:"";position:absolute;inset:0;background:repeating-linear-gradient(115deg,transparent 0 26px,#ffffff14 26px 34px);pointer-events:none}
.hero>*{position:relative}
.hero h1{font-size:1.7rem;font-weight:900;font-style:italic;margin:6px 0 4px}.hero small{color:#fffc;display:block}
.hero a{display:inline-block;color:#fff;background:#ffffff26;border:1px solid #ffffff55;border-radius:999px;padding:4px 13px;font-size:.9rem}
h2{font-size:1.1rem;margin:1.4em 0 .5em;border-left:5px solid var(--c);padding-left:9px}
input,select,button{font:inherit;padding:7px 12px;border:1px solid var(--line);border-radius:999px;background:var(--card);color:var(--text)}
button{cursor:pointer}button:disabled{opacity:.35}button.on{background:var(--c);border-color:var(--c);color:#fff;font-weight:700}
.bar{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0}input[type=search]{flex:1;min-width:180px}
.meta,small{color:var(--sub);font-size:.86rem}
.race,.shoe,.news{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px;margin:8px 0;box-shadow:0 1px 3px #0000000f;animation:in .35s ease both;transition:transform .15s,box-shadow .15s}
.race{border-left:5px solid var(--k,var(--c))}.race a,.news a{font-weight:700}
.race:hover,.shoe:hover{transform:translateY(-3px);box-shadow:0 8px 20px #00000022}
@keyframes in{from{opacity:0;transform:translateY(10px)}}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
.shoe{display:flex;gap:12px;align-items:flex-start}.shoe input{width:22px;height:22px;flex:none;accent-color:var(--c)}.info{flex:1;min-width:0}
.yen{font-weight:700;font-size:.92rem}
.guide{margin:12px 0}.guide summary{display:inline-block;cursor:pointer;list-style:none;padding:8px 16px;border-radius:999px;background:#c2570c;color:#fff;font-weight:700}.guide summary::-webkit-details-marker{display:none}.guide summary::after{content:" ▾"}.guide[open] summary::after{content:" ▴"}.guide[open] summary{margin-bottom:8px}
.pic{flex:none;width:84px;height:84px;border-radius:12px;background:linear-gradient(135deg,#ffedd5,#fef3c7);display:flex;flex-direction:column;align-items:center;justify-content:center;font-size:.75rem;color:#4b5563;overflow:hidden}
.pic img{width:100%;height:100%;object-fit:contain;background:#fff}.icon{font-size:2rem;line-height:1.2}
.wrap{overflow-x:auto}table{border-collapse:collapse;width:100%;background:var(--card)}td,th{border:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top;font-size:.9rem}th{background:#c2570c1f}
</style></head><body>
<header class="hero"><a href="index.html">← 賽事</a>
<h1>👟 跑鞋與手錶比較</h1>
<small>型號整理於 __CHECKED__，新一代推出後需手動更新。落差、續航與價格只填有查到的；價格是美國參考價（美元），台灣售價不同。舊款的美元價是上市定價，現在通常買得到更低。日圓是查到的日本定價（含稅），沒查到的不填，店家折扣價可能更低。</small></header>
<details class="guide"><summary>💡 什麼情境選哪一類</summary>
<div class="wrap"><table>
<tr><th>情境</th><th>建議類型</th></tr>
<tr><td>剛開始跑、只買一雙</td><td>日常慢跑；需要支撐再選穩定支撐</td></tr>
<tr><td>恢復跑、長距離慢跑（LSD）</td><td>緩震長跑</td></tr>
<tr><td>間歇、節奏跑</td><td>速度訓練</td></tr>
<tr><td>半馬、全馬比賽</td><td>競賽碳板（先在訓練穿過，別比賽當天才開箱）</td></tr>
<tr><td>郊山、步道</td><td>全能越野；泥濘選深鞋齒；超長距離選緩震款</td></tr>
<tr><td>第一支運動錶、預算有限</td><td>入門款；要玩三鐵看「高性價比三鐵」</td></tr>
<tr><td>三鐵</td><td>需要多項運動（鐵人）模式；長距離要先看續航</td></tr>
</table></div>
<small>續航是各家在不同定位模式下的數字，不能直接比。腳型差異很大，下單前建議實穿。有傷痛或明顯足內旋，請找醫師或物理治療師評估。</small></details>
<h2>比較</h2>
<small>勾 2–3 個就會並排比較。</small>
<div class="wrap" id="compare"></div>
<div class="bar" id="kinds"></div>
<div class="bar"><select id="cat"></select><select id="brand"></select><select id="gen"><option value="">現行＋舊款</option><option value="now">只看現行款</option><option value="old">只看舊款</option></select></div>
<div id="list"></div>
<h2>最新評測／消息</h2>
<div id="news"></div>
<script>
const items=__ITEMS__,news=__NEWS__,$=id=>document.getElementById(id);
const el=(t,text,cls)=>{const e=document.createElement(t);if(text)e.textContent=text;if(cls)e.className=cls;return e};
const picked=[],name=s=>`${s.brand} ${s.model}`,specName=()=>kind==="watch"?"GPS 續航":"落差",usd=s=>s.usd===null?"—":"US$"+s.usd,jpy=s=>s.jpy?"¥"+s.jpy.toLocaleString("en-US"):"—";
const photos=s=>"https://www.google.com/search?tbm=isch&q="+encodeURIComponent(name(s));
const search=s=>"https://www.google.com/search?q="+encodeURIComponent(name(s)+" 台灣 價格");
let kind="road";
function compare(){
  const box=$("compare");box.replaceChildren();
  if(picked.length<2)return;
  const t=el("table");
  for(const [label,f] of [["型號",name],["類型",s=>s.cat],["世代",s=>s.prev||"現行款"],["適合時機",s=>s.use],["特色",s=>s.note],[specName(),s=>s.spec],["美國參考價",usd],["日本定價（含稅）",jpy]]){
    const tr=el("tr");tr.append(el("th",label));
    for(const s of picked)tr.append(el("td",f(s)));
    t.append(tr);
  }
  box.append(t);
}
function options(){
  $("gen").hidden=kind==="watch";
  const mine=items.filter(s=>s.kind===kind);
  for(const [id,all,key] of [["cat","全部類型","cat"],["brand","全部品牌","brand"]]){
    $(id).replaceChildren(new Option(all,""),...[...new Set(mine.map(s=>s[key]))].map(v=>new Option(v,v)));
  }
}
function draw(){
  $("list").replaceChildren();
  for(const s of items.filter(s=>s.kind===kind&&(!$("cat").value||s.cat===$("cat").value)&&(!$("brand").value||s.brand===$("brand").value)&&(s.kind==="watch"||!$("gen").value||($("gen").value==="old")===!!s.prev))){
    const row=el("div","","shoe"),box=el("input"),body=el("div","","info"),a=el("a","💰 查台灣價格");
    const pic=el("a","","pic");pic.href=photos(s);pic.target="_blank";pic.rel="noopener";pic.title="看照片 "+name(s);
    const holder=()=>[el("span",{road:"👟",trail:"🥾",watch:"⌚"}[s.kind],"icon"),el("span","看照片")];
    if((s.img||"").startsWith("https://")||(s.img||"").startsWith("img/")){
      const im=el("img");im.alt=name(s);im.loading="lazy";
      im.onerror=()=>{pic.href=photos(s);pic.title="看照片 "+name(s);pic.replaceChildren(...holder())};
      im.src=s.img;pic.append(im);
      if(s.page&&!s.credit){pic.href=s.page;pic.title="圖片來自官網 "+name(s)}
    }else pic.append(...holder());
    box.type="checkbox";box.checked=picked.includes(s);box.setAttribute("aria-label","比較 "+name(s));
    box.onchange=()=>{
      if(box.checked){picked.push(s);if(picked.length>3)picked.shift()}else picked.splice(picked.indexOf(s),1);
      compare();draw();
    };
    a.href=search(s);a.target="_blank";a.rel="noopener";
    body.append(el("strong",name(s)),el("div",`${s.cat}｜${s.use}`),el("div",`${s.note}｜${specName()} ${s.spec}｜${usd(s)}`,"meta"));
    if(s.jpy)body.append(el("div","🇯🇵 日本定價 "+jpy(s)+"（含稅）","yen"));
    body.append(a);
    if(s.img&&(s.credit||s.page))body.append(el("div",s.credit?"照片："+s.credit:"照片來自品牌官網，點圖前往","meta"));
    if(s.kind!=="watch"){const j=el("a","🇯🇵 查日本價格");j.href="https://www.google.com/search?q="+encodeURIComponent(name(s)+" 価格 税込");j.target="_blank";j.rel="noopener";body.append("　",j)}
    row.append(pic,body,box);$("list").append(row);
  }
}
for(const [id,label] of [["road","路跑鞋"],["trail","越野跑鞋"],["watch","運動手錶"]]){
  const b=el("button",label,id===kind?"on":"");
  b.onclick=()=>{kind=id;for(const x of $("kinds").children)x.className=x===b?"on":"";picked.length=0;compare();options();draw();drawNews()};
  $("kinds").append(b);
}
function drawNews(){
$("news").replaceChildren();
for(const n of news.filter(n=>n.kind===kind).slice(0,20)){
  const d=el("div","","news"),a=el("a",n.title);a.href=/^https?:/.test(n.url)?n.url:"#";a.target="_blank";a.rel="noopener";
  d.append(a,el("div",`${n.date}｜${n.source}`,"meta"));$("news").append(d);
}
if(!$("news").children.length)$("news").textContent="目前沒有新消息。";
}
$("cat").onchange=$("brand").onchange=$("gen").onchange=draw;
options();draw();drawNews();
</script></body></html>
"""


def build(state):
    """寫出 docs/gear.html。"""
    data = json.loads((ROOT / "gear.json").read_text(encoding="utf-8"))
    try:
        photos = json.loads((ROOT / "data" / "photos.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        photos = {}
    for item in data["items"]:
        got = photos.get(f"{item['brand']} {item['model']}", {})
        if got.get("page") and got["page"] == item.get("page"):
            item["img"] = got["img"]
    safe = lambda x: json.dumps(x, ensure_ascii=False).replace("<", "\\u003c")
    html = (PAGE.replace("__CHECKED__", data["checked"]).replace("__ITEMS__", safe(data["items"]))
            .replace("__NEWS__", safe(state.get("gear_news", []))))
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "gear.html").write_text(html, encoding="utf-8")
