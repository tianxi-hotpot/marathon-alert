"""每天跑一次：python -m marathon.main [--dry-run]"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import calendar_file, dates, web

ROOT = Path(__file__).resolve().parent.parent
KEYWORDS = re.compile(r"報名|早鳥|抽籤|登記|額滿|簡章|截止")
RACE_NAME = re.compile(r"馬拉松|半馬|超馬")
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


def check_discovery(source, state, today, fetch):
    url = source["url"]
    s = state["discovery"].setdefault(url, {"seen": None, "fails": 0})
    try:
        from .listing import parse_runner
        names = list(dict.fromkeys(
            x["name"] for x in parse_runner(fetch(url), today)
            if RACE_NAME.search(x["name"]) and not dates.ENDED.search(x["signup"])))
        if not names:
            raise RuntimeError("找不到任何賽事名稱（網站可能改版）")
    except Exception as e:
        s["fails"] += 1
        if s["fails"] == 2 or s["fails"] % 7 == 0:
            return [f"⚠️ {source['name']} 已連續 {s['fails']} 天讀不到：{e}"]
        return []
    s["fails"] = 0
    first = s["seen"] is None
    new = [n for n in names if n not in (s["seen"] or [])]
    s["seen"] = ((s["seen"] or []) + new)[-2000:]
    if first or not new:  # 第一次只建立基準
        return []
    return [f"🆕 {source['name']} 出現新賽事\n" + "\n".join("・" + n for n in new[:20]) + f"\n{url}"]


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


def run(config, state, today, fetch=web.fetch):
    for k in ("pages", "discovery", "detected"):
        state.setdefault(k, {})
    state.setdefault("conflicts", [])
    races = [r for r in config["races"] if wanted(r, config["filters"])]
    messages = []
    for r in races:
        messages += check_race(r, state, today, fetch)
    for src in config.get("discovery", []):
        messages += check_discovery(src, state, today, fetch)
    messages += reminders(races, state, today)
    still_open = [r for r in races if not re.search("已截止|已額滿|抽籤已公布", r.get("note", ""))
                  and not (r.get("reg_close") and r["reg_close"] < today.isoformat())]
    for c in calendar_file.conflicts(still_open, today):
        if c not in state["conflicts"]:
            state["conflicts"].append(c)
            messages.append("📅 " + c)
    return messages, calendar_file.build(races)


def send(text):
    token, chat = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (token and chat):
        raise SystemExit("缺少 TELEGRAM_TOKEN 或 TELEGRAM_CHAT_ID（想先試跑請加 --dry-run）")
    failed = 0
    for one in filter(None, (x.strip() for x in chat.split(","))):  # 多個收件者用逗號分隔
        try:
            for i in range(0, len(text), 4000):
                data = urllib.parse.urlencode({"chat_id": one, "text": text[i:i + 4000],
                                               "disable_web_page_preview": "true"}).encode()
                urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", data, timeout=30).close()
        except Exception as e:
            failed += 1  # 一個失敗仍繼續傳給其他人；不印網址與 id
            print(f"Telegram 傳送失敗：{type(e).__name__}")
    if failed:
        raise SystemExit(f"有 {failed} 個收件者傳送失敗，請檢查 TELEGRAM_CHAT_ID")


def main():
    dry = "--dry-run" in sys.argv
    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    path = ROOT / "data" / "state.json"
    state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    today = datetime.now(ZoneInfo("Asia/Taipei")).date()
    messages, ics = run(config, state, today)
    for m in messages:
        print(m, end="\n\n") if dry else send(m)
    print(f"{today} 完成，{len(messages)} 則通知")
    if not dry:  # 全部送出後才存檔，傳送失敗的消息下次會再送
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
        (ROOT / "docs").mkdir(exist_ok=True)
        (ROOT / "docs" / "calendar.ics").write_bytes(ics.encode("utf-8"))


if __name__ == "__main__":
    main()
