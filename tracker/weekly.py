"""The weekly bulletin (private view, tab "Bản tin tuần"): what grew from Monday 00:00 to Sunday 24:00 (Vietnam).

Written by the first update after Monday 08:00, so it is ready before 9, and then kept as it was sent (setting
``weekly_reports``). Only its Spotify part is completed once when Spotify's count comes later that morning, whole or in
part, with a second notification.
Spotify counts Sunday on Monday morning: its numbers are read then, so they too cover the seven days of the week.
Every number is a reading the tracker already has; only the covers of the songs and MVs it names are downloaded, once
each, because the PDF drawn in the browser may only use pictures the website serves itself. A start or end that falls in
a hole of the history is worked out between the readings around it and marked ``est`` (the page and the text show ≈).
Posts about him leave the TikTok tab after four days, so the most viewed ones are put aside for the bulletin on every
update (setting ``weekly_clips``).
"""
from __future__ import annotations

import copy
import hashlib
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional, Sequence, Tuple

from .analytics import interpolate

VN = timezone(timedelta(hours=7))
HOUR, DAY, WEEK = 3600, 86400, 7 * 86400
OPEN = 8 * HOUR              # Monday 08:00: the bulletin is written, and Spotify's count of Sunday is read
SPOTIFY_LAST = 13 * HOUR     # a count that comes later on Monday, until 13:00, still belongs to the week that ended
SETTLE = 15 * 60             # the songs and the monthly listeners follow the total within minutes
FRESH = 12 * HOUR            # an older reading does not stand for the number at that moment …
FRESH_SLOW = 48 * HOUR       # … except for counts that change about once a day, or hardly at all (X)
RULES = 2                    # 2: whole days (until 28/12/2026 a week went from Monday 08:00 to Monday 08:00)
KEEP_REPORTS, SHOWN_REPORTS = 53, 12
KEEP_CLIPS, CLIP_AGE = 150, 15 * DAY
TOP, TOP_CLIPS = 5, 6
COVERS_RUN, COVER_TRIES = 20, 3  # covers downloaded in one update at most; a cover that keeps failing is given up
SOCIAL = (("facebook", "Facebook"), ("instagram", "Instagram"), ("tiktok", "TikTok"), ("threads", "Threads"), ("x", "X"))
STREAMS, VIEWS = ("milestone", "target", "song_milestone"), ("yt_milestone", "yt_subs", "yt_total")  # milestones
KINDS = {"visualizer": "Visualizer", "remix": "Remix", "version": "Phiên bản", "lyric": "Lyric"}
PAGE = "https://lehanrilee.github.io/SonTung-tracking/rieng.html#/ban-tin"


# ------------------------------------------------------------------ numbers
def monday(ts: int) -> int:
    """Monday 00:00 (Vietnam) of the week ``ts`` is in."""
    day = datetime.fromtimestamp(ts, VN).date()
    first = day - timedelta(days=day.weekday())
    return int(datetime(first.year, first.month, first.day, tzinfo=VN).timestamp())


def reading(pts: Sequence, t: int, fresh: int) -> Optional[Dict]:
    """The number at ``t``: how = "read" (a real reading), "est" (between two readings far apart), "old" (nothing
    after the last reading, long before ``t``) or "late" (the first reading came after ``t``)."""
    before = after = None
    for p in pts:
        if p[0] > t:
            after = p
            break
        before = p
    if before and t - before[0] <= fresh:
        return {"v": before[1], "at": before[0], "how": "read"}
    if before and after and before[1] == after[1]:
        return {"v": before[1], "at": t, "how": "read"}  # the same on both sides: it simply did not move
    if before and after:
        return {"v": int(round(interpolate(pts, t))), "at": t, "how": "est", "gap": [before[0], after[0]]}
    if before:
        return {"v": before[1], "at": before[0], "how": "old"}
    return {"v": after[1], "at": after[0], "how": "late"} if after else None


