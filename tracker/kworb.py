"""Spotify's Vietnam daily chart (Top 200) as mirrored by kworb.net.

kworb keeps, for every song that ever entered the chart, its highest streams in
Vietnam in a single day ("PkStreams"): the Peak 24h stream record. A song page
also lists the last ~30 days of daily streams, which dates a new peak exactly.
"""
from __future__ import annotations

import html as htmllib
import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Dict, List, Optional, Tuple

from .spotify import _http

TOTALS_URL = "https://kworb.net/spotify/country/vn_daily_totals.html"
TRACK_URL = "https://kworb.net/spotify/track/%s.html"
CHART_URL = "https://kworb.net/spotify/country/vn_daily.html"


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


def parse_chart(page: str, artist_id: str) -> Dict:
    """An artist's songs (own and featured) on the latest Vietnam Top 200: {"date": "YYYY-MM-DD", "size": rows on
    the chart, "songs": [...]}. Columns are found by their names, so a new column does not shift the numbers."""
    day = re.search(r"Spotify Daily Chart\s*-\s*Vietnam\s*-\s*(\d{4})/(\d\d)/(\d\d)", page)
    head = re.search(r"<thead>(.*?)</thead>", page, re.S)
    body = re.search(r"<tbody>(.*?)</tbody>", page, re.S)
    if not (day and head and body):
        raise KworbError("BXH Spotify Việt Nam trên kworb đã đổi cấu trúc")
    names = [_text(h) for h in re.findall(r"<th[^>]*>(.*?)</th>", head.group(1), re.S)]
    try:
        col = {k: names.index(k) for k in ("Pos", "P+", "Artist and Title", "Days", "Pk", "Streams")}
    except ValueError:
        raise KworbError("BXH Spotify Việt Nam trên kworb đã đổi cột")
    size, songs = 0, []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", body.group(1), re.S):
        cells = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        if len(cells) != len(names):
            continue
        name = cells[col["Artist and Title"]]
        track = re.search(r'href="[^"]*track/(\w+)\.html">(.*?)</a>', name, re.S)
        if not track or not _num(cells[col["Pos"]]):
            continue
        size += 1
        if artist_id in re.findall(r'href="[^"]*artist/(\w+)\.html"', name):
            songs.append({"track_id": track.group(1), "title": _text(track.group(2)), "pos": _num(cells[col["Pos"]]),
                          "change": _text(cells[col["P+"]]), "days": _num(cells[col["Days"]]),
                          "peak_pos": _num(cells[col["Pk"]]), "streams": _num(cells[col["Streams"]])})
    if size < 100:  # a half-loaded page must not look like "he dropped off the chart"
        raise KworbError("BXH Spotify Việt Nam trên kworb thiếu bài")
    return {"date": "-".join(day.groups()), "size": size, "songs": songs}


def fetch_chart(artist_id: str) -> Dict:
    return parse_chart(_get(CHART_URL), artist_id)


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


_COPIES: Dict[str, Tuple[str, str]] = {}  # url -> (Last-Modified, page) of the last copy read in this run


def _get(url: str, missing_ok: bool = False) -> Optional[str]:
    """A kworb page. Read again within a run, it is only sent if kworb changed it since (If-Modified-Since):
    checking every few minutes costs kworb next to nothing."""
    headers = {"Accept": "text/html"}
    if url in _COPIES:
        headers["If-Modified-Since"] = _COPIES[url][0]
    status, page, hdrs = _http(url, headers, timeout=60)
    if status == 304 and url in _COPIES:
        return _COPIES[url][1]
    if status == 404 and missing_ok:
        _COPIES.pop(url, None)
        return None
    if status != 200:
        raise KworbError("kworb trả lỗi HTTP %s" % status)
    if hdrs.get("last-modified"):
        _COPIES[url] = (hdrs["last-modified"], page)
    else:
        _COPIES.pop(url, None)
    return page


def page_time(url: str) -> Optional[int]:
    """When kworb made the page last read at ``url`` (its Last-Modified), None when unknown."""
    try:
        return int(parsedate_to_datetime(_COPIES[url][0]).timestamp())
    except (KeyError, TypeError, ValueError, IndexError):
        return None


