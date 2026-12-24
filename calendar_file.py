"""行事曆 (.ics) 與撞期檢查。"""
from datetime import date, timedelta

LABELS = {"reg_open": "開放報名", "early_bird_end": "早鳥截止", "reg_close": "報名截止", "lottery": "抽籤公布"}


def events(races):
    for r in races:
        for day in r.get("race_days", []):
            yield f"{r['id']}-race-{day}", date.fromisoformat(day), f"🏃 {r['name']}", r["urls"][0]
        for key, label in LABELS.items():
            if r.get(key):
                yield f"{r['id']}-{key}", date.fromisoformat(r[key]), f"⏰ {r['name']} {label}", r["urls"][0]


def _escape(text):
    return text.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", "\\n")


def _fold(line):
    """iCalendar 每行上限 75 bytes。"""
    out, cur = [], ""
    for ch in line:
        if len((cur + ch).encode()) > 73:
            out.append(cur)
            cur = " " + ch
        else:
            cur += ch
    return out + [cur]


def build(races):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//marathon-alert//TW", "X-WR-CALNAME:馬拉松"]
    for uid, day, title, url in events(races):
        lines += ["BEGIN:VEVENT", f"UID:{uid}@marathon-alert",
                  f"DTSTAMP:{day:%Y%m%d}T000000Z",
                  f"DTSTART;VALUE=DATE:{day:%Y%m%d}",
                  f"DTEND;VALUE=DATE:{day + timedelta(days=1):%Y%m%d}",
                  f"SUMMARY:{_escape(title)}", f"URL:{url}", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(part for line in lines for part in _fold(line)) + "\r\n"


def conflicts(races, today):
    """同一天或相鄰兩天的不同賽事。"""
    days = sorted((date.fromisoformat(d), r["name"]) for r in races for d in r.get("race_days", []))
    found, pairs = [], set()
    for i, (d1, n1) in enumerate(days):
        for d2, n2 in days[i + 1:]:
            if (d2 - d1).days > 1:
                break
            if n1 != n2 and d1 >= today and frozenset((n1, n2)) not in pairs:
                pairs.add(frozenset((n1, n2)))
                msg = f"{n1}（{d1:%m/%d}）與 {n2}（{d2:%m/%d}）撞期或相鄰"
                found.append(msg)
    return found
