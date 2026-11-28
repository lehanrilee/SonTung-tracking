"""Music Metrics Vault: daily monthly-listener history (last ~28 days).

Spotify only exposes today's monthly listeners, so this backfills the recent
history once a day per tracked artist (robots.txt allows crawling; one
request per artist per day keeps it polite).
"""
from __future__ import annotations

import calendar
import json
import re
from typing import Dict, List, Tuple

from .spotify import _http

ARTIST_URL = "https://www.musicmetricsvault.com/artists/a/{id}"
_CHART_RE = re.compile(r"show(Listeners|Followers)Modal\)\s*initChart\(JSON\.parse\('(.*?)'\)\)", re.S)


class MMVError(Exception):
    pass


def page_url(artist_id: str) -> str:
    return ARTIST_URL.format(id=artist_id)


def parse_history(html: str) -> Dict[str, List[Tuple[int, int]]]:
    """Return {'ml': [(ts, value)], 'followers': [(ts, value)]} with ts at 12:00 UTC of each day."""
    out: Dict[str, List[Tuple[int, int]]] = {"ml": [], "followers": []}
    for kind, raw in _CHART_RE.findall(html):
        try:
            rows = json.loads(json.loads('"' + raw + '"'))
        except ValueError:
            continue
        key, field = ("ml", "listeners") if kind == "Listeners" else ("followers", "followers")
        for r in rows:
            try:
                y, m, d = (int(x) for x in str(r["date"]).split("-"))
                value = int(r[field])
            except (KeyError, TypeError, ValueError):
                continue
            out[key].append((calendar.timegm((y, m, d, 12, 0, 0)), value))
        out[key].sort()
    return out


def fetch_history(artist_id: str) -> Dict[str, List[Tuple[int, int]]]:
    status, html, _ = _http(page_url(artist_id), {"Accept": "text/html"}, timeout=40)
    if status != 200:
        raise MMVError("MusicMetricsVault trả lỗi HTTP %s" % status)
    data = parse_history(html)
    if not data["ml"]:
        raise MMVError("Không thấy lịch sử monthly listeners trên MusicMetricsVault")
    return data
