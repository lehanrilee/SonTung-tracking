"""Viberate national charts (Viberate Popularity, exact values).

The chart pages are server-rendered, so one request per country every few hours is
enough; the data comes from the page's embedded ``__NEXT_DATA__`` JSON.
"""
from __future__ import annotations

import json
import re
from typing import Dict, List, Optional

from .spotify import _http
from .util import dig, to_int

CHART_URL = "https://www.viberate.com/music-charts/top-artists-from-vietnam/"


class ViberateError(Exception):
    pass


def parse_chart(html: str, limit: int = 10) -> Dict:
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        raise ViberateError("Trang Viberate đã đổi cấu trúc (không thấy dữ liệu)")
    try:
        data = dig(json.loads(m.group(1)), "props", "pageProps", "data") or {}
    except ValueError:
        raise ViberateError("Không đọc được dữ liệu Viberate")
    rows: List[Dict] = []
    for i, a in enumerate((data.get("data") or [])[:limit], start=1):
        genres = a.get("genres") or []
        images = a.get("images") or []
        rows.append({
            "rank": i,
            "name": a.get("name") or "",
            "slug": a.get("slug"),
            "image": images[0] if images else None,
            "genre": genres[0].get("name") if genres and isinstance(genres[0], dict) else None,
            "popularity": to_int(dig(a, "metric", "value")),
        })
    if not rows:
        raise ViberateError("Bảng xếp hạng Viberate trống")
    return {"updated_at": data.get("updated_at"), "rows": rows}


def fetch_chart(limit: int = 10) -> Dict:
    status, html, _ = _http(CHART_URL, {"Accept": "text/html"}, timeout=40)
    if status != 200:
        raise ViberateError("Viberate trả lỗi HTTP %s" % status)
    return parse_chart(html, limit)


def guess_spotify_id(name: str, known: Dict[str, str]) -> Optional[str]:
    """Match a Viberate name to a tracked Spotify artist (case/diacritic-insensitive)."""
    import unicodedata

    def key(s: str) -> str:
        s = unicodedata.normalize("NFD", (s or "").replace("đ", "d").replace("Đ", "D"))
        return re.sub(r"[^a-z0-9]", "", "".join(c for c in s if not unicodedata.combining(c)).lower())

    k = key(name)
    for sname, sid in known.items():
        ks = key(sname)
        if ks and (ks == k or (len(ks) > 3 and (ks in k or k in ks))):
            return sid
    return None


# Only the first ten artists per country can make the regional Top 10.
SEA = {
    "vietnam": "Việt Nam", "thailand": "Thái Lan", "indonesia": "Indonesia",
    "philippines": "Philippines", "singapore": "Singapore", "malaysia": "Malaysia",
    "myanmar": "Myanmar", "cambodia": "Campuchia", "brunei-darussalam": "Brunei",
    "timor-leste": "Timor-Leste", "lao-people-s-democratic-republic": "Lào",
}


def country_chart(country: str) -> Dict:
    url = CHART_URL.replace("from-vietnam/", "from-%s/" % country)
    status, html, _ = _http(url, {"Accept": "text/html"}, timeout=10)
    # Some missing charts redirect to the charts home page with HTTP 200.
    if status != 200 or not re.search(r"<(?:title|h1)\b[^>]*>\s*Top Artists From ", html, re.I):
        raise ViberateError("Không có bảng nghệ sĩ")
    rows = parse_chart(html)["rows"]
    if not all(r["name"] and r["slug"] and r["popularity"] is not None for r in rows):
        raise ViberateError("Thiếu điểm Viberate")
    return {"url": url, "rows": rows}


def sea_chart(charts: Dict, previous: Dict) -> Dict:
    """Merge the national charts by exact popularity, never by country rank."""
    last = {r["slug"]: r for r in previous.get("rows", [])}
    ranked = {}
    for country, chart in charts.items():
        for row in chart["rows"]:
            slug, score = row["slug"], row["popularity"]
            if not slug or score is None or (slug in ranked and ranked[slug]["popularity"] >= score):
                continue
            old = last.get(slug)
            ranked[slug] = dict(row, country=SEA[country], is_main=slug == "son-tung-m-tp",
                                delta=score - old["popularity"] if old else None)
    rows = sorted(ranked.values(), key=lambda r: -r["popularity"])[:10]
    for i, row in enumerate(rows, 1):
        row["rank"] = i
    return {"rows": rows, "sources": [[SEA[k], c["url"]] for k, c in charts.items()],
            "missing": [name for k, name in SEA.items() if k not in charts]}
