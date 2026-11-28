"""Background tracker.

Every ``refresh_minutes`` the engine reads each tracked artist's overview (one
cheap request). Spotify refreshes playcounts about once a day; when the
overview shows new numbers, the artist's whole catalogue is re-counted so the
total stays exact. Every change is stored with its timestamp and checked for
milestones / danger-zone changes.
"""
from __future__ import annotations

import json
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from typing import Callable, Dict, List, Optional, Tuple

from . import mmv, viberate
from .analytics import ZONE_LABEL, ZONE_RANK, classify_gap, crossed_milestones
from .catalog import build_catalog
from .seeds import RIVAL_COLORS
from .spotify import SpotifyClient, SpotifyError, overview_signature
from .util import norm_title, now

POOL_CHECK_SECONDS = 3600          # leaderboard-only artists: overview at most hourly
POOL_BUDGET_SECONDS = 150          # max pool work per cycle (keeps request rate gentle)


def fmt_num(n: Optional[int]) -> str:
    return "—" if n is None else "{:,}".format(int(n)).replace(",", ".")


def fmt_time(ts: Optional[int] = None) -> str:
    return time.strftime("%H:%M %d/%m/%Y", time.localtime(ts or now()))


class Engine:
    def __init__(self, db, sp: SpotifyClient, notifier, settings: Callable[[], Dict]):
        self.db = db
        self.sp = sp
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
            self._check_viberate(s, force)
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
        if a["total"] and totals["total"] < a["total"] * 0.99 and a["scan_state"] != "suspect":
            self.db.update_artist(a["id"], scan_state="suspect",
                                  last_error="Tổng stream giảm bất thường — sẽ kiểm tra lại ở lần sau")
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
            if up_title and not up.get("track_id") and norm_title(r["name"]).startswith(up_title):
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
        recent = bool(release_date) and release_date >= (date.today() - timedelta(days=120)).isoformat()
        small = new < int(s["song_milestone_step"])
        step = int(s["new_song_step"]) if small and (pinned or recent) else int(s["song_milestone_step"])
        crossed = crossed_milestones(prev, new, step)
        if crossed:
            m = crossed[-1]
            self.notifier.alert("song_milestone", "success", "🎶 %s chạm %s stream" % (name, fmt_num(m)),
                                "Hiện tại: %s stream (lúc %s)" % (fmt_num(new), fmt_time()),
                                dedupe="ms:t:%s:%d" % (tid, m), track_id=tid, value=m)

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