def growth(pts: Sequence, t0: int, t1: int, fresh: int = FRESH) -> Optional[Dict]:
    """{"value" at the end, "gain" over the week, "prev": the week before (only between two real readings)}, plus
    "est", "gap" (the hole), "measured" (what was really read inside the week) or "from"/"to" (not the whole week)."""
    a, b = reading(pts, t0, fresh), reading(pts, t1, fresh)
    if not a or not b or b["at"] <= a["at"]:
        return None
    out = {"value": b["v"], "gain": b["v"] - a["v"], "prev": None}
    if a["how"] == "late":
        out["from"] = a["at"]
    if b["how"] == "old":
        out["to"] = b["at"]
    if "est" in (a["how"], b["how"]):
        out["est"] = True
        out["est_value"] = b["how"] == "est"
        out["gap"] = a.get("gap") or b.get("gap")
        inside = [p for p in pts if t0 <= p[0] <= t1]
        if len(inside) > 1:
            out["measured"] = [inside[0][0], inside[-1][0], inside[-1][1] - inside[0][1]]
    z = reading(pts, t0 - WEEK, fresh)
    if z and z["how"] == a["how"] == "read":
        out["prev"] = a["v"] - z["v"]
    return out


def spotify_cut(total: Sequence, start: int) -> Tuple[int, bool]:
    """(when to read Spotify's counts on the Monday starting at ``start``, whether that day's count was in).

    The same Monday ends one week and starts the next, so both read it here: nothing is lost or counted twice."""
    news = [t for t, _, kind in total if kind == "change" and start <= t <= start + SPOTIFY_LAST]
    return (start + OPEN if not news or news[-1] <= start + OPEN else news[-1] + SETTLE), bool(news)