def fetch_totals() -> Tuple[Optional[str], List[Dict]]:
    return parse_totals(_get(TOTALS_URL))


def fetch_track_daily(track_id: str) -> List[Tuple[str, int]]:
    return parse_track_daily(_get(TRACK_URL % track_id))


# --------------------------------------------------------------- a new release
VIDEO_URL = "https://kworb.net/youtube/video/%s.html"
TRENDING_VIDEO_URL = "https://kworb.net/youtube/trending/video/%s.html"
# The 500 most viewed music videos worldwide in the past 24 hours, remade by kworb a few times a day. YouTube's own
# daily chart (charts.youtube.com) only answers real browsers (reCAPTCHA), so this is the daily global ranking.
DAILY_CHART_URL = "https://kworb.net/youtube/"
try:  # kworb writes the list's time in New York; its label says "EDT" even in winter, so the zone decides
    from zoneinfo import ZoneInfo
    _NEW_YORK = ZoneInfo("America/New_York")
except Exception:  # no time zone data: fall back to the label
    _NEW_YORK = None
_US_EASTERN = {"EDT": -4, "EST": -5}


# Music videos trending worldwide: kworb adds up every country's YouTube trending list (remade every ~30 minutes).
TRENDING_WORLD_URL = "https://kworb.net/youtube/trending.html"


def _made_at(page: str, title: str) -> Optional[int]:
    """When kworb made a list, from its heading "<title> | 2026-12-03 13:40 EST" (New York time)."""
    m = re.search(re.escape(title) + r" \| (\d{4}-\d\d-\d\d \d\d:\d\d) ([A-Z]{2,4})", page)
    if not m:
        return None
    made = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M")
    zone = _NEW_YORK or timezone(timedelta(hours=_US_EASTERN.get(m.group(2), -5)))
    return int(made.replace(tzinfo=zone).timestamp())


def parse_daily_chart(page: str, video_id: str) -> Dict:
    """A video's place among the most viewed music videos worldwide in the past 24 hours (``pos``, None when it is
    not on the list), its views in those 24 hours, the list's size and when kworb made it (``at``)."""
    rows = re.findall(r'<tr><td>(\d+)</td><td>[^<]*</td><td class="text"><div><a href="(?:video/|https://www\.youtube\.com/'
                      r'watch\?v=)([A-Za-z0-9_-]{11})[^"]*">[^<]*</a></div></td>\s*<td>([\d,]+)</td>', page)
    if not rows:
        raise KworbError("kworb: không đọc được BXH 24 giờ của YouTube")
    hit = next((r for r in rows if r[1] == video_id), None)
    return {"pos": int(hit[0]) if hit else None, "views": _num(hit[2]) if hit else None, "size": len(rows),
            "at": _made_at(page, "past 24 hours")}


def parse_world_trending(page: str, video_id: str) -> Dict:
    """A video's place on kworb's list of music videos trending worldwide (``pos``, None when it is not on it), in
    how many countries it trends (``countries``) and its three best places there (``top``), with the list's size
    and when kworb made it (``at``)."""
    rows = re.findall(r'<tr><td>(\d+)</td>(?:(?!</tr>).)*?href="/youtube/trending/video/([A-Za-z0-9_-]{11})\.html"'
                      r'(?:(?!</tr>).)*?<td>(\d+)</td>\s*<td class="mp text"><div>(.*?)</div>', page, re.S)
    if not rows:
        raise KworbError("kworb: không đọc được danh sách thịnh hành toàn cầu")
    hit = next((r for r in rows if r[1] == video_id), None)
    return {"pos": int(hit[0]) if hit else None, "countries": int(hit[2]) if hit else None,
            "top": _text(hit[3]) if hit else None, "size": len(rows), "at": _made_at(page, "trending worldwide")}


def fetch_world_trending(video_id: str) -> Dict:
    return parse_world_trending(_get(TRENDING_WORLD_URL), video_id)


def fetch_daily_chart(video_id: str) -> Dict:
    return parse_daily_chart(_get(DAILY_CHART_URL), video_id)


