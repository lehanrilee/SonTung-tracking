"""Anniversaries of Sơn Tùng M-TP's songs and MVs: the list in the tab "Lịch mốc" and the owner's private reminders.

The date is the day a song or MV first came out, in Vietnam time. Neither Spotify nor the watch page is enough: Spotify
shows the day a song was put on Spotify (years late for the first ones), and the watch page gives California's date (a
midnight release in Vietnam looks a day early). So the dates in config/anniversaries.json were each confirmed by a
source of that time, and every other MV of the channel counts from the exact moment YouTube's official API gives.
"""
from __future__ import annotations

import json
import os
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional

from .util import norm_title

CONFIG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", "anniversaries.json")
VN = timezone(timedelta(hours=7))
REMIND_DAYS = (7, 1)     # a reminder a week before (time to prepare a post) and another one the day before
REMIND_HOURS = (8, 22)   # Vietnam time: never at night
AHEAD_DAYS = 366


def load(path: str = CONFIG) -> Dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _day(ts: int) -> date:
    return datetime.fromtimestamp(ts, VN).date()


def _in_year(day: date, year: int) -> date:
    try:
        return day.replace(year=year)
    except ValueError:  # 29 February
        return date(year, 2, 28)


def upcoming(db, main_id: str, ts: int, conf: Optional[Dict] = None) -> List[Dict]:
    """Every song or MV with a confirmed date, by its next anniversary (today included)."""
    conf = conf or load()
    tracks = {t["id"]: t for t in db.tracks_of(main_id)}
    names = {}
    for t in tracks.values():
        names.setdefault(norm_title(t["name"]), t["id"])
    videos = {v["id"]: v for v in db.yt_videos() if v["active"] and not v["upcoming"]}
    entries = [dict(e, date=date.fromisoformat(e["date"])) for e in conf["list"]]
    known = {e.get("video") for e in entries} | set(conf.get("old_uploads") or [])
    for v in videos.values():
        if v["kind"] == "mv" and v["published_at"] and v["id"] not in known:
            entries.append({"title": v["song"] or v["title"], "what": "MV", "date": _day(v["published_at"]),
                            "video": v["id"], "track": names.get(norm_title(v["song"]))})
    today, out = _day(ts), []
    for e in entries:
        nxt = _in_year(e["date"], today.year)
        if nxt < today:
            nxt = _in_year(e["date"], today.year + 1)
        years = nxt.year - e["date"].year
        if years < 1 or (nxt - today).days > AHEAD_DAYS:
            continue
        t, v = tracks.get(e.get("track")) or {}, videos.get(e.get("video")) or {}
        out.append({
            "id": "%s:%s" % (e.get("video") or e.get("track"), e["date"].isoformat()), "title": e["title"],
            "what": e["what"], "released": e["date"].isoformat(), "next": nxt.isoformat(),
            "next_at": int(datetime(nxt.year, nxt.month, nxt.day, tzinfo=VN).timestamp()),
            "days": (nxt - today).days, "years": years,
            "track": t.get("id"), "streams": t.get("playcount"), "streams_at": t.get("last_checked_at"),
            "video": v.get("id"), "views": v.get("views"), "views_at": v.get("last_checked_at"),
            "cover": v.get("thumb") or t.get("cover"), "wide": bool(v.get("thumb")),
        })
    return sorted(out, key=lambda a: (a["next"], -a["years"], a["title"]))


def view(db, main_id: str, ts: int) -> Dict:
    conf = load()
    return {"list": upcoming(db, main_id, ts, conf), "unsure": conf.get("unsure") or []}


def remind(db, notifier, main_id: str, ts: int) -> int:
    """Tell the owner, privately: once in the last week and once the day before. Returns how many were sent."""
    from .engine import fmt_num, fmt_time
    if not REMIND_HOURS[0] <= datetime.fromtimestamp(ts, VN).hour < REMIND_HOURS[1]:
        return 0
    sent = 0
    for a in upcoming(db, main_id, ts):
        # A reminder missed (no update that day) still goes out later, but never on the day itself or twice at once.
        stage = next((d for d in sorted(REMIND_DAYS) if 1 <= a["days"] <= d), None)
        if stage is None:
            continue
        day = date.fromisoformat(a["next"]).strftime("%d/%m/%Y")
        lines = ["Ra mắt ngày %s." % date.fromisoformat(a["released"]).strftime("%d/%m/%Y")]
        if a["views"]:
            lines.append("YouTube: %s lượt xem (lúc %s)" % (fmt_num(a["views"]), fmt_time(a["views_at"])))
        if a["streams"]:
            lines.append("Spotify: %s stream (lúc %s)" % (fmt_num(a["streams"]), fmt_time(a["streams_at"])))
        lines.append("Tạo ảnh để đăng: bản riêng, tab Lịch mốc.")
        when = "Ngày mai" if a["days"] == 1 else "Còn %d ngày" % a["days"]
        if notifier.alert("anniversary", "info", "🎂 %s: %s %s tròn %d năm (%s)" % (
                when, a["what"], a["title"], a["years"], day), "\n".join(lines),
                dedupe="anniversary:%s:%s:%d" % (a["id"], a["next"], stage), artist_id=main_id):
            sent += 1
    return sent