def daily(total: Sequence, start: int, gain: int) -> Optional[List[int]]:
    """The week's Spotify gain day by day, Monday to Sunday, or None when a day's count is missing.

    A day is counted the next morning, now and then in two steps (part at 04:00, the rest at 10:00): it ends with the
    last count of that next day. The week's own start and end stay, so the seven days always add up to ``gain``."""
    first = start - WEEK
    (s0, _), (s1, _) = spotify_cut(total, first), spotify_cut(total, start)
    news = {(t - first) // DAY for t, _, kind in total if kind == "change" and first <= t <= s1}
    ends = [s0] + [first + d * DAY - 1 for d in range(2, 8)] + [s1]
    values = [reading(total, t, FRESH_SLOW) for t in ends]
    if not set(range(8)) <= news or any(not v or v["how"] != "read" for v in values):
        return None
    days = [b["v"] - a["v"] for a, b in zip(values, values[1:])]
    return days if sum(days) == gain and min(days) >= 0 else None


def _chart(db, tracks: Dict[str, Dict], sunday: date) -> Optional[Dict]:
    """His songs on Spotify's daily Vietnam Top 200: the week's last chart against the one seven days earlier."""
    state = db.get_setting("vn_chart", {}) or {}
    days = {t: d for t, d in (state.get("days") or {}).items() if t in tracks}
    dates = {d for rows in days.values() for d in rows}
    done = [d for d in dates if d <= sunday.isoformat()]
    if not done:
        return None
    last = max(done)
    if date.fromisoformat(last) <= sunday - timedelta(days=7):
        return None  # nothing newer than the bulletin before
    base = (date.fromisoformat(last) - timedelta(days=7)).isoformat()
    rows, left = [], []
    for tid, rec in days.items():
        now, was = rec.get(last), rec.get(base)
        row = {"id": tid, "name": tracks[tid]["name"], "cover": tracks[tid]["cover"], "was": was[0] if was else None}
        if now:
            rows.append(dict(row, pos=now[0], streams=now[1], best=min(r[0] for d, r in rec.items() if base < d <= last)))
        elif was:
            left.append(row)
    return {"date": last, "base": base if base in dates else None, "rows": sorted(rows, key=lambda r: r["pos"]),
            "left": sorted(left, key=lambda r: r["was"])}


# ------------------------------------------------------------------- TikTok
def collect(db, ts: int) -> None:
    """Put the posts about him aside before the TikTok tab drops them."""
    from . import tiktok
    d = db.get_setting("tt_listen", {}) or {}
    kept = db.get_setting("weekly_clips", {}) or {}
    new, tags = dict(kept), tiktok.stances(db, ts)
    for v in (d.get("mentions") or {}).values():
        if v.get("views") is None or v["id"] not in tags:
            continue
        new[v["id"]] = dict({k: v.get(k) for k in ("id", "handle", "at", "views", "likes", "comments", "shares", "rounded",
                                                   "checked", "ad")},
                            text=" ".join((v.get("text") or "").split())[:160], stance=tags[v["id"]]["is"])
    rows = sorted((v for v in new.values() if ts - v["at"] <= CLIP_AGE), key=lambda v: -v["views"])[:KEEP_CLIPS]
    new = {v["id"]: v for v in rows}
    if new != kept:
        db.set_setting("weekly_clips", new)


def pictures(db) -> List[str]:
    """Covers the bulletin still needs once the TikTok tab is done with them (tiktok.py, keep_pictures)."""
    clips = sorted((db.get_setting("weekly_clips", {}) or {}).values(), key=lambda v: -v["views"])
    reports = (db.get_setting("weekly_reports", []) or [])[-SHOWN_REPORTS:]
    return [v["id"] for v in clips[:4 * TOP_CLIPS]] + [v["id"] for r in reports for v in r["tiktok"]["clips"]]


def _tiktok(db, t0: int, t1: int) -> Dict:
    clips = [v for v in (db.get_setting("weekly_clips", {}) or {}).values() if t0 <= v["at"] < t1]
    tags = db.get_setting("tt_tags", {}) or {}
    clips = [dict(v, stance=(tags.get(v["id"]) or {}).get("is") or v["stance"]) for v in clips]
    own = []
    for v in ((db.get_setting("tt_listen", {}) or {}).get("channel") or {}).values():
        if v.get("views") is None or v["at"] >= t1:
            continue
        new = v["at"] >= t0
        g = growth(db.points("tt:v:" + v["id"], "views"), t0, t1, FRESH_SLOW)
        if not new and (not g or g.get("from")):
            continue
        row = {k: v.get(k) for k in ("id", "handle", "at", "rounded")}
        # A new video started from 0: all its views belong to the week.
        row.update(text=" ".join((v.get("text") or "").split())[:160], new=new, views=g["value"] if g else v["views"])
        row["gain"] = row["views"] if new else g["gain"]
        own.append(row)
    first = min((v["at"] for v in (db.get_setting("weekly_clips", {}) or {}).values()), default=None)
    return {"clips": sorted(clips, key=lambda v: -v["views"])[:TOP_CLIPS],
            "own": [v for v in sorted(own, key=lambda v: -v["gain"])[:3] if v["gain"] > 0],
            "own_new": sum(v["new"] for v in own),
            # The very first bulletin: the posts of the week's first days were gone before they could be kept.
            "clips_from": first if first and first > t0 + DAY else None}


# ------------------------------------------------------------------- covers
def _covers(r: Dict) -> List[Tuple[Dict, str]]:
    """(song or MV of a bulletin, where its cover is)."""
    chart = r.get("chart") or {}
    return ([(s, s["cover"]) for s in r["songs"] + chart.get("rows", []) + chart.get("left", []) if s.get("cover")]
            + [(v, "https://i.ytimg.com/vi/%s/hqdefault.jpg" % v["id"]) for v in r["mvs"]])


def cover_id(prefix: str, url: str) -> str:
    return prefix + hashlib.sha256(url.encode()).hexdigest()[:16]


def fetch_covers(db, prefix: str, setting: str, urls: List[str]) -> None:
    """Download the covers still missing under ``prefix``; drop those no longer in ``urls``."""
    from . import social
    wanted = {cover_id(prefix, url): url for url in urls}
    have = {p["id"] for p in db.pictures(prefix)}
    kept = db.get_setting(setting, {}) or {}
    tries = {k: n for k, n in kept.items() if k in wanted and k not in have}
    for key in [k for k in wanted if k not in have and tries.get(k, 0) < COVER_TRIES][:COVERS_RUN]:
        try:
            data = social.http_bytes(wanted[key], 15)
        except social.SocialError:
            data = b""
        if data[:2] == b"\xff\xd8" and len(data) < 300_000:
            db.save_picture(key, data)
            tries.pop(key, None)
        else:
            tries[key] = tries.get(key, 0) + 1
    if tries != kept:
        db.set_setting(setting, tries)
    if have - set(wanted):
        db.keep_pictures(prefix, wanted)


def covers(db, reports: List[Dict]) -> None:
    """The covers of the bulletins shown."""
    fetch_covers(db, "wk:", "weekly_covers", [url for r in reports[-SHOWN_REPORTS:] for _, url in _covers(r)])


# ------------------------------------------------------------------- report
def _spotify(db, main_id: str, tracks: Dict[str, Dict], start: int, ts: int) -> Optional[Dict]:
    """The part of a bulletin that comes from Spotify, as known at ``ts``."""
    total = db.points("a:" + main_id, "total")
    (s1, in1), (s0, in0) = spotify_cut(total, start), spotify_cut(total, start - WEEK)
    spotify = {"total": growth(total, s0, s1, FRESH_SLOW), "ml": growth(db.points("a:" + main_id, "ml"), s0, s1, FRESH_SLOW),
               # Followers change around noon, on the day itself.
               "followers": growth(db.points("a:" + main_id, "followers"), start - WEEK, start, FRESH_SLOW)}
    if not spotify["total"]:
        return None
    plays = db.points_many(["t:" + t for t in tracks], "plays")
    songs = []
    for tid, t in tracks.items():
        g = growth(plays["t:" + tid], s0, s1, FRESH_SLOW)
        if g and g["gain"] > 0 and not g.get("est"):
            songs.append(dict(g, id=tid, name=t["name"], cover=t["cover"]))
    # A stream milestone belongs to the count that brought it, a view milestone to its own time.
    reached = [{"ts": min(a["ts"], start - 1), "title": a["title"]} for a in sorted(
        db.q("SELECT ts, kind, title, artist_id, track_id FROM alerts WHERE ts>=? AND ts<=?", (start - WEEK, s1)), key=lambda a: a["ts"])
        if (a["kind"] in STREAMS and s0 < a["ts"] <= s1 or a["kind"] in VIEWS and a["ts"] < start)
        and (a["track_id"] in tracks if a["kind"] == "song_milestone" else a["artist_id"] == main_id)]
    return {"milestones": reached, "spotify": spotify, "days": daily(total, start, spotify["total"]["gain"]),
            "spotify_missing": [d for d, ok in (("start", in0), ("end", in1)) if not ok],
            "spotify_cut": s1, "spotify_read": ts, "songs": sorted(songs, key=lambda s: -s["gain"])[:TOP],
            "chart": _chart(db, tracks, datetime.fromtimestamp(start, VN).date() - timedelta(days=1))}


def _complete(db, notifier, main_id: str, start: int, ts: int, r: Dict) -> bool:
    """Spotify's count came, or went on, after the bulletin was written: redo its Spotify part, leave the rest as it is.
    Returns whether the bulletin changed."""
    cut, _ = spotify_cut(db.points("a:" + main_id, "total"), start)
    if r.get("spotify_cut") == cut and r.get("spotify_read", 0) >= min(cut, ts):
        return False
    new = _spotify(db, main_id, {t["id"]: t for t in db.tracks_of(main_id)}, start, ts)
    if not new:
        return False
    was, now = r["spotify"]["total"], new["spotify"]["total"]
    r.update(new)
    if was["value"] != now["value"]:
        r["completed_at"] = ts
        notifier.alert("weekly", "info", "📰 Bản tin tuần %s đã bổ sung số Spotify" % week_name(r),
                       "Stream Spotify: %s (bản đầu: %s)\nCác số khác giữ nguyên. Nếu đã lưu PDF, bạn tạo lại nhé: %s"
                       % (_s(now["gain"]), _s(was["gain"]), PAGE), dedupe="weekly-full:" + r["id"])
    r["notes"] = notes(r)
    r["text"] = text(r)
    return True


def build(db, main_id: str, channel: Optional[str], start: int, ts: int) -> Optional[Dict]:
    """The bulletin of the week that ended on the Monday starting at ``start``."""
    t1, t0 = start, start - WEEK
    artist, tracks = db.artist(main_id), {t["id"]: t for t in db.tracks_of(main_id)}
    spotify = _spotify(db, main_id, tracks, start, ts)
    if not spotify:
        return None
    videos = {v["id"]: v for v in db.yt_videos(music_only=True) if v["active"]}
    views = db.points_many(["y:" + v for v in videos], "views")
    mvs = []
    for vid, v in videos.items():
        g = growth(views["y:" + vid], t0, t1, FRESH_SLOW)
        if g and g["gain"] > 0:
            mvs.append(dict(g, id=vid, name=v["song"] or v["title"], kind=KINDS.get(v["kind"]), cover=v["thumb"]))
    followers, state = [], db.get_setting("social_state", {}) or {}
    for key, name in SOCIAL:
        pts, now = db.points("so:" + key, "followers"), state.get(key) or {}
        if pts and now.get("exact") and now.get("followers") == pts[-1][1] and (now.get("checked_at") or 0) > pts[-1][0]:
            pts.append((now["checked_at"], pts[-1][1], "change"))  # only changes are kept: it was still the same then
        g = growth(pts, t0, t1, FRESH_SLOW if key == "x" else FRESH)
        followers.append(dict(g or {"value": None, "gain": None, "prev": None}, key=key, name=name))
    subs = ((db.get_setting("yt_state", {}) or {}).get("channel") or {}).get("subs")
    first = datetime.fromtimestamp(start - WEEK, VN).date()
    report = {"id": first.isoformat(), "from": first.isoformat(), "to": (first + timedelta(days=6)).isoformat(),
              "t0": t0, "t1": t1, "made_at": ts, "name": artist["name"],
              "youtube": growth(db.points("yc:%s" % channel, "views"), t0, t1),
              "mvs": sorted(mvs, key=lambda s: -s["gain"])[:TOP], "subs": subs, "followers": followers,
              "tiktok": _tiktok(db, t0, t1), "rules": RULES, **spotify}
    report["notes"] = notes(report)
    report["text"] = text(report)
    return report


# ---------------------------------------------------------------- the words
def _n(n: Optional[int]) -> str:
    return "N/A" if n is None else "{:,}".format(int(n)).replace(",", ".")


def _s(n: Optional[int], est: bool = False) -> str:
    if n is None:
        return "N/A"
    return "%s%s%s" % ("≈ " if est else "", "+" if n > 0 else "−" if n < 0 else "±", _n(abs(n)))


def _day(iso: str, year: bool = False) -> str:
    return date.fromisoformat(iso).strftime("%d/%m/%Y" if year else "%d/%m")


def _at(ts: int) -> str:
    return datetime.fromtimestamp(ts, VN).strftime("%H:%M %d/%m")


def week_name(r: Dict) -> str:
    return "%s – %s" % (_day(r["from"], r["from"][:4] != r["to"][:4]), _day(r["to"], True))


def notes(r: Dict) -> List[str]:
    """What is missing or worked out this week, in plain words."""
    out = []
    if "end" in r["spotify_missing"]:
        out.append("Spotify chưa cập nhật số của Chủ nhật, nên phần stream có thể thiếu một ngày.")
    if "start" in r["spotify_missing"]:
        out.append("Spotify không cập nhật số vào sáng thứ Hai đầu tuần này, nên phần stream có thể dư một ngày.")
    for f in r["followers"]:
        if f["gain"] is None:
            out.append("%s: chưa đọc được số trong tuần này." % f["name"])
        elif f.get("est"):
            line = "%s: không có số từ %s đến %s, nên mức tăng cả tuần là ước tính (chia đều cho những ngày thiếu)." % (
                f["name"], _at(f["gap"][0]), _at(f["gap"][1]))
            if f.get("measured"):
                line += " Phần đo được thật: %s, từ %s đến %s." % (_s(f["measured"][2]), _at(f["measured"][0]), _at(f["measured"][1]))
            out.append(line)
        elif f.get("to") or f.get("from"):
            out.append("%s: chỉ có số %s, chưa đủ cả tuần." % (f["name"], " ".join(
                ([("từ " + _at(f["from"]))] if f.get("from") else []) + ([("đến " + _at(f["to"]))] if f.get("to") else []))))
    y = r["youtube"]
    if y and y.get("est"):
        out.append("YouTube: thiếu số từ %s đến %s, nên tổng lượt xem trong tuần là ước tính." % (_at(y["gap"][0]), _at(y["gap"][1])))
    if r["subs"]:
        out.append("YouTube chỉ công bố số người đăng ký đã làm tròn, nên không tính được mức tăng theo tuần.")
    if r["tiktok"]["clips_from"]:
        out.append("Clip nói về Sơn Tùng: app bắt đầu lưu từ %s, clip đăng trước đó không có trong bản tin này."
                   % _at(r["tiktok"]["clips_from"]))
    return out


def moves(chart: Dict) -> Tuple[List[Dict], List[Dict], List[Dict]]:
    """(songs that rose or came in, fell, stayed), the biggest moves first."""
    if not chart["base"]:
        return [], [], []
    size = lambda s: (s["was"] or 201) - s["pos"]
    return (sorted((s for s in chart["rows"] if size(s) > 0), key=lambda s: -size(s)),
            sorted((s for s in chart["rows"] if size(s) < 0), key=size), [s for s in chart["rows"] if size(s) == 0])


def _move(s: Dict) -> str:
    return "%s: #%d → #%d" % (s["name"], s["was"], s["pos"]) if s["was"] else "%s: vào Top 200, #%d" % (s["name"], s["pos"])


def text(r: Dict) -> str:
    """The bulletin as plain text, ready to paste in a message or an email."""
    out = ["BẢN TIN SỐ LIỆU %s" % r["name"].upper(), "Tuần %s" % week_name(r)]

    def part(title: str, lines: List[str]) -> None:
        if lines:
            out.extend(["", title] + lines)

    def grew(label: str, g: Optional[Dict]) -> List[str]:
        if not g:
            return ["- %s: N/A" % label]
        prev = ", tuần trước %s" % _s(g["prev"]) if g["prev"] is not None else ""
        return ["- %s: %s%s (%s%s)" % (label, "≈ " if g.get("est_value") else "", _n(g["value"]), _s(g["gain"], g.get("est")), prev)]

    sp = r["spotify"]
    part("SPOTIFY", grew("Tổng stream", sp["total"]) + grew("Monthly listeners", sp["ml"]) + grew("Followers", sp["followers"]))
    part("BÀI HÁT TĂNG NHIỀU STREAM NHẤT", ["%d. %s: %s" % (i, s["name"], _s(s["gain"])) for i, s in enumerate(r["songs"], 1)])
    c = r["chart"]
    if c and c["base"]:
        up, down, same = moves(c)
        part("HẠNG SPOTIFY VIỆT NAM (%s so với %s)" % (_day(c["date"]), _day(c["base"])),
             ["- Lên hạng: %s" % ("; ".join(map(_move, up)) or "không có bài nào")]
             + (["- Xuống hạng: %s" % "; ".join(map(_move, down))] if down else [])
             + (["- Giữ hạng: %s" % "; ".join("%s #%d" % (s["name"], s["pos"]) for s in same)] if same else [])
             + (["- Rời Top 200: %s" % "; ".join(s["name"] for s in c["left"])] if c["left"] else []))
    part("YOUTUBE", grew("Tổng lượt xem (không tính Shorts)", r["youtube"])
         + ["%d. %s%s: %s lượt xem" % (i, v["name"], " (%s)" % v["kind"] if v["kind"] else "", _s(v["gain"]))
            for i, v in enumerate(r["mvs"], 1)])
    part("FOLLOWER MẠNG XÃ HỘI", [line for f in r["followers"] for line in grew(f["name"], f if f["gain"] is not None else None)])
    tt, link = r["tiktok"], lambda v: "https://www.tiktok.com/@%s/video/%s" % (v["handle"], v["id"])
    about = lambda v: "%s%s" % ("≈ " if v.get("rounded") else "", _n(v["views"]))
    part("VIDEO TIKTOK CỦA SƠN TÙNG", ["- %s: %s lượt xem trong tuần%s\n  %s" % (
        "Video mới" if v["new"] else "Video ngày %s" % datetime.fromtimestamp(v["at"], VN).strftime("%d/%m/%Y"),
        _s(v["gain"], v.get("rounded")), "" if v["new"] else ", tổng %s" % about(v), link(v)) for v in tt["own"]])
    part("CLIP TIKTOK NỔI BẬT VỀ SƠN TÙNG", ["%d. @%s: %s lượt xem\n   %s" % (i, v["handle"], about(v), link(v))
                                            for i, v in enumerate(tt["clips"], 1)])
    part("MỐC ĐẠT TRONG TUẦN", ["- %s (%s)" % (m["title"].split(" ", 1)[-1], _at(m["ts"])[6:]) for m in r["milestones"]])
    part("GHI CHÚ", ["- Số liệu tính từ 0:00 thứ Hai %s đến hết Chủ nhật %s." % (_day(r["from"]), _day(r["to"]))]
         + ["- " + n for n in r["notes"]])
    return "\n".join(out)


def message(r: Dict) -> str:
    """The private notification: the main numbers, then where to read the rest."""
    sp, y = r["spotify"], r["youtube"]
    lines = ["Stream Spotify: %s" % _s(sp["total"]["gain"])]
    if "end" in r["spotify_missing"]:
        wait = r["made_at"] < r["t1"] + SPOTIFY_LAST
        lines[0] += " (chưa có số Chủ nhật%s)" % (", app sẽ bổ sung và báo lại khi Spotify cập nhật" if wait else "")
    if sp["ml"]:
        lines.append("Monthly listeners: %s" % _s(sp["ml"]["gain"]))
    if y:
        lines.append("Lượt xem YouTube: %s" % _s(y["gain"], y.get("est")))
    up = moves(r["chart"])[0] if r["chart"] else []
    if up:
        lines.append("Lên hạng Spotify Việt Nam: %s" % "; ".join(map(_move, up[:3])))
    return "\n".join(lines + ["Xem và sao chép bản đầy đủ: %s" % PAGE])


# ---------------------------------------------------------------------- run
def run(db, notifier, main_id: str, channel: Optional[str], ts: int) -> Optional[Dict]:
    """Every update: keep the week's clips; once the week is over, write its bulletin (or complete it) and tell the owner."""
    collect(db, ts)
    report = _write(db, notifier, main_id, channel, ts)
    reports = db.get_setting("weekly_reports", []) or []
    old = [r for r in reports if "days" not in r]  # written before the bulletin had its daily chart
    for r in old:
        r["days"] = daily(db.points("a:" + main_id, "total"), monday(r["t1"]), r["spotify"]["total"]["gain"])
    if old:
        db.set_setting("weekly_reports", reports)
    covers(db, reports)
    return report


def _write(db, notifier, main_id: str, channel: Optional[str], ts: int) -> Optional[Dict]:
    start = monday(ts - OPEN)  # the latest Monday 08:00 that has passed
    reports = db.get_setting("weekly_reports", []) or []
    key = datetime.fromtimestamp(start - WEEK, VN).date().isoformat()
    done = next((r for r in reports if r["id"] == key), None)
    if done and done.get("rules") != RULES:  # counted another way: the whole bulletin again
        report = build(db, main_id, channel, start, ts)
        if report:
            report.update(made_at=done["made_at"], completed_at=ts)
            db.set_setting("weekly_reports", [report if r is done else r for r in reports])
            notifier.alert("weekly", "info", "📰 Bản tin tuần %s đã tính lại theo trọn ngày" % week_name(report), message(report),
                           dedupe="weekly-rules%d:%s" % (RULES, key))
        return None
    if done:
        if _complete(db, notifier, main_id, start, ts, done):
            db.set_setting("weekly_reports", reports)
        return None
    report = build(db, main_id, channel, start, ts)
    if not report:
        return None
    db.set_setting("weekly_reports", sorted(reports + [report], key=lambda r: r["id"])[-KEEP_REPORTS:])
    notifier.alert("weekly", "info", "📰 Bản tin tuần %s đã sẵn sàng" % week_name(report), message(report),
                   dedupe="weekly:" + key)
    return report


def view(db) -> Dict:
    """For the private page: the latest bulletins, newest first, with the covers the website serves itself (``pic``)."""
    reports = copy.deepcopy((db.get_setting("weekly_reports", []) or [])[-SHOWN_REPORTS:][::-1])
    have = {p["id"] for p in db.pictures("wk:")}
    for r in reports:
        for row, url in _covers(r):
            if cover_id("wk:", url) in have:
                row["pic"] = "data/wk/%s.jpg" % cover_id("wk:", url)[3:]
    return {"reports": reports}