def parse_track_countries(page: str) -> Dict:
    """Latest day of a song on Spotify's daily charts in every country, with its best rank there — and its
    days on the Vietnam chart (``vn_days``: [date, rank, streams], the last ~30 days)."""
    block = re.search(r'<div class="daily">(.*?)</table>', page, re.S)
    if not block:
        return {"date": None, "countries": [], "vn_days": []}
    heads = [_text(h) for h in re.findall(r"<th[^>]*>(.*?)</th>", block.group(1), re.S)][1:]

    def cells(row: str) -> List[Tuple[Optional[int], Optional[int]]]:
        out = []
        for td in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S):
            pos, streams = re.search(r'<span class="p">(\d+)</span>', td), re.search(r'<span class="s">([\d,]+)</span>', td)
            out.append((int(pos.group(1)) if pos else None, _num(streams.group(1)) if streams else None))
        return out

    peak = re.search(r'<tr class="pr"><td>Peak</td>(.*?)</tr>', block.group(1), re.S)
    days = re.findall(r"<tr><td>(\d{4}/\d\d/\d\d)</td>(.*?)</tr>", block.group(1), re.S)
    if not days:
        return {"date": None, "countries": [], "vn_days": []}
    vn = heads.index("VN") if "VN" in heads else None
    vn_days = []
    for d, row in days:
        c = cells(row)
        if vn is not None and vn < len(c) and c[vn][0]:
            vn_days.append([d.replace("/", "-"), c[vn][0], c[vn][1]])
    day, last = days[-1]
    best = cells(peak.group(1)) if peak else []
    countries = []
    for i, (pos, streams) in enumerate(cells(last)):
        if i < len(heads) and pos:
            bp, bs = best[i] if i < len(best) else (None, None)
            countries.append({"code": heads[i].lower(), "pos": pos, "streams": streams, "peak_pos": bp, "peak_streams": bs})
    countries.sort(key=lambda c: c["pos"])
    return {"date": day.replace("/", "-"), "countries": countries, "vn_days": vn_days}


def parse_video_trending(page: Optional[str]) -> Dict:
    """Where a YouTube video is trending right now, per country (overall and music lists)."""
    out = {"overall": [], "music": []}
    for kind in out:
        block = re.search(r'<div class="%s"[^>]*>(.*?)</div>' % kind, page or "", re.S)
        for code, pos, name in re.findall(r'href="/youtube/trending/(\w+)\.html">#(\d+) ([^<]+)</a>',
                                          block.group(1) if block else ""):
            out[kind].append({"code": code.lower(), "country": _text(name), "pos": int(pos)})
    return out


def parse_video_stats(page: Optional[str]) -> Optional[Dict]:
    """kworb's daily stats of a video: most views in one day (and which day), likes, global chart peak."""
    if not page:
        return None
    best = re.search(r"Most views in a day: ([\d,]+) \((\d{4}/\d\d/\d\d)\)", page)
    chart = re.search(r"Peaked at #(\d+)</a> and charted for (\d+) weeks?", page)
    daily = re.search(r'<div class="daily">(.*?)</table>', page, re.S)
    return {
        "best_day": {"views": _num(best.group(1)), "date": best.group(2).replace("/", "-")} if best else None,
        "likes": _num(m.group(1)) if (m := re.search(r"Likes: ([\d,]+)", page)) else None,
        "chart_peak": int(chart.group(1)) if chart else None, "chart_weeks": int(chart.group(2)) if chart else None,
        "daily": [[d.replace("/", "-"), _num(v)] for d, v in
                  re.findall(r"<tr><td>(\d{4}/\d\d/\d\d)</td><td>([\d,]+)</td></tr>", daily.group(1) if daily else "")],
    }


def fetch_track_countries(track_id: str) -> Dict:
    return parse_track_countries(_get(TRACK_URL % track_id, missing_ok=True) or "")


def fetch_video_trending(video_id: str) -> Dict:
    """Where the video trends now (see parse_video_trending), and when kworb made that list (``at``)."""
    url = TRENDING_VIDEO_URL % video_id
    return dict(parse_video_trending(_get(url, missing_ok=True)), at=page_time(url))


def fetch_video_stats(video_id: str) -> Optional[Dict]:
    return parse_video_stats(_get(VIDEO_URL % video_id, missing_ok=True))
