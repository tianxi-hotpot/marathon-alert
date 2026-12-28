import unittest

from marathon import gear


def feed(*titles):
    items = "".join(f"<item><title>{t}</title><link>https://x/{i}</link><category>Road Running Gear</category>"
                    f"<pubDate>Thu, 24 Dec 2026 10:00:00 +0000</pubDate></item>" for i, t in titles)
    return f"<rss><channel>{items}</channel></rss>"


class Gear(unittest.TestCase):
    def test_first_run_silent_then_notify_new(self):
        state = {}
        first = gear.news(state, lambda u: feed((1, "Saucony Guide 20 Review")))
        self.assertEqual(len(first), 1)
        self.assertIn("啟用", first[0])
        self.assertEqual(gear.news(state, lambda u: feed((1, "Saucony Guide 20 Review"))), [])
        out = gear.news(state, lambda u: feed((2, "ASICS Trabuco Max 6 Review")))
        self.assertIn("[越野鞋] ASICS", out[0])

    def test_skip_apparel(self):
        got = list(gear.parse_feed(feed((1, "Nike Winter Running Vest Review")), "RoadTrailRun"))
        self.assertEqual(got, [])

    def test_watch_filter(self):
        xml = feed((1, "COROS Vertix 4 In-Depth Review"), (2, "Garmin Black Friday Deal review"))
        got = list(gear.parse_feed(xml, "DC Rainmaker"))
        self.assertEqual([g["kind"] for g in got], ["watch"])


if __name__ == "__main__":
    unittest.main()
