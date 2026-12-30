"""Application facade used by the HTTP layer: builds views and handles actions."""
from __future__ import annotations

import csv
import io
import json
import os
import re
import time
from collections import Counter
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

from . import anniversary, kworb, mmv, recap, talk
from .analytics import (chart_first_week, classify_gap, daily_channel_views, daily_gains, daily_rate, eta_days,
                        gain_24h, interpolate, last_change, milestone_times, next_milestone, overtake_days,
                        per_day_series, value_at)
from .db import DB
from .engine import (APPLE_COUNTRIES, NEW_SONG_DAYS, NEW_SONG_SP_MARKS, NEW_SONG_YT_MARKS, SOCIAL_ORDER, SOCIAL_POSTS,
                     WATCH_SECONDS, Engine, fmt_time, in_campaign, release_ts, yt_step)
from .notifier import Notifier
from .posts import fb_url
from .seeds import (DEFAULT_RIVALS, DEFAULT_SETTINGS, MAIN_ARTIST, MAIN_COLOR, RIVAL_COLORS, SEED_VERSION,
                    VPOP_POOL)
from .spotify import SpotifyClient, SpotifyError
from .util import is_bare_id, norm_title, now
from .web import ApiError
from .youtube import YouTubeClient, video_id

NUMERIC_SETTINGS = {
    "refresh_minutes": (5, 1440), "pool_refresh_hours": (6, 168), "viberate_refresh_hours": (1, 168),
    "milestone_step": (1_000, 10**10), "song_milestone_step": (1_000, 10**10), "new_song_step": (1_000, 10**10),
    "target": (1, 10**12), "danger_gap": (0, 10**11), "potential_gap": (0, 10**11), "auto_rival_top": (0, 50),
    "yt_milestone_step": (1_000, 10**10), "yt_new_step": (1_000, 10**10), "yt_subs_step": (1_000, 10**9),
    "yt_total_step": (1_000_000, 10**11),
}
BOOL_SETTINGS = {"rival_milestones", "notify_macos", "notify_sound"}
TEXT_SETTINGS = {"telegram_token", "telegram_chat_id", "discord_webhook"}
SOCIAL_STALE = 12 * 3600  # followers not read for longer: their growth shows N/A, not ±0
SOCIAL_URL = {"facebook": "https://www.facebook.com/%s", "instagram": "https://www.instagram.com/%s/",
              "tiktok": "https://www.tiktok.com/@%s", "x": "https://x.com/%s", "threads": "https://www.threads.com/@%s"}
# What counts as an interaction on a post (engagement rate = interactions ÷ followers).
SOCIAL_INTERACTIONS = {"facebook": ("reactions", "comments", "shares"), "instagram": ("likes", "comments"),
                       "tiktok": ("likes", "comments", "shares"), "x": ("likes", "reposts", "replies", "quotes"),
                       "threads": ("likes", "replies", "reposts", "quotes", "shares")}


def _gain(pts, seconds: int, t: int):
    """(growth over the last ``seconds``, seconds actually covered) — shorter while tracking is younger."""
    if len(pts) < 2:
        return None, 0
    start = max(pts[0][0], t - seconds)
    v0 = interpolate(pts, start)
    return int(round(pts[-1][1] - v0)), pts[-1][0] - start


