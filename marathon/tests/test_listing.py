import unittest
from datetime import date

from marathon import listing


class ListingTests(unittest.TestCase):
    def test_runner_row_and_merge(self):
        html = ('<table><tr><td></td><td>2月</td><td><a href="http://r">2027 測試馬拉松</a></td><td></td>'
                '<td class="datecell">02/27 六 06:00</td><td>台北市</td><td><button>42.195K</button></td>'
                '<td>主辦</td><td>已截止</td></tr></table>')
        a = list(listing.parse_runner(html, date(2026, 12, 24)))
        self.assertEqual((a[0]["name"], a[0]["date"]), ("2027 測試馬拉松", "2027-02-27"))
        b = [dict(a[0], source="RaceLink", signup="報名中")]
        merged = listing.merge([a, b])
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["other"], "RaceLink：報名中")
        self.assertTrue(merged[0]["full"])

    def test_expired(self):
        from marathon import dates
        t = date(2026, 12, 24)
        self.assertTrue(dates.expired("2026年9月2日開放報名～10月30日 16:00報名截止", t))
        self.assertTrue(dates.expired("報名額滿", t))
        self.assertFalse(dates.expired("2026/11/10 至 2027/1/7 報名", t))
        self.assertFalse(dates.expired("早鳥報名即將開放", t))

    def test_categories_and_cycling(self):
        html = '<table><tr><td>3/14</td><td>甲協會</td><td><a href="http://b">西濱自行車挑戰賽</a></td><td></td></tr></table>'
        bike = list(listing.parse_cycling(html, date(2026, 12, 28)))
        self.assertEqual((bike[0]["date"], bike[0]["category"]), ("2027-03-14", "bike"))
        self.assertEqual(listing.category({"name": "Challenge Taiwan"}), "tri")
        self.assertEqual(listing.category({"name": "第14屆 北高360"}), "bike")
        self.assertEqual(listing.category({"name": "瘋系列第八屆東三塔"}), "bike")
        self.assertEqual(listing.category({"name": "北高超級馬拉松"}), "run")
        self.assertEqual(listing.category({"name": "西子灣長泳"}), "swim")

    def test_new_official_line(self):
        cfg = {"races": [{"name": "甲", "urls": ["http://a"]}]}
        seen = {}
        page = lambda *x: lambda u: "".join(f"<p>{i}</p>" for i in x)
        listing.official(cfg, seen, date(2027, 1, 1), page("舊的早鳥報名公告內容"))
        out = listing.official(cfg, seen, date(2027, 1, 2), page("舊的早鳥報名公告內容", "1/10 開放報名"))
        self.assertEqual(out[0]["lines"][0], {"text": "1/10 開放報名", "new": True})


class Japan(unittest.TestCase):
    def test_parse_japan(self):
        row = "<tr><td><a href='/a/'>京都マラソン</a></td><td>{}</td><td>京都府</td><td>フル 42.195km・10km</td><td>{}</td><td>公式</td></tr>"
        html = (row.format("2027年2月21日(日)", "受付終了(締切 2026年8月31日)")
                + row.format("2027年3月7日(日)", "2027年1月5日(受付中)")
                + row.format("2027年2月上旬ごろ(未発表)", "要項の発表前")
                + row.format("2026年12月1日(火)", "公式で確認"))
        got = list(listing.parse_japan(html, date(2026, 12, 28)))
        self.assertEqual([g["signup"] for g in got], ["已截止（2026-08-31）", "報名中，截止 2027-01-05"])
        self.assertEqual(got[0]["url"], "https://marathon.sports-shirabe.com/a/")


if __name__ == "__main__":
    unittest.main()
