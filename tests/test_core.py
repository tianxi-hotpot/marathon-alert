import unittest
from datetime import date, timedelta

from marathon import calendar_file, dates, main

TODAY = date(2027, 5, 6)


def page(*lines):
    return "<html><body>" + "".join(f"<p>{x}</p>" for x in ("這是一個測試用的賽事官方網站首頁" * 4, *lines)) + "</body></html>"


def config():
    return {"filters": {}, "discovery": [], "races": [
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
