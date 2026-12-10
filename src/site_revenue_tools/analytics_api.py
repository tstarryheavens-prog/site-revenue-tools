"""GA4 Data API / Search Console API fetchers (service account).

Optional dependencies (not needed for the stdlib-only core tools)::

    pip install 'site-revenue-tools[analytics]'   # google-auth + requests

Setup (one-time, in Google Cloud / each property):
  1. Create/select a Google Cloud project and enable
     "Google Analytics Data API" and "Search Console API".
  2. Create a service account and download its JSON key.
  3. Search Console: add the service-account email to each property
     (Settings > Users and permissions, Full user).
  4. GA4: add the service-account email to each property
     (Admin > Property access management, Viewer). The numeric property
     ID is in Admin > Property settings > Property ID (not the G-xxxx
     measurement ID).
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from urllib.parse import quote

GSC_SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"
GA4_SCOPE = "https://www.googleapis.com/auth/analytics.readonly"
GSC_ENDPOINT = (
    "https://searchconsole.googleapis.com/webmasters/v3/sites/{site}/searchAnalytics/query"
)
GA4_ENDPOINT = "https://analyticsdata.googleapis.com/v1beta/properties/{pid}:runReport"


def date_range(days: int, today: date | None = None) -> tuple[str, str]:
    """(start, end) ISO dates covering the last `days` days ending today."""
    end = today or date.today()
    return (end - timedelta(days=days - 1)).isoformat(), end.isoformat()


def _session(credentials_path: str, scope: str):
    try:
        from google.auth.transport.requests import AuthorizedSession
        from google.oauth2 import service_account
    except ImportError as e:  # pragma: no cover - exercised only without extras
        raise RuntimeError(
            "google-auth/requests not installed. Install the analytics extra: "
            "pip install 'site-revenue-tools[analytics]'"
        ) from e
    creds = service_account.Credentials.from_service_account_file(
        credentials_path, scopes=[scope]
    )
    return AuthorizedSession(creds)


def fetch_search_console(
    credentials_path: str,
    site_url: str,
    start_date: str,
    end_date: str,
    dimensions=("query", "page"),
    row_limit: int = 1000,
    session=None,
) -> dict:
    """Search Console click/impression rows via the Search Analytics API."""
    sess = session or _session(credentials_path, GSC_SCOPE)
    body = {
        "startDate": start_date,
        "endDate": end_date,
        "dimensions": list(dimensions),
        "rowLimit": row_limit,
    }
    url = GSC_ENDPOINT.format(site=quote(site_url, safe=""))
    resp = sess.post(url, json=body, timeout=60)
    resp.raise_for_status()
    data = resp.json()
    return {
        "site": site_url,
        "startDate": start_date,
        "endDate": end_date,
        "dimensions": list(dimensions),
        "rows": data.get("rows", []),
    }


def _num(v: str):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return v
    return int(f) if f.is_integer() else f


def fetch_ga4(
    credentials_path: str,
    property_id: str,
    start_date: str,
    end_date: str,
    dimensions=("pagePath",),
    metrics=("screenPageViews", "sessions"),
    session=None,
) -> dict:
    """GA4 Data API runReport rows as flat dicts (dimensions + metrics)."""
    pid = str(property_id).strip()
    if not re.fullmatch(r"\d+", pid):
        raise ValueError(
            f"GA4 property_id must be the numeric ID from GA > Admin > Property "
            f"settings, not a measurement ID like {pid!r}."
        )
    sess = session or _session(credentials_path, GA4_SCOPE)
    body = {
        "dateRanges": [{"startDate": start_date, "endDate": end_date}],
        "dimensions": [{"name": d} for d in dimensions],
        "metrics": [{"name": m} for m in metrics],
    }
    resp = sess.post(GA4_ENDPOINT.format(pid=pid), json=body, timeout=60)
    resp.raise_for_status()
    data = resp.json()
    dim_names = [d.get("name", "") for d in data.get("dimensionHeaders", [])]
    met_names = [m.get("name", "") for m in data.get("metricHeaders", [])]
    rows = []
    for r in data.get("rows", []):
        row = {}
        for name, val in zip(dim_names, r.get("dimensionValues", [])):
            row[name] = val.get("value", "")
        for name, val in zip(met_names, r.get("metricValues", [])):
            row[name] = _num(val.get("value", ""))
        rows.append(row)
    return {
        "propertyId": pid,
        "startDate": start_date,
        "endDate": end_date,
        "dimensions": list(dimensions),
        "metrics": list(metrics),
        "rows": rows,
    }
