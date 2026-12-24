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
