"""Wrapped (private view, tab "Wrapped"): what a month and a year brought, in whole days of Vietnam time.

A preview (``final`` false) appears in the last week of a month or year and follows every update. The day after the last
one, once Spotify's count of that day is in and settled (13:00; until midnight when Spotify is late), the edition is
written for good and the owner is told; only its best rank on Spotify's Vietnam chart, which comes out a day or two
later, may still be added. Editions are kept in the setting ``wrapped_reports``.
Detailed counting began on 29/11/2026. An edition never claims more than was counted: when the period began earlier,
``partial`` is true and ``from`` is the first whole day; what is known for the whole year (its releases, all their
views and streams, the highest monthly listeners on record) does not depend on it.
"""
from __future__ import annotations

import copy
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Sequence, Tuple

from . import posts
from .analytics import daily_channel_views
from .weekly import (DAY, FRESH, FRESH_SLOW, HOUR, KINDS, SETTLE, SOCIAL, SPOTIFY_LAST, VN, cover_id, fetch_covers,
                     growth, reading, spotify_cut)

PREVIEW = 7 * DAY        # an unfinished month or year is shown in its last week
MIN_DAYS = 20            # a month counted for fewer days has no edition
CHART_WAIT = 5 * DAY     # the chart of the last day comes out late, or never when no song of his is on it
TOP = 5
SHOWN_MONTHS = 24        # on the page; every year stays
PAGE = "https://lehanrilee.github.io/SonTung-tracking/rieng.html#/wrapped"
GOALS = ("milestone", "target", "song_milestone", "yt_milestone", "yt_total", "yt_subs")
STREAM_GOALS = ("milestone", "target", "song_milestone")


# ------------------------------------------------------------------ time
def midnight(day: date) -> int:
    return int(datetime(day.year, day.month, day.day, tzinfo=VN).timestamp())


def day_of(ts: int) -> date:
    return datetime.fromtimestamp(ts, VN).date()


def cut(total: Sequence, start: int) -> Tuple[int, bool]:
    """(when Spotify's counts of the day that ended at ``start`` are read, whether they were in). As in the weekly
    bulletin, except that a count after 13:00 is still waited for until midnight."""
    at, there = spotify_cut(total, start)
    if there:
        return at, True
    late = next((t for t, _, kind in total if kind == "change" and start + SPOTIFY_LAST < t < start + DAY), None)
    return (late + SETTLE, True) if late else (at, False)


def tracked_from(total: Sequence) -> Optional[int]:
    """The first midnight from which whole days of streams are known."""
    first = next((t for t, _, kind in total if kind == "change"), None)
    if first is None:
        return None
    start = midnight(day_of(first))
    return start if first <= start + SPOTIFY_LAST else start + DAY


