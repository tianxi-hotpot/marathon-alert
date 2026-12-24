"""從公告文字中找出「開放報名」的日期。"""
import re
from datetime import date

PATTERN = re.compile(
    r"(?:(?P<y>20\d\d|1[12]\d)\s*[年/.\-]\s*)?(?<!\d)(?P<m>1[0-2]|0?[1-9])\s*(?:月|/)\s*(?P<d>3[01]|[12]\d|0?[1-9])(?!\d)"
)
OPENING = re.compile(r"(開放|開始|起跑報名|起)")
TOPIC = re.compile(r"(報名|早鳥|登記)")


def opening_date(line, today):
    """回傳公告中的開放日，沒有把握就回傳 None。只取第一個日期。"""
    if not (TOPIC.search(line) and OPENING.search(line)):
        return None
    m = PATTERN.search(line)
    if not m:
        return None
    year = int(m["y"]) if m["y"] else today.year
    if year < 1911:
        year += 1911  # 民國年
    try:
        found = date(year, int(m["m"]), int(m["d"]))
        if not m["y"] and (today - found).days > 180:
            found = found.replace(year=year + 1)
    except ValueError:
        return None
    return found if found >= today else None


ENDED = re.compile(r"已截止|已結束|已額滿|報名額滿$|圓滿落幕")


def all_dates(line):
    """句子裡的所有日期。沒寫年份的沿用同一句中最近寫出的年份。"""
    found, year = [], None
    for m in PATTERN.finditer(line):
        if m["y"]:
            year = int(m["y"]) + (1911 if int(m["y"]) < 1911 else 0)
        found.append((year, int(m["m"]), int(m["d"])))
    first = next((y for y, _, _ in found if y), None)
    out = []
    for y, mon, d in found:
        try:
            out.append(date(y or first, mon, d) if (y or first) else None)
        except ValueError:
            pass
    return out


def expired(line, today):
    """日期全部過了，或寫明已結束且沒有未來日期。無法判斷的一律保留。"""
    days = all_dates(line)
    if any(d and d >= today for d in days):
        return False
    if ENDED.search(line):
        return True
    return bool(days) and all(d is not None for d in days)


def has_future(line, today):
    return any(d and d >= today for d in all_dates(line))
