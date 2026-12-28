import unittest
from datetime import date, timedelta

from marathon import calendar_file, dates, main

TODAY = date(2027, 5, 6)


def page(*lines):
    return "<html><body>" + "".join(f"<p>{x}</p>" for x in ("這是一個測試用的賽事官方網站首頁" * 4, *lines)) + "</body></html>"


def config():
    return {"filters": {}, "races": [
        {"id": "a", "name": "甲馬", "urls": ["http://a"], "race_days": ["2027-10-24"], "reg_close": "2027-05-07"}]}


class Tests(unittest.TestCase):
    def test_new_notice_then_day_before_reminder(self):
        state = {}
        main.run(config(), state, TODAY, lambda u: page("敬請期待"))
        msgs, _ = main.run(config(), state, TODAY, lambda u: page("5月8日下午5點開放報名"))
        self.assertTrue(any("有新消息" in m for m in msgs))
        msgs, _ = main.run(config(), state, TODAY + timedelta(1), lambda u: page("5月8日下午5點開放報名"))
        self.assertTrue(any("明天可能開放報名" in m for m in msgs))
        self.assertFalse(any("有新消息" in m for m in msgs))

    def test_failure_is_reported_on_second_day(self):
        def boom(url):
            raise OSError("timeout")
        state = {}
        first, _ = main.run(config(), state, date(2027, 1, 1), boom)
        second, _ = main.run(config(), state, date(2027, 1, 2), boom)
        self.assertEqual(first, [])
        self.assertIn("讀不到", second[0])

    def test_dates(self):
        self.assertEqual(dates.opening_date("116年5月8日起開放報名", TODAY), date(2027, 5, 8))
        self.assertEqual(dates.opening_date("早鳥報名 2027/5/8 開始", TODAY), date(2027, 5, 8))
        self.assertIsNone(dates.opening_date("報名截止 5/8", TODAY))
        self.assertIsNone(dates.opening_date("2026年5月8日開放報名", TODAY))

    def test_triathlon_notified_once(self):
        manual = [{"date": "2027-09-01", "name": "測試鐵人三項", "url": "http://t", "place": "臺東縣",
                   "distances": [], "signup": "請確認", "source": "人工整理", "reg_close": "2027-05-07"}]
        def offline(url):
            raise OSError("offline")
        state = {}
        first = main.check_triathlon(state, TODAY, offline, manual)
        second = main.check_triathlon(state, TODAY, offline, manual)
        self.assertTrue(any("鐵人賽" in m for m in first))
        self.assertFalse(any("🏊" in m for m in second))
        self.assertTrue(any("1 天後報名截止" in m for m in second))

    def test_race_changes(self):
        def page(day, place, signup):
            return lambda u: ('<table><tr><td></td><td><a href="http://r">測試馬拉松</a></td><td></td>'
                              f'<td class="datecell">{day}</td><td>{place}</td><td></td><td>主辦</td><td>{signup}</td></tr></table>'
                              if "taipeimarathon" in u else "")
        state = {}
        main.check_changes(state, TODAY, page("10/24 日", "臺北市", ""))
        same = main.check_changes(state, TODAY, page("10/24 日", "臺北市", ""))
        changed = main.check_changes(state, TODAY, page("10/31 日", "新北市", "6月01日 ~ 7月01日"))
        self.assertFalse(any("✏️" in m for m in same))
        text = "\n".join(changed)
        for word in ("日期：2027-10-24 → 2027-10-31", "地點：臺北市 → 新北市", "報名："):
            self.assertIn(word, text)

    def test_filters_keep_unknown(self):
        f = {"distances": ["full"], "min_cutoff_hours": 6}
        self.assertTrue(main.wanted({"distances": [], "cutoff_hours": None}, f))
        self.assertFalse(main.wanted({"distances": ["half"]}, f))
        self.assertFalse(main.wanted({"distances": ["full"], "cutoff_hours": 5}, f))

    def test_calendar_and_conflicts(self):
        races = config()["races"] + [{"id": "b", "name": "乙馬", "urls": ["http://b"], "race_days": ["2027-10-23"]}]
        self.assertEqual(len(calendar_file.conflicts(races, TODAY)), 1)
        ics = calendar_file.build(races)
        self.assertEqual(ics.count("BEGIN:VEVENT"), 3)
        self.assertTrue(all(len(x.encode()) <= 75 for x in ics.split("\r\n")))


if __name__ == "__main__":
    unittest.main()
