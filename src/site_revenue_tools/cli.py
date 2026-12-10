"""Unified CLI: site-revenue-tools {adsense|links|ledger} ..."""
from __future__ import annotations

import argparse
import json
import os
import sys

from . import adsense, ledger, links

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
