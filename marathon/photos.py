"""跑鞋照片:到官方商品頁讀分享用的預覽圖(og:image)網址。圖片不下載、不存進專案。"""
import datetime
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, urljoin

ROOT = Path(__file__).resolve().parent.parent
DAYS = 7  # 抓到圖之後隔幾天再檢查一次


class _Meta(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta, self.title, self.in_title = {}, "", False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "title":
            self.in_title = True
        if tag == "meta" and a.get("content"):
            self.meta.setdefault((a.get("property") or a.get("name") or "").lower(), a["content"])

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data


def norm(text):
    return "".join(c for c in text.lower() if c.isalnum())


def extract(html, item):
    """回傳圖片網址;頁面不是這款鞋或沒有圖就丟例外。"""
    page = _Meta()
    page.feed(html)
    title = norm(page.title + " " + page.meta.get("og:title", ""))
    wanted = [norm(x) for x in item.get("match", [item["model"]])]
    if not any(w in title for w in wanted):
        raise ValueError("頁面標題對不上型號")
    img = page.meta.get("og:image") or page.meta.get("twitter:image")
    if not img:
        raise ValueError("頁面沒有預覽圖")
    img = urljoin(item["page"], img)
    if not img.startswith("https://") or re.search(r"logo|placeholder|default", img, re.I):
        raise ValueError("預覽圖不是商品照")
    return img


def update(items, fetch, today=None, path=None):
    path = path or ROOT / "data" / "photos.json"
    today = today or datetime.date.today()
    try:
        cache = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    for item in items:
        url = item.get("page")
        if not url:
            continue
        key = f"{item['brand']} {item['model']}"
        old = cache.get(key, {})
        if old.get("page") == url and (today - datetime.date.fromisoformat(old["date"])).days < DAYS:
            continue
        try:
            img = extract(fetch(quote(url, safe=":/?=&%#._-~")), item)
            cache[key] = {"page": url, "img": img, "date": today.isoformat()}
        except Exception as e:  # 單一品牌擋掉或改版,不能讓整個排程失敗
            print(f"照片抓不到 {key}: {e}")
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    return cache
