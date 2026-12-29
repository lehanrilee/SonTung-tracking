"""New Songs recaps: the first 15 days of every release, kept for good.

The view and stream counts of a song stay in the database, but where it charted (kworb) and its premiere are only held
for the song the New Songs tab follows, and the next release overwrites them. When a campaign ends, or the owner
announces the next song, ``keep`` puts a copy aside; ``build`` works out the numbers shown on the website.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, List, Optional, Sequence

from .analytics import DAY, chart_first_week, interpolate, milestone_times, value_at
from .seeds import RECAP_TRENDING
from .util import norm_title, now

DAYS = 15
VN = 7 * 3600
SETTLE_EVERY = 3 * 3600      # Spotify's chart of day 15 comes out a day or two after the campaign…
SETTLE_FOR = 5 * DAY         # … or never, when the song has left the chart: stop waiting after 5 days
SETTLE_LIMIT = 30 * DAY      # kworb lists about 30 days, no use asking later
START_GAP = 1800             # counting began within 30 minutes of the release: the curve starts there at 0
LATE_COUNT = DAY             # a counter last read longer than this before day 15 ended says nothing about day 15


def chart_dates(rel: int) -> List[str]:
    """The 15 chart days: calendar dates in Vietnam from the release day."""
    first = datetime.fromtimestamp(rel + VN, timezone.utc).date()
    return [(first + timedelta(days=k)).isoformat() for k in range(DAYS)]


def keep(db, up: Dict, rel: Optional[int]) -> bool:
    """Put aside what is only known while ``up`` is the song followed. A copy made after the 15 days is final."""
    if not up.get("title") or rel is None or now() < rel:
        return False
    recaps = dict(db.get_setting("recaps", {}) or {})
    key, end = str(rel), rel + DAYS * DAY
    if (recaps.get(key) or {}).get("kept_at", 0) >= end:
        return False
    data = db.get_setting("new_song_data", {}) or {}
    refs = {"sp_charts": up.get("track_id"), "am_charts": up.get("title")}
    kworb = {k: v["data"] for k, v in data.items()
             if (v or {}).get("data") and v.get("ref") and v["ref"] == refs.get(k, up.get("yt_id"))}
    premiere = db.get_setting("premiere", {}) or {}
    recaps[key] = {"title": up["title"], "release_at": rel, "logo": up.get("logo"), "yt_id": up.get("yt_id"),
                   "track_id": up.get("track_id"), "kworb": kworb, "kept_at": now(),
                   "premiere": premiere if up.get("yt_id") and premiere.get("vid") == up["yt_id"] else {}}
    db.set_setting("recaps", recaps)
    return True


def settle(db, fetch: Callable[[str], Dict]) -> None:
    """After day 15, read a song's Spotify chart days again until the last of them is out."""
    recaps, changed = dict(db.get_setting("recaps", {}) or {}), False
    for key, r in recaps.items():
        t, end = now(), r["release_at"] + DAYS * DAY
        if r.get("settled") or not r.get("track_id") or not end < t < end + SETTLE_LIMIT \
                or t - int(r.get("tried_at") or 0) < SETTLE_EVERY - 30:
            continue
        r = dict(r, tried_at=t)
        try:
            new = fetch(r["track_id"])
            charts = dict(r["kworb"].get("sp_charts") or {})
            days = {d[0]: d for d in (charts.get("vn_days") or []) + (new.get("vn_days") or [])}
            charts["vn_days"] = [days[d] for d in sorted(days)]
            r.update(kworb=dict(r["kworb"], sp_charts=charts),
                     settled=chart_dates(r["release_at"])[-1] in days or t > end + SETTLE_FOR)
        except Exception as e:  # optional source: tried again in 3 hours
            print("recap: chưa đọc được BXH Spotify (%s)" % e, flush=True)
        recaps[key], changed = r, True
    if changed:
        db.set_setting("recaps", recaps)


