"""Viberate "Top Artists From Vietnam" chart (Viberate Popularity, exact values).

The chart page is server-rendered, so one polite request every few hours is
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
