"""每天跑一次：python -m marathon.main [--dry-run]"""
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import calendar_file, dates, web, gear, photos, verify

ROOT = Path(__file__).resolve().parent.parent
KEYWORDS = re.compile(r"報名|早鳥|抽籤|登記|額滿|簡章|截止")
REMIND_DAYS = {"reg_open": (1, 0), "early_bird_end": (3, 1, 0), "reg_close": (3, 1, 0), "lottery": (0,)}


def wanted(race, f):
    """資料不明（空值）的賽事一律保留，避免漏掉。"""
    if f.get("regions") and race.get("region") not in f["regions"]:
        return False
    if f.get("distances") and race.get("distances") and not set(f["distances"]) & set(race["distances"]):
        return False
    if f.get("aims_only") and not race.get("aims"):
        return False
    need, have = f.get("min_cutoff_hours"), race.get("cutoff_hours")
    return not (need and have and have < need)


def informative(line):
    """濾掉「報名查詢」這類選單文字。"""
    return len(line) >= 10 or any(c.isdigit() for c in line) or "額滿" in line


def link(url):
    """轉載網站的整理頁不當成賽事連結附上。"""
    return url if verify.official_url(url) else "（來源沒有提供主辦或報名網址）"


def check_race(race, state, today, fetch):
    messages = []
    for url in race["urls"]:
        s = state["pages"].setdefault(url, {"seen": None, "fails": 0})
        try:
            lines, _ = web.parse(fetch(url), url)
            if sum(map(len, lines)) < 50:
                raise RuntimeError("頁面幾乎沒有文字（可能要靠 JavaScript 顯示）")
        except Exception as e:
            s["fails"] += 1
            # 連續第 2 天失敗時通知，之後每週提醒一次
            if s["fails"] == 2 or s["fails"] % 7 == 0:
                messages.append(f"⚠️ {race['name']} 已連續 {s['fails']} 天讀不到，請自己看一下：{url}\n{e}")
            continue
        s["fails"] = 0
        hits = list(dict.fromkeys(x[:200] for x in lines if KEYWORDS.search(x) and informative(x)))
        hits = [x for x in hits if not dates.expired(x, today)]
        first = s["seen"] is None
        new = [x for x in hits if x not in (s["seen"] or [])]
        s["seen"] = ((s["seen"] or []) + new)[-500:]
        if first:  # 第一次只寄寫明未來日期的，避免整批舊公告
            new = [x for x in new if dates.has_future(x, today)]
        for line in new:
            day = dates.opening_date(line, today)
            if day:
                state["detected"][f"{race['id']}|{day.isoformat()}"] = {"name": race["name"], "line": line, "url": url}
        if new:
            title = "目前頁面上的報名資訊" if first else "有新消息"
            body = "\n".join("・" + x for x in new[:8])
            more = f"\n（另有 {len(new) - 8} 行）" if len(new) > 8 else ""
            messages.append(f"📢 {race['name']}：{title}\n{body}{more}\n{url}")
    return messages


def check_triathlon(state, today, fetch, manual):
    """彙整所有來源的鐵人賽：出現新的就通知，已知截止日會提前提醒。"""
    from . import listing
    lists, messages = [[x for x in manual if x["date"] >= today.isoformat()]], []
    for name, parser in (("跑者廣場", listing.parse_runner), ("RaceLink", listing.parse_racelink)):
        try:
            lists.append(list(parser(fetch(listing.SOURCES[name]), today)))
        except Exception as e:
            print(f"鐵人賽來源 {name} 讀取失敗：{e}")
    seen = state.setdefault("triathlon", [])
    new = []
    for race in listing.merge(lists):
        if not race["tri"] or any(listing.same(race, s) for s in seen):
            continue
        seen.append({"date": race["date"], "name": race["name"]})
        if not dates.ENDED.search(race["signup"]):
            new.append(f"・{race['date']} {race['name']}\n　報名：{race['signup'] or '未註明'}（轉載，未核對）\n　{link(race['url'])}")
    for i in range(0, len(new), 8):
        messages.append("🏊 鐵人賽（報名狀態請點連結確認）\n" + "\n".join(new[i:i + 8]))
    for race in manual:
        if race.get("reg_close"):
            left = (date.fromisoformat(race["reg_close"]) - today).days
            if left in REMIND_DAYS["reg_close"]:
                when = "今天" if left == 0 else f"{left} 天後"
                messages.append(f"⏰ {race['name']}：{when}報名截止（{race['reg_close']}，可能提前額滿）\n{race['url']}")
    return messages


