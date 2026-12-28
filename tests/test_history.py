import unittest
from datetime import date

from marathon import history


def race(day, name):
    return {"date": day, "name": name, "place": "花蓮", "distances": [], "url": "https://x", "category": "run"}


class History(unittest.TestCase):
    def test_group_and_refresh(self):
        data = [race("2025-11-01", "2025 第26屆太魯閣馬拉松"), race("2026-11-07", "2026 太魯閣馬拉松"),
                race("2027-11-06", "舊日期 太魯閣馬拉松")]
        today = date(2026, 12, 28)
        got = history.add(data, [race("2027-11-13", "2027 臺東馬拉松")], today)
        self.assertEqual([r["date"] for r in got], ["2025-11-01", "2026-11-07", "2027-11-13"])
        taroko = next(g for g in history.group(got, today) if "太魯閣" in g["name"])
        self.assertEqual(taroko["guess"], "往年多在 11 月")


if __name__ == "__main__":
    unittest.main()
