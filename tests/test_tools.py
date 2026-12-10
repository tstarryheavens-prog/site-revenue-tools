import tempfile
import unittest
from pathlib import Path

from site_revenue_tools import adsense, ledger, links

GOOD_ADS = "google.com, pub-1234567890123456, DIRECT, f08c47fec0942fa0\n"


class TestAdsTxt(unittest.TestCase):
    def test_parse_good(self):
        r = adsense.parse_ads_txt(GOOD_ADS)
        self.assertEqual(r["issues"], [])
        self.assertEqual(r["entries"][0]["pub"], "1234567890123456")

    def test_parse_bad_line(self):
        r = adsense.parse_ads_txt("not a valid line\n")
        self.assertTrue(r["issues"])
        self.assertEqual(r["entries"], [])

    def test_parse_empty(self):
        self.assertTrue(adsense.parse_ads_txt("")["issues"])


class TestLinks(unittest.TestCase):
    def test_orphan_and_broken(self):
        pages = {
            "http://ex.com/": '<a href="/a">a</a><a href="/gone">x</a>',
            "http://ex.com/a": '<a href="/">home</a>',
            "http://ex.com/orphan": "no links",
        }
        r = links.audit(pages, base="http://ex.com")
        self.assertIn("http://ex.com/orphan", r["orphans"])
        self.assertEqual(r["broken_targets_top"][0][0], "http://ex.com/gone")
        self.assertEqual(r["pages"], 3)

    def test_index_html_alias(self):
        pages = {
            "http://ex.com/index.html": '<a href="/a.html">a</a><script>const s=`<a href="${x}">y</a>`</script>',
            "http://ex.com/a.html": '<a href="/">home</a>',
        }
        r = links.audit(pages, base="http://ex.com")
        self.assertEqual(r["orphans"], [])
        self.assertEqual(r["broken_targets_top"], [])


class TestLedger(unittest.TestCase):
    def test_add_and_summary(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "led.jsonl"
            ledger.add(p, "title", "A", "ctr", 0.03)
            ledger.add(p, "title", "A", "ctr", 0.05)
            ledger.add(p, "title", "B", "ctr", 0.01)
            rows = ledger.summary(p)
            self.assertEqual(rows[0]["name"], "A")
            self.assertEqual(rows[0]["n"], 2)
            self.assertAlmostEqual(rows[0]["mean"], 0.04)


if __name__ == "__main__":
    unittest.main()
