"""Experiment ledger: append-only JSONL record of title/thumbnail/ad experiments.

Revenue optimization without a ledger is guesswork. Every experiment is one
JSON line; summary aggregates per (kind, name, metric).
"""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path


def add(path: str | Path, kind: str, name: str, metric: str, value: float, note: str = "") -> dict:
    rec = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "kind": kind, "name": name, "metric": metric, "value": float(value), "note": note,
    }
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def load(path: str | Path) -> list[dict]:
    p = Path(path)
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return out


def summary(path: str | Path) -> list[dict]:
    groups: dict[tuple, list[float]] = defaultdict(list)
    for r in load(path):
        groups[(r.get("kind", ""), r.get("name", ""), r.get("metric", ""))].append(float(r.get("value", 0)))
    rows = []
    for (kind, name, metric), vals in sorted(groups.items()):
        rows.append({
            "kind": kind, "name": name, "metric": metric, "n": len(vals),
            "mean": round(sum(vals) / len(vals), 6), "max": max(vals), "min": min(vals),
            "last": vals[-1],
        })
    # best-first inside each (kind, metric)
    rows.sort(key=lambda r: (r["kind"], r["metric"], -r["mean"]))
    return rows