class App:
    def __init__(self, data_dir: str):
        os.makedirs(data_dir, exist_ok=True)
        self.db = DB(os.path.join(data_dir, "tracker.db"))
        self.sp = SpotifyClient(hashes=self.db.get_setting("spotify_hashes") or {},
                                on_hashes_updated=lambda h: self.db.set_setting("spotify_hashes", h))
        self.notifier = Notifier(self.db, self.settings)
        self.yt = YouTubeClient(api_key=os.environ.get("YOUTUBE_API_KEY"))
        self.engine = Engine(self.db, self.sp, self.notifier, self.settings, yt=self.yt)
        self._seed()

    def start(self) -> None:
        self.engine.start()

    def settings(self) -> Dict:
        return self.db.settings(DEFAULT_SETTINGS)

    def _seed(self) -> None:
        version = self.db.get_setting("seed_version", 1 if self.db.get_setting("seeded") else 0)
        if version >= SEED_VERSION:
            return
        if version < 1:
            main_id, main_name = MAIN_ARTIST
            self.db.upsert_artist(main_id, name=main_name, role="main", in_pool=1, color=MAIN_COLOR)
            for i, (aid, name) in enumerate(DEFAULT_RIVALS):
                self.db.upsert_artist(aid, name=name, role="rival", in_pool=1, auto=1,
                                      color=RIVAL_COLORS[i % len(RIVAL_COLORS)])
        if version < 3:
            # Starting rivals are only a seed: they follow the live Top-10 like any auto rival.
            for aid, _name in DEFAULT_RIVALS:
                a = self.db.artist(aid)
                if a and a["role"] == "rival":
                    self.db.update_artist(aid, auto=1)
        for aid, name in VPOP_POOL:
            if self.db.artist(aid) is None:
                self.db.upsert_artist(aid, name=name, role="pool", in_pool=1)
        self.db.set_setting("seed_version", SEED_VERSION)

    # ================================================================= views
    @staticmethod
    def _basis(s: Dict) -> str:
        return "lead" if s.get("compare_basis") == "lead" else "total"

    def _color(self, a: Dict) -> str:
        if a.get("color"):
            return a["color"]
        return RIVAL_COLORS[sum(map(ord, a["id"])) % len(RIVAL_COLORS)]

    def _artist_view(self, a: Dict, s: Dict, main: Optional[Dict] = None) -> Dict:
        basis = self._basis(s)
        ent = "a:" + a["id"]
        pts = self.db.points(ent, basis)
        lc, rate = last_change(pts), daily_rate(pts)
        mlc, flc = last_change(self.db.points(ent, "ml")), last_change(self.db.points(ent, "followers"))
        keys = ("id", "name", "image", "header_image", "bio", "role", "in_pool", "auto", "total", "lead", "solo",
                "feature",
                "track_count", "release_count", "top10_sum", "monthly_listeners", "followers", "world_rank",
                "last_checked_at", "last_scan_at", "last_change_at", "last_error", "scan_state")
        v = {k: a.get(k) for k in keys}
        v["color"] = self._color(a)
        v["top_cities"] = json.loads(a["top_cities"]) if a.get("top_cities") else []
        value = a.get(basis)
        v.update(value=value, rate=rate,
                 last_delta=lc[0] if lc else None, last_delta_at=lc[1] if lc else None,
                 ml_delta=mlc[0] if mlc else None, ml_delta_at=mlc[1] if mlc else None,
                 followers_delta=flc[0] if flc else None)
        if value is not None:
            step, target = int(s["milestone_step"]), int(s["target"])
            nm = next_milestone(value, step)
            eta_t, eta_n = eta_days(target - value, rate), eta_days(nm - value, rate)
            v.update(step=step, next_milestone=nm, to_next=nm - value, target=target,
                     to_target=max(0, target - value), progress=min(1.0, value / target),
                     eta_days=eta_t, eta_at=int(now() + eta_t * 86400) if eta_t else None,
                     next_eta_at=int(now() + eta_n * 86400) if eta_n else None)
        if main is not None and main["id"] != a["id"] and main.get(basis) is not None and value is not None:
            gap = main[basis] - value
            od = overtake_days(gap, daily_rate(self.db.points("a:" + main["id"], basis)), rate)
            v.update(gap=gap, zone=classify_gap(gap, int(s["danger_gap"]), int(s["potential_gap"])),
                     overtake_days=od, overtake_at=int(now() + od * 86400) if od else None)
            if main.get("total") is not None and a.get("total") is not None:
                v["gap_total"] = main["total"] - a["total"]
            if main.get("lead") is not None and a.get("lead") is not None:
                v["gap_lead"] = main["lead"] - a["lead"]
        return v

    def _song_step(self, s: Dict, playcount: Optional[int], pinned: bool, release_date: Optional[str]) -> int:
        recent = bool(release_date) and release_date >= (date.today() - timedelta(days=120)).isoformat()
        if (playcount or 0) < int(s["song_milestone_step"]) and (pinned or recent):
            return int(s["new_song_step"])
        return int(s["song_milestone_step"])

    def _track_view(self, r: Dict, pts, s: Dict) -> Dict:
        pc = r.get("playcount")
        lc = last_change(pts)
        # Streams gained between the two latest Spotify refreshes, normalised to one day.
        daily = per_day_series(pts)
        week_ago = now() - 7 * 86400
        v7 = value_at(pts, week_ago) if pts and pts[0][0] <= week_ago else None
        step = self._song_step(s, pc, bool(r.get("pinned")), r.get("release_date"))
        nm = next_milestone(pc or 0, step)
        return {
            "id": r["id"], "name": r["name"], "artists": json.loads(r["artists"] or "[]"),
            "album_name": r.get("album_name"), "album_type": r.get("album_type"),
            "release_date": r.get("release_date"), "cover": r.get("cover"), "duration_ms": r.get("duration_ms"),
            "playcount": pc, "pinned": bool(r.get("pinned")), "role": r.get("role"),
            "aliases": json.loads(r.get("aliases") or "[]"),
            "last_delta": lc[0] if lc else None, "last_delta_at": lc[1] if lc else None,
            "day_gain": daily[-1][1] if daily else None, "day_gain_at": daily[-1][0] if daily else None,
            "delta_7d": (pc - v7) if pc is not None and v7 is not None else None,
            "rate": daily_rate(pts), "step": step, "next_milestone": nm, "to_next": nm - (pc or 0),
            "first_seen_at": pts[0][0] if pts else None,
            "last_checked_at": r.get("last_checked_at"), "last_change_at": r.get("last_change_at"),
        }

    def _song_views(self, artist_id: str, s: Dict) -> List[Dict]:
        rows = self.db.tracks_of(artist_id)
        pts = self.db.points_many(["t:" + r["id"] for r in rows], "plays")
        return [self._track_view(r, pts.get("t:" + r["id"], []), s) for r in rows]

    # --------------------------------------------------------------- youtube
    def _yt_view(self, r: Dict, pts, s: Dict) -> Dict:
        views = r["views"]
        gain, span = gain_24h(pts)
        rate = gain * 86400 / span if gain is not None and span >= 3600 else None
        step = yt_step(s, views, r["pinned"], r["published"])
        nm = next_milestone(views or 0, step)
        eta = eta_days(nm - (views or 0), rate)
        return {
            "id": r["id"], "title": r["title"], "song": r["song"] or r["title"], "kind": r["kind"],
            "published": r["published"], "published_at": r["published_at"], "duration_s": r["duration_s"], "thumb": r["thumb"],
            "views": views, "likes": r["likes"], "comments": r["comments"],
            "comments_exact": bool(r["comments_exact"]), "upcoming": bool(r["upcoming"]),
            "pinned": bool(r["pinned"]), "manual": r["tab"] == "manual",
            "gain_24h": gain, "gain_span": span, "rate": rate, "step": step, "next_milestone": nm,
            "to_next": nm - (views or 0), "next_eta_at": int(now() + eta * 86400) if eta else None,
            "first_seen_at": pts[0][0] if pts else None,
            "last_checked_at": r["last_checked_at"], "last_change_at": r["last_change_at"],
        }

    def youtube(self, params: Dict, body: Dict) -> Dict:
        s = self.settings()
        ch_id = (s.get("youtube") or {}).get("channel")
        state = self.db.get_setting("yt_state", {}) or {}
        info = state.get("channel") or {}
        rows = [r for r in self.db.yt_videos() if r["active"]]
        mvs = [r for r in rows if r["kind"]]
        pts = self.db.points_many(["y:" + r["id"] for r in mvs], "views")
        said = talk.view(self.db, "youtube")
        videos = [dict(self._yt_view(r, pts.get("y:" + r["id"], []), s), talk=said.get(r["id"])) for r in mvs]
        tot = self.db.points("yc:%s" % ch_id, "views")
        total = tot[-1][1] if tot else None
        tgain, tspan = gain_24h(tot)
        subs, sstep, tstep = info.get("subs"), int(s["yt_subs_step"]), int(s["yt_total_step"])
        up = s.get("upcoming") or {}
        if not in_campaign(up):
            up = {}
        return {
            "channel": {
                "id": ch_id, "title": info.get("title"), "url": info.get("url"), "handle": info.get("handle"),
                "avatar": info.get("avatar"), "subs": subs, "subs_text": info.get("subs_text"), "subs_step": sstep,
                "subs_next": next_milestone(subs, sstep) if subs else None,
                "views_all": info.get("views"), "video_count": info.get("videos"),
                "total": total, "total_gain_24h": tgain, "total_span": tspan, "total_step": tstep,
                "daily_views": daily_channel_views(tot, state.get("checked_at")),
                "total_next": next_milestone(total, tstep) if total else None,
                "long_count": sum(1 for r in rows if r["tab"] in ("videos", "live")),
                "mv_count": len(videos), "mv_views": sum(v["views"] or 0 for v in videos),
                "mv_gain_24h": sum(v["gain_24h"] or 0 for v in videos),
                "checked_at": state.get("checked_at"), "full_at": state.get("full_at"),
                "error": self.db.get_setting("yt_error"),
            },
            "videos": videos,
            "upcoming": {"title": up.get("title"), "video": next((v for v in videos if v["id"] == up.get("yt_id")), None)},
        }

    def youtube_video(self, params: Dict, body: Dict, video_id: str) -> Dict:
        s = self.settings()
        r = self.db.yt_video(video_id)
        if not r or not r["kind"]:
            raise ApiError(404, "Chưa theo dõi video này")
        pts = {m: self.db.points("y:" + video_id, m) for m in ("views", "likes", "comments")}
        return {"video": dict(self._yt_view(r, pts["views"], s), talk=talk.view(self.db, "youtube").get(video_id)), "points": pts,
                "daily": [list(d) for d in daily_gains(pts["views"])]}

    def new_song(self, params: Dict, body: Dict) -> Dict:
        """New Songs tab: the one upcoming release (config ``upcoming``) — a countdown, then its YouTube
        and Spotify numbers for its first 15 days (the campaign)."""
        s = self.settings()
        up = s.get("upcoming") or {}
        rel, t = release_ts(up), now()
        state = "none"
        if up.get("title") and rel:
            state = "countdown" if t < rel else "live" if t <= rel + NEW_SONG_DAYS * 86400 else "none"
        out = {"state": state, "title": up.get("title"), "release_at": rel, "logo": up.get("logo"),
               "watch_until": rel + WATCH_SECONDS if rel else None, "days": NEW_SONG_DAYS,
               "recaps": recap.build(self.db)}
        if state == "none":
            return out
        out["marks"] = {"youtube": list(NEW_SONG_YT_MARKS), "spotify": list(NEW_SONG_SP_MARKS)}
        kworb_data = self.db.get_setting("new_song_data", {}) or {}

        def snap(key: str, ref: Optional[str]) -> Dict:
            d = kworb_data.get(key) or {}
            return d if ref and d.get("ref") == ref else {}

        vid = up.get("yt_id")
        row = self.db.yt_video(vid) if vid else None
        if row:
            pts = self.db.points("y:" + vid, "views")
            hour_ago = pts[-1][0] - 3600 if pts else 0
            ago = interpolate(pts, hour_ago) if pts and pts[0][0] <= hour_ago else None
            day_end = rel + 86400
            first24h = None
            if pts and pts[0][0] <= day_end <= pts[-1][0]:
                i = next(k for k, p in enumerate(pts) if p[0] >= day_end)
                first24h = {"views": int(round(interpolate(pts, day_end))),
                            "within": 0 if pts[i][0] == day_end else pts[i][0] - pts[i - 1][0]}
            trending, stats, chart = snap("yt_trending", vid), snap("yt_stats", vid), snap("yt_daily", vid)
            world = snap("yt_world", vid)
            pr = self.db.get_setting("premiere", {}) or {}
            out["youtube"] = {
                "video": self._yt_view(row, pts, s),
                "points": [[p[0], p[1]] for p in pts if p[0] >= rel - 3600],
                "milestones": milestone_times(pts, rel, NEW_SONG_YT_MARKS),
                "gain_1h": int(pts[-1][1] - ago) if ago is not None else None,
                "first24h": first24h,
                "premiere": {k: pr.get(k) for k in ("status", "peak", "peak_at", "peak_note", "now", "now_at", "waiting",
                                                    "waiting_at", "live_from", "live_to", "count")}
                if pr.get("vid") == vid else None,
                # People in the premiere's waiting room, then watching it at the same time (every 5 seconds).
                "premiere_points": {m: [[p[0], p[1]] for p in self.db.points("y:" + vid, m)]
                                    for m in ("waiting", "watching")},
                "trending": trending.get("data"), "trending_at": trending.get("checked_at"),
                "stats": stats.get("data"), "stats_at": stats.get("checked_at"),
                "chart": chart.get("data"), "chart_at": chart.get("checked_at"),
                "world": world.get("data"), "world_at": world.get("checked_at"),
            }
        tid = up.get("track_id")
        track = self.db.track(tid) if tid else None
        if track:
            plays = self.db.points("t:" + tid, "plays")
            charts = snap("sp_charts", tid)
            cd = charts.get("data") or {}
            # Streams after 7 days: the first number Spotify shows once the 7 days are over.
            week_end = rel + 7 * 86400
            after7 = next(([p[0], p[1]] for p in plays if p[0] >= week_end and p[1] is not None), None)
            out["spotify"] = {
                "track": self._track_view(track, plays, s),
                "milestones": milestone_times(plays, rel, NEW_SONG_SP_MARKS),
                "charts": cd or None, "charts_at": charts.get("checked_at"),
                "week": chart_first_week(cd.get("vn_days") or [], rel),
                "plays_7d": {"plays": after7[1], "at": after7[0]} if after7 else None,
            }
        am = snap("am_charts", up.get("title"))
        out["apple"] = {"charts": am.get("data"), "charts_at": am.get("checked_at"), "countries": list(APPLE_COUNTRIES)}
        return out

    # ----------------------------------------------------------------- social
    def anniversaries(self, params: Dict, body: Dict) -> Dict:
        return anniversary.view(self.db, self.settings()["main_artist_id"], now())

    def tiktok(self, params: Dict, body: Dict) -> Dict:
        from . import tiktok
        return tiktok.snapshot(self.db, self.settings()["main_artist_id"], now())

    def social_posts(self, params: Dict, body: Dict, network: str) -> Dict:
        """Every post kept so far on one network (tracker/posts.py), also those no longer among the latest five."""
        from . import posts
        if network not in posts.FIELDS:
            raise ApiError(404, "Không có dữ liệu cho mục này")
        return posts.view(self.db, network, SOCIAL_INTERACTIONS[network])

    def social(self, params: Dict, body: Dict) -> Dict:
        """Social tab: followers on each network (and how they grow), the latest posts with their engagement
        rate, a side-by-side summary (with YouTube and Spotify) and Apple Music's Vietnam chart."""
        s = self.settings()
        st = self.db.get_setting("social_state", {}) or {}
        t = now()
        nets = []
        for key in SOCIAL_ORDER:
            d = st.get(key) or {}
            handle = d.get("handle") or (s.get("social") or {}).get(key)
            if not handle:
                continue
            pts = self.db.points("so:" + key, "followers")
            followers = d.get("followers")
            # Only changes are stored: a count read again unchanged still counts as a point (growth 0 so far).
            if pts and d.get("exact") and followers == pts[-1][1] and int(d.get("checked_at") or 0) > pts[-1][0]:
                pts = pts + [(int(d["checked_at"]), followers, "check")]
            fields = SOCIAL_INTERACTIONS[key]
            posts = []
            for p in (d.get("latest") or [])[:SOCIAL_POSTS]:
                vals = [p.get(f) for f in fields]
                inter = sum(v or 0 for v in vals) if fields and any(v is not None for v in vals) else None
                url = p.get("url") or ("https://www.tiktok.com/@%s/video/%s" % (handle, p["id"]) if key == "tiktok"
                                       and p.get("id") else None) or (fb_url(self.db, p) if key == "facebook" else None)
                posts.append(dict(p, url=url, interactions=inter,
                                  er=inter / followers if inter is not None and followers else None))
            ers = [p["er"] for p in posts if p["er"] is not None]
            g24, s24 = _gain(pts, 86400, t)
            g7, s7 = _gain(pts, 7 * 86400, t)
            # Not read for a while (e.g. the login expired): no growth is known, which is not the same as ±0.
            stale = bool(d.get("checked_at")) and t - int(d["checked_at"]) > SOCIAL_STALE
            if stale:
                g24 = g7 = None
            nets.append({
                "key": key, "handle": handle, "url": SOCIAL_URL[key] % handle, "name": d.get("name"),
                "followers": followers, "followers_text": d.get("followers_text"), "exact": bool(d.get("exact")),
                "gain_24h": g24, "span_24h": s24, "gain_7d": g7, "span_7d": s7, "stale": stale,
                "posts": d.get("posts"), "likes": d.get("likes"), "talking": d.get("talking"),
                "following": d.get("following"), "media": d.get("media"),
                "latest": posts, "er": sum(ers) / len(ers) if ers else None, "er_posts": len(ers),
                "rounded": any(p.get("rounded") for p in posts),
                "points": [[p[0], p[1]] for p in pts], "since": pts[0][0] if pts else None,
                "checked_at": d.get("checked_at"), "posts_at": d.get("posts_at"), "source": d.get("source"),
                "error": d.get("error"), "posts_error": d.get("posts_error"), "login_error": bool(d.get("login_error")),
            })
        main = self.db.artist(s["main_artist_id"]) or {}
        yt = (self.db.get_setting("yt_state", {}) or {}).get("channel") or {}
        summary = [{"key": n["key"], "followers": n["followers"], "text": n["followers_text"], "exact": n["exact"]}
                   for n in nets]
        summary += [{"key": "youtube", "followers": yt.get("subs"), "text": None, "exact": False},
                    {"key": "spotify", "followers": main.get("followers"), "text": None, "exact": True}]
        ap = st.get("apple") or {}
        return {"networks": nets, "summary": summary,
                "apple": {"checked_at": ap.get("checked_at"), "updated": ap.get("updated"), "size": ap.get("size"),
                          "songs": ap.get("songs") or [], "error": ap.get("error")}}

    def _leaderboard_rows(self, s: Dict) -> List[Dict]:
        basis = self._basis(s)
        rows = [a for a in self.db.artists() if a["in_pool"]]
        rows.sort(key=lambda a: (a[basis] is None, -(a[basis] or 0), -(a["top10_sum"] or 0)))
        out = []
        for i, a in enumerate(rows, 1):
            out.append({"rank": i if a[basis] is not None else None, "id": a["id"], "name": a["name"],
                        "image": a["image"], "color": self._color(a), "role": a["role"], "value": a[basis],
                        "total": a["total"], "lead": a["lead"], "monthly_listeners": a["monthly_listeners"],
                        "followers": a["followers"], "track_count": a["track_count"], "top10_sum": a["top10_sum"],
                        "last_scan_at": a["last_scan_at"], "scan_state": a["scan_state"],
                        "is_main": a["id"] == s["main_artist_id"]})
        return out

    def _upcoming(self, s: Dict) -> Optional[Dict]:
        up = s.get("upcoming") or {}
        if not in_campaign(up):  # 15 days after the release the song is just one of the others
            return None
        try:
            release_ts = int(datetime.fromisoformat(up.get("release_at")).timestamp())
        except (TypeError, ValueError):
            release_ts = None
        tv = None
        if up.get("track_id"):
            t = self.db.track(up["track_id"])
            if t:
                tv = self._track_view(t, self.db.points("t:" + t["id"], "plays"), s)
        return {"title": up["title"], "release_at": release_ts, "release_at_text": up.get("release_at"),
                "released": bool(tv) or (release_ts is not None and now() >= release_ts), "track": tv}

    def _viberate_view(self, s: Dict) -> Dict:
        ts, rows = self.db.latest_viberate()
        main = self.db.artist(s["main_artist_id"])
        out = []
        for r in rows:
            pts = self.db.points("v:%s" % r["slug"], "viberate")
            lc = last_change(pts)
            is_main = bool(main) and (r["spotify_id"] == main["id"] or norm_title(r["name"]).replace(" ", "")
                                      in (norm_title(main["name"]).replace(" ", ""), "sontungm-tp"))
            out.append(dict(r, is_main=is_main, delta=lc[0] if lc else None, delta_at=lc[1] if lc else None))
        return {"fetched_at": ts, "updated_at": self.db.get_setting("viberate_updated_at"), "rows": out}

    def _public_settings(self, s: Dict) -> Dict:
        out = dict(s)
        for key in TEXT_SETTINGS:  # never send secrets back in full
            v = str(out.get(key) or "")
            out[key] = ("••••" + v[-4:]) if v else ""
        return out

    # ================================================================== API
    def state(self, params: Dict, body: Dict) -> Dict:
        s = self.settings()
        artists = self.db.artists()
        main = next((a for a in artists if a["id"] == s["main_artist_id"]), None)
        rivals = [self._artist_view(a, s, main) for a in artists if a["role"] == "rival"]
        rivals.sort(key=lambda r: (r.get("gap") is None, r.get("gap") if r.get("gap") is not None else 0))
        leader = self._leaderboard_rows(s)
        rank = next((r["rank"] for r in leader if r["is_main"]), None)
        status = dict(self.engine.status)
        status["requests"] = self.sp.request_count
        return {
            "now": now(), "status": status, "settings": self._public_settings(s),
            "main": self._artist_view(main, s) if main else None,
            "rivals": rivals, "zones": dict(Counter(r.get("zone") for r in rivals if r.get("zone"))),
            "top_songs": self._song_views(main["id"], s)[:5] if main else [],
            "upcoming": self._upcoming(s),
            "alerts": {"unseen": self.db.unseen_alerts(), "recent": self.db.alerts(6)},
            "leader": {"rank": rank, "top5": leader[:5], "count": len(leader),
                       "counted": sum(1 for r in leader if r["value"] is not None)},
            "viberate": self._viberate_view(s),
        }

    def series(self, params: Dict, body: Dict) -> Dict:
        s = self.settings()
        metric = params.get("metric") or "total"
        days = int(params.get("days") or 0)
        since = now() - days * 86400 if days else 0
        out = []
        for ent in [e for e in (params.get("entities") or "").split(",") if e]:
            kind, _, eid = ent.partition(":")
            last_checked = None
            if kind == "a":
                a = self.db.artist(eid)
                if not a:
                    continue
                name, color, last_checked = a["name"], self._color(a), a["last_checked_at"]
                base = {"total": "total", "lead": "lead", "ml": "ml", "followers": "followers"}.get(
                    metric, self._basis(s))
            elif kind == "t":
                t = self.db.track(eid)
                if not t:
                    continue
                name, color, last_checked, base = t["name"], None, t["last_checked_at"], "plays"
            elif kind == "v":
                row = self.db.q1("SELECT name FROM viberate WHERE slug=? ORDER BY ts DESC LIMIT 1", (eid,))
                name, color, base = (row["name"] if row else eid), None, "viberate"
            elif kind == "y":
                r = self.db.yt_video(eid)
                if not r:
                    continue
                name, color, last_checked = r["song"] or r["title"], None, r["last_checked_at"]
                base = metric if metric in ("views", "likes", "comments") else "views"
            else:
                continue
            pts = self.db.points(ent, base)
            if metric == "daily":
                data = [(d, g) for d, g, _ in daily_gains(pts)] if kind == "y" else per_day_series(pts)
            else:
                data = [(t, v) for t, v, _ in pts]
                if data and last_checked and last_checked > data[-1][0]:
                    data.append((last_checked, data[-1][1]))
            if since:
                before = [d for d in data if d[0] < since]
                data = ([(since, before[-1][1])] if before and metric != "daily" else []) + \
                       [d for d in data if d[0] >= since]
            out.append({"entity": ent, "name": name, "color": color,
                        "main": kind == "a" and eid == s["main_artist_id"], "points": data})
        return {"metric": metric, "series": out}

    def songs(self, params: Dict, body: Dict) -> Dict:
        s = self.settings()
        artist_id = params.get("artist") or s["main_artist_id"]
        songs = self._song_views(artist_id, s)
        pinned_ids = {x["id"] for x in songs}
        pinned = [self._track_view(t, self.db.points("t:" + t["id"], "plays"), s)
                  for t in self.db.pinned_tracks()]
        chart = self.db.get_setting("vn_chart", {}) or {}
        vn = {k: chart.get(k) for k in ("date", "size", "checked_at", "error", "songs")} \
            if chart.get("date") and chart.get("artist_id") == artist_id else None
        return {"artist_id": artist_id, "songs": songs, "pinned": pinned, "vn_chart": vn,
                "pinned_outside": [p for p in pinned if p["id"] not in pinned_ids]}

    def add_songs(self, params: Dict, body: Dict) -> Dict:
        raw = body.get("input") or ""
        items = [x.strip() for x in re.split(r"[\s,;]+", raw) if x.strip()][:30]
        if not items:
            raise ApiError(400, "Dán link bài hát hoặc album Spotify vào nhé")
        added, errors = [], []
        for item in items:
            kind, sid = self.sp.resolve_link(item)
            if kind is None and is_bare_id(item):
                kind, sid = "track", item
            try:
                if kind == "track":
                    info = self.sp.track(sid)
                    self._save_pinned(info["id"], info["name"], info["artists"], info["album"], info["duration_ms"],
                                      info["playcount"])
                    added.append({"id": info["id"], "name": info["name"]})
                elif kind == "album":
                    alb, tracks = self.sp.album_tracks(sid)
                    for t in tracks:
                        self._save_pinned(t["id"], t["name"], t["artists"], alb, t["duration_ms"], t["playcount"])
                        added.append({"id": t["id"], "name": t["name"]})
                else:
                    errors.append({"input": item, "error": "Không phải link bài hát/album Spotify"})
            except SpotifyError as e:
                errors.append({"input": item, "error": str(e)})
        if added:
            self.notifier.broadcast("refresh", {"at": now()})
        return {"added": added, "errors": errors}

    def _save_pinned(self, tid, name, artists, album, duration_ms, playcount) -> None:
        ts = now()
        self.db.upsert_track(tid, name=name, artists=artists, album_id=album.get("id"), album_name=album.get("name"),
                             album_type=album.get("type"), release_date=album.get("date"), cover=album.get("cover"),
                             duration_ms=duration_ms, playcount=playcount, pinned=1, last_checked_at=ts)
        self.db.record("t:" + tid, "plays", playcount, ts)

    def song_detail(self, params: Dict, body: Dict, track_id: str) -> Dict:
        s = self.settings()
        t = self.db.track(track_id)
        if not t:
            raise ApiError(404, "Chưa theo dõi bài này")
        pts = self.db.points("t:" + track_id, "plays")
        days = ((self.db.get_setting("vn_chart", {}) or {}).get("days") or {}).get(track_id) or {}
        return {"song": self._track_view(t, pts, s), "points": pts, "daily": per_day_series(pts),
                "vn_days": [[d, *days[d]] for d in sorted(days)]}

    def unpin_song(self, params: Dict, body: Dict, track_id: str) -> Dict:
        self.db.upsert_track(track_id, pinned=0)
        return {"ok": True}

    def artists(self, params: Dict, body: Dict) -> Dict:
        s = self.settings()
        main = self.db.artist(s["main_artist_id"])
        return {"artists": [self._artist_view(a, s, main) for a in self.db.artists()]}

    def _resolve_artist(self, text: str):
        kind, sid = self.sp.resolve_link(text)
        if kind is None and is_bare_id(text):
            kind, sid = "artist", text.strip()
        if kind == "artist":
            ov = self.sp.artist_overview(sid)
            return sid, ov["name"]
        if kind == "track":
            t = self.sp.track(sid)
            if t["artists"]:
                return t["artists"][0]["id"], t["artists"][0]["name"]
        if kind == "album":
            info, _ = self.sp.album_tracks(sid)
            if info.get("artists"):
                return info["artists"][0]["id"], info["artists"][0]["name"]
        results = self.sp.search_artists(text, 5)
        exact = [r for r in results if norm_title(r["name"]) == norm_title(text)]
        pick = (exact or results or [None])[0]
        if not pick:
            raise ApiError(404, "Không tìm thấy nghệ sĩ “%s” trên Spotify" % text)
        return pick["id"], pick["name"]

    def add_artists(self, params: Dict, body: Dict) -> Dict:
        role = body.get("role") or "rival"
        raw = body.get("inputs") if body.get("inputs") is not None else body.get("input", "")
        items = raw if isinstance(raw, list) else re.split(r"[\n;]+", raw or "")
        items = [x.strip() for x in items if x and x.strip()][:30]
        if not items:
            raise ApiError(400, "Nhập link Spotify hoặc tên nghệ sĩ (mỗi dòng một người)")
        used = {a["color"] for a in self.db.artists() if a["color"]}
        added, errors = [], []
        for item in items:
            try:
                aid, name = self._resolve_artist(item)
            except (SpotifyError, ApiError) as e:
                errors.append({"input": item, "error": getattr(e, "message", None) or str(e)})
                continue
            existing = self.db.artist(aid)
            fields: Dict = {"name": name}
            if existing and existing["role"] == "main" and role != "pool":
                errors.append({"input": item, "error": "%s đang là nghệ sĩ chính" % name})
                continue
            if role == "pool":
                fields["in_pool"] = 1
                if not existing:
                    fields["role"] = "pool"
            else:
                fields["role"] = "rival"
                fields["auto"] = 0
                fields["dismissed"] = 0
                if not (existing and existing["color"]):
                    free = [c for c in RIVAL_COLORS if c not in used] or RIVAL_COLORS
                    fields["color"] = free[0]
                    used.add(free[0])
            self.db.upsert_artist(aid, **fields)
            added.append({"id": aid, "name": name})
        if added:
            self.engine.trigger()
        return {"added": added, "errors": errors}

    def artist_detail(self, params: Dict, body: Dict, artist_id: str) -> Dict:
        s = self.settings()
        a = self.db.artist(artist_id)
        if not a:
            raise ApiError(404, "Không có nghệ sĩ này")
        main = self.db.artist(s["main_artist_id"])
        return {"artist": self._artist_view(a, s, main), "songs": self._song_views(artist_id, s)[:20]}

    def remove_artist(self, params: Dict, body: Dict, artist_id: str) -> Dict:
        a = self.db.artist(artist_id)
        if not a:
            raise ApiError(404, "Không có nghệ sĩ này")
        if a["role"] == "main":
            raise ApiError(400, "Không thể xoá nghệ sĩ chính — hãy chọn nghệ sĩ chính khác trước")
        if params.get("from") == "pool":
            if a["role"] == "pool":
                self.db.delete_artist(artist_id)
            else:
                self.db.update_artist(artist_id, in_pool=0)
        elif a["in_pool"]:
            self.db.update_artist(artist_id, role="pool", zone=None, auto=0, dismissed=1)
        else:
            self.db.delete_artist(artist_id)
        return {"ok": True}

    def set_main(self, params: Dict, body: Dict, artist_id: str) -> Dict:
        s = self.settings()
        new = self.db.artist(artist_id)
        if not new:
            raise ApiError(404, "Không có nghệ sĩ này")
        old_id = s["main_artist_id"]
        if old_id != artist_id and self.db.artist(old_id):
            self.db.update_artist(old_id, role="rival", zone=None)
        self.db.update_artist(artist_id, role="main", zone=None, color=MAIN_COLOR)
        self.db.set_setting("main_artist_id", artist_id)
        self.engine.trigger(force=True)
        return {"ok": True}

    def set_peak(self, params: Dict, body: Dict, artist_id: str) -> Dict:
        """Save (or clear) an all-time monthly-listeners peak taken from another site."""
        if not self.db.artist(artist_id):
            raise ApiError(404, "Không có nghệ sĩ này")
        peaks = dict(self.settings().get("ml_peaks") or {})
        raw = str(body.get("value") or "").replace(".", "").replace(",", "").strip()
        if not raw:
            peaks.pop(artist_id, None)
        else:
            if not raw.isdigit():
                raise ApiError(400, "Số monthly listeners không hợp lệ")
            date_s = str(body.get("date") or "").strip()
            if date_s:
                try:
                    datetime.fromisoformat(date_s)
                except ValueError:
                    raise ApiError(400, "Ngày không hợp lệ (dạng YYYY-MM-DD)")
            peaks[artist_id] = {"value": int(raw), "date": date_s or None,
                                "source": str(body.get("source") or "").strip() or "nhập tay",
                                "url": str(body.get("url") or "").strip() or None}
        self.db.set_setting("ml_peaks", peaks)
        return {"ok": True, "ml_peaks": peaks}

    def leaderboard(self, params: Dict, body: Dict) -> Dict:
        s = self.settings()
        rows = self._leaderboard_rows(s)
        return {"rows": rows, "basis": self._basis(s), "counted": sum(1 for r in rows if r["value"] is not None)}

    def records(self, params: Dict, body: Dict) -> Dict:
        """Top-5 boards for Vpop: monthly listeners (now/peak), total streams, songs (all-time / 24h)."""
        s = self.settings()
        basis = self._basis(s)
        people = [a for a in self.db.artists() if a["in_pool"] or a["role"] in ("main", "rival")]
        by_id = {a["id"]: a for a in people}

        def artist_row(a, value, ts, **extra):
            return dict({"artist_id": a["id"], "name": a["name"], "image": a["image"], "value": value, "ts": ts},
                        **extra)

        ml_now = sorted([a for a in people if a["monthly_listeners"]], key=lambda a: -a["monthly_listeners"])[:5]
        ml_pts = self.db.points_many(["a:" + a["id"] for a in people], "ml")
        manual = s.get("ml_peaks") or {}
        peaks_ml = []
        for ent, pts in ml_pts.items():
            a = by_id[ent[2:]]
            best = None
            if pts:
                ts, value, kind = max(pts, key=lambda p: (p[1], -p[0]))
                best = artist_row(a, value, ts, source="MusicMetricsVault (lịch sử 28 ngày)" if kind == "backfill"
                                  else "Spotify (app ghi nhận)",
                                  source_url=mmv.page_url(a["id"]) if kind == "backfill"
                                  else "https://open.spotify.com/artist/" + a["id"])
            m = manual.get(a["id"])
            if m and m.get("value") and (best is None or int(m["value"]) >= best["value"]):
                try:
                    mts = int(datetime.fromisoformat(m["date"]).timestamp()) if m.get("date") else None
                except ValueError:
                    mts = None
                best = artist_row(a, int(m["value"]), mts, source=m.get("source") or "nhập tay",
                                  source_url=m.get("url"), when=m.get("when"), manual=True)
            if best:
                peaks_ml.append(best)
        peaks_ml.sort(key=lambda r: -r["value"])
        totals = sorted([a for a in people if a[basis]], key=lambda a: -a[basis])[:5]

        tracks = self.db.record_tracks()
        plays = self.db.points_many(["t:" + t["id"] for t in tracks], "plays")
        seen, songs = set(), []
        for t in sorted(tracks, key=lambda t: -(t["playcount"] or 0)):
            key = (norm_title(t["name"]), t["playcount"])
            if key in seen or not t["playcount"]:
                continue
            seen.add(key)
            names = ", ".join(a["name"] for a in json.loads(t["artists"] or "[]"))
            songs.append({"track_id": t["id"], "name": t["name"], "artist_names": names, "image": t["cover"],
                          "value": t["playcount"], "ts": t["last_checked_at"],
                          "daily": per_day_series(plays.get("t:" + t["id"], []))})
        recent_cut = now() - 36 * 3600
        last24 = []
        for sg in songs:
            if sg["daily"] and sg["daily"][-1][0] >= recent_cut:
                t_last, v_last = sg["daily"][-1]
                last24.append(dict(sg, value=v_last, ts=t_last))
        strip = lambda rows: [{k: v for k, v in r.items() if k != "daily"} for r in rows]
        mmv_since = self.db.q1("SELECT MIN(ts) AS ts FROM series WHERE metric='ml' AND kind='backfill'")
        peaks = self.db.get_setting("vn_peaks", {}) or {}
        # kworb may list another release of a song tracked here: match on lead artist + title as well
        by_title = {}
        for t in tracks:
            for a in json.loads(t["artists"] or "[]"):
                key = (a["id"], norm_title(t["name"]))
                cur = by_title.get(key)
                if cur is None or (t["playcount"] or 0) > (cur["playcount"] or 0):
                    by_title[key] = t

        def tracked_id(r):
            if self.db.track(r["track_id"]):
                return r["track_id"]
            t = by_title.get((r["artists"][0]["id"] if r["artists"] else None, norm_title(r["title"])))
            return t["id"] if t else None

        peak24 = []
        for r in peaks.get("rows") or []:
            tid = tracked_id(r)
            peak24.append(dict({"name": r["title"], "image": r.get("cover"), "value": r["peak"], "date": r.get("date"),
                                "artist_names": r.get("artist_names") or ", ".join(a["name"] for a in r["artists"]),
                                "release": r.get("release"), "source_url": kworb.TRACK_URL % r["track_id"]},
                               **({"track_id": tid} if tid else {})))  # only songs tracked here open details
        return {
            "since": self.db.first_ts(),
            "ml_history_since": mmv_since["ts"] if mmv_since else None,
            "ml_now": [artist_row(a, a["monthly_listeners"], a["last_checked_at"]) for a in ml_now],
            "ml_peak": peaks_ml[:5],
            "artists_total": [artist_row(a, a[basis], a["last_scan_at"], track_count=a["track_count"]) for a in totals],
            "songs_total": strip(songs[:5]),
            "songs_24h": strip(sorted(last24, key=lambda r: -r["value"])[:5]),
            "songs_peak24": peak24,
            "peak24_chart_to": peaks.get("chart_to"),
        }

    def viberate(self, params: Dict, body: Dict) -> Dict:
        return dict(self._viberate_view(self.settings()), sea=self.db.get_setting("viberate_sea", {}))

    def alerts(self, params: Dict, body: Dict) -> Dict:
        limit = max(1, min(500, int(params.get("limit") or 200)))
        return {"alerts": self.db.alerts(limit), "unseen": self.db.unseen_alerts()}

    def weekly(self, params: Dict, body: Dict) -> Dict:
        from . import weekly
        return weekly.view(self.db)

    def wrapped(self, params: Dict, body: Dict) -> Dict:
        from . import wrapped
        return wrapped.view(self.db)

    def countdown(self, params: Dict, body: Dict) -> Dict:
        from . import countdown
        return countdown.view(self.db)

    def alerts_seen(self, params: Dict, body: Dict) -> Dict:
        self.db.x("UPDATE alerts SET seen=1 WHERE seen=0")
        return {"ok": True}

    def get_settings(self, params: Dict, body: Dict) -> Dict:
        return self._public_settings(self.settings())

    def save_settings(self, params: Dict, body: Dict) -> Dict:
        s = self.settings()
        changed = False
        for key, value in body.items():
            if key in NUMERIC_SETTINGS:
                lo, hi = NUMERIC_SETTINGS[key]
                try:
                    v = int(float(value))
                except (TypeError, ValueError):
                    raise ApiError(400, "Giá trị “%s” không hợp lệ" % key)
                v = max(lo, min(hi, v))
            elif key in BOOL_SETTINGS:
                v = bool(value)
            elif key in TEXT_SETTINGS:
                v = str(value or "").strip()
                if v.startswith("••••"):
                    continue  # masked value sent back unchanged
            elif key == "compare_basis":
                v = "lead" if value == "lead" else "total"
            elif key == "upcoming":
                up = dict(s.get("upcoming") or {})
                title = str((value or {}).get("title") or "").strip()
                release_at = str((value or {}).get("release_at") or "").strip()
                if release_at:
                    try:
                        datetime.fromisoformat(release_at)
                    except ValueError:
                        raise ApiError(400, "Ngày phát hành không hợp lệ")
                if norm_title(title) != norm_title(up.get("title")):
                    up["track_id"] = None
                    up["yt_id"] = None
                up.update(title=title, release_at=release_at,
                          logo=re.sub(r"[^a-z0-9-]", "", str((value or {}).get("logo") or "").lower()) or None)
                link = str((value or {}).get("youtube") or "").strip()
                if link:  # the video given by the owner (premiere link): followed instead of guessing by title
                    vid = video_id(link)
                    if not vid:
                        raise ApiError(400, "upcoming.youtube: “%s” không phải link/ID video YouTube" % link)
                    up.update(yt_id=vid, yt_fixed=True)
                elif up.get("yt_fixed"):
                    up["yt_fixed"] = False
                if recap.replaced(s.get("upcoming") or {}, up):  # its charts are about to be overwritten
                    recap.keep(self.db, s.get("upcoming") or {}, release_ts(s.get("upcoming")))
                v = up
            else:
                continue
            if s.get(key) != v:
                self.db.set_setting(key, v)
                changed = True
        if changed:
            self.engine.evaluate(self.settings())
            self.engine.trigger()
        return self._public_settings(self.settings())

    def refresh(self, params: Dict, body: Dict) -> Dict:
        self.engine.trigger(force=bool(body.get("full")))
        return {"ok": True}

    def notify_test(self, params: Dict, body: Dict) -> Dict:
        title, text = "🔔 Thông báo thử", "Thông báo đã hoạt động — %s" % fmt_time()
        results = self.notifier.push(title, text)
        self.notifier.broadcast("alert", {"id": 0, "ts": now(), "kind": "test", "level": "info",
                                          "title": title, "body": text})
        return {"results": results}

    def search(self, params: Dict, body: Dict) -> Dict:
        q = (params.get("q") or "").strip()
        if len(q) < 2:
            return {"results": []}
        try:
            return {"results": self.sp.search_artists(q, 8)}
        except SpotifyError as e:
            raise ApiError(502, str(e))

    def export_csv(self, params: Dict, body: Dict):
        ent = params.get("entity") or ""
        metric = params.get("metric") or "total"
        kind, _, eid = ent.partition(":")
        if kind == "a":
            row = self.db.artist(eid)
        elif kind == "t":
            row = self.db.track(eid)
        else:
            row = None
        if not row:
            raise ApiError(404, "Không có dữ liệu")
        base = {"a": metric, "t": "plays"}[kind]
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Thời gian", "Giá trị", "Tăng thêm", "Ghi chú"])
        prev = None
        for ts, value, k in self.db.points(ent, base):
            w.writerow([time.strftime("%d/%m/%Y %H:%M:%S", time.localtime(ts)), value,
                        "" if prev is None else value - prev, "Lần đầu ghi nhận" if k == "initial" else ""])
            prev = value
        name = re.sub(r"[^A-Za-z0-9_-]+", "-", norm_title(row["name"]).encode("ascii", "ignore").decode()) or eid
        data = ("\ufeff" + buf.getvalue()).encode("utf-8")
        return data, "text/csv; charset=utf-8", {
            "Content-Disposition": 'attachment; filename="%s-%s.csv"' % (name.strip("-") or eid, base)}