def _youtube(db, r: Dict) -> Optional[Dict]:
    vid, rel = r.get("yt_id"), r["release_at"]
    row = db.yt_video(vid) if vid else None
    if not row:
        return None
    end = rel + DAYS * DAY
    pts = [p for p in db.points("y:" + vid, "views") if p[0] >= rel]
    curve = [(rel, 0, "start")] + pts if pts and 0 < pts[0][0] - rel <= START_GAP else pts

    def at(ts: int) -> Optional[int]:
        if not curve or ts < curve[0][0] or curve[-1][0] < ts - LATE_COUNT:
            return None
        return int(round(interpolate(curve, ts)))

    def gains(size: int, count: int) -> List[Optional[int]]:
        v = [at(rel + k * size) for k in range(count + 1)]
        return [b - a if a is not None and b is not None else None for a, b in zip(v, v[1:])]

    def last(metric: str) -> Optional[int]:
        p = db.points("y:" + vid, metric)
        return value_at(p, end) if p and p[-1][0] >= end - LATE_COUNT else None

    from .engine import NEW_SONG_YT_MARKS
    k, pr = r["kworb"], r.get("premiere") or {}
    seen = (k.get("yt_trending") or {}).get("best") or RECAP_TRENDING.get(vid) or {}
    world, chart = k.get("yt_world") or {}, k.get("yt_daily") or {}
    steps = [h * 3600 for h in range(25)] + [h * 3600 for h in range(30, DAYS * 24 + 1, 6)]
    return {"id": vid, "title": row["title"], "thumb": row["thumb"], "views": at(end),
            "likes": last("likes"), "comments": last("comments"),
            "first_hour": at(rel + 3600), "first24h": at(rel + DAY), "first7d": at(rel + 7 * DAY),
            "hours": gains(3600, 24), "days": gains(DAY, DAYS),
            "milestones": [m for m in milestone_times(pts, rel, NEW_SONG_YT_MARKS) if m["at"] <= end],
            "curve": [[s, v] for s, v in ((s, at(rel + s)) for s in steps) if v is not None],
            "premiere": {x: pr.get(x) for x in ("status", "peak", "peak_at", "peak_note")} if pr else None,
            "trending": seen, "world_best": world.get("best"), "world_countries": world.get("most") or seen.get("most"),
            "chart_best": chart.get("best"), "chart_best_at": chart.get("best_at")}


def _chart(days: Sequence[Sequence], dates: List[str]) -> Optional[Dict]:
    """Days on a daily chart, best rank (first day it was reached), day with the most streams, streams added up."""
    rows = [d for d in days if d[0] in dates and d[1]]
    if not rows:
        return None
    best, peak = min(rows, key=lambda d: (d[1], d[0])), max(rows, key=lambda d: d[2] or 0)
    return {"days": len(rows), "best": {"date": best[0], "pos": best[1]},
            "best_days": sum(1 for d in rows if d[1] == best[1]),
            "peak": {"date": peak[0], "streams": peak[2]} if peak[2] else None,
            "streams": sum(d[2] or 0 for d in rows) or None}


def _spotify(db, r: Dict, dates: List[str]) -> Optional[Dict]:
    tid, rel = r.get("track_id"), r["release_at"]
    track = db.track(tid) if tid else None
    if not track:
        return None
    from .engine import NEW_SONG_SP_MARKS
    end, plays = rel + DAYS * DAY, db.points("t:" + tid, "plays")

    def after(ts: int) -> Optional[Dict]:  # the first number Spotify shows once these days are over
        return next(({"plays": p[1], "at": p[0]} for p in plays if p[0] >= ts), None)

    charts = r["kworb"].get("sp_charts") or {}
    vn = [d for d in charts.get("vn_days") or [] if d[0] in dates]
    return {"id": tid, "cover": track["cover"], "plays": after(end), "plays_7d": after(rel + 7 * DAY),
            "milestones": [m for m in milestone_times(plays, rel, NEW_SONG_SP_MARKS) if m["seen"] <= end],
            "vn_days": vn, "vn": _chart(vn, dates), "week": chart_first_week(vn, rel),
            "read": bool(charts), "pending": not r.get("settled")}


def _apple(r: Dict, dates: List[str]) -> Optional[Dict]:
    am = r["kworb"].get("am_charts")
    if not am:
        return None
    days = {d: p for d, p in (am.get("vn_days") or {}).items() if d in dates}
    return {"vn_days": days, "vn": _chart([[d, p, None] for d, p in sorted(days.items())], dates),
            "countries": [{"code": c["code"], "best": c["best"]} for c in am.get("countries") or [] if c.get("best")],
            "of": am.get("of")}


def build(db) -> List[Dict]:
    """Every finished campaign, newest first."""
    out = []
    for r in (db.get_setting("recaps", {}) or {}).values():
        rel = r["release_at"]
        if now() < rel + DAYS * DAY:
            continue
        dates = chart_dates(rel)
        out.append({"title": r["title"], "release_at": rel, "end_at": rel + DAYS * DAY, "days": DAYS, "logo": r.get("logo"),
                    "dates": dates, "youtube": _youtube(db, r), "spotify": _spotify(db, r, dates),
                    "apple": _apple(r, dates)})
    return sorted(out, key=lambda x: -x["release_at"])


def replaced(old: Dict, new: Dict) -> bool:
    """The owner announces another song (or another release of the same one)."""
    return norm_title(old.get("title") or "") != norm_title(new.get("title") or "") \
        or old.get("release_at") != new.get("release_at")