FIELDS = {"date": "日期", "place": "地點", "signup": "報名（轉載，未核對）"}


def check_changes(state, today, fetch):
    """路跑與越野跑逐場比對：新賽事、日期、地點、報名時間有變就通知。"""
    from . import listing
    old = state.get("races")
    first, old = old is None, old or {}
    messages, news, changes, main_list = [], [], [], []
    for source, parser in (("跑者廣場", listing.parse_runner), ("RaceLink", listing.parse_racelink)):
        try:
            items = list(parser(fetch(listing.SOURCES[source]), today))
            if not items:
                raise RuntimeError("解析不到賽事（網站可能改版）")
        except Exception as e:
            messages.append(f"⚠️ {source} 今天讀不到，無法比對變動：{e}")
            continue
        names = [x["name"] for x in items]
        for x in items:
            if listing.category(x) not in ("run", "trail") or listing.OVERSEAS.search(x["name"]):
                continue
            # 同名多場（例如兩天賽事）才把日期放進識別碼
            key = f"{source}|{x['name']}" + (f"|{x['date']}" if names.count(x["name"]) > 1 else "")
            now = {"date": x["date"], "place": x["place"],
                   "signup": re.sub(r"[（(].*?[）)]", "", x["signup"]).strip()}
            before, old[key] = old.get(key), now
            # RaceLink 只用來補跑者廣場沒有的賽事，以及回報「開始報名」
            twin = source == "RaceLink" and any(listing.same(x, y) for y in main_list)
            ended = dates.ENDED.search(now["signup"])
            if before is None:
                if not twin and not ended:
                    news.append(f"🆕 {x['name']}\n　{x['date']}｜{x['place']}\n　報名：{now['signup'] or '未註明'}（{source}轉載，未核對）\n　{link(x['url'])}")
                continue
            diff = [k for k in FIELDS if before[k] != now[k]]
            if twin:
                diff = [k for k in diff if k == "signup" and now[k] == "報名中"]
            if ended and diff == ["signup"]:  # 只是變成截止就不打擾
                diff = []
            if diff:
                lines = "\n".join(f"　{FIELDS[k]}：{before[k] or '未註明'} → {now[k] or '未註明'}" for k in diff)
                changes.append(f"✏️ {x['name']}（{source}）\n{lines}\n　{link(x['url'])}")
        if source == "跑者廣場":
            main_list = items
    cutoff = (today - timedelta(days=1)).isoformat()
    state["races"] = {k: v for k, v in old.items() if v["date"] >= cutoff}
    if first:
        return messages + [f"✅ 路跑變動追蹤啟用，目前記錄 {len(state['races'])} 筆。之後有新增或異動才通知。"]
    found = changes + news
    return messages + ["\n".join(found[i:i + 8]) for i in range(0, len(found), 8)]


def reminders(races, state, today):
    out = []
    for r in races:
        for key, offsets in REMIND_DAYS.items():
            if r.get(key):
                left = (date.fromisoformat(r[key]) - today).days
                if left in offsets:
                    when = "今天" if left == 0 else f"{left} 天後"
                    out.append(f"⏰ {r['name']}：{when}{calendar_file.LABELS[key]}（{r[key]}）\n{r['urls'][0]}")
    ids = {r["id"] for r in races}
    for key, info in state["detected"].items():
        race_id, day = key.split("|")
        left = (date.fromisoformat(day) - today).days
        if race_id in ids and left in (1, 0):
            when = "今天" if left == 0 else "明天"
            out.append(f"⏰ {info['name']}：{when}可能開放報名（程式自動判讀，請核對）\n{info['line']}\n{info['url']}")
    return out


