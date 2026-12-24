"""抓網頁、轉成文字行與連結。"""
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

AGENT = "marathon-alert/1.0 (personal use, once a day)"
_robots = {}


def allowed(url):
    parts = urlsplit(url)
    root = f"{parts.scheme}://{parts.netloc}"
    if root not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            req = urllib.request.Request(root + "/robots.txt", headers={"User-Agent": AGENT})
            with urllib.request.urlopen(req, timeout=20) as res:
                rp.parse(res.read().decode("utf-8", "replace").splitlines())
        except Exception:
            rp.parse([])  # 沒有 robots.txt 視為未限制
        _robots[root] = rp
    return _robots[root].can_fetch(AGENT, url)


def fetch(url):
    if not allowed(url):
        raise RuntimeError("robots.txt 不允許抓取")
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(req, timeout=30) as res:
        raw = res.read(3_000_000)
        charset = res.headers.get_content_charset()
    for enc in (charset, "utf-8", "cp950"):
        if enc:
            try:
                return raw.decode(enc)
            except (UnicodeDecodeError, LookupError):
                pass
    return raw.decode("utf-8", "replace")


class _Page(HTMLParser):
    BLOCK = {"p", "div", "li", "tr", "br", "h1", "h2", "h3", "h4", "table", "section", "a"}

    def __init__(self, base):
        super().__init__()
        self.base, self.skip, self.buf = base, 0, []
        self.links, self.href, self.anchor = [], None, []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.skip += 1
        if tag in self.BLOCK:
            self.buf.append("\n")
        if tag == "a":
            self.href, self.anchor = dict(attrs).get("href"), []

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self.skip:
            self.skip -= 1
        if tag == "a" and self.href:
            text = " ".join("".join(self.anchor).split())
            if text:
                self.links.append((text, urljoin(self.base, self.href)))
            self.href = None
        if tag in self.BLOCK:
            self.buf.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.buf.append(data)
            if self.href:
                self.anchor.append(data)


def parse(html, base=""):
    page = _Page(base)
    page.feed(html)
    lines = [" ".join(x.split()) for x in "".join(page.buf).split("\n")]
    return [x for x in lines if x], page.links
