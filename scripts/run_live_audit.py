#!/usr/bin/env python3
"""Live audit runner: AdSense check + internal-link audit for a list of sites.

Usage: python3 scripts/run_live_audit.py URL [URL...] --out reports/latest.json [--limit 80]
"""
import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from site_revenue_tools import adsense, links  # noqa: E402


def audit_site(base: str, limit: int) -> dict:
    base = base.rstrip("/")
    ad = adsense.check_site(base).to_dict()
    sm = links.sitemap_urls(base + "/sitemap.xml") or links.sitemap_urls(base + "/sitemap-index.xml")
    sm = sm[:limit]
    if sm:
        pages = {}
        with ThreadPoolExecutor(max_workers=8) as ex:
            fetched = list(ex.map(lambda u: (links._norm(u), links._fetch(u)), sm))
        pages = dict(fetched)
        lk = links.audit(pages, base=base)
        lk["sitemap_urls_total"] = len(sm)
    else:
        lk = {"error": "sitemap not found or empty", "pages": 0, "orphans": []}
    return {"site": base, "adsense": ad, "links": lk}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("urls", nargs="+")
    ap.add_argument("--out", default="reports/latest.json")
    ap.add_argument("--limit", type=int, default=80)
    args = ap.parse_args()
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sites": [audit_site(u, args.limit) for u in args.urls],
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for s in report["sites"]:
        lk = s["links"]
        print(f"{s['site']}: adsense={s['adsense']['status']} "
              f"pages={lk.get('pages', 0)} orphans={len(lk.get('orphans', []))} "
              f"broken={len(lk.get('broken_targets_top', []))}")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