def run(config, state, today, fetch=web.fetch, manual=None):
    for k in ("pages", "detected"):
        state.setdefault(k, {})
    state.setdefault("conflicts", [])
    races = [r for r in config["races"] if wanted(r, config["filters"])]
    messages = []
    for r in races:
        messages += check_race(r, state, today, fetch)
    messages += reminders(races, state, today)
    if manual is not None:
        messages += check_triathlon(state, today, fetch, manual)
        messages += check_changes(state, today, fetch)
    still_open = [r for r in races if not re.search("已截止|已額滿|抽籤已公布", r.get("note", ""))
                  and not (r.get("reg_close") and r["reg_close"] < today.isoformat())]
    for c in calendar_file.conflicts(still_open, today):
        if c not in state["conflicts"]:
            state["conflicts"].append(c)
            messages.append("📅 " + c)
    return messages, calendar_file.build(races)


def send(text):
    """傳給所有收件者，回傳失敗的是第幾個；全部失敗才中止。"""
    token, chat = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (token and chat):
        raise SystemExit("缺少 TELEGRAM_TOKEN 或 TELEGRAM_CHAT_ID（想先試跑請加 --dry-run）")
    chats = [x.strip() for x in chat.split(",") if x.strip()]  # 多個收件者用逗號分隔
    failed = []
    for n, one in enumerate(chats, 1):
        try:
            for i in range(0, len(text), 4000):
                data = urllib.parse.urlencode({"chat_id": one, "text": text[i:i + 4000],
                                               "disable_web_page_preview": "true"}).encode()
                urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", data, timeout=30).close()
        except Exception as e:
            failed.append(n)  # 不印網址與 id，只印 Telegram 回的原因
            reason = type(e).__name__
            if isinstance(e, urllib.error.HTTPError):
                try:
                    reason = f"{e.code} {json.load(e)['description']}"
                except Exception:
                    reason = str(e.code)
            print(f"Telegram 第 {n} 個收件者（共 {len(chats)} 個）傳送失敗：{reason}", flush=True)
    if len(failed) == len(chats):
        raise SystemExit("所有收件者都傳送失敗，請檢查 TELEGRAM_TOKEN 和 TELEGRAM_CHAT_ID")
    return failed


def main():
    dry = "--dry-run" in sys.argv
    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    path = ROOT / "data" / "state.json"
    state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    today = datetime.now(ZoneInfo("Asia/Taipei")).date()
    cache = {}

    def fetch(url):
        if url not in cache:
            cache[url] = web.fetch(url)
        return cache[url]

    manual = json.loads((ROOT / "extra.json").read_text(encoding="utf-8"))
    messages, ics = run(config, state, today, fetch, manual=manual)
    messages += gear.news(state, fetch)
    failed = set()
    for m in messages:
        if dry:
            print(m, end="\n\n")
        else:
            failed.update(send(m))
    print(f"{today} 完成，{len(messages)} 則通知")
    if not dry:  # 全部送出後才存檔，傳送失敗的消息下次會再送
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
        (ROOT / "docs").mkdir(exist_ok=True)
        (ROOT / "docs" / "calendar.ics").write_bytes(ics.encode("utf-8"))
        try:
            photos.update(json.loads((ROOT / "gear.json").read_text(encoding="utf-8"))["items"], web.fetch, today)
        except Exception as e:
            print(f"更新照片失敗: {e}")
        gear.build(state)
    if failed:  # 成功的人已收到，狀態照存；仍亮紅燈提醒
        raise SystemExit(f"第 {sorted(failed)} 個收件者沒收到，原因見上方")


if __name__ == "__main__":
    main()
