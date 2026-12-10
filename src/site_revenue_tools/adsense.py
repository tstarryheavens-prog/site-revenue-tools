"""AdSense / ads.txt revenue-readiness checker.

A site earns nothing if ads.txt is missing/malformed or the publisher ID on
pages disagrees with ads.txt. This module checks exactly those mechanical
prerequisites; it never tries to bypass any platform policy.
"""
from __future__ import annotations

import re
import urllib.request
from dataclasses import dataclass, field

ADS_TXT_LINE = re.compile(
    r"^(?P<domain>[a-zA-Z0-9.-]+),\s*pub-(?P<pub>\d+),\s*(DIRECT|RESELLER)(,\s*[a-fA-F0-9]+)?\s*$",
    re.I,
)
PUB_RE = re.compile(r"ca-pub-(\d+)")
UA = {"User-Agent": "site-revenue-tools/0.1 (+adsense-check)"}


def parse_ads_txt(text: str) -> dict:
    """Return {'entries': [...], 'issues': [...]} for ads.txt content."""
    entries, issues = [], []
    for lineno, raw in enumerate((text or "").splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        m = ADS_TXT_LINE.match(line)
        if not m:
            issues.append(f"line {lineno}: malformed entry: {raw.strip()[:80]}")
            continue
        entries.append(
            {"domain": m.group("domain"), "pub": m.group("pub"),
             "type": m.group(2).upper(), "line": lineno}
        )
    if not entries and not issues:
        issues.append("ads.txt is empty")
    return {"entries": entries, "issues": issues}


def _fetch(url: str, timeout: float = 15.0) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "ignore")
    except Exception:
        return 0, ""


@dataclass
class SiteReport:
    url: str
    status: str  # ok | warn | fail
    issues: list[str] = field(default_factory=list)
    page_pubs: list[str] = field(default_factory=list)
    ads_txt_pubs: list[str] = field(default_factory=list)
    has_adsbygoogle: bool = False

    def to_dict(self) -> dict:
        return vars(self)


def check_site(base_url: str, expected_pub: str | None = None, timeout: float = 15.0) -> SiteReport:
    base = base_url.rstrip("/")
    rep = SiteReport(url=base, status="ok")
    exp = (expected_pub or "").replace("ca-pub-", "") or None

    code, txt = _fetch(base + "/ads.txt", timeout)
    if code != 200:
        rep.issues.append(f"ads.txt: HTTP {code or 'unreachable'}")
    else:
        parsed = parse_ads_txt(txt)
        rep.issues += [f"ads.txt {i}" for i in parsed["issues"]]
        rep.ads_txt_pubs = sorted({e["pub"] for e in parsed["entries"]})
        if not rep.ads_txt_pubs:
            rep.issues.append("ads.txt: no valid DIRECT/RESELLER entry")

    code, html = _fetch(base + "/", timeout)
    if code != 200:
        rep.issues.append(f"top page: HTTP {code or 'unreachable'}")
    else:
        rep.page_pubs = sorted(set(PUB_RE.findall(html)))
        rep.has_adsbygoogle = "adsbygoogle" in html or "googlesyndication" in html

    if exp:
        if exp not in rep.ads_txt_pubs:
            rep.issues.append(f"expected pub-{exp} not in ads.txt")
        if rep.page_pubs and exp not in rep.page_pubs:
            rep.issues.append(f"expected pub-{exp} not found on top page")
    if rep.page_pubs and rep.ads_txt_pubs and not set(rep.page_pubs) & set(rep.ads_txt_pubs):
        rep.issues.append("publisher ID mismatch between page and ads.txt (revenue leak)")

    hard = any(i.startswith(("ads.txt:", "expected", "publisher")) for i in rep.issues)
    if hard:
        rep.status = "fail"
    elif rep.issues or not rep.has_adsbygoogle:
        rep.status = "warn"
        if not rep.has_adsbygoogle and code == 200:
            rep.issues.append("no adsbygoogle script on top page (ok only if using auto ads elsewhere)")
    return rep
