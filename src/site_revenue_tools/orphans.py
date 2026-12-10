"""Orphan-page internal-link planner/applier.

An orphan page (zero inbound internal links) is invisible to readers and
weakly indexed. This module plans sensible insertions — same-section
siblings first, then the site's strongest pages — and, for local HTML
directories, applies them idempotently as a small "related pages" nav block
inserted before </body>. Re-running never duplicates a link.
"""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlparse

from . import links as _links

TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
H1_RE = re.compile(r"<h1[^>]*>(.*?)</h1>", re.I | re.S)
TAG_RE = re.compile(r"<[^>]+>")


def page_title(url: str, html: str) -> str:
    for rx in (TITLE_RE, H1_RE):
        m = rx.search(html or "")
        if m:
            t = re.sub(r"\s+", " ", TAG_RE.sub("", m.group(1))).strip()
            if t:
                return t[:80]
    slug = urlparse(url).path.rstrip("/").rsplit("/", 1)[-1]
    slug = re.sub(r"\.(html?|php)$", "", slug)
    return slug.replace("-", " ").strip().title() or url


def _section(url: str) -> str:
    parts = [p for p in urlparse(url).path.split("/") if p]
    return "/" + parts[0] if len(parts) > 1 else "/"


def plan(pages: dict[str, str], base: str = "", per_orphan: int = 2, max_per_source: int = 5) -> dict:
    """pages: url -> html. Returns {'proposals': [...], 'orphans': [...]}."""
    audit = _links.audit(pages, base=base)
    orphans = audit["orphans"]
    inbound = audit["inbound"]
    titles = {u: page_title(u, h) for u, h in pages.items()}
    # urls each page already links to (canonicalised like the auditor)
    linked: dict[str, set[str]] = {}
    for src, html in pages.items():
        html = _links.SCRIPT.sub("", html or "")
        targets = set()
        for href in _links.HREF.findall(html):
            if "${" in href:
                continue
            from urllib.parse import urljoin
            targets.add(_links._canon(_links._norm(urljoin(src, href))))
        linked[src] = targets

    strong = sorted(pages, key=lambda u: (-inbound.get(u, 0), u))
    proposals = []
    used: dict[str, int] = {u: 0 for u in pages}
    for orphan in orphans:
        sec = _section(orphan)
        siblings = [u for u in strong if u != orphan and _section(u) == sec]
        chosen = []
        for cand in siblings + [u for u in strong if u not in siblings]:
            if len(chosen) >= per_orphan:
                break
            if cand == orphan or used[cand] >= max_per_source:
                continue
            if _links._canon(orphan) in linked.get(cand, set()):
                continue
            chosen.append(cand)
            used[cand] += 1
        proposals.append({
            "orphan": orphan,
            "title": titles[orphan],
            "insert_into": [{"source": c, "anchor_text": titles[orphan]} for c in chosen],
        })
    return {"proposals": proposals, "orphans": orphans, "audit_pages": audit["pages"]}


def _snippet(items: list[tuple[str, str]]) -> str:
    lis = "".join(f'<li><a href="{href}">{txt}</a></li>' for href, txt in items)
    return f'<nav class="srt-related" aria-label="Related pages"><p>関連ページ</p><ul>{lis}</ul></nav>'


def apply_to_dir(root: str | Path, plan_result: dict, max_per_source: int = 5) -> dict:
    """Insert related-links nav into local HTML files. Idempotent.

    plan urls are http://local/... keys produced by links.audit_dir.
    Returns {'files_changed': [...], 'insertions': n}.
    """
    root = Path(root)
    # url -> file mapping (mirrors links.audit_dir key scheme)
    url_to_file: dict[str, Path] = {}
    for f in root.rglob("*.html"):
        rel = "/" + f.relative_to(root).as_posix()
        if rel.endswith("/index.html"):
            rel = rel[: -len("index.html")].rstrip("/") or "/"
        url_to_file[f"http://local{rel}"] = f

    inserts: dict[Path, list[tuple[str, str]]] = {}
    for prop in plan_result.get("proposals", []):
        orphan_url = prop["orphan"]
        orphan_file = url_to_file.get(orphan_url)
        if orphan_file is None:
            continue
        for ins in prop["insert_into"]:
            src_file = url_to_file.get(ins["source"])
            if src_file is None or src_file == orphan_file:
                continue
            href = Path(Path(orphan_file).relative_to(root)).as_posix()
            # relative href from the source file's directory
            try:
                rel_href = Path("../" * len(src_file.relative_to(root).parent.parts)) / href \
                    if str(src_file.relative_to(root).parent) != "." else Path(href)
                rel_href = rel_href.as_posix()
                # normalise ./x and a/../x spellings
                parts: list[str] = []
                for seg in rel_href.split("/"):
                    if seg == "..":
                        if parts and parts[-1] != "..":
                            parts.pop()
                        else:
                            parts.append(seg)
                    elif seg and seg != ".":
                        parts.append(seg)
                href_use = "/".join(parts) or href
            except Exception:
                href_use = "/" + href
            inserts.setdefault(src_file, []).append((href_use, ins["anchor_text"]))

    changed, insertions = [], 0
    for src_file, items in inserts.items():
        html = src_file.read_text(encoding="utf-8", errors="ignore")
        # drop links already present
        fresh = [(h, t) for h, t in items if f'href="{h}"' not in html and f"href='{h}'" not in html]
        fresh = fresh[:max_per_source]
        if not fresh or "srt-related" in html:
            continue
        block = _snippet(fresh)
        if "</body>" in html:
            html = html.replace("</body>", block + "</body>", 1)
        else:
            html += block
        src_file.write_text(html, encoding="utf-8")
        changed.append(str(src_file))
        insertions += len(fresh)
    return {"files_changed": changed, "insertions": insertions}
