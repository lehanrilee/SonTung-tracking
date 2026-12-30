"""Background tracker.

Every ``refresh_minutes`` the engine reads each tracked artist's overview (one
cheap request). Spotify refreshes playcounts about once a day; when the
overview shows new numbers, the artist's whole catalogue is re-counted so the
total stays exact. Every change is stored with its timestamp and checked for
milestones / danger-zone changes.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta
from typing import Callable, Dict, List, Optional, Tuple

from . import anniversary, kworb, mmv, posts, recap, social, viberate
from .analytics import ZONE_LABEL, ZONE_RANK, classify_gap, crossed_milestones
from .catalog import build_catalog
from .seeds import RIVAL_COLORS, VN_PEAK_DATES
from .spotify import SpotifyClient, SpotifyError, overview_signature
from .util import norm_title, now
from .youtube import YouTubeError, classify, song_keys, song_name, video_id

POOL_CHECK_SECONDS = 3600          # leaderboard-only artists: overview at most hourly
POOL_BUDGET_SECONDS = 150          # max pool work per cycle (keeps request rate gentle)
YT_FULL_SECONDS = 3 * 3600         # whole channel (exact views of every long video) every 3 hours
YT_NEW_DAYS = 120                  # newer MVs under 10M views get +1M milestones
PEAKS_SECONDS = 3 * 3600           # Spotify's Vietnam daily chart (via kworb) changes once a day
PEAKS_KEEP = 5                     # Vpop songs on the Peak 24h stream board
NEW_SONG_DAYS = 15                 # the New Songs campaign: the tab follows a release for its first 15 days
NEW_SONG_YT_MARKS = (1_000_000,) + tuple(range(5_000_000, 200_000_001, 5_000_000))  # 1M, 5M, 10M, 15M… views
NEW_SONG_SP_MARKS = tuple(range(1_000_000, 100_000_001, 1_000_000))  # Spotify grows gradually: every +1M streams
WATCH_LEAD, WATCH_SECONDS = 15 * 60, 6 * 3600  # the new MV's views minute by minute: 15 min before to 6 h after
NEW_SONG_FAST = 24 * 3600          # the release's first 24 hours: kworb's trending ranks and 24-hour chart…
KWORB_FAST_EVERY = 5 * 60          # … every 5 minutes
KWORB_FAST = ("yt_trending", "yt_world", "yt_daily")
KWORB_PUBLISH_TAIL = 3 * 60        # ranks changed this close to the run's end: its own website update shows them
# An artist's total rising this much in one count (2% and over 5M) is held back until the next count confirms it.
SCAN_RISE, SCAN_RISE_MIN = 0.02, 5_000_000
PREMIERE_LEAD = 25 * 60            # update runs starting from 25 min before the release follow its premiere first
PREMIERE_MAX = 20 * 60             # … until it is over, 20 minutes after the start at the latest
# People waiting: every 30 seconds, the pace YouTube's own watch page asks for. People watching: every 5 seconds — and
# every 5 seconds from 1 minute before the start, so it is caught at once.
PREMIERE_EVERY = 5
PREMIERE_WAIT_EVERY = 30
PREMIERE_START_LEAD = 60
PREMIERE_DONE = ("over", "missed", "none")
SOCIAL_ORDER = ("facebook", "instagram", "tiktok", "x", "threads")
SOCIAL_NAMES = {"facebook": "Facebook", "instagram": "Instagram", "tiktok": "TikTok", "x": "X", "threads": "Threads"}
SOCIAL_POSTS = 5                   # the latest posts shown per network
FB_POSTS_SECONDS = 30 * 60         # Facebook's latest posts (its Page Plugin, headless Chrome): every 30 minutes,
FB_NEW_POST_SECONDS = 10 * 60      # … and right away (10 minutes apart at most) when a new post shows on the page
TT_STALE_SECONDS = 2 * 3600        # TikTok answers now and then with an older (lower) cached follower count
X_POSTS_SECONDS = 30 * 60          # X's latest posts (signed in, one request): every 30 minutes
IG_EMBED_SECONDS = 3600            # Instagram without a login: its public embed, hourly
IG_RETRY_SECONDS = 3 * 3600        # Instagram refused the login: leave it alone for 3 hours
REST_SECONDS, REST_MAX = 3600, 86400  # a network says "too many requests": an hour of rest, doubled each time
APPLE_SECONDS = 3 * 3600           # Apple Music charts (via kworb) change about once a day
APPLE_PAUSE = 0.5                  # seconds between two countries' charts (gentle with kworb)
APPLE_COUNTRIES = ("vn", "kh", "la", "th", "my", "sg", "id", "ph", "tw", "hk", "jp", "kr", "au", "us", "uk", "ca",
                   "fr", "de")


def release_ts(up: Optional[Dict]) -> Optional[int]:
    """Release moment of the upcoming song (``upcoming.release_at``, ISO with time zone)."""
    try:
        return int(datetime.fromisoformat((up or {}).get("release_at")).timestamp())
    except (TypeError, ValueError):
        return None


def in_campaign(up: Optional[Dict], ts: Optional[int] = None) -> bool:
    """The new-song campaign: from the announcement until 15 days after the release. After that the song is
    tracked like every other one (no countdown cards, no pin)."""
    rel, t = release_ts(up), now() if ts is None else ts
    return bool((up or {}).get("title")) and (rel is None or t <= rel + NEW_SONG_DAYS * 86400)


def watching(up: Optional[Dict], ts: Optional[int] = None) -> bool:
    """True from 15 minutes before a release until 6 hours after it."""
    rel, t = release_ts(up), now() if ts is None else ts
    return rel is not None and rel - WATCH_LEAD <= t <= rel + WATCH_SECONDS


def first_day(up: Optional[Dict], ts: Optional[int] = None) -> bool:
    """The release's first 24 hours: kworb's trending ranks and 24-hour chart are read every 5 minutes."""
    rel, t = release_ts(up), now() if ts is None else ts
    return rel is not None and rel <= t < rel + NEW_SONG_FAST


def premiere_until(up: Optional[Dict], ts: float) -> Optional[int]:
    """Until when an update run starting at ``ts`` follows the release's YouTube premiere (None: it does not).
    Runs starting from 25 minutes before the release follow it first, so it is never cut between two runs."""
    rel = release_ts(up)
    if rel is None or not rel - PREMIERE_LEAD <= ts < rel + PREMIERE_MAX:
        return None
    return rel + PREMIERE_MAX


def premiere_run_at(up: Optional[Dict], rec: Optional[Dict], ts: float) -> Optional[int]:
    """When the next update run should start at the latest so the release's premiere is followed from 25 minutes
    before (the workflow books it then, or right away when that time has passed). None: nothing left to follow."""
    rel, rec = release_ts(up), rec or {}
    if rel is None or ts >= rel + PREMIERE_MAX:
        return None
    if rec.get("status") in PREMIERE_DONE and rec.get("vid") and rec.get("vid") == (up or {}).get("yt_id"):
        return None
    return rel - PREMIERE_LEAD


def fmt_num(n: Optional[int]) -> str:
    return "—" if n is None else "{:,}".format(int(n)).replace(",", ".")


def fmt_time(ts: Optional[int] = None) -> str:
    return time.strftime("%H:%M %d/%m/%Y", time.localtime(ts or now()))


def fmt_span(sec: float) -> str:
    """Time since a release: "41 phút", "2 giờ 5 phút", "3 ngày 4 giờ"."""
    m = max(0, int(sec) // 60)
    d, h, m = m // 1440, m % 1440 // 60, m % 60
    if d:
        return "%d ngày %d giờ" % (d, h) if h else "%d ngày" % d
    if h:
        return "%d giờ %d phút" % (h, m) if m else "%d giờ" % h
    return "%d phút" % m


def fmt_short(n: Optional[int]) -> str:
    """12000000 -> "12 triệu", 11900000 -> "11,9 triệu" (3 significant digits, like YouTube)."""
    if n is None:
        return "—"
    for div, unit in ((10 ** 9, "tỷ"), (10 ** 6, "triệu"), (10 ** 3, "nghìn")):
        if n >= div:
            return "%s %s" % (("%.3g" % (n / div)).replace(".", ","), unit)
    return str(n)


def yt_step(s: Dict, views: Optional[int], pinned, published: Optional[str]) -> int:
    """Milestone step of a music video: +1M while a new (or pinned) MV is under 10M views, else +10M."""
    recent = bool(published) and published >= (date.today() - timedelta(days=YT_NEW_DAYS)).isoformat()
    if (views or 0) < int(s["yt_milestone_step"]) and (pinned or recent):
        return int(s["yt_new_step"])
    return int(s["yt_milestone_step"])


class Engine:
    kworb_news = False  # the new song's kworb ranks changed since the website was last published mid-run
    _kworb_at = 0.0     # last time kworb was asked by the 5-minute loops

    def __init__(self, db, sp: SpotifyClient, notifier, settings: Callable[[], Dict], yt=None):
        self.db = db
        self.sp = sp
        self.yt = yt
        self.notifier = notifier
        self.settings = settings
        self.status: Dict = {"state": "idle", "message": "Đang khởi động…", "progress": None,
                             "started_at": None, "finished_at": None, "next_run_at": None, "last_error": None}
        self._wake = threading.Event()
        self._force = False
        self._run_lock = threading.Lock()

    # ---------------------------------------------------------------- control
    def start(self) -> None:
        threading.Thread(target=self._loop, name="engine", daemon=True).start()

    def trigger(self, force: bool = False) -> None:
        self._force = self._force or force
        self._wake.set()

    def _loop(self) -> None:
        while True:
            force, self._force = self._force, False
            self._wake.clear()
            self.run_cycle(force=force)
            minutes = max(5, int(self.settings().get("refresh_minutes") or 15))
            self._status(next_run_at=now() + minutes * 60)
            self._wake.wait(minutes * 60)

    def _status(self, **kw) -> None:
        self.status.update(kw)
        self.status["requests"] = self.sp.request_count
        self.notifier.broadcast("status", dict(self.status))

    # ------------------------------------------------------------------ cycle
    def run_cycle(self, force: bool = False) -> None:
        if not self._run_lock.acquire(blocking=False):
            return
        try:
            s = self.settings()
            started = now()
            self._status(state="running", message="Đang kiểm tra số liệu Spotify…", started_at=started,
                         progress=None)
            errors: List[str] = []
            main_id = s["main_artist_id"]
            tracked = sorted([a for a in self.db.artists() if a["role"] in ("main", "rival")],
                             key=lambda a: (a["id"] != main_id, a["added_at"]))
            for i, a in enumerate(tracked, 1):
                self._status(progress="%d/%d" % (i, len(tracked)),
                             message="Đang kiểm tra %s" % (a["name"] or a["id"]))
                try:
                    ov, sig, due = self.check_artist(a, force, (6 if a["id"] == main_id else 12) * 3600)
                    if due:
                        self._status(message="Đang đếm lại toàn bộ bài hát của %s" % (ov["name"] or a["id"]))
                        self.scan_artist(self.db.artist(a["id"]), s, sig, store_tracks=True)
                except SpotifyError as e:
                    errors.append(str(e))
                    self.db.update_artist(a["id"], last_error=str(e), last_checked_at=now())
            self._check_pinned(s, started)
            self.evaluate(s)
            self.notifier.broadcast("refresh", {"at": now()})
            try:
                self._check_youtube(s, force)
            except YouTubeError as e:
                errors.append(str(e))
                self.db.set_setting("yt_error", str(e))
            self._check_viberate(s, force)
            try:
                self._check_viberate_sea(s, force)
            except Exception as e:
                self.status["last_error"] = "Viberate Đông Nam Á: %s" % e
            self._check_peaks(force)
            self._check_vn_chart(main_id, force)
            self._check_new_song(force)
            self._check_social(force)
            try:
                from . import countdown
                if os.environ.get("GITHUB_ACTIONS"):  # never from the owner's own computer (their home IP)
                    for battle in countdown.battles(self.db, now()):
                        countdown.refresh(self.db, battle, now())
                        countdown.search(self.db, self.yt, battle, now())
            except Exception:
                traceback.print_exc()
            try:
                from . import tiktok
                if os.environ.get("GITHUB_ACTIONS"):  # never from the owner's own computer (their home IP)
                    tt = s.get("tiktok") or {}
                    tiktok.refresh(self.db, main_id, now(), tt.get("listen") or [], tt.get("accounts") or [], force)
                    tiktok.warn(self.db, self.notifier, now())
            except Exception:
                traceback.print_exc()  # Keep the last sample if TikTok changes its markup.
            try:
                from . import clips, countdown
                if os.environ.get("GITHUB_ACTIONS"):  # after the TikTok tab, which goes first if TikTok refuses
                    for battle in countdown.battles(self.db, now()):
                        clips.refresh(self.db, battle, now())
            except Exception:
                traceback.print_exc()
            try:
                from . import talk
                if os.environ.get("GITHUB_ACTIONS"):  # never from the owner's own computer (their home IP)
                    talk.run(self.db, self.yt, now())
            except Exception:
                traceback.print_exc()
            try:
                anniversary.remind(self.db, self.notifier, main_id, now())
            except Exception:
                traceback.print_exc()
            try:
                from . import weekly
                if os.environ.get("GITHUB_ACTIONS"):  # one bulletin a week, from the one complete database
                    weekly.run(self.db, self.notifier, main_id, (s.get("youtube") or {}).get("channel"), now())
            except Exception:
                traceback.print_exc()
            try:
                from . import wrapped
                if os.environ.get("GITHUB_ACTIONS"):
                    wrapped.run(self.db, self.notifier, main_id, (s.get("youtube") or {}).get("channel"), now())
            except Exception:
                traceback.print_exc()
            self._check_mmv(s)
            self._check_pool(s, force)
            self.evaluate(s)
            self._status(state="idle", progress=None, finished_at=now(),
                         message="Đã cập nhật lúc %s" % fmt_time(),
                         last_error=errors[0] if errors else None)
        except Exception as e:  # keep the loop alive no matter what
            traceback.print_exc()
            self._status(state="error", finished_at=now(), message="Lỗi: %s" % e, last_error=str(e))
        finally:
            self._run_lock.release()
            self.notifier.broadcast("refresh", {"at": now()})

    # ---------------------------------------------------------------- artists
    def check_artist(self, a: Dict, force: bool, max_age: int) -> Tuple[Dict, str, bool]:
        ov = self.sp.artist_overview(a["id"])
        ts = now()
        ent = "a:" + a["id"]
        sig = overview_signature(ov)
        self.db.update_artist(
            a["id"], name=ov["name"] or a["name"], image=ov["image"] or a["image"], header_image=ov["header"],
            bio=ov.get("bio") or a.get("bio"),
            monthly_listeners=ov["monthly_listeners"], followers=ov["followers"], world_rank=ov["world_rank"],
            top_cities=json.dumps(ov["top_cities"], ensure_ascii=False),
            top10_sum=sum(t["playcount"] or 0 for t in ov["top_tracks"]), last_checked_at=ts, last_error=None)
        self.db.record(ent, "ml", ov["monthly_listeners"], ts)
        self.db.record(ent, "followers", ov["followers"], ts)
        self.db.set_top_tracks(a["id"], ov["top_tracks"], ts)
        due = (force or not a["last_scan_at"] or a["signature"] != sig
               or ts - (a["last_scan_at"] or 0) > max_age or a["scan_state"] == "suspect")
        return ov, sig, due

    def _fetch_releases(self, releases: List[Dict]):
        results, failed = [], []
        with ThreadPoolExecutor(max_workers=3) as ex:
            futures = {ex.submit(self.sp.album_tracks, r["id"]): r for r in releases}
            for f in as_completed(futures):
                r = futures[f]
                try:
                    info, tracks = f.result()
                except SpotifyError:
                    failed.append(r)
                    continue
                rel = dict(r)
                for k in ("name", "type", "date", "cover"):
                    if info.get(k):
                        rel[k] = info[k]
                results.append((rel, tracks))
        for r in list(failed):  # one calm retry
            try:
                info, tracks = self.sp.album_tracks(r["id"])
                rel = dict(r)
                rel["type"] = info.get("type") or r.get("type")
                results.append((rel, tracks))
                failed.remove(r)
            except SpotifyError:
                pass
        return results, failed

    def scan_artist(self, a: Dict, s: Dict, sig: str, store_tracks: bool) -> None:
        name = a["name"] or a["id"]
        # Own discography + releases they appear on, minus compilations: the same rule
        # app.artist.tools uses for "total Spotify streams".
        listed = self.sp.artist_releases(a["id"], include_appears_on=True)
        results, failed = self._fetch_releases(listed)
        if failed:
            raise SpotifyError("Không đọc được %d/%d phát hành của %s — giữ số cũ, sẽ thử lại"
                               % (len(failed), len(listed), name))
        # Spotify lists a slightly different catalogue in each country (the cloud runner is
        # abroad), so keep counting every release ever seen for this artist: totals then never
        # jump just because the request came from somewhere else.
        listed_ids = {r["id"] for r in listed}
        remembered = [r for r in self.db.known_releases(a["id"]) if r["id"] not in listed_ids]
        extra, missed = self._fetch_releases(remembered)
        ts = now()
        self.db.save_releases(a["id"], listed, ts, loaded=[rel["id"] for rel, _ in extra],
                              missed=[r["id"] for r in missed])
        results = [(rel, tracks) for rel, tracks in results + extra
                   if not (rel.get("appears_on") and (rel.get("type") or "").upper() == "COMPILATION")]
        known = self.db.artist_track_ids(a["id"]) if store_tracks else ()
        recs, totals = build_catalog(a["id"], results, known)
        old = a["total"]
        rise = old and totals["total"] > old * (1 + SCAN_RISE) and totals["total"] - old > SCAN_RISE_MIN
        if old and (totals["total"] < old * 0.99 or rise) and a["scan_state"] != "suspect":
            # A count far from the last one (e.g. read while Spotify was updating): keep the old numbers, no
            # alerts, and count again at the next run — only a second count confirms it.
            self.db.update_artist(a["id"], scan_state="suspect", last_error="Tổng stream %s bất thường (%s → %s) — sẽ "
                                  "đếm lại ở lần sau cho chắc" % ("tăng" if rise else "giảm", fmt_num(old),
                                                                   fmt_num(totals["total"])))
            return
        ent = "a:" + a["id"]
        prev_t, ch_t = self.db.record(ent, "total", totals["total"], ts)
        prev_l, ch_l = self.db.record(ent, "lead", totals["lead"], ts)
        fields = dict(total=totals["total"], lead=totals["lead"], solo=totals["solo"], feature=totals["feature"],
                      track_count=totals["tracks"], release_count=len(results), signature=sig,
                      last_scan_at=ts, scan_state=None, last_error=None)
        if ch_t or ch_l:
            fields["last_change_at"] = ts
        self.db.update_artist(a["id"], **fields)
        if store_tracks:
            self._store_tracks(a, recs, s, ts)
        is_main = a["id"] == s["main_artist_id"]
        if s["compare_basis"] == "lead":
            prev, changed, new = prev_l, ch_l, totals["lead"]
        else:
            prev, changed, new = prev_t, ch_t, totals["total"]
        if changed and prev is not None and (is_main or s.get("rival_milestones")):
            self._artist_milestones(a["id"], name, prev, new, s, is_main)

    def _artist_milestones(self, aid: str, name: str, prev: int, new: int, s: Dict, is_main: bool) -> None:
        crossed = crossed_milestones(prev, new, int(s["milestone_step"]))
        if crossed:
            m = crossed[-1]
            self.notifier.alert(
                "milestone", "success", "🎉 %s chạm mốc %s stream" % (name, fmt_num(m)),
                "Tổng stream Spotify hiện tại: %s (lúc %s)" % (fmt_num(new), fmt_time()),
                dedupe="ms:a:%s:%d" % (aid, m), artist_id=aid, value=m)
        target = int(s["target"])
        if is_main and prev < target <= new:
            self.notifier.alert(
                "target", "success", "👑 %s CHẠM MỐC %s STREAM SPOTIFY!" % (name.upper(), fmt_num(target)),
                "Con số chính xác: %s — lúc %s" % (fmt_num(new), fmt_time()),
                dedupe="target:a:%s:%d" % (aid, target), artist_id=aid, value=target)

    def _store_tracks(self, a: Dict, recs: List[Dict], s: Dict, ts: int) -> None:
        is_main = a["id"] == s["main_artist_id"]
        had_tracks = bool(self.db.artist_track_ids(a["id"]))
        up = dict(s.get("upcoming") or {})
        up_title = norm_title(up.get("title"))
        # Only fresh releases are news: an old song can also show up for the first time when
        # Spotify lists it in another country.
        fresh = (date.today() - timedelta(days=30)).isoformat()
        for r in recs:
            existing = self.db.track(r["id"])
            self.db.upsert_track(
                r["id"], name=r["name"], artists=r["artists"], album_id=r["album_id"], album_name=r["album_name"],
                album_type=r["album_type"], release_date=r["release_date"], cover=r["cover"],
                duration_ms=r["duration_ms"], aliases=r["aliases"], playcount=r["playcount"], last_checked_at=ts)
            self.db.link_track(a["id"], r["id"], r["role"])
            prev, changed = self.db.record("t:" + r["id"], "plays", r["playcount"], ts)
            if changed:
                self.db.upsert_track(r["id"], last_change_at=ts)
            if not is_main:
                continue
            if existing is None and had_tracks and (r["release_date"] or "") >= fresh:
                self.notifier.alert("new_song", "info", "🎵 Bài mới của %s: %s" % (a["name"], r["name"]),
                                    "Đã tự động thêm vào danh sách theo dõi (%s)" % fmt_time(),
                                    dedupe="new:t:%s" % r["id"], artist_id=a["id"], track_id=r["id"])
            if up_title and not up.get("track_id") and in_campaign(up, ts) and norm_title(r["name"]).startswith(up_title):
                up["track_id"] = r["id"]
                self.db.set_setting("upcoming", up)
                self.db.upsert_track(r["id"], pinned=1)
                self.notifier.alert("release", "success", "🚗 %s đã lên Spotify!" % r["name"],
                                    "Bắt đầu đếm stream từng phút từ %s" % fmt_time(),
                                    dedupe="release:%s" % r["id"], artist_id=a["id"], track_id=r["id"])
            if changed and prev is not None:
                pinned = bool(existing and existing["pinned"])
                self._song_milestones(r["id"], r["name"], prev, r["playcount"], s, pinned, r["release_date"])
        self.db.deactivate_missing(a["id"], [r["id"] for r in recs])

    def _song_milestones(self, tid: str, name: str, prev: int, new: int, s: Dict, pinned: bool,
                         release_date: Optional[str]) -> None:
        age = self._release_age(s, "track_id", tid)
        if age is not None:  # the new song in its first 15 days: the same marks as the New Songs tab
            crossed = [m for m in NEW_SONG_SP_MARKS if prev < m <= new]
        else:
            recent = bool(release_date) and release_date >= (date.today() - timedelta(days=120)).isoformat()
            small = new < int(s["song_milestone_step"])
            step = int(s["new_song_step"]) if small and (pinned or recent) else int(s["song_milestone_step"])
            crossed = crossed_milestones(prev, new, step)
        if crossed:
            m = crossed[-1]
            since = " — %s sau khi ra mắt" % fmt_span(age) if age is not None else ""
            self.notifier.alert("song_milestone", "success", "🎶 %s chạm %s stream" % (name, fmt_num(m)),
                                "Hiện tại: %s stream (lúc %s)%s" % (fmt_num(new), fmt_time(), since),
                                dedupe="ms:t:%s:%d" % (tid, m), track_id=tid, value=m)

    @staticmethod
    def _release_age(s: Dict, key: str, ref: str) -> Optional[int]:
        """Seconds since the release when ``ref`` is the new song's track / MV (``key``: "track_id" or "yt_id")
        and its 15-day campaign is still on; otherwise None."""
        up = s.get("upcoming") or {}
        rel = release_ts(up)
        if not ref or up.get(key) != ref or rel is None:
            return None
        age = now() - rel
        return age if 0 <= age <= NEW_SONG_DAYS * 86400 else None

    def _check_pinned(self, s: Dict, cycle_start: int) -> None:
        for t in self.db.pinned_tracks():
            if (t["last_checked_at"] or 0) >= cycle_start:
                continue
            try:
                info = self.sp.track(t["id"])
            except SpotifyError as e:
                self.db.upsert_track(t["id"], last_checked_at=now())
                self.status["last_error"] = str(e)
                continue
            ts = now()
            alb = info["album"]
            self.db.upsert_track(t["id"], name=info["name"], artists=info["artists"], album_id=alb["id"],
                                 album_name=alb["name"], album_type=alb["type"], release_date=alb["date"],
                                 cover=alb["cover"], duration_ms=info["duration_ms"], playcount=info["playcount"],
                                 last_checked_at=ts)
            prev, changed = self.db.record("t:" + t["id"], "plays", info["playcount"], ts)
            if changed:
                self.db.upsert_track(t["id"], last_change_at=ts)
                if prev is not None:
                    self._song_milestones(t["id"], info["name"], prev, info["playcount"], s, True, alb["date"])

    # ---------------------------------------------------------------- youtube
    def _check_youtube(self, s: Dict, force: bool) -> None:
        """The main artist's YouTube channel: subscribers, total views without Shorts and every music
        video (exact views, likes and comments, every run). Other long videos only add to the total,
        so they are re-read with the whole channel every 3 hours."""
        conf = s.get("youtube") or {}
        ch_id = conf.get("channel")
        if self.yt is None or not ch_id:
            return
        self._status(progress=None, message="Đang cập nhật YouTube…")
        ts = now()
        state = dict(self.db.get_setting("yt_state", {}) or {})
        info = self.yt.channel(ch_id)
        ent = "yc:" + ch_id
        prev_subs, subs_changed = self.db.record(ent, "subs", info["subs"], ts)
        self.db.record_bucketed(ent, "views_all", info["views"], ts, 3600)
        full = (force or ts - (state.get("full_at") or 0) >= YT_FULL_SECONDS
                or info["videos"] != state.get("video_count"))
        listed = self.yt.uploads(ch_id, "videos", max_pages=None if full else 1)
        if full:
            listed += self.yt.uploads(ch_id, "live")

        main_id = s["main_artist_id"]
        names = [t["name"] for t in self.db.tracks_of(main_id)]
        songs = song_keys(names)
        up = dict(s.get("upcoming") or {})
        keep_case = names + ([up["title"]] if up.get("title") else [])
        hide = {v for v in (video_id(x) for x in conf.get("hide") or []) if v}
        add = [v for v in (video_id(x) for x in conf.get("add") or []) if v]
        if up.get("yt_fixed") and up.get("yt_id") and up["yt_id"] not in add:
            add.append(up["yt_id"])  # the new song's video, set in the config: tracked even off the channel
        had_videos = bool(self.db.yt_videos())
        fresh = set()
        for v in listed:
            kind = None if v["id"] in hide else classify(v["title"], v["duration_s"], songs)
            if v["id"] in add:
                kind = kind or "mv"
            if self.db.upsert_yt_video(
                    v["id"], channel_id=ch_id, title=v["title"], song=song_name(v["title"], songs, keep_case),
                    kind=kind, tab=v["tab"], duration_s=v["duration_s"], thumb=v["thumb"], active=1,
                    upcoming=0 if v["duration_s"] else 1, last_listed_at=ts):
                fresh.add(v["id"])
        listed_ids = {v["id"] for v in listed}
        for vid in add:
            row = self.db.yt_video(vid)
            if vid not in listed_ids and not (row and row["tab"] in ("videos", "live")):
                self.db.upsert_yt_video(vid, tab="manual", kind=(row or {}).get("kind") or "mv", active=1)
        self.db.x("UPDATE yt_videos SET active=0 WHERE tab='manual' AND id NOT IN (%s)"
                  % ",".join("?" * len(add) or "''"), add)
        for vid in hide:
            if self.db.yt_video(vid):
                self.db.upsert_yt_video(vid, kind=None, pinned=0)
        if full:  # gone from the channel (deleted or private): stop counting it
            self.db.x("UPDATE yt_videos SET active=0 WHERE tab IN ('videos', 'live') "
                      "AND (last_listed_at IS NULL OR last_listed_at<?)", (ts,))

        rows = [r for r in self.db.yt_videos() if r["active"]]
        due = [r for r in rows if r["kind"] or full or ts - (r["last_checked_at"] or 0) >= YT_FULL_SECONDS]
        self._status(message="Đang đọc lượt xem %d video YouTube…" % len(due))
        with ThreadPoolExecutor(max_workers=4) as ex:
            results = list(ex.map(self._yt_fetch, [r["id"] for r in due]))
        exact: Dict[str, Dict] = {}
        if self.yt.api_key:
            try:
                exact = self.yt.api_stats([r["id"] for r in due if r["kind"]])
            except YouTubeError as e:  # numbers from the watch pages are used instead
                print("youtube: %s" % e, flush=True)
            if full or not self.db.get_setting("yt_posted"):
                try:
                    self.db.set_setting("yt_posted", self.yt.posted(ch_id))  # for the number of posts in Wrapped
                except (YouTubeError, ValueError) as e:  # the last list stays
                    print("youtube: %s" % e, flush=True)
        failed = 0
        for r, res in zip(due, results):
            api = exact.get(r["id"]) or {}
            if res.get("error") and api.get("views") is not None:  # watch page failed: official numbers
                upcoming = bool(api.get("upcoming"))  # a scheduled premiere: no views yet, whatever the API says
                res = {"id": r["id"], "available": True, "title": r["title"], "channel_id": r["channel_id"],
                       "published": r["published"], "views": None if upcoming else api["views"],
                       "likes": api.get("likes"), "comments": api.get("comments"),
                       "comments_exact": api.get("comments") is not None, "live": bool(api.get("live")),
                       "upcoming": upcoming, "source": "api"}
            if res.get("error"):
                failed += 1
                continue
            if not res["available"]:
                self.db.upsert_yt_video(r["id"], last_checked_at=ts, active=0 if r["tab"] == "manual" else 1)
                continue
            self._yt_store(dict(r), res, api, s, ts, up, songs, keep_case,
                           fresh=r["id"] in fresh and had_videos)
        if due and failed > len(due) // 2:
            raise YouTubeError("Không đọc được %d/%d video YouTube — giữ số cũ, sẽ thử lại" % (failed, len(due)))

        counted = [r for r in self.db.yt_videos() if r["active"] and r["tab"] in ("videos", "live")]
        total = sum(r["views"] or 0 for r in counted) if counted else None
        prev_total, _ = self.db.record_bucketed(ent, "views", total, ts, 3600)
        name = self.db.artist(main_id)["name"] if self.db.artist(main_id) else info["title"]
        crossed = crossed_milestones(prev_total, total, int(s["yt_total_step"]))
        if crossed:
            self.notifier.alert(
                "yt_total", "success", "📺 Tổng view YouTube của %s vượt %s" % (name, fmt_num(crossed[-1])),
                "Không tính Shorts: %s view (lúc %s)" % (fmt_num(total), fmt_time()),
                dedupe="yt:total:%d" % crossed[-1], artist_id=main_id, value=crossed[-1])
        if subs_changed:
            crossed = crossed_milestones(prev_subs, info["subs"], int(s["yt_subs_step"]))
            if crossed:
                self.notifier.alert(
                    "yt_subs", "success", "🔔 Kênh YouTube %s đạt %s subscribers" % (name, fmt_num(crossed[-1])),
                    "YouTube đang hiển thị %s subscribers (lúc %s)" % (fmt_short(info["subs"]), fmt_time()),
                    dedupe="yt:subs:%d" % crossed[-1], artist_id=main_id, value=crossed[-1])
        state.update(checked_at=ts, video_count=info["videos"], channel=info)
        if full:
            state["full_at"] = ts
        self.db.set_setting("yt_state", state)
        self.db.set_setting("yt_error", None)

    def _yt_fetch(self, vid: str) -> Dict:
        try:
            return self.yt.video(vid)
        except YouTubeError as e:
            return {"id": vid, "error": str(e)}

    @staticmethod
    def _yt_bucket(row: Dict) -> int:
        """History resolution: every check for new or pinned videos, hourly for a month, then every 3 hours."""
        try:
            age = (date.today() - date.fromisoformat(row["published"])).days if row.get("published") else 0
        except ValueError:
            age = 0
        if row.get("pinned") or age <= 3:
            return 600
        return 3600 if age <= 30 else 3 * 3600

    def _yt_store(self, row: Dict, res: Dict, api: Dict, s: Dict, ts: int, up: Dict, songs, keep_case,
                  fresh: bool) -> None:
        vid = row["id"]
        comments, exact = res["comments"], res["comments_exact"]
        if api.get("comments") is not None and not exact:
            comments, exact = api["comments"], True  # "1,2 Mio." on the page: exact number from the Data API
        fields = dict(views=None if res["upcoming"] else res["views"] if res["views"] is not None else row["views"],
                      likes=res["likes"] if res["likes"] is not None else row["likes"],
                      comments=comments if comments is not None else row["comments"],
                      comments_exact=1 if exact or comments is None else 0,
                      published=res["published"] or row["published"], upcoming=1 if res["upcoming"] else 0,
                      last_checked_at=ts)
        if api.get("published_at") and not res["upcoming"]:
            fields["published_at"] = api["published_at"]
        if row["tab"] == "manual":
            fields.update(title=res["title"], channel_id=res["channel_id"],
                          song=song_name(res["title"], songs, keep_case))
        row.update(fields)
        main_id = s["main_artist_id"]
        up_title = norm_title(up.get("title"))
        campaign = in_campaign(up, ts)
        fixed = up.get("yt_id") if up.get("yt_fixed") else None  # the video set in the config
        ours = vid == fixed if fixed else bool(row["kind"] and up_title and norm_title(row["song"]).startswith(up_title))
        if ours and campaign:
            if not row["pinned"]:
                row["pinned"] = fields["pinned"] = 1
            if up.get("yt_id") != vid:
                up["yt_id"] = vid
                self.db.set_setting("upcoming", up)
            rel = release_ts(up)
            # Numbers from the official API alone (the watch page failed) never announce a release early.
            if res["views"] is not None and not res["upcoming"] and (res.get("source") != "api" or ts >= (rel or 0)):
                self.notifier.alert("yt_release", "success", "🚗 %s đã lên YouTube!" % row["song"],
                                    "Bắt đầu đếm view từ %s%s" % (fmt_time(), " — mỗi phút trong 6 giờ đầu"
                                                                  if watching(up, ts) else ""),
                                    dedupe="yt:release:%s" % vid, artist_id=main_id)
        if campaign and up.get("yt_id") == vid and "watching" in res:  # read from the watch page itself
            self._premiere_sample(vid, res, ts, s)
        if row["kind"]:
            bucket = 60 if up.get("yt_id") == vid and watching(up, ts) else self._yt_bucket(row)
            prev, changed = self.db.record_bucketed("y:" + vid, "views", fields["views"], ts, bucket)
            self.db.record_bucketed("y:" + vid, "likes", fields["likes"], ts, bucket)
            self.db.record_bucketed("y:" + vid, "comments", fields["comments"], ts, bucket)
            if changed:
                fields["last_change_at"] = ts
                if prev is not None:
                    self._yt_milestones(row, prev, fields["views"], s)
            recent = bool(row["published"]) and row["published"] >= (date.today() - timedelta(days=30)).isoformat()
            if fresh and recent and not res["upcoming"]:
                self.notifier.alert("yt_new", "info", "🎬 MV mới trên YouTube: %s" % row["song"],
                                    "Đã tự động thêm vào tab YouTube (%s)" % fmt_time(),
                                    dedupe="yt:new:%s" % vid, artist_id=main_id)
        self.db.upsert_yt_video(vid, **fields)

    def _yt_milestones(self, row: Dict, prev: int, new: int, s: Dict) -> None:
        age = self._release_age(s, "yt_id", row["id"])
        if age is not None:  # the new MV in its first 15 days: 1M, 5M, 10M, 15M… like the New Songs tab
            crossed = [m for m in NEW_SONG_YT_MARKS if prev < m <= new]
        else:
            crossed = crossed_milestones(prev, new, yt_step(s, new, row["pinned"], row["published"]))
        if crossed:
            m = crossed[-1]
            # The new release: also say how long it took (e.g. 1.000.000 views 41 minutes after the premiere).
            since = " — %s sau khi ra mắt" % fmt_span(age) if age is not None else ""
            self.notifier.alert("yt_milestone", "success", "🎬 %s chạm %s view YouTube" % (row["song"], fmt_num(m)),
                                "Hiện tại: %s view (lúc %s)%s" % (fmt_num(new), fmt_time(), since),
                                dedupe="yt:v:%s:%d" % (row["id"], m), artist_id=s["main_artist_id"], value=m)

    def _premiere_sample(self, vid: str, res: Dict, ts: int, s: Dict) -> Dict:
        """One look at the new MV's page, kept in the premiere record (setting ``premiere``): people waiting
        before it starts, people watching at the same time while it runs (with the peak), and once the
        premiere is over whether it was caught ("over"), missed ("missed") or never was one ("none")."""
        rec = dict(self.db.get_setting("premiere", {}) or {})
        rel = release_ts(s.get("upcoming"))
        # New video, or — before the release — its waiting room once taken for a running premiere: start over.
        if rec.get("vid") != vid or (res.get("upcoming") and rec.get("status") == "live" and (rel is None or ts < rel)):
            rec = {"vid": vid}
        old = rec.get("status")
        if old in PREMIERE_DONE or not res.get("available", True):
            return rec
        if res.get("upcoming") and old == "live":
            return rec  # a stray "waiting" from YouTube once the premiere runs: keep the running record
        if res.get("live") and res.get("watching") is not None:
            n = int(res["watching"])
            rec.update(status="live", now=n, now_at=ts, live_to=ts, count=int(rec.get("count") or 0) + 1)
            rec.setdefault("live_from", ts)
            if n > int(rec.get("peak") or -1):
                rec.update(peak=n, peak_at=ts)
            self.db.record_bucketed("y:" + vid, "watching", n, ts, PREMIERE_EVERY)
        elif res.get("upcoming"):
            rec["status"] = "scheduled"
            if res.get("waiting") is not None:
                rec.update(waiting=int(res["waiting"]), waiting_at=ts)
                self.db.record_bucketed("y:" + vid, "waiting", int(res["waiting"]), ts, 60)
        elif res.get("views") is not None and (old == "live" or (rel is not None and ts >= rel)):
            was = rec.get("live_from") or old == "scheduled" or res.get("premiere")
            rec.update(status="over" if rec.get("live_from") else "missed" if was else "none", ended_at=ts)
            if rec["status"] == "over" and rec.get("peak") is not None:
                up = s.get("upcoming") or {}
                self.notifier.alert(
                    "yt_premiere", "success", "🎬 %s: peak %s người xem cùng lúc khi công chiếu"
                    % (up.get("title") or "MV mới", fmt_num(rec["peak"])),
                    "Lúc %s (app đếm mỗi %d giây trong lúc công chiếu)" % (fmt_time(rec["peak_at"]), PREMIERE_EVERY),
                    dedupe="yt:premiere:%s" % vid, artist_id=s["main_artist_id"], value=rec["peak"])
        else:
            return rec
        rec["checked_at"] = ts
        self.db.set_setting("premiere", rec)
        return rec

    # -------------------------------------------------------------- the pool
    def _check_pool(self, s: Dict, force: bool) -> None:
        t0 = time.time()
        pool = [a for a in self.db.artists() if a["role"] == "pool" and a["in_pool"]]
        max_age = int(s.get("pool_refresh_hours") or 24) * 3600
        # Never-counted artists first (biggest catalogues first), then hourly overview checks.
        due = [a for a in pool if force or a["total"] is None
               or now() - (a["last_checked_at"] or 0) >= POOL_CHECK_SECONDS]
        due.sort(key=lambda a: (a["total"] is not None, -(a["top10_sum"] or 0)))
        for i, a in enumerate(due, 1):
            if time.time() - t0 > POOL_BUDGET_SECONDS:
                break
            self._status(progress="Top Vpop %d/%d" % (i, len(due)),
                         message="Đang cập nhật bảng Top Vpop: %s" % (a["name"] or a["id"]))
            try:
                ov, sig, needs = self.check_artist(a, False, max_age)
                if needs:
                    self.scan_artist(self.db.artist(a["id"]), s, sig, store_tracks=False)
            except SpotifyError as e:
                self.db.update_artist(a["id"], last_error=str(e), last_checked_at=now())

    # ------------------------------------------------------- ML history (MMV)
    def _check_mmv(self, s: Dict) -> None:
        """Backfill ~28 days of monthly listeners for main + rivals, once a day each."""
        fetched = dict(self.db.get_setting("mmv_fetched", {}) or {})
        people = [a for a in self.db.artists() if a["role"] in ("main", "rival")]
        due = [a for a in people if now() - int(fetched.get(a["id"], 0)) >= 24 * 3600][:12]
        for i, a in enumerate(due):
            if i:
                time.sleep(2)
            self._status(message="Đang lấy lịch sử monthly listeners: %s" % (a["name"] or a["id"]))
            try:
                hist = mmv.fetch_history(a["id"])
            except Exception as e:  # optional source: never break tracking
                self.status["last_error"] = "MusicMetricsVault: %s" % e
                fetched[a["id"]] = now() - 20 * 3600  # retry in ~4h
                continue
            self.db.backfill("a:" + a["id"], "ml", hist["ml"])
            self.db.backfill("a:" + a["id"], "followers", hist["followers"])
            fetched[a["id"]] = now()
        if due:
            self.db.set_setting("mmv_fetched", fetched)

    # --------------------------------------------------------------- viberate
    def _check_viberate(self, s: Dict, force: bool) -> None:
        ts_last, _ = self.db.latest_viberate()
        hours = int(s.get("viberate_refresh_hours") or 6)
        if not force and ts_last and now() - ts_last < hours * 3600:
            return
        self._status(message="Đang lấy bảng xếp hạng Viberate…")
        try:
            chart = viberate.fetch_chart(10)
        except Exception as e:  # never let Viberate break Spotify tracking
            self.status["last_error"] = "Viberate: %s" % e
            return
        ts = now()
        known = {a["name"]: a["id"] for a in self.db.artists() if a["name"]}
        for r in chart["rows"]:
            r["spotify_id"] = viberate.guess_spotify_id(r["name"], known)
            self.db.record("v:%s" % r["slug"], "viberate", r["popularity"], ts)
        self.db.save_viberate(ts, chart["rows"])
        self.db.set_setting("viberate_updated_at", chart.get("updated_at"))

    def _check_viberate_sea(self, s: Dict, force: bool) -> None:
        previous = self.db.get_setting("viberate_sea", {})
        ts = now()
        interval = int(s.get("viberate_refresh_hours") or 6) * 3600
        def enrich(rows):
            for row in rows:
                time.sleep(1)
                row.update(viberate.sea_spotify_stats(row))

        if not force and ts - previous.get("checked_at", 0) < interval:
            # One-time enrichment of the already-published regional snapshot.
            if previous.get("rows") and not previous.get("spotify_metrics_ready"):
                enrich(previous["rows"])
                previous["spotify_metrics_ready"] = True
                self.db.set_setting("viberate_sea", previous)
            return
        vn_ts, vn_rows = self.db.latest_viberate()
        charts = {}
        if vn_ts and ts - vn_ts < interval and len(vn_rows) == 10:
            charts["vietnam"] = {"rows": vn_rows, "url": viberate.CHART_URL}
        for country in viberate.SEA:
            if country == "vietnam":
                continue
            time.sleep(1)
            try:
                charts[country] = viberate.country_chart(country)
            except Exception:
                continue
        result = viberate.sea_chart(charts, previous)
        # Do not replace a better snapshot if some sources temporarily fail.
        if len(result["rows"]) == 10 and len(charts) >= max(2, len(previous.get("sources", []))):
            enrich(result["rows"])
            previous = dict(result, fetched_at=now(), spotify_metrics_ready=True)
        previous.update(checked_at=ts, unavailable=result["missing"])
        self.db.set_setting("viberate_sea", previous)

    # ------------------------------------------------------- peak 24h stream
    def _check_peaks(self, force: bool) -> None:
        """Peak 24h stream: the most streams each Vpop song ever got in Vietnam in one day (Spotify's daily
        Top 200, via kworb), with the day it happened."""
        state = self.db.get_setting("vn_peaks", {}) or {}
        if not force and now() - int(state.get("checked_at") or 0) < PEAKS_SECONDS:
            return
        self._status(message="Đang lấy kỷ lục stream 1 ngày tại Việt Nam…")
        try:
            chart_to, rows = kworb.fetch_totals()
        except Exception as e:  # optional source: never break tracking
            self.status["last_error"] = "kworb: %s" % e
            self.db.set_setting("vn_peaks", dict(state, checked_at=now() - PEAKS_SECONDS + 1800))  # retry in 30 min
            return
        # Vpop = the song's lead artist is tracked here or is most listened to in a Vietnamese city.
        vpop = {a["id"] for a in self.db.artists() if a["in_pool"] or a["role"] in ("main", "rival")}
        country = dict(self.db.get_setting("artist_country", {}) or {})
        picked = []
        for r in sorted(rows, key=lambda r: -r["peak"]):
            lead = r["artists"][0]["id"] if r["artists"] else None
            if lead and lead not in vpop and lead not in country:
                try:
                    cities = self.sp.artist_overview(lead)["top_cities"]
                except SpotifyError:
                    continue
                country[lead] = cities[0]["country"] if cities else None
            if lead and (lead in vpop or country.get(lead) == "VN"):
                picked.append(r)
                if len(picked) >= PEAKS_KEEP:
                    break
        self.db.set_setting("artist_country", country)
        before = {r["track_id"]: r for r in state.get("rows") or []}
        out = []
        for r in picked:
            old = before.get(r["track_id"]) or {}
            row = dict(r, date=old.get("date") if old.get("peak") == r["peak"] else None,
                       **{k: old.get(k) for k in ("cover", "release", "artist_names")})
            if not row["date"]:
                row["date"] = self._peak_day(r)
            if not row["cover"]:
                try:
                    t = self.sp.track(r["track_id"])
                    row.update(cover=t["album"]["cover"], release=t["album"]["date"],
                               artist_names=", ".join(a["name"] for a in t["artists"]))
                except SpotifyError:
                    pass
            out.append(row)
        self.db.set_setting("vn_peaks", {"checked_at": now(), "chart_to": chart_to, "rows": out})

    @staticmethod
    def _peak_day(r: Dict) -> Optional[str]:
        """Day of a song's Peak 24h: from Spotify Charts for records set before tracking began, otherwise the
        day in kworb's last ~30 days with exactly that many streams."""
        known = VN_PEAK_DATES.get(r["track_id"])
        if known and known[1] == r["peak"]:
            return known[0]
        try:
            return next((day for day, streams in reversed(kworb.fetch_track_daily(r["track_id"]))
                         if streams == r["peak"]), None)
        except Exception:
            return None

    # ------------------------------------------------- daily Spotify Vietnam ranks
    def _check_vn_chart(self, main_id: str, force: bool) -> None:
        """Every song of the main artist on Spotify's daily Vietnam Top 200 (via kworb), kept day by day:
        ``days[track][date] = [rank, streams]``. A song seen for the first time also gets the ~30 days its own
        kworb page still lists."""
        state = self.db.get_setting("vn_chart", {}) or {}
        if state.get("artist_id") != main_id:
            state = {"artist_id": main_id}
        if not force and now() < int(state.get("next_at") or 0):
            return
        self._status(message="Đang lấy BXH Spotify Việt Nam hằng ngày…")
        try:
            chart = kworb.fetch_chart(main_id)
        except Exception as e:  # optional source: the last ranks stay, with their date
            self.status["last_error"] = "kworb: %s" % e
            self.db.set_setting("vn_chart", dict(state, error=str(e)[:200], next_at=now() + 1800))
            return
        if (state.get("date") or "") > chart["date"]:  # an older copy of the page: keep the newer ranks
            self.db.set_setting("vn_chart", dict(state, error=None, next_at=now() + PEAKS_SECONDS))
            return
        tracks, by_title = self.db.tracks_of(main_id), {}
        ids = {i: t["id"] for t in tracks for i in json.loads(t["aliases"] or "[]")}  # other releases of the same song
        ids.update((t["id"], t["id"]) for t in tracks)
        for t in tracks:
            cur = by_title.get(norm_title(t["name"]))
            if cur is None or (t["playcount"] or 0) > (cur["playcount"] or 0):
                by_title[norm_title(t["name"])] = t
        days, filled = dict(state.get("days") or {}), set(state.get("filled") or [])
        for r in chart["songs"]:
            r["kworb_id"] = r["track_id"]
            r["track_id"] = ids.get(r["track_id"]) or (by_title.get(norm_title(r["title"])) or {"id": r["track_id"]})["id"]
            mine = days[r["track_id"]] = dict(days.get(r["track_id"]) or {})
            if r["track_id"] not in filled:
                try:
                    time.sleep(APPLE_PAUSE)
                    for day, pos, streams in kworb.fetch_track_countries(r["kworb_id"])["vn_days"]:
                        mine.setdefault(day, [pos, streams])
                    filled.add(r["track_id"])
                except Exception:
                    pass  # asked again at the next check
            mine[chart["date"]] = [r["pos"], r["streams"]]
        self.db.set_setting("vn_chart", dict(chart, artist_id=main_id, checked_at=now(), error=None, days=days,
                                             filled=sorted(filled), next_at=now() + PEAKS_SECONDS))

    # -------------------------------------------------------------- new release
    def _check_new_song(self, force: bool, only: Optional[Tuple[str, ...]] = None) -> bool:
        """New Songs tab: where the new release trends on YouTube and charts on Spotify (kworb, updated
        a few times a day), while the tab follows it — in its first 24 hours kworb's trending ranks and 24-hour
        chart every 5 minutes. ``only``: just these checks. Returns whether any number changed."""
        up = self.settings().get("upcoming") or {}
        rel = release_ts(up)
        if only is None and rel is not None and now() > rel + NEW_SONG_DAYS * 86400:
            self._end_campaign(up, rel)
            recap.keep(self.db, up, rel)
        if only is None:
            recap.settle(self.db, kworb.fetch_track_countries)
        if only is None and rel is not None and now() < rel - WATCH_LEAD:
            self._undo_early_release(up)
        if rel is None or not rel <= now() <= rel + NEW_SONG_DAYS * 86400:
            return False
        fast = first_day(up)
        data = dict(self.db.get_setting("new_song_data", {}) or {})
        jobs = (("yt_trending", up.get("yt_id"), KWORB_FAST_EVERY if fast else 3600, kworb.fetch_video_trending),
                ("yt_stats", up.get("yt_id"), 3 * 3600, kworb.fetch_video_stats),
                ("yt_world", up.get("yt_id"), KWORB_FAST_EVERY if fast else 3600, kworb.fetch_world_trending),
                ("yt_daily", up.get("yt_id"), KWORB_FAST_EVERY if fast else 3 * 3600, kworb.fetch_daily_chart),
                ("sp_charts", up.get("track_id"), 3 * 3600, kworb.fetch_track_countries),
                ("am_charts", up.get("title"), APPLE_SECONDS, self._apple_new_song))
        changed = False
        for key, ref, every, fetch in jobs:
            if only and key not in only:
                continue
            old = data.get(key) or {}
            # 30 seconds of slack: a check every 5 minutes never slips to the next turn by a few seconds
            if not ref or (not force and old.get("ref") == ref
                           and now() - int(old.get("checked_at") or 0) < every - 30):
                continue
            try:
                new = fetch(ref)
                if key in ("yt_daily", "yt_world"):  # the best place so far on the list, and when it was reached
                    prev = (old.get("data") or {}) if old.get("ref") == ref else {}
                    if new.get("pos") and (not prev.get("best") or new["pos"] < prev["best"]):
                        new.update(best=new["pos"], best_at=new.get("at") or now())
                    else:
                        new.update(best=prev.get("best"), best_at=prev.get("best_at"))
                if key == "yt_world":  # the most countries it trended in at the same time
                    prev = (old.get("data") or {}) if old.get("ref") == ref else {}
                    new["most"] = max(new.get("countries") or 0, prev.get("most") or prev.get("countries") or 0) or None
                if key == "yt_trending":  # the best place so far in each country, for the recap (tracker/recap.py)
                    prev = ((old.get("data") or {}) if old.get("ref") == ref else {}).get("best") or {}
                    new["best"] = {k: dict(prev.get(k) or {}) for k in ("overall", "music")}
                    for k, best in new["best"].items():
                        for r in new[k]:
                            best[r["code"]] = min(r["pos"], best.get(r["code"]) or r["pos"])
                if key == "am_charts":
                    prev = old.get("data") if old.get("ref") == ref else None
                    new["countries"] = self._apple_best(new["countries"], prev)
                    new["vn_days"] = self._apple_vn_days(new["countries"], prev)
                new = json.loads(json.dumps(new))  # as stored: compared exactly with the last check
                if new != old.get("data"):
                    changed = True
                    self.kworb_news = self.kworb_news or key in KWORB_FAST
                data[key] = {"ref": ref, "checked_at": now(), "data": new}
            except Exception as e:  # optional source: never break tracking
                self.status["last_error"] = "kworb: %s" % e
        if data != (self.db.get_setting("new_song_data", {}) or {}):
            self.db.set_setting("new_song_data", data)
        return changed

    def watch_kworb(self, until: float, publish: Optional[Callable[[], bool]] = None) -> int:
        """In the release's first 24 hours, after its first 6 (minute by minute, see watch_release): kworb's
        trending ranks and 24-hour chart every 5 minutes until ``until`` (time the update run would otherwise spend
        idle); ``publish`` the website as soon as they change. Returns the number of checks."""
        checks = 0
        while True:
            up = self.settings().get("upcoming") or {}
            if not up.get("yt_id") or not first_day(up):
                break
            checks += self._kworb_now(publish, until)
            at = self._kworb_next()
            if at > until:
                break
            time.sleep(max(0.0, at - time.time()))
        return checks

    def _kworb_next(self) -> float:
        """When kworb is next due: 5 minutes after its last check (done, or tried — kworb down is not asked again
        sooner)."""
        up = self.settings().get("upcoming") or {}
        data = self.db.get_setting("new_song_data", {}) or {}
        last = min(int(d.get("checked_at") or 0) if d.get("ref") == up.get("yt_id") else 0
                   for d in (data.get(k) or {} for k in KWORB_FAST))
        return max(last, self._kworb_at) + KWORB_FAST_EVERY

    def _kworb_now(self, publish: Optional[Callable[[], bool]], until: float, slack: float = 0) -> int:
        """Check kworb if due (``slack`` seconds early at most); when the new song's ranks changed (here or in the
        run's own check before), ``publish`` the website — unless the run publishes it within 3 minutes anyway.
        Returns 1 when kworb was checked."""
        checked = 0
        if time.time() + slack >= self._kworb_next():
            self._kworb_at, checked = time.time(), 1
            try:
                self._check_new_song(False, only=KWORB_FAST)
            except Exception as e:  # kworb can wait; the run goes on
                print("kworb: %s" % e, flush=True)
        if self.kworb_news and publish and until - time.time() > KWORB_PUBLISH_TAIL:
            try:
                if publish():
                    self.kworb_news = False
            except Exception:
                traceback.print_exc()
        return checked

    def _undo_early_release(self, up: Dict) -> None:
        """Before the release, while the new song's video is still a scheduled premiere: no "đã lên YouTube"
        alert and no view counts can exist yet. Any left by a misread waiting room are removed, so the release
        is announced and counted from its real start."""
        vid = up.get("yt_id")
        row = self.db.yt_video(vid) if vid else None
        if not row or not row["upcoming"]:
            return
        self.db.x("DELETE FROM alerts WHERE dedupe IN (?, ?)", ("yt:release:%s" % vid, "yt:new:%s" % vid))
        self.db.x("DELETE FROM series WHERE entity=? AND metric='views'", ("y:" + vid,))
        if row["views"] is not None:
            self.db.upsert_yt_video(vid, views=None, last_change_at=None)

    def _end_campaign(self, up: Dict, rel: int) -> None:
        """15 days after the release the new-song campaign is over: its Spotify track and MV are unpinned
        once and from then on tracked like every other song."""
        if self.db.get_setting("campaign_done") == rel:
            return
        if up.get("track_id") and self.db.track(up["track_id"]):
            self.db.upsert_track(up["track_id"], pinned=0)
        if up.get("yt_id") and self.db.yt_video(up["yt_id"]):
            self.db.upsert_yt_video(up["yt_id"], pinned=0)
        self.db.set_setting("campaign_done", rel)

    # ------------------------------------------------------------ apple music
    def _main_name(self) -> str:
        a = self.db.artist(self.settings()["main_artist_id"])
        return (a and a["name"]) or "Sơn Tùng M-TP"

    @staticmethod
    def _by(artist_text: str, name: str) -> bool:
        return norm_title(name) in norm_title(artist_text)

    def _apple_new_song(self, title: str) -> Dict:
        """Where the new song stands on Apple Music's daily Top Songs chart in a few countries (via kworb)."""
        want, name = norm_title(title), self._main_name()
        rows, checked, updated = [], 0, None
        for cc in APPLE_COUNTRIES:
            try:
                chart = social.fetch_apple_chart(cc)
            except Exception:
                continue
            checked += 1
            if cc == "vn":
                updated = chart["updated"]
            hit = next((r for r in chart["rows"] if self._by(r["artist"], name)
                        and re.match(re.escape(want) + r"(?!\w)", norm_title(r["title"]))), None)
            if hit:
                rows.append({"code": cc, "pos": hit["pos"], "change": hit["change"], "size": len(chart["rows"])})
            time.sleep(APPLE_PAUSE)
        if not checked:
            raise social.SocialError("không đọc được BXH Apple Music")
        return {"countries": rows, "checked": checked, "of": len(APPLE_COUNTRIES), "updated": updated}

    @staticmethod
    def _apple_best(rows: List[Dict], old: Optional[Dict]) -> List[Dict]:
        """Keep each country's best position seen so far, also for countries the song has dropped out of."""
        cur = {r["code"]: dict(r, best=r["pos"]) for r in rows}
        for r in (old or {}).get("countries") or []:
            if r["code"] in cur:
                cur[r["code"]]["best"] = min(cur[r["code"]]["pos"], r.get("best") or r["pos"] or 10 ** 6)
            elif r.get("best"):
                cur[r["code"]] = dict(r, pos=None, change=None)
        return sorted(cur.values(), key=lambda r: (r["code"] != "vn", r["pos"] is None, r["pos"] or 0, r["best"]))

    @staticmethod
    def _apple_vn_days(rows: List[Dict], old: Optional[Dict]) -> Dict[str, Optional[int]]:
        """The new song's place on Apple Music's Vietnam chart each day (Vietnam date it was seen; None = checked,
        not on the chart). The chart changes once a day, so the latest check of a day stands."""
        days = dict((old or {}).get("vn_days") or {})
        vn = next((r for r in rows if r["code"] == "vn" and r.get("pos")), None)
        day = datetime.utcfromtimestamp(now() + 7 * 3600).date().isoformat()
        if vn or days.get(day) is None:
            days[day] = vn["pos"] if vn else None
        return days

    def _apple_vn(self, old: Dict, force: bool) -> Dict:
        """The main artist's songs on Apple Music's daily Top Songs chart for Vietnam (via kworb)."""
        ts = now()
        if not force and ts < int(old.get("next_at") or 0):
            return old
        try:
            chart = social.fetch_apple_chart("vn")
        except Exception as e:  # optional source
            return dict(old, error=str(e)[:200], next_at=ts + 1800)
        name, best = self._main_name(), dict(old.get("best") or {})
        songs = []
        for r in chart["rows"]:
            if self._by(r["artist"], name):
                key = norm_title(r["title"])
                best[key] = min(r["pos"], best.get(key) or r["pos"])
                songs.append(dict(r, best=best[key]))
        return {"checked_at": ts, "next_at": ts + APPLE_SECONDS, "updated": chart["updated"],
                "size": len(chart["rows"]), "songs": songs, "best": best, "error": None}

    # ------------------------------------------------------------------ social
    def _check_social(self, force: bool) -> None:
        """Social tab: the main artist's followers and latest posts on Facebook, Instagram, TikTok, X and Threads,
        and his songs on Apple Music's Vietnam chart. Every source is optional: an error is kept for the page and
        the last numbers stay."""
        handles = self.settings().get("social") or {}
        state = dict(self.db.get_setting("social_state", {}) or {})
        for key in SOCIAL_ORDER:
            handle = str(handles.get(key) or "").strip()
            if not handle:
                state.pop(key, None)
                continue
            old = state.get(key) or {}
            if old.get("handle") != handle:
                old = {}
            rest = old.get("rest") or {}
            if now() < rest.get("until", 0):
                continue
            self._status(message="Đang lấy số liệu %s…" % SOCIAL_NAMES[key])
            try:
                new = getattr(self, "_social_" + key)(handle, dict(old, handle=handle), force)
                new.pop("rest", None)
                listed = new.pop("_posts", None) or new.get("latest") or []  # every post read, not only the five shown
                new["error"] = new.pop("_error", None)
                if new["error"]:
                    new["error_at"] = now()
                self._social_store(key, new)
                if not new.get("posts_error"):
                    posts.keep(self.db, key, listed, int(new.get("posts_at") or 0), new.get("followers"))
            except Exception as e:  # optional source: never break tracking
                new = dict(old, handle=handle, error=str(e)[:200], error_at=now())
                if isinstance(e, social.Blocked):
                    n = rest.get("n", 0)
                    new["rest"] = {"n": n + 1, "until": now() + min(REST_SECONDS * 2 ** n, REST_MAX)}
            state[key] = new
        self._status(message="Đang lấy BXH Apple Music…")
        state["apple"] = self._apple_vn(state.get("apple") or {}, force)
        self.db.set_setting("social_state", state)

    def _social_store(self, key: str, s: Dict) -> None:
        ent, ts = "so:" + key, int(s.get("checked_at") or now())
        if s.get("exact") and s.get("followers") is not None:
            self.db.record_bucketed(ent, "followers", s["followers"], ts, 3600)
        if s.get("posts") is not None:
            self.db.record(ent, "posts", s["posts"], ts)
        if key == "tiktok" and s.get("likes") is not None:
            self.db.record_bucketed(ent, "likes", s["likes"], ts, 3600)

    def _social_facebook(self, handle: str, s: Dict, force: bool) -> Dict:
        ts = now()
        page = social.fetch_facebook(handle)
        s.update(checked_at=ts, name=page["name"], followers=page["followers"], talking=page["talking"], exact=True)
        posts = s.get("latest") or []
        since = ts - int(s.get("posts_at") or 0)
        due, merged = force or not posts or since >= FB_POSTS_SECONDS, False
        if not due and page.get("latest"):
            merged = social.merge_fb_latest(posts, page.get("latest"))  # the newest post's exact numbers, every run
            # The page's newest numbers fit no listed post: most likely a new post — read the list right away.
            due = not merged and since >= FB_NEW_POST_SECONDS
        if due:
            try:
                s.update(latest=social.fetch_facebook_posts(handle, page["name"], page.get("latest")), posts_error=None)
            except Exception as e:
                s["posts_error"] = str(e)[:200]
            s["posts_at"] = ts
        elif merged:
            s["latest"] = posts
        return s

    def _social_instagram(self, handle: str, s: Dict, force: bool) -> Dict:
        ts = now()
        if social.ig_session():
            key = social.ig_session_key()
            # Refused before: left alone for 3 hours — unless the login was replaced since (a new IG_SESSION).
            if ts < int(s.get("retry_at") or 0) and s.get("login_key") == key and not force:
                return s
            try:
                d = social.fetch_instagram(handle)
            except social.SocialError as e:
                # Keep the last exact numbers (the page shows when they were read) and try again later.
                s.update(retry_at=ts + IG_RETRY_SECONDS, login_error=str(e)[:200], login_key=key)
                self.notifier.alert("social_login", "warning", "🔑 Instagram: chưa đọc được số liệu",
                                    "%s. Số liệu Instagram tạm giữ nguyên, app tự thử lại sau 3 giờ. Nếu lỗi kéo "
                                    "dài: mở app Instagram xác nhận đăng nhập, hoặc đăng nhập lại." % e,
                                    dedupe="ig_login:%s" % date.today().isoformat())
                if s.get("exact"):
                    return s
            else:
                s.update(checked_at=ts, name=d["name"], followers=d["followers"], following=d["following"],
                         posts=d["posts"], latest=d["latest"], posts_at=ts, exact=True, followers_text=None,
                         _posts=d.get("recent"), source="login", retry_at=None, login_error=None, login_key=None)
                return s
        if not force and s.get("source") == "embed" and ts - int(s.get("checked_at") or 0) < IG_EMBED_SECONDS:
            return s
        d = social.fetch_instagram_embed(handle)  # exact post count, followers rounded by Instagram
        s.update(checked_at=ts, followers=None, followers_text=d["followers_text"], posts=d["posts"], exact=False,
                 latest=[], source="embed")
        return s

    def _social_tiktok(self, handle: str, s: Dict, force: bool) -> Dict:
        ts = now()
        prof = social.fetch_tiktok(handle)
        # TikTok's servers sometimes answer with an older cached count (a little lower): for 2 hours a lower
        # reading doesn't replace a higher one; a higher reading always does.
        followers, kept = prof["followers"], int(s.get("followers_at") or s.get("checked_at") or 0)
        if followers is not None and (s.get("followers") or 0) > followers and ts - kept < TT_STALE_SECONDS:
            followers = s["followers"]
        else:
            s["followers_at"] = ts
        s.update(checked_at=ts, name=prof["name"], followers=followers, likes=prof["likes"],
                 posts=prof["posts"], exact=followers is not None)
        s["sec_uid"] = prof.get("sec_uid") or s.get("sec_uid")  # tiktok.py reads the videos with it
        return s

    def _social_threads(self, handle: str, s: Dict, force: bool) -> Dict:
        """Threads' public profile page, every run (one request): exact followers and the latest posts."""
        ts = now()
        d = social.fetch_threads(handle)
        s.update(checked_at=ts, name=d["name"] or s.get("name"), followers=d["followers"],
                 followers_text=None if d["followers"] is not None else d["followers_text"],
                 posts=d["posts"], exact=d["followers"] is not None)
        if d["latest"]:
            s.update(latest=d["latest"][:SOCIAL_POSTS], _posts=d["latest"], posts_at=ts, posts_error=None)
        else:
            s["posts_error"] = "Threads không trả về bài đăng"
        return s

    def _social_x(self, handle: str, s: Dict, force: bool) -> Dict:
        ts = now()
        try:
            d = social.fetch_x(handle)  # followers and post count: public, no login
            s.update(checked_at=ts, name=d["name"], followers=d["followers"], posts=d["posts"], media=d["media"],
                     exact=d["followers"] is not None, user_id=d.get("user_id") or s.get("user_id"))
        except social.SocialError as e:
            if not s.get("followers") or isinstance(e, social.Blocked):
                raise
            s["_error"] = str(e)[:200]  # keep the last count; the posts below can still be read
        due = force or (ts - int(s.get("posts_at") or 0) >= X_POSTS_SECONDS and ts >= int(s.get("retry_at") or 0))
        if social.x_session() and s.get("user_id") and due:
            try:
                found = social.fetch_x_posts(handle, s["user_id"])
                s.update(latest=found[:SOCIAL_POSTS], _posts=found, posts_at=ts,
                         posts_error=None, retry_at=None)
            except social.SocialError as e:  # keep the last posts, leave X alone for a while
                s.update(posts_error=str(e)[:200], retry_at=ts + IG_RETRY_SECONDS)
                self.notifier.alert("social_login", "warning", "🔑 X: chưa đọc được bài đăng",
                                    "%s. Bài đăng X tạm giữ nguyên, app tự thử lại sau 3 giờ. Nếu lỗi kéo dài: "
                                    "mở X xác nhận đăng nhập, hoặc đăng nhập lại." % e,
                                    dedupe="x_login:%s" % date.today().isoformat())
        return s

    def _premiere_look(self, vid: str, quick: bool) -> Tuple[Optional[Dict], Optional[float], bool]:
        """One look at the premiere, as a watch-page result for _premiere_sample, plus the seconds YouTube's own
        page waits before its next look and whether the small update worked. First that small update (``quick``:
        it has worked so far); the watch page once the premiere looks over or when the update fails; while it runs,
        the official API (never blocked) as the last resort for the people watching."""
        lc = None
        if quick and hasattr(self.yt, "live_count"):
            try:
                lc = self.yt.live_count(vid)
            except Exception as e:
                print("premiere: %s" % e, flush=True)
        base = {"id": vid, "available": True, "views": None}
        if lc and lc["kind"] == "waiting":
            return dict(base, upcoming=True, live=False, waiting=lc["n"]), lc.get("every"), True
        if lc and lc["kind"] == "watching":
            return dict(base, upcoming=False, live=True, watching=lc["n"]), lc.get("every"), True
        try:
            return self.yt.video(vid), None, lc is not None  # "views": the watch page says whether it is over
        except Exception as e:
            print("premiere: %s" % e, flush=True)
        if getattr(self.yt, "api_key", None):
            try:
                row = self.yt.api_stats([vid]).get(vid) or {}
            except Exception as e:
                print("premiere: %s" % e, flush=True)
                row = {}
            if row.get("live") and row.get("watching") is not None:
                return dict(base, upcoming=False, live=True, watching=row["watching"]), None, lc is not None
        return None, None, lc is not None

    def watch_premiere(self, until: float, publish: Optional[Callable[[Dict], None]] = None,
                       relay: Optional[Callable[[str, Dict], None]] = None) -> Dict:
        """Follow the new MV's YouTube premiere from now until it is over (``until`` at the latest): the people
        waiting every 30 seconds (the pace YouTube's own watch page asks for), then — from 1 minute before the
        start — the people watching at the same time every 5 seconds, so the peak is caught.
        After every count, ``relay`` gets it at once (the website's open pages: publish.LiveFeed) and
        ``publish`` the whole record (the website itself, every few minutes: publish.LiveSite).
        Returns the premiere record."""
        rec: Dict = {}
        last_scan, quick, misses = 0.0, True, 0
        while self.yt:
            t = time.time()
            s = self.settings()
            up = s.get("upcoming") or {}
            rel = release_ts(up)
            if t >= until or rel is None:
                break
            vid = up.get("yt_id")
            if not vid and t >= rel - 600 and t - last_scan >= 180:
                last_scan = t  # the premiere may be listed late: look for it on the channel
                try:
                    self._check_youtube(s, False)
                except Exception as e:  # one failed look never ends the watch (nor this update run)
                    print("premiere: %s" % e, flush=True)
                s = self.settings()
                vid = (s.get("upcoming") or {}).get("yt_id")
            every = None
            if not vid:
                if t < rel - 600 or t > rel + 180:
                    break  # no premiere on the channel: nothing to wait for
            else:
                done = self.db.get_setting("premiere", {}) or {}
                if done.get("vid") == vid and done.get("status") in PREMIERE_DONE:
                    rec = done
                    break
                res, every, worked = self._premiere_look(vid, quick)
                misses = 0 if worked else misses + 1
                if quick and misses >= 3:
                    quick = False  # the small update keeps failing: the watch page from now on
                    print("premiere: đọc trang video thay cho bản cập nhật nhỏ", flush=True)
                if res:
                    rec = self._premiere_sample(vid, res, now(), s)
                    if rec:  # the website can wait; the counting goes on
                        try:
                            if relay:
                                relay(vid, rec)  # the website's open pages, within a second
                        except Exception as e:
                            print("premiere: %s" % e, flush=True)
                        try:
                            if publish:
                                publish(rec)  # the website itself, every few minutes
                        except Exception as e:
                            print("premiere: %s" % e, flush=True)
                    if rec.get("status") in PREMIERE_DONE:
                        break
                    if t < rel and res.get("views") is not None and not (res.get("live") or res.get("upcoming")):
                        break  # already public: no premiere to wait for
            if rec.get("status") == "live" or t >= rel - PREMIERE_START_LEAD:
                # While it runs: every 5 seconds whatever YouTube's page asks for — for a premiere YouTube's own page
                # waits 30 seconds, and on 3/12 that missed the last half minute (peak 146.973 read, 148.919 shown).
                step = PREMIERE_EVERY
            else:
                step = max(PREMIERE_EVERY, min(every or PREMIERE_WAIT_EVERY, PREMIERE_WAIT_EVERY))
            time.sleep(max(0.0, min(t + step, until) - time.time()))
        return rec

    def watch_release(self, until: float, every: int = 60, publish: Optional[Callable[[], bool]] = None) -> int:
        """Around a release, sample the new MV's views every minute until ``until`` (time the update run
        would otherwise spend idle), so milestones such as 1,000,000 views are timed to the minute — and kworb's
        trending ranks and 24-hour chart every 5 minutes (``publish``: the website as soon as they change).
        Returns the number of samples taken."""
        taken, last_scan = 0, time.time()
        while self.yt and time.time() + every <= until:
            s = self.settings()
            up = s.get("upcoming") or {}
            if not watching(up):
                break
            if not up.get("yt_id") and time.time() - last_scan >= 180:
                last_scan = time.time()  # released without a premiere: look for it on the channel
                try:
                    self._check_youtube(s, False)
                except YouTubeError:
                    pass
                up = self.settings().get("upcoming") or {}
            vid = up.get("yt_id")
            try:
                res = self.yt.video(vid) if vid else None
            except YouTubeError:
                res = None
            if res and "watching" in res:
                self._premiere_sample(vid, res, now(), s)  # a premiere running now: also counted here
            if res and res.get("views") is not None and not res.get("upcoming"):
                ts = now()
                prev, changed = self.db.record_bucketed("y:" + vid, "views", res["views"], ts, 60)
                fields = {"views": res["views"], "upcoming": 0, "last_checked_at": ts}
                if res.get("likes") is not None:
                    self.db.record_bucketed("y:" + vid, "likes", res["likes"], ts, 60)
                    fields["likes"] = res["likes"]
                if res.get("comments") is not None and res.get("comments_exact"):
                    self.db.record_bucketed("y:" + vid, "comments", res["comments"], ts, 60)
                    fields.update(comments=res["comments"], comments_exact=1)
                if changed:
                    fields["last_change_at"] = ts
                self.db.upsert_yt_video(vid, **fields)
                row = self.db.yt_video(vid)
                if changed and prev is not None and row and row["kind"]:
                    self._yt_milestones(row, prev, res["views"], s)
                taken += 1
            if vid and first_day(up):
                self._kworb_now(publish, until, slack=every / 2)
            time.sleep(every)
        return taken

    # ------------------------------------------------------------------ zones
    def _auto_rivals(self, s: Dict, basis: str, main: Dict) -> None:
        """Rivals follow the latest Top-N Vpop ranking (plus anyone within the potential-danger gap).

        Auto rivals that drop out are moved back to the pool; rivals the user added
        manually (auto=0) are never touched, and removed ones (dismissed) never come back.
        """
        top_n = int(s.get("auto_rival_top") or 0)
        everyone = self.db.artists()
        counted = sorted([a for a in everyone if a["in_pool"] and a[basis] is not None and a["id"] != main["id"]
                          and not a.get("dismissed")], key=lambda a: -a[basis])
        top_ids = {a["id"] for a in counted[:top_n]}
        used = {a["color"] for a in everyone if a["color"] and a["role"] in ("main", "rival")}
        for a in counted:
            near = main[basis] - a[basis] <= int(s["potential_gap"])
            want = (a["id"] in top_ids or near) and not a.get("dismissed")
            if a["role"] == "pool" and want:
                color = a["color"] if a["color"] and a["color"] not in used else \
                    next((c for c in RIVAL_COLORS if c not in used), RIVAL_COLORS[0])
                used.add(color)
                self.db.update_artist(a["id"], role="rival", auto=1, color=color, zone=None)
            elif a["role"] == "rival" and a.get("auto") and not want:
                self.db.update_artist(a["id"], role="pool", zone=None)

    def evaluate(self, s: Dict) -> None:
        basis = "lead" if s["compare_basis"] == "lead" else "total"
        main = self.db.artist(s["main_artist_id"])
        if not main or main[basis] is None:
            return
        self._auto_rivals(s, basis, main)
        today = time.strftime("%Y%m%d")
        for r in self.db.artists():
            if r["role"] != "rival" or r[basis] is None:
                continue
            gap = main[basis] - r[basis]
            zone = classify_gap(gap, int(s["danger_gap"]), int(s["potential_gap"]))
            old = r["zone"]
            if zone == old:
                continue
            self.db.update_artist(r["id"], zone=zone)
            escalated = ZONE_RANK[zone] > ZONE_RANK.get(old, -1)
            if zone == "safe" or not escalated or (old is None and zone == "potential"):
                continue
            if zone == "overtaken":
                title = "🚨 %s đã VƯỢT %s" % (r["name"], main["name"])
                body = "Hơn %s stream (lúc %s)" % (fmt_num(-gap), fmt_time())
                level = "critical"
            elif zone == "danger":
                title = "⚠️ NGUY HIỂM: %s chỉ còn cách %s %s stream" % (r["name"], main["name"], fmt_num(gap))
                body = "Khoảng cách ≤ %s stream (lúc %s)" % (fmt_num(int(s["danger_gap"])), fmt_time())
                level = "danger"
            else:
                title = "👀 %s vào vùng %s" % (r["name"], ZONE_LABEL["potential"].lower())
                body = "Còn cách %s %s stream (lúc %s)" % (main["name"], fmt_num(gap), fmt_time())
                level = "warning"
            self.notifier.alert("zone", level, title, body, dedupe="zone:%s:%s:%s" % (r["id"], zone, today),
                                artist_id=r["id"], value=gap)
