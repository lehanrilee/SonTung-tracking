"""Spotify's Vietnam daily chart (Top 200) as mirrored by kworb.net.

kworb keeps, for every song that ever entered the chart, its highest streams in
Vietnam in a single day ("PkStreams"): the Peak 24h stream record. A song page
also lists the last ~30 days of daily streams, which dates a new peak exactly.
"""
from __future__ import annotations

import html as htmllib
import re
from typing import Dict, List, Optional, Tuple

from .spotify import _http

TOTALS_URL = "https://kworb.net/spotify/country/vn_daily_totals.html"
TRACK_URL = "https://kworb.net/spotify/track/%s.html"


class KworbError(Exception):
    pass


def _num(s: str) -> int:
    digits = re.sub(r"[^\d]", "", s or "")
    return int(digits) if digits else 0


def _text(s: str) -> str:
    return htmllib.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()


def parse_totals(page: str) -> Tuple[Optional[str], List[Dict]]:
    """(date of the latest chart "YYYY-MM-DD", one row per song) from the chart totals page."""
    m = re.search(r"Covers charts from \d{4}/\d\d/\d\d to (\d{4})/(\d\d)/(\d\d)", page)
    body = re.search(r"<tbody>(.*?)</tbody>", page, re.S)
    if not body:
        raise KworbError("Trang kworb đã đổi cấu trúc (không thấy bảng)")
    rows: List[Dict] = []
    for tr in body.group(1).split("<tr>")[1:]:
        # Artist and Title | Days | T10 | Pk | (x?) | PkStreams | Total
        cells = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        track = re.search(r'href="\.\./track/(\w+)\.html">(.*?)</a>', cells[0]) if len(cells) >= 7 else None
        if not track:
            continue
        rows.append({
            "track_id": track.group(1), "title": _text(track.group(2)),
            "artists": [{"id": i, "name": _text(n)}
                        for i, n in re.findall(r'href="\.\./artist/(\w+)\.html">(.*?)</a>', cells[0])],
            "days": _num(cells[1]), "peak_pos": _num(cells[3]), "peak": _num(cells[5]), "total": _num(cells[6]),
        })
    if not rows:
        raise KworbError("Bảng xếp hạng trên kworb trống")
    return ("%s-%s-%s" % m.groups() if m else None), rows


def parse_track_daily(page: str, country: str = "VN") -> List[Tuple[str, int]]:
    """[("YYYY-MM-DD", streams that day in the country)] from a song page's daily table (last ~30 days)."""
    block = re.search(r'<div class="daily">(.*?)</table>', page, re.S)
    if not block:
        return []
    heads = [_text(h) for h in re.findall(r"<th[^>]*>(.*?)</th>", block.group(1), re.S)]
    if country not in heads:
        return []
    col = heads.index(country)
    out: List[Tuple[str, int]] = []
    for day, cells in re.findall(r"<tr><td>(\d{4}/\d\d/\d\d)</td>(.*?)</tr>", block.group(1), re.S):
        tds = [""] + re.findall(r"<td[^>]*>(.*?)</td>", cells, re.S)
        streams = re.search(r'<span class="s">([\d,]+)</span>', tds[col]) if col < len(tds) else None
        if streams:
            out.append((day.replace("/", "-"), _num(streams.group(1))))
    return out


def _get(url: str) -> str:
    status, page, _ = _http(url, {"Accept": "text/html"}, timeout=60)
    if status != 200:
        raise KworbError("kworb trả lỗi HTTP %s" % status)
    return page


def fetch_totals() -> Tuple[Optional[str], List[Dict]]:
    return parse_totals(_get(TOTALS_URL))


def fetch_track_daily(track_id: str) -> List[Tuple[str, int]]:
    return parse_track_daily(_get(TRACK_URL % track_id))
