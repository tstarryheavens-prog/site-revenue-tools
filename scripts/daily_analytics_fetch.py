#!/usr/bin/env python3
"""Daily snapshot: Search Console + GA4 totals/top rows per site -> latest.json.

Config format (JSON):
  {"sites": [{"name": "...", "gscSite": "https://example.com/",
              "ga4PropertyId": "123456789"}, ...]}   # ga4PropertyId optional
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from site_revenue_tools import analytics_api as A  # noqa: E402


def _top(rows, key_idx, n=5, click_key="clicks"):
    out = []
    for r in rows[:n]:
        keys = r.get("keys", [])
        out.append({
            "name": keys[key_idx] if len(keys) > key_idx else "",
            "clicks": r.get("clicks", 0),
            "impressions": r.get("impressions", 0),
        })
    return sorted(out, key=lambda x: x["clicks"], reverse=True)


def fetch_site(entry: dict, credentials: str, start: str, end: str) -> dict:
    result: dict = {"name": entry["name"]}
    try:
        totals = A.fetch_search_console(credentials, entry["gscSite"], start, end,
                                        dimensions=(), row_limit=1)
        t = totals["rows"][0] if totals["rows"] else {}
        queries = A.fetch_search_console(credentials, entry["gscSite"], start, end,
                                         dimensions=("query",), row_limit=1000)
        pages = A.fetch_search_console(credentials, entry["gscSite"], start, end,
                                       dimensions=("page",), row_limit=1000)
        result["gsc"] = {
            "clicks": t.get("clicks", 0),
            "impressions": t.get("impressions", 0),
            "ctr": t.get("ctr", 0),
            "position": t.get("position", 0),
            "topQueries": _top(queries["rows"], 0),
            "topPages": _top(pages["rows"], 0),
        }
    except Exception as e:  # per-site isolation: one failure must not kill the run
        result["gsc"] = {"error": f"{type(e).__name__}: {e}"[:300]}
    pid = entry.get("ga4PropertyId")
    if pid:
        try:
            from urllib.parse import urlparse
            host = urlparse(entry["gscSite"]).hostname or ""
            ga = A.fetch_ga4(credentials, str(pid), start, end,
                             dimensions=("hostName", "pagePath"),
                             metrics=("screenPageViews", "sessions"))
            # One GA4 property may host several sites as data streams:
            # split by hostName so each site gets only its own numbers.
            rows = [r for r in ga["rows"] if r.get("hostName", "") == host] if host else ga["rows"]
            result["ga4"] = {
                "propertyId": str(pid),
                "screenPageViews": sum(r.get("screenPageViews", 0) for r in rows),
                "sessions": sum(r.get("sessions", 0) for r in rows),
                "topPages": [
                    {"path": r.get("pagePath", ""), "screenPageViews": r.get("screenPageViews", 0)}
                    for r in sorted(rows, key=lambda x: x.get("screenPageViews", 0), reverse=True)[:5]
                ],
            }
        except Exception as e:
            result["ga4"] = {"error": f"{type(e).__name__}: {e}"[:300]}
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--credentials", required=True)
    ap.add_argument("--config", required=True)
    ap.add_argument("--out-dir", default="reports/analytics")
    ap.add_argument("--days", type=int, default=28)
    args = ap.parse_args()
    sites = json.loads(Path(args.config).read_text(encoding="utf-8"))["sites"]
    start, end = A.date_range(args.days)
    out = {
        "fetchedAt": datetime.now().astimezone().isoformat(timespec="seconds"),
        "days": args.days,
        "startDate": start,
        "endDate": end,
        "sites": [fetch_site(s, args.credentials, start, end) for s in sites],
    }
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "latest.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {path} sites={len(out['sites'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
