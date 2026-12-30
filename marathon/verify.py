"""到各賽事的主辦／報名頁面核對報名狀態。轉載網站（跑者廣場等）不算數。

寧可回答「不知道」，也不猜：只認「寫明年份的報名起訖日」或「已截止」字樣。
"""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from . import dates, web

PATH = Path(__file__).resolve().parent.parent / "data" / "verified.json"
LINKS = PATH.parent.parent / "reg_links.json"
NOT_OFFICIAL = ("taipeimarathon.org.tw", "racelink.info", "running.biji.co", "ensage.tours",
                "facebook.com", "instagram.com")
LABEL = re.compile(r"報名(時間|日期|期間|期限)|開放報名|受理報名|線上報名")
OTHER = re.compile(r"領取|寄送|退費|成績|補寄|更改|修改|轉讓")
CLOSED = re.compile(r"^[\W_]*(本?(活動|賽事))?(報名已(截止|結束)|已截止(報名)?|已結束報名)[\W_]*$")


def official_url(url):
    host = (urlsplit(url).hostname or "").lower()
    return bool(host) and not any(host == h or host.endswith("." + h) for h in NOT_OFFICIAL)


def judge(lines, today):
    """回傳 (open/soon/closed, 依據原文) 或 None。"""
    ranges, closed = [], None
    for i, line in enumerate(lines):
        if CLOSED.match(line):
            closed = closed or line
        if not LABEL.search(line) or OTHER.search(line):
            continue
        text = line
        if len(dates.all_dates(text)) < 2 and i + 1 < len(lines):
            text = f"{line} {lines[i + 1]}"
        days = dates.all_dates(text)
        if len(days) == 2 and None not in days and days[0] <= days[1] and not OTHER.search(text):
            ranges.append((days[0], days[1], text[:120]))
    now = [r for r in ranges if r[0] <= today <= r[1]]
    if now:
        return None if closed else ("open", now[0][2])
    if closed:
        return "closed", closed
    later = [r for r in ranges if r[0] > today]
    if later:
        return "soon", min(later)[2]
    # 只看到早鳥期間過了，不代表一般報名也結束
    full = [r for r in ranges if "早鳥" not in r[2]]
    if full:
        return "closed", max(full, key=lambda r: r[1])[2]
    return None


# 可以讓程式讀取的報名網站列表。伊貝特（bao-ming.com）有防機器人驗證，不抓。
PLATFORMS = ("https://irunner.biji.co/list", "https://www.joinnow.com.tw/")


def norm(name):
    """去掉年份、屆次、空白與標點，留下可比對的名稱。"""
    name = re.sub(r"20\d\d|1[12]\d年度?|第[\d一二三四五六七八九十]+屆|年", "", name.replace("臺", "台"))
    return re.sub(r"[\W_]+", "", name).upper()


def years(name):
    return set(re.findall(r"20\d\d", name))


def listings(fetch):
    out = []
    for url in PLATFORMS:
        try:
            _, links = web.parse(fetch(url), url)
        except Exception as e:
            print("報名網站讀取失敗", url, e)
            continue
        out += [(t, u) for t, u in links if len(norm(t)) >= 6 and official_url(u)]
    return out


def find_page(race, pages):
    """名稱相符的報名頁；有兩個以上不同網址就當作分不出來。"""
    mine, year = norm(race["name"]), race.get("date", "")[:4]
    found = set()
    for title, url in pages:
        if years(title) and year not in years(title):
            continue
        other = norm(title)
        # 列表的連結文字常在賽事名稱後面接主辦單位和日期
        if len(mine) >= 6 and other.startswith(mine):
            found.add(url)
    return found.pop() if len(found) == 1 else None


def add_links(races, path=LINKS):
    """人工用網頁搜尋找到的報名頁（例如程式讀不到的伊貝特），只提供連結和查到的摘要。"""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    for r in races:
        for x in data["links"]:
            if norm(x["match"]) in norm(r["name"]):
                r["reg_page"] = x["url"]
                if x.get("note"):
                    r["found"] = f"網頁搜尋（{data['found']}）：{x['note']}"
                if not official_url(r.get("url", "")):
                    r["url"] = x["url"]
                break


def check(url, today, fetch):
    if "bao-ming.com" in url:  # 有防機器人驗證，不抓
        return None
    try:
        lines, _ = web.parse(fetch(url), url)
    except Exception as e:
        print("核對失敗", url, e)
        return None
    return judge(lines, today)


def apply(races, today, fetch=web.fetch, path=PATH):
    """替尚未舉行的台灣賽事加上 verified 欄位。查不到的不加。"""
    try:
        cache = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    upcoming = [r for r in races if r.get("category") not in ("major", "japan")
                and r.get("date", "") >= today.isoformat()]
    pages = listings(fetch)
    for r in upcoming:
        page = find_page(r, pages)
        if page and page != r.get("url"):
            r["reg_page"] = page
            if not official_url(r.get("url", "")):
                r["url"] = page
    add_links(upcoming)
    def candidates(r):
        """先查報名頁；查不出結果或不能抓，再查原本的主辦網址。"""
        out = []
        for u in (r.get("reg_page"), r.get("url", "")):
            if u and official_url(u) and "bao-ming.com" not in u and u not in out:
                out.append(u)
        return out

    fresh = (today - timedelta(days=7)).isoformat()
    recent_closed = lambda u: cache.get(u, {}).get("status") == "closed" and cache[u]["date"] > fresh
    urls = sorted({u for r in upcoming for u in candidates(r)})
    todo = [u for u in urls if not recent_closed(u)]
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda u: check(u, today, fetch), todo))
    for url, got in zip(todo, results):
        if got:
            cache[url] = {"status": got[0], "line": got[1], "date": today.isoformat()}
        else:
            cache.pop(url, None)  # 今天查不到就不沿用舊結果
    # 同一個網址掛了好幾場（通常是主辦的首頁），無法分辨是哪一場
    names = {}
    for r in upcoming:
        for u in candidates(r):
            names.setdefault(u, set()).add(norm(r["name"]))
    for r in races:
        r["official"] = official_url(r.get("url", ""))
    targets = [r for r in upcoming if candidates(r)]
    for r in targets:
        for u in candidates(r):
            if u in cache and len(names[u]) == 1:
                r["verified"] = cache[u]
                break
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({u: v for u, v in cache.items() if u in set(urls)}, ensure_ascii=False, indent=1),
                    encoding="utf-8")
    done = sum("verified" in r for r in targets)
    print(f"報名頁核對：{done}/{len(targets)} 場有結果")
    return done
