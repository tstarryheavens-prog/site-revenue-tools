import tempfile
import unittest
from pathlib import Path

from site_revenue_tools import adsense, analytics_api, ledger, links, orphans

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
        self.assertEqual(r["pages"], 2)  # asset/xml entries excluded

    def test_asset_pages_excluded(self):
        pages = {
            "http://ex.com/": '<a href="/a">a</a>',
            "http://ex.com/a": '<a href="/">home</a>',
            "http://ex.com/sitemap-0.xml": "<xml/>",
            "http://ex.com/_internal_admin_assets": "admin",
        }
        r = links.audit(pages, base="http://ex.com")
        self.assertEqual(r["pages"], 3)  # _internal_admin_assets has no extension: still a page key
        self.assertIn("http://ex.com/_internal_admin_assets", r["orphans"])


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


class TestOrphans(unittest.TestCase):
    def _site(self, d: Path):
        (d / "index.html").write_text(
            '<html><head><title>Home</title></head><body><a href="a.html">A</a></body></html>')
        (d / "a.html").write_text(
            '<html><head><title>Page A</title></head><body><a href="index.html">home</a></body></html>')
        (d / "orphan.html").write_text(
            '<html><head><title>Lonely Orphan</title></head><body>no inbound</body></html>')
        (d / "sub").mkdir()
        (d / "sub" / "deep.html").write_text(
            '<html><head><title>Deep Page</title></head><body><a href="../index.html">home</a></body></html>')

    def test_plan_and_apply_idempotent(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            self._site(d)
            pages = {}
            for f in d.rglob("*.html"):
                rel = "/" + f.relative_to(d).as_posix()
                if rel.endswith("/index.html"):
                    rel = rel[: -len("index.html")].rstrip("/") or "/"
                pages[f"http://local{rel}"] = f.read_text()
            res = orphans.plan(pages, base="http://local")
            orphans_found = [p["orphan"] for p in res["proposals"]]
            self.assertIn("http://local/orphan.html", orphans_found)
            prop = [p for p in res["proposals"] if p["orphan"].endswith("orphan.html")][0]
            self.assertEqual(prop["title"], "Lonely Orphan")
            self.assertTrue(prop["insert_into"])

            out1 = orphans.apply_to_dir(d, res)
            self.assertGreaterEqual(out1["insertions"], 1)
            joined = (d / "index.html").read_text() + (d / "a.html").read_text()
            self.assertIn("srt-related", joined)
            self.assertIn("orphan.html", joined)

            out2 = orphans.apply_to_dir(d, res)  # idempotent
            self.assertEqual(out2["insertions"], 0)


class _FakeResp:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


class _FakeSession:
    def __init__(self, payload):
        self.payload = payload
        self.calls = []

    def post(self, url, json=None, timeout=None):
        self.calls.append((url, json))
        return _FakeResp(self.payload)


class TestAnalyticsApi(unittest.TestCase):
    def test_gsc_request_and_rows(self):
        sess = _FakeSession({"rows": [{"keys": ["いちご", "https://ex.com/a"],
                                        "clicks": 3, "impressions": 40}]})
        r = analytics_api.fetch_search_console(
            "sa.json", "https://ex.com/", "2026-11-01", "2026-11-28", session=sess)
        url, body = sess.calls[0]
        self.assertIn("searchconsole.googleapis.com", url)
        self.assertIn("ex.com%2F", url)
        self.assertEqual(body["dimensions"], ["query", "page"])
        self.assertEqual(body["startDate"], "2026-11-01")
        self.assertEqual(r["rows"][0]["clicks"], 3)

    def test_ga4_rows_parsed(self):
        sess = _FakeSession({
            "dimensionHeaders": [{"name": "pagePath"}],
            "metricHeaders": [{"name": "screenPageViews"}, {"name": "sessions"}],
            "rows": [{"dimensionValues": [{"value": "/"}],
                      "metricValues": [{"value": "10"}, {"value": "7"}]}],
        })
        r = analytics_api.fetch_ga4("sa.json", "123456789", "2026-11-01", "2026-11-28",
                                     session=sess)
        self.assertEqual(r["rows"], [{"pagePath": "/", "screenPageViews": 10, "sessions": 7}])
        self.assertIn("properties/123456789:runReport", sess.calls[0][0])

    def test_ga4_rejects_measurement_id(self):
        with self.assertRaises(ValueError):
            analytics_api.fetch_ga4("sa.json", "G-ABC123", "2026-11-01", "2026-11-28",
                                     session=_FakeSession({}))

    def test_cred_kind(self):
        self.assertEqual(analytics_api._cred_kind(
            {"client_email": "a@x", "private_key": "k"}), "service_account")
        self.assertEqual(analytics_api._cred_kind(
            {"client_id": "x", "refresh_token": "r"}), "authorized_user")
        self.assertEqual(analytics_api._cred_kind({"foo": 1}), "unknown")

    def test_date_range(self):
        from datetime import date
        self.assertEqual(analytics_api.date_range(7, today=date(2026, 11, 28)),
                         ("2026-11-22", "2026-11-28"))


if __name__ == "__main__":
    unittest.main()
