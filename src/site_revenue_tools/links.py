"""Internal-link auditor.

Builds the link graph of a site (from a sitemap URL or a directory of HTML
files) and reports orphan pages (no inbound internal links), broken internal
targets, and the pages most at risk of being unreachable.
"""
from __future__ import annotations

import re
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from urllib.parse import urljoin, urlparse

HREF = re.compile(r"""href\s*=\s*["']([^"'#]+)[\"']""", re.I)
SCRIPT = re.compile(r"<script\b[^>]*>.*?</script>", re.I | re.S)
UA = {"User-Agent": "site-revenue-tools/0.1 (+link-audit)"}


def _norm(url: str) -> str:
    p = urlparse(url)
    path = re.sub(r"/+$", "", p.path) or "/"
    return f"{p.scheme}://{p.netloc}{path}"


def _fetch(url: str, timeout: float = 15.0) -> str:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
            return r.read().decode("utf-8", "ignore")
    except Exception:
        return ""


def sitemap_urls(sitemap_url: str, timeout: float = 15.0) -> list[str]:
    xml = _fetch(sitemap_url, timeout)
    if not xml:
        return []
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return re.findall(r"<loc>(.*?)</loc>", xml)
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [e.text for e in root.findall(".//sm:loc", ns) if e.text]
    orphans = [e.text for e in root.findall(".//sm:sitemap/sm:loc", ns) if e.text]
    out: list[str] = []
    for sub in orphans[:20]:  # sitemap index
        out += sitemap_urls(sub, timeout)
    return out + locs


ASSET_EXT = (
    ".css", ".js", ".ico", ".png", ".jpg", ".jpeg", ".svg", ".webp", ".gif",
    ".woff", ".woff2", ".ttf", ".xml", ".txt", ".json", ".webmanifest", ".pdf", ".mp4",
)


def _canon(url: str) -> str:
    """Canonical key: /index.html == /  and /page.html == /page (same page on many SSGs)."""
    u = _norm(url)
    p = urlparse(u)
    path = p.path
    if path.endswith("/index.html"):
        path = path[: -len("index.html")].rstrip("/") or "/"
    return f"{p.scheme}://{p.netloc}{path}"


def audit(pages: dict[str, str], base: str = "") -> dict:
    """pages: url -> html. Returns graph summary + proposals."""
    pages = {u: h for u, h in pages.items()
             if not urlparse(u).path.lower().endswith(ASSET_EXT)}  # assets/xml are not pages
    # canonical page keys (merge /x, /x/, /x/index.html, /x.html spellings)
    canon_of: dict[str, str] = {}
    for u in pages:
        c = _canon(u)
        canon_of.setdefault(c, _norm(u))
        canon_of[c.removesuffix(".html")] = _norm(u)
    keys = set(pages)
    inbound: Counter = Counter()
    broken: Counter = Counter()
    for src, html in pages.items():
        html = SCRIPT.sub("", html or "")  # JS template literals are not links
        for href in HREF.findall(html):
            if href.startswith(("mailto:", "tel:", "javascript:", "data:")) or "${" in href:
                continue
            dst_raw = urljoin(src, href)
            if urlparse(dst_raw).path.lower().endswith(ASSET_EXT):
                continue  # assets are not pages; not broken-link material
            dst = _norm(dst_raw)
            if base and urlparse(dst).netloc != urlparse(base).netloc:
                continue
            target = canon_of.get(_canon(dst)) or canon_of.get(_canon(dst).removesuffix(".html"))
            if target is not None:
                if target != src:
                    inbound[target] += 1
            else:
                broken[dst] += 1
    orphans = sorted(k for k in keys if inbound[k] == 0)
    return {
        "pages": len(keys),
        "inbound_total": sum(inbound.values()),
        "orphans": orphans,
        "broken_targets_top": broken.most_common(20),
        "broken_targets_all": [[u, c] for u, c in broken.most_common()],
        "weak_pages": sorted(keys, key=lambda k: inbound[k])[:20],
        "inbound": {k: inbound[k] for k in sorted(keys)},
    }


def audit_sitemap(sitemap_url: str, limit: int = 100, timeout: float = 15.0) -> dict:
    urls = sitemap_urls(sitemap_url, timeout)[:limit]
    pages = {_norm(u): _fetch(u, timeout) for u in urls}
    return audit(pages, base=sitemap_url)


def audit_dir(path: str | Path) -> dict:
    root = Path(path)
    pages: dict[str, str] = {}
    for f in root.rglob("*.html"):
        rel = "/" + f.relative_to(root).as_posix()
        if rel.endswith("/index.html"):
            rel = rel[: -len("index.html")].rstrip("/") or "/"
        pages[f"http://local{rel}"] = f.read_text(encoding="utf-8", errors="ignore")
    return audit(pages, base="http://local")