def periods(since: int, ts: int) -> List[Tuple[str, date, date]]:
    """(id, first day, first day after it) of every month and year from ``since`` to ``ts``."""
    first, today, out = day_of(since), day_of(ts), []
    for year in range(first.year, today.year + 1):
        out.append((str(year), date(year, 1, 1), date(year + 1, 1, 1)))
        for month in range(1, 13):
            a, b = date(year, month, 1), date(year + month // 12, month % 12 + 1, 1)
            if b > first and a <= today:
                out.append(("%d-%02d" % (year, month), a, b))
    return out


# ------------------------------------------------------------------ parts
def _stream_days(total: Sequence, t0: int, t1: int) -> Tuple[List[List], int]:
    """([[day, streams]] for every whole day counted, end of the last one)."""
    out, last = [], t0
    for start in range(t0, t1, DAY):
        (a, there_a), (b, there_b) = cut(total, start), cut(total, start + DAY)
        if not there_b:
            continue
        last = start + DAY
        v0, v1 = reading(total, a, FRESH_SLOW), reading(total, b, FRESH_SLOW)
        if there_a and v0 and v1 and v0["how"] == v1["how"] == "read" and v1["v"] >= v0["v"]:
            out.append([day_of(start).isoformat(), v1["v"] - v0["v"]])
    return out, last


def _view_days(points: Sequence, t0: int, t1: int) -> List[List]:
    """[[day, views]]: like the YouTube tab, a day next to a hole in the history has no number."""
    a, b = day_of(t0).isoformat(), day_of(t1 - 1).isoformat()
    return [[d["date"], d["gain"]] for d in daily_channel_views(points, None)
            if a <= d["date"] <= b and d["gain"] is not None and not d["partial"]]


def _best(days: List[List]) -> Optional[Dict]:
    top = max(days, key=lambda d: d[1], default=None)
    return {"date": top[0], "n": top[1]} if top and len(days) > 1 else None


def _listeners(db, main_id: str, year: Optional[int], s0: int, s1: int) -> Optional[Dict]:
    pts = db.points("a:" + main_id, "ml")
    out = growth(pts, s0, s1, FRESH_SLOW)
    if not out:
        return None
    inside = [p for p in pts if s0 <= p[0] <= s1]
    if inside:
        t, v, _ = max(inside, key=lambda p: (p[1], -p[0]))
        out["peak"] = {"n": v, "date": day_of(t).isoformat()}
    known = (db.get_setting("ml_peaks", {}) or {}).get(main_id) or {}  # the owner's list: its year is sure, its day often not
    when = str(known.get("date") or known.get("when") or "")
    if year and (when.startswith("%d-" % year) or when.endswith("/%d" % year)) and known["value"] > (out.get("peak") or {}).get("n", 0):
        out["peak"] = {"n": known["value"], "when": when, "source": known.get("source")}
    return out


def _releases(db, tracks: Dict[str, Dict], a: date, b: date, s1: int, t1: int) -> List[Dict]:
    """What came out in the period: the channel's MVs and versions, and songs that are only on Spotify. The whole period
    counts, also the days before the counting began: a release starts from 0, so all its numbers are of this period."""
    from .anniversary import _key, _what, load
    by_name = {}
    for t in tracks.values():
        by_name.setdefault(_key(t["name"]), t)
    out, used = [], set()

    def add(title, what, day, video=None, track=None):
        views = reading(db.points("y:" + video["id"], "views"), t1, FRESH_SLOW) if video else None
        plays = reading(db.points("t:" + track["id"], "plays"), s1, FRESH_SLOW) if track else None
        out.append({"title": title, "what": what, "date": day.isoformat(), "video": video and video["id"],
                    "track": track and track["id"], "cover": track and track["cover"],
                    "views": views and views["v"], "streams": plays and plays["v"]})

    for v in db.yt_videos(music_only=True):
        if v["active"] and not v["upcoming"] and v["published_at"] and _what(v) and a <= day_of(v["published_at"]) < b:
            track = by_name.get(_key(v["song"]))
            used.add(track and track["id"])
            add(v["song"] or v["title"], _what(v), day_of(v["published_at"]), v, track)
    # Spotify's own date is the day a song was put there: not a release when the song is known to be older.
    older = {e.get("track") for e in load()["list"] if e["date"] < a.isoformat()}
    older_names = {_key(v["song"]) for v in db.yt_videos(music_only=True) if v["published_at"] and day_of(v["published_at"]) < a}
    for t in tracks.values():
        day = t["release_date"] or ""
        if len(day) == 10 and a.isoformat() <= day < b.isoformat() and t["id"] not in used | older and _key(t["name"]) not in older_names:
            add(t["name"], "Bài hát", date.fromisoformat(day), None, t)
    return sorted(out, key=lambda r: (-(r["views"] or 0), -(r["streams"] or 0)))


def _chart(db, tracks: Dict[str, Dict], first: str, last: str) -> Optional[Dict]:
    """The best rank on Spotify's daily Vietnam Top 200 and how many songs were on it."""
    state = db.get_setting("vn_chart", {}) or {}
    days = {t: dict(d) for t, d in (state.get("days") or {}).items() if t in tracks}
    for r in (db.get_setting("recaps", {}) or {}).values():  # a new song's own days, read before this list existed
        if r.get("track_id") in tracks:
            mine = days.setdefault(r["track_id"], {})
            for d in ((r.get("kworb") or {}).get("sp_charts") or {}).get("vn_days") or []:
                mine.setdefault(d[0], [d[1], d[2]])
    rows = [(r[0], d, t) for t, all_days in days.items() for d, r in all_days.items() if first <= d <= last and r[0]]
    if not rows:
        return None
    pos, day, tid = min(rows)
    return {"pos": pos, "date": day, "id": tid, "name": tracks[tid]["name"], "songs": len({t for _, _, t in rows}),
            "until": max(d for _, d, _ in rows)}


def _grown(points: Sequence, born: Optional[int], a: int, b: int, t0: int) -> Optional[Dict]:
    """Growth from ``a`` to ``b``; a work that came out in the days counted (from ``t0``) started from 0."""
    g = growth(points, a, b, FRESH_SLOW)
    if g and born and t0 <= born < b:
        g["gain"] = g["value"]
        g.pop("from", None)
    return g


def _milestones(db, main_id: str, tracks: Dict[str, Dict], t0: int, t1: int, s0: int, s1: int) -> List[Dict]:
    """A stream milestone belongs to the day Spotify counted, the others to their own time."""
    rows = db.q("SELECT ts, kind, title, artist_id, track_id FROM alerts WHERE ts>=? AND ts<=? AND kind IN (%s) ORDER BY ts, id"
                % ",".join("?" * len(GOALS)), (t0, s1, *GOALS))
    return [{"ts": min(a["ts"], t1 - 1), "kind": a["kind"], "title": a["title"]} for a in rows
            if (s0 < a["ts"] <= s1 if a["kind"] in STREAM_GOALS else a["ts"] < t1)
            and (a["track_id"] in tracks if a["kind"] == "song_milestone" else a["artist_id"] == main_id)]


def _premiere(db, a: date, b: date) -> Optional[Dict]:
    rows = [r for r in (db.get_setting("recaps", {}) or {}).values()
            if a <= day_of(r["release_at"]) < b and (r.get("premiere") or {}).get("peak")]
    top = max(rows, key=lambda r: r["premiere"]["peak"], default=None)
    return {"title": top["title"], "peak": top["premiere"]["peak"]} if top else None


def _posts(db, channel: Optional[str], a: date, t0: int, t1: int) -> Optional[Dict]:
    """How many posts he made on each network from ``t0`` to ``t1``. TikTok and YouTube list the whole channel, so in a
    partly counted year theirs are also known from its first day (``all``)."""
    state = db.get_setting("social_state", {}) or {}
    rows, days = [], {}
    for key, name in (*SOCIAL, ("youtube", "YouTube")):
        now, whole = state.get(key) or {}, key in ("tiktok", "youtube")
        if key == "youtube":
            # Shorts are posts too: they are only in the channel's own list of uploads. A premiere counts when it began.
            rows_of = {v["id"]: v for v in db.yt_videos() if v["channel_id"] == channel}
            came = {i: v["published_at"] or midnight(date.fromisoformat(v["published"])) + DAY // 2 for i, v in rows_of.items()
                    if (v["published_at"] or v["published"]) and v["active"] and v["tab"] in ("videos", "live")}
            listed = db.get_setting("yt_posted", {}) or {}
            if listed:
                came = {i: (rows_of.get(i) or {}).get("published_at") or at for i, at in listed.items()}
            made = [at for i, at in came.items() if not (rows_of.get(i) or {}).get("upcoming")]
        elif key == "tiktok":
            made = [v["at"] for v in ((db.get_setting("tt_listen", {}) or {}).get("channel") or {}).values() if v.get("at")]
        else:
            made = posts.times(db, key)
        if not made:
            continue
        mine = [t for t in made if t0 <= t < t1]
        row = {"key": key, "name": name, "n": len(mine)}
        # The list could not be read lately, the profile's own count could: what it grew by is the better number.
        grown = growth(db.points("so:" + key, "posts"), t0, t1) if key in ("instagram", "threads", "tiktok") else None
        if (now.get("posts_at") or t1) < t1 - DAY:
            row["read_to"] = now["posts_at"]
            if grown and grown["gain"] > row["n"]:
                row["n"] = grown["gain"]
        if whole and t0 > midnight(a):
            row["all"] = sum(midnight(a) <= t < t1 for t in made)
        rows.append(row)
        for t in mine:
            d = day_of(t).isoformat()
            days[d] = days.get(d, 0) + 1
    if not rows:
        return None
    return {"total": sum(r["n"] for r in rows), "best": _best(sorted([d, n] for d, n in days.items())),
            "rows": sorted(rows, key=lambda r: -r["n"])}


# ----------------------------------------------------------------- edition
def build(db, main_id: str, channel: Optional[str], key: str, a: date, b: date, ts: int) -> Optional[Dict]:
    total = db.points("a:" + main_id, "total")
    since = tracked_from(total)
    if since is None:
        return None
    t0, over = max(midnight(a), since), midnight(b)
    t1 = min(over, ts)
    if t1 <= t0:
        return None
    s0, there0 = cut(total, t0)
    end, there1 = cut(total, over)
    s1 = min(end, ts)
    streams = growth(total, s0, s1, FRESH_SLOW)
    if not streams:
        return None
    days, spotify_to = _stream_days(total, t0, over if ts >= over else t1)
    streams["days"] = (spotify_to - t0) // DAY
    streams["best"] = _best(days)
    tracks = {t["id"]: t for t in db.tracks_of(main_id)}
    videos = {v["id"]: v for v in db.yt_videos(music_only=True) if v["active"] and not v["upcoming"]}
    plays, seen = db.points_many(["t:" + t for t in tracks], "plays"), db.points_many(["y:" + v for v in videos], "views")
    # Spotify's date may be a re-release: a song is new here when its very first count came with that day.
    born = {i: midnight(date.fromisoformat(t["release_date"])) for i, t in tracks.items()
            if len(t["release_date"] or "") == 10 and plays["t:" + i]
            and plays["t:" + i][0][0] - midnight(date.fromisoformat(t["release_date"])) < 2 * DAY}
    songs = [dict(g, id=i, name=t["name"], cover=t["cover"]) for i, t in tracks.items()
             for g in [_grown(plays["t:" + i], born.get(i), s0, s1, t0)] if g and g["gain"] > 0]
    mvs = [dict(g, id=i, name=v["song"] or v["title"], kind=KINDS.get(v["kind"])) for i, v in videos.items()
           for g in [_grown(seen["y:" + i], v["published_at"], t0, t1, t0)] if g and g["gain"] > 0]
    channel_views = db.points("yc:%s" % channel, "views")
    views = growth(channel_views, t0, t1)
    if views:
        views["best"] = _best(_view_days(channel_views, t0, t1))
    followers = [dict(growth(db.points("a:" + main_id, "followers"), t0, t1, FRESH_SLOW) or {}, key="spotify", name="Spotify")]
    state = db.get_setting("social_state", {}) or {}
    for net, name in SOCIAL:
        pts, now = db.points("so:" + net, "followers"), state.get(net) or {}
        if pts and now.get("exact") and now.get("followers") == pts[-1][1] and (now.get("checked_at") or 0) > pts[-1][0]:
            pts.append((now["checked_at"], pts[-1][1], "change"))  # only changes are kept
        followers.append(dict(growth(pts, t0, t1, FRESH_SLOW if net == "x" else FRESH) or {}, key=net, name=name))
    strip = lambda g: {k: v for k, v in g.items() if k not in ("prev", "measured", "gap")}
    year = a.year if len(key) == 4 else None
    report = {
        "id": key, "name": db.artist(main_id)["name"], "from": day_of(t0).isoformat(), "to": day_of(over - 1).isoformat(),
        "partial": t0 > midnight(a), "t0": t0, "t1": over, "made_at": ts, "final": False,
        "waiting": ts >= over and not there1, "late_start": not there0, "missing_end": False,
        "spotify_to": day_of(spotify_to - 1).isoformat() if spotify_to > t0 else None, "until": t1,
        "streams": strip(streams), "views": views and strip(views), "ml": _listeners(db, main_id, year, s0, s1),
        "songs": [strip(g) for g in sorted(songs, key=lambda g: -g["gain"])[:TOP]],
        "mvs": [strip(g) for g in sorted(mvs, key=lambda g: -g["gain"])[:TOP]],
        "releases": _releases(db, tracks, a, b, s1, t1), "premiere": _premiere(db, a, b),
        "followers": [strip(f) for f in followers if f.get("gain") is not None],
        "posts": _posts(db, channel, a, t0, t1),
        "chart": _chart(db, tracks, day_of(t0).isoformat(), day_of(over - 1).isoformat()),
        "milestones": _milestones(db, main_id, tracks, t0, t1, s0, s1)}
    if report["ml"]:
        report["ml"] = strip(report["ml"])
    return report


def label(r: Dict) -> str:
    return "năm %s" % r["id"] if len(r["id"]) == 4 else "tháng %d/%s" % (int(r["id"][5:]), r["id"][:4])


def run(db, notifier, main_id: str, channel: Optional[str], ts: int) -> List[Dict]:
    """Every update: refresh the previews, finish the editions whose last day is counted. Returns those finished now."""
    total = db.points("a:" + main_id, "total")
    since = tracked_from(total)
    if since is None:
        return []
    old = db.get_setting("wrapped_reports", {}) or {}
    reports, done = dict(old), []
    for key, a, b in periods(since, ts):
        over, have = midnight(b), reports.get(key)
        if have and have["final"]:
            if not have.get("chart_done"):
                have = dict(have, chart=_chart(db, {t["id"]: t for t in db.tracks_of(main_id)}, have["from"], have["to"]) or have["chart"])
                have["chart_done"] = ((have["chart"] or {}).get("until") == have["to"]) or ts > over + CHART_WAIT
                reports[key] = have
            continue
        if ts < over - PREVIEW or (len(key) > 4 and over - max(since, midnight(a)) < MIN_DAYS * DAY):
            continue
        report = build(db, main_id, channel, key, a, b, ts)
        if not report:
            continue
        at, there = cut(total, over)
        if (there and ts >= max(at, over + SPOTIFY_LAST)) or ts >= over + DAY + HOUR:
            report.update(final=True, waiting=False, missing_end=not there)
            done.append(report)
        reports[key] = report
    if reports != old:
        db.set_setting("wrapped_reports", reports)
    fetch_covers(db, "wr:", "wrapped_covers", [url for r in _shown(reports) for _, url in _covers(r)])
    if done:
        names = " và ".join(label(r) for r in done)
        lines = ["%s: %s stream, %s lượt xem%s" % (
            label(r).capitalize(), _n(r["streams"]["gain"]), _n(r["views"] and r["views"]["gain"]),
            " (tính từ %s)" % date.fromisoformat(r["from"]).strftime("%d/%m") if r["partial"] else "") for r in done]
        notifier.alert("wrapped", "info", "🎁 Wrapped %s đã xong" % names, "\n".join(lines + ["Xem và lưu ảnh: %s" % PAGE]),
                       dedupe="wrapped:" + "+".join(r["id"] for r in done))
    return done


def _n(n: Optional[int]) -> str:
    return "N/A" if n is None else "+" + "{:,}".format(n).replace(",", ".")


# -------------------------------------------------------------------- page
def _covers(r: Dict) -> List[Tuple[Dict, str]]:
    thumb = "https://i.ytimg.com/vi/%s/hqdefault.jpg"
    return ([(s, s["cover"]) for s in r["songs"] if s.get("cover")] + [(v, thumb % v["id"]) for v in r["mvs"]]
            + [(x, x["cover"] or thumb % x["video"]) for x in r["releases"][:TOP] if x["cover"] or x["video"]])


def _shown(reports: Dict[str, Dict]) -> List[Dict]:
    """Newest first; a year before its December."""
    rows = sorted(reports.values(), key=lambda r: (r["t1"], len(r["id"]) == 4), reverse=True)
    months = [r["id"] for r in rows if len(r["id"]) > 4][:SHOWN_MONTHS]
    return [r for r in rows if len(r["id"]) == 4 or r["id"] in months]


def view(db) -> Dict:
    reports = copy.deepcopy(_shown(db.get_setting("wrapped_reports", {}) or {}))
    have = {p["id"] for p in db.pictures("wr:")}
    for r in reports:
        for row, url in _covers(r):
            if cover_id("wr:", url) in have:
                row["pic"] = "data/wr/%s.jpg" % cover_id("wr:", url)[3:]
    return {"reports": reports}
