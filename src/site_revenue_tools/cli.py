"""Unified CLI: site-revenue-tools {adsense|links|ledger} ..."""
from __future__ import annotations

import argparse
import json
import os
import sys

from . import adsense, analytics_api, ledger, links, orphans

DEFAULT_LEDGER = os.environ.get("SITE_REVENUE_LEDGER", "experiment_ledger.jsonl")


def _dump(obj, out: str | None) -> None:
    s = json.dumps(obj, ensure_ascii=False, indent=2)
    if out:
        with open(out, "w", encoding="utf-8") as f:
            f.write(s + "\n")
        print(f"wrote {out}")
    else:
        print(s)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="site-revenue-tools")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("adsense", help="check ads.txt / AdSense readiness")
    p.add_argument("urls", nargs="+")
    p.add_argument("--pub", default=None, help="expected publisher id, e.g. ca-pub-1234")
    p.add_argument("--json-out")

    p = sub.add_parser("links", help="audit internal links (sitemap URL or HTML dir)")
    p.add_argument("target")
    p.add_argument("--limit", type=int, default=100)
    p.add_argument("--json-out")

    p = sub.add_parser("orphans", help="plan (and optionally apply) internal links to orphan pages")
    p.add_argument("target", help="sitemap URL or local HTML directory")
    p.add_argument("--limit", type=int, default=5000)
    p.add_argument("--per-orphan", type=int, default=2)
    p.add_argument("--apply", action="store_true", help="local dirs only: insert related-links nav")
    p.add_argument("--json-out")

    p = sub.add_parser("auth-user", help="user OAuth consent (fallback when SA cannot be added)")
    p.add_argument("--client-secrets", required=True, help="OAuth client JSON (desktop app)")
    p.add_argument("--token-out", required=True, help="where to save the authorized-user token")

    p = sub.add_parser("fetch-gsc", help="Search Console performance rows (service account)")
    p.add_argument("--credentials", required=True, help="service account JSON key path")
    p.add_argument("--site", required=True, help="GSC property, e.g. https://example.pages.dev/")
    p.add_argument("--days", type=int, default=28)
    p.add_argument("--dimensions", default="query,page")
    p.add_argument("--json-out")

    p = sub.add_parser("fetch-ga4", help="GA4 Data API report rows (service account)")
    p.add_argument("--credentials", required=True, help="service account JSON key path")
    p.add_argument("--property", required=True, help="numeric GA4 property ID (not G-...)")
    p.add_argument("--days", type=int, default=28)
    p.add_argument("--dimensions", default="pagePath")
    p.add_argument("--metrics", default="screenPageViews,sessions")
    p.add_argument("--json-out")

    p = sub.add_parser("ledger", help="experiment ledger")
    ls = p.add_subparsers(dest="lcmd", required=True)
    a = ls.add_parser("add")
    a.add_argument("--kind", required=True); a.add_argument("--name", required=True)
    a.add_argument("--metric", required=True); a.add_argument("--value", type=float, required=True)
    a.add_argument("--note", default=""); a.add_argument("--path", default=DEFAULT_LEDGER)
    ls.add_parser("list").add_argument("--path", default=DEFAULT_LEDGER)
    ls.add_parser("summary").add_argument("--path", default=DEFAULT_LEDGER)

    args = ap.parse_args(argv)

    if args.cmd == "adsense":
        reports = [adsense.check_site(u, args.pub).to_dict() for u in args.urls]
        _dump(reports, args.json_out)
        return 1 if any(r["status"] == "fail" for r in reports) else 0

    if args.cmd == "links":
        if args.target.startswith(("http://", "https://")):
            res = links.audit_sitemap(args.target, args.limit)
        else:
            res = links.audit_dir(args.target)
        _dump(res, args.json_out)
        return 0

    if args.cmd == "orphans":
        if args.target.startswith(("http://", "https://")):
            sm = links.sitemap_urls(args.target) or links.sitemap_urls(
                args.target.rsplit("/", 1)[0] + "/sitemap-index.xml")
            from concurrent.futures import ThreadPoolExecutor
            urls = sm[: args.limit]
            with ThreadPoolExecutor(max_workers=8) as ex:
                pages = dict(ex.map(lambda u: (links._norm(u), links._fetch(u)), urls))
            res = orphans.plan(pages, base=args.target)
            res["applied"] = False
        else:
            from pathlib import Path as _P
            root = _P(args.target)
            pages: dict[str, str] = {}
            for f in root.rglob("*.html"):
                rel = "/" + f.relative_to(root).as_posix()
                if rel.endswith("/index.html"):
                    rel = rel[: -len("index.html")].rstrip("/") or "/"
                pages[f"http://local{rel}"] = f.read_text(encoding="utf-8", errors="ignore")
            res = orphans.plan(pages, base="http://local", per_orphan=args.per_orphan)
            if args.apply:
                res["apply_result"] = orphans.apply_to_dir(root, res)
                res["applied"] = True
            else:
                res["applied"] = False
        _dump(res, args.json_out)
        return 0

    if args.cmd == "auth-user":
        out = analytics_api.run_user_auth(args.client_secrets, args.token_out)
        print(f"token saved: {out}")
        return 0

    if args.cmd == "fetch-gsc":
        start, end = analytics_api.date_range(args.days)
        res = analytics_api.fetch_search_console(
            args.credentials, args.site, start, end,
            dimensions=tuple(d.strip() for d in args.dimensions.split(",") if d.strip()),
        )
        _dump(res, args.json_out)
        return 0

    if args.cmd == "fetch-ga4":
        start, end = analytics_api.date_range(args.days)
        res = analytics_api.fetch_ga4(
            args.credentials, args.property, start, end,
            dimensions=tuple(d.strip() for d in args.dimensions.split(",") if d.strip()),
            metrics=tuple(m.strip() for m in args.metrics.split(",") if m.strip()),
        )
        _dump(res, args.json_out)
        return 0

    if args.cmd == "ledger":
        if args.lcmd == "add":
            print(json.dumps(ledger.add(args.path, args.kind, args.name, args.metric, args.value, args.note), ensure_ascii=False))
        elif args.lcmd == "list":
            _dump(ledger.load(args.path), None)
        else:
            _dump(ledger.summary(args.path), None)
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
