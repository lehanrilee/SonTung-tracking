"""One-shot update + read-only static website (GitHub Actions → GitHub Pages).

    python3 -m tracker.publish --data data --out site --config config/tracking.json [--full]

The public site is neutral on purpose: it shows Sơn Tùng M-TP's numbers and a
plain Vpop leaderboard, never rival labels, danger zones, gaps or rival alerts.
Those are pushed privately to the owner (ntfy / email / Discord / Telegram) and,
when PRIVATE_KEY is set, saved encrypted for the owner's private view
(``rieng.html``, unlocked once per device with ``rieng.html#k=<key>``).
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
from typing import Dict, List, Optional

from . import config as tracking_config
from . import countdown, ed25519, posts, tags, vault
from .analytics import per_day_series
from .app import TEXT_SETTINGS, App
from .engine import first_day, premiere_run_at, premiere_until, watching
from .util import now
from .web import WEB_ROOT

WATCH_RUN_SECONDS = 12 * 60  # around a release, one update run counts views until 12 minutes in
# The release's first 24 hours (after the first 6): kworb every 5 minutes until ~14 minutes into a run — the next run
# starts ~15 minutes after this one, so the checks keep a ~5-minute pace from run to run.
KWORB_RUN_SECONDS = 14 * 60
# While a run follows a YouTube premiere (up to ~45 minutes), the website gets its counts every few minutes instead
# of only at the end. GitHub Pages builds the site in ~30 seconds and allows about 10 builds an hour.
LIVE_SITE_WAITING = 6 * 60   # people waiting: every 6 minutes
LIVE_SITE_WATCHING = 3 * 60  # people watching the premiere: every 3 minutes, and as soon as it starts
LIVE_SITE_MIN_GAP = 2 * 60   # never two builds less than 2 minutes apart
LIVE_SITE_MAX = 8            # builds from one run at most
KWORB_SITE_MAX = 1           # the new song's kworb ranks changed: one extra build per run at most (Pages: ≤ ~10/hour)
PUSH_SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "push-site.sh")
# … and every count goes at once to the pages open on the website, through ntfy.sh (free, no account: 250
# messages a day per IP address), signed with the secret LIVE_SIGN_KEY so the pages only show the tracker's numbers.
NTFY = "https://ntfy.sh/"
LIVE_FEED_MAX = 230          # messages from one run at most
LIVE_FEED_BEAT = 30          # an unchanged count is sent again after 30 seconds (the page sees the feed is alive)

CLOUD_REFRESH_MINUTES = 15
PUBLIC_ALERT_KINDS = ("milestone", "target", "new_song", "release", "song_milestone",
                      "yt_milestone", "yt_subs", "yt_total", "yt_new", "yt_release", "yt_premiere")
PRIVATE_FIELDS = ("zone", "gap", "gap_total", "gap_lead", "overtake_days", "overtake_at", "auto", "last_error")
PRIVATE_SETTINGS = set(TEXT_SETTINGS) | {"danger_gap", "potential_gap", "rival_milestones", "notify_macos"}
VERSIONED_ASSETS = ("css/app.css", "js/app.js", "config.js")


def neutral(view: Dict, main_id: str) -> Dict:
    """Drop rival-only fields (zones, gaps, overtake dates) from an artist view."""
    out = {k: v for k, v in view.items() if k not in PRIVATE_FIELDS}
    if "role" in out:
        out["role"] = "main" if view.get("id") == main_id else "artist"
    return out


def public_alerts(app: App, limit: int) -> List[Dict]:
    """Alerts about the main artist only — anything about other artists stays private."""
    main_id = app.settings()["main_artist_id"]
    rows = app.db.q("SELECT id, ts, kind, level, title, body, artist_id, track_id FROM alerts "
                    "WHERE kind IN (%s) ORDER BY id DESC LIMIT ?" % ",".join("?" * len(PUBLIC_ALERT_KINDS)),
                    (*PUBLIC_ALERT_KINDS, limit * 4))
    out = []
    for a in rows:
        if a["kind"] == "song_milestone":
            t = app.db.track(a["track_id"]) if a["track_id"] else None
            if not t or main_id not in {x.get("id") for x in json.loads(t["artists"] or "[]")}:
                continue
        elif a["artist_id"] != main_id:
            continue
        out.append({k: a[k] for k in ("id", "ts", "kind", "level", "title", "body")})
        if len(out) >= limit:
            break
    return out


def _series_file(entity: str, name: str, color, main: bool, last_checked, points: Dict, daily: Dict) -> Dict:
    return {"entity": entity, "name": name, "color": color, "main": main, "last_checked": last_checked,
            "points": {m: [[t, v, k[:1]] for t, v, k in pts] for m, pts in points.items()},
            "daily": daily}


def tag_password(text: str) -> Dict:
    """What the private page needs to check the password asked before TikTok tags are sent (web/js/app.js, ttPassOk).
    A short password can still be guessed by someone who holds the private link: see tags.EDITORS for the real check."""
    salt, rounds = os.urandom(16), 200000
    digest = hashlib.pbkdf2_hmac("sha256", text.encode("utf-8"), salt, rounds)
    return {"salt": base64.b64encode(salt).decode(), "hash": base64.b64encode(digest).decode(), "rounds": rounds}


def private_bundle(app: App, ts: int) -> Dict:
    """Everything the owner sees in the full app (rivals, zones, gaps, all alerts, why a TikTok post got its tag) — encrypted later."""
    s = app.settings()
    alerts = [{k: a[k] for k in ("id", "ts", "kind", "level", "title", "body")} for a in app.db.alerts(300)]
    state = app.state({}, {})
    settings = {k: v for k, v in s.items() if k not in TEXT_SETTINGS and k != "notify_macos"}
    settings["refresh_minutes"] = CLOUD_REFRESH_MINUTES
    state.update(generated_at=ts, settings=settings, alerts={"recent": alerts[:6], "ids": [a["id"] for a in alerts[:100]]})
    state["status"]["next_run_at"] = ts + CLOUD_REFRESH_MINUTES * 60
    main = app.db.artist(s["main_artist_id"])
    extras = {}
    for a in app.db.artists():
        if a["in_pool"] or a["role"] in ("main", "rival"):
            view = app._artist_view(a, s, main)
            extras[a["id"]] = {k: view[k] for k in PRIVATE_FIELDS + ("role",) if view.get(k) is not None}
    from . import tiktok, weekly, wrapped
    password = (os.environ.get("TAG_PASSWORD") or "").strip()
    return {"state": state, "tag_password": tag_password(password) if password else None,
            "leaderboard": app.leaderboard({}, {}), "alerts": {"alerts": alerts, "unseen": 0},
            "artists": extras, "weekly": weekly.view(app.db), "wrapped": wrapped.view(app.db),
            "events": countdown.view(app.db),
            "stances": {i: s.get("why", "") for i, s in tiktok.stances(app.db, ts).items()}}


def _version_assets(out: str) -> None:
    """Link the stylesheet and scripts as e.g. ``css/app.css?v=<content hash>``: browsers (phones especially)
    keep these files for a while, and a new name makes them load the new version right after a deploy."""
    path = os.path.join(out, "index.html")
    with open(path, encoding="utf-8") as f:
        page = f.read()
    for rel in VERSIONED_ASSETS:
        with open(os.path.join(out, rel), "rb") as f:
            tag = "%s?v=%s" % (rel, hashlib.sha1(f.read()).hexdigest()[:10])
        linked = ['%s="%s"' % (attr, rel) for attr in ("href", "src") if '%s="%s"' % (attr, rel) in page]
        if not linked:
            raise RuntimeError("index.html không thấy %s" % rel)
        for old in linked:
            page = page.replace(old, old.replace(rel, tag))
    with open(path, "w", encoding="utf-8") as f:
        f.write(page)


def _write_private_page(out: str) -> None:
    """rieng.html: same app, but it is the owner's private view (its own link and home-screen app)."""
    with open(os.path.join(out, "index.html"), encoding="utf-8") as f:
        page = f.read()
    for old, new in (('<html lang="vi" data-theme="dark">', '<html lang="vi" data-theme="dark" data-view="private">'),
                     ("<title>SƠN TÙNG M-TP's DATA TRACKING</title>",
                      "<title>🔒 Bản riêng · SƠN TÙNG M-TP's DATA TRACKING</title>\n"
                      '  <meta name="robots" content="noindex, nofollow">'),
                     ('href="manifest.webmanifest"', 'href="manifest-rieng.webmanifest"'),
                     ('name="apple-mobile-web-app-title" content="Sơn Tùng Data"',
                      'name="apple-mobile-web-app-title" content="Sơn Tùng riêng"')):
        if old not in page:
            raise RuntimeError("index.html thiếu đoạn %r" % old)
        page = page.replace(old, new)
    with open(os.path.join(out, "rieng.html"), "w", encoding="utf-8") as f:
        f.write(page)
    with open(os.path.join(WEB_ROOT, "manifest.webmanifest"), encoding="utf-8") as f:
        manifest = json.load(f)
    manifest.update(name=manifest["name"] + " (riêng)", short_name="Sơn Tùng riêng", id="rieng.html",
                    start_url="rieng.html")
    with open(os.path.join(out, "manifest-rieng.webmanifest"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)


def export_site(app: App, out: str, private_key: Optional[str] = None, goatcounter: Optional[str] = None,
                live: Optional[Dict] = None) -> int:
    """Write the website (static files + JSON snapshots of every view) into ``out``. ``live``: where the pages
    listen for the premiere's live counts (live_config)."""
    s = app.settings()
    main_id = s["main_artist_id"]
    ts = now()
    if os.path.isdir(out):
        shutil.rmtree(out)
    shutil.copytree(WEB_ROOT, out, ignore=shutil.ignore_patterns(".DS_Store", "config.js"))
    with open(os.path.join(out, "config.js"), "w", encoding="utf-8") as f:
        site = {"mode": "static", "refresh_minutes": CLOUD_REFRESH_MINUTES}
        if goatcounter:  # visitor counter of the public website (config "goatcounter": code or count URL)
            site["goatcounter"] = goatcounter if "/" in goatcounter else "https://%s.goatcounter.com/count" % goatcounter
        if live:
            site["live"] = live
        f.write("window.ST_CONFIG = %s;\n" % json.dumps(site))
    open(os.path.join(out, ".nojekyll"), "w").close()
    _version_assets(out)
    _write_private_page(out)
    count = 0

    def dump(rel: str, obj) -> None:
        nonlocal count
        path = os.path.join(out, "data", rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
        count += 1

    public_settings = {k: v for k, v in s.items() if k not in PRIVATE_SETTINGS}
    public_settings["refresh_minutes"] = CLOUD_REFRESH_MINUTES
    alerts = public_alerts(app, 300)

    state = app.state({}, {})
    state.pop("zones", None)
    state["peers"] = [{k: v for k, v in neutral(r, main_id).items() if k not in ("bio", "header_image", "top_cities")}
                      for r in state.pop("rivals")]
    state["main"] = neutral(state["main"], main_id) if state.get("main") else None
    state["leader"]["top5"] = [neutral(r, main_id) for r in state["leader"]["top5"]]
    state.update(generated_at=ts, settings=public_settings,
                 alerts={"recent": alerts[:6], "ids": [a["id"] for a in alerts[:100]]})
    state["status"]["next_run_at"] = ts + CLOUD_REFRESH_MINUTES * 60
    dump("state.json", state)

    songs = app.songs({}, {})
    dump("songs.json", songs)
    records = app.records({}, {})
    dump("records.json", records)
    board = app.leaderboard({}, {})
    board["rows"] = [neutral(r, main_id) for r in board["rows"]]
    dump("leaderboard.json", board)
    dump("viberate.json", app.viberate({}, {}))
    dump("alerts.json", {"alerts": alerts, "unseen": 0})

    track_ids = {t["id"] for t in songs["songs"] + songs["pinned"]}
    track_ids |= {r["track_id"] for key in ("songs_total", "songs_24h", "songs_peak24") for r in records[key]
                  if r.get("track_id")}
    if state.get("upcoming") and state["upcoming"].get("track"):
        track_ids.add(state["upcoming"]["track"]["id"])
    for tid in sorted(track_ids):
        detail = app.song_detail({}, {}, tid)
        dump("songs/%s.json" % tid, detail)
        t = app.db.track(tid)
        pts = app.db.points("t:" + tid, "plays")
        dump("series/t/%s.json" % tid, _series_file("t:" + tid, t["name"], None, False, t["last_checked_at"],
                                                    {"plays": pts}, {"plays": per_day_series(pts)}))

    youtube = app.youtube({}, {})
    dump("youtube.json", youtube)
    dump("newsong.json", app.new_song({}, {}))
    dump("anniversaries.json", app.anniversaries({}, {}))
    dump("tiktok.json", app.tiktok({}, {}))
    dump("events.json", countdown.public_view(app.db))
    for p in app.db.pictures("tt:") + app.db.pictures("cd:") + (app.db.pictures("wk:") + app.db.pictures("wr:") if private_key else []):  # covers: bulletin, Wrapped
        path = os.path.join(out, "data", p["id"][:2], "%s.jpg" % p["id"][3:])
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(p["data"])
    dump("social.json", app.social({}, {}))
    for key in posts.FIELDS:
        dump("posts/%s.json" % key, app.social_posts({}, {}, key))
    for v in youtube["videos"]:
        detail = app.youtube_video({}, {}, v["id"])
        dump("youtube/%s.json" % v["id"], detail)
        dump("series/y/%s.json" % v["id"],
             _series_file("y:" + v["id"], v["song"], None, False, v["last_checked_at"], detail["points"],
                          {"views": [d[:2] for d in detail["daily"]]}))

    for a in app.db.artists():
        if not (a["in_pool"] or a["role"] in ("main", "rival")):
            continue
        detail = app.artist_detail({}, {}, a["id"])
        detail["artist"] = neutral(detail["artist"], main_id)
        dump("artists/%s.json" % a["id"], detail)
        ent = "a:" + a["id"]
        pts = {m: app.db.points(ent, m) for m in ("total", "lead", "ml", "followers")}
        dump("series/a/%s.json" % a["id"],
             _series_file(ent, a["name"], app._color(a), a["id"] == main_id, a["last_checked_at"], pts,
                          {m: per_day_series(pts[m]) for m in ("total", "lead")}))

    if private_key:
        dump("private.json", vault.seal(private_bundle(app, ts), private_key))
    dump("meta.json", {"version": ts, "generated_at": ts, "private": bool(private_key)})
    return count


def push_site(out: str) -> bool:
    """Publish the folder ``out`` as the gh-pages branch, as the workflow does (scripts/push-site.sh)."""
    try:
        r = subprocess.run(["bash", PUSH_SCRIPT, os.path.abspath(out)], capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as e:
        print("live site: LỖI %s" % e, flush=True)
        return False
    print("live site: %s" % ("đã đăng lúc %s" % time.strftime("%H:%M:%S") if r.returncode == 0
                             else "LỖI %s" % (r.stderr or r.stdout).strip()[-300:]), flush=True)
    return r.returncode == 0


class LiveSite:
    """``publish`` callback of Engine.watch_premiere on GitHub Actions (LIVE_SITE=1): while the run follows the
    premiere, the website is exported and pushed every few minutes — the push in the background, so the
    counting every 5 seconds goes on. Its ``changed`` method does the same for the new song's kworb ranks."""

    def __init__(self, app: App, out: str, key: Optional[str], goatcounter: Optional[str], live: Optional[Dict] = None):
        self.site = (app, out, key, goatcounter, live)
        self.at, self.status, self.started, self.count = time.time(), None, False, 0
        self.pushing: Optional[threading.Thread] = None

    def __call__(self, rec: Dict) -> None:
        status = rec.get("status")
        if status == "live" and self.status != "live":
            self.started = True  # the premiere has just begun: on the website right away
        self.status = status
        since = time.time() - self.at
        due = since >= (LIVE_SITE_WATCHING if status == "live" else LIVE_SITE_WAITING)
        if not (due or (self.started and since >= LIVE_SITE_MIN_GAP)) or self.count >= LIVE_SITE_MAX:
            return
        if self.pushing and self.pushing.is_alive():
            return
        self.started = False
        self._build()

    def changed(self) -> bool:
        """``publish`` callback of Engine.watch_release / watch_kworb: kworb's ranks for the new song just changed —
        on the website at once, KWORB_SITE_MAX times per run at most (the run publishes it at its end as well).
        Returns whether the website was rebuilt."""
        if self.count >= KWORB_SITE_MAX or (self.pushing and self.pushing.is_alive()):
            return False
        return self._build()

    def _build(self) -> bool:
        self.at, self.count = time.time(), self.count + 1
        try:
            export_site(*self.site)
        except Exception:
            traceback.print_exc()
            return False
        self.pushing = threading.Thread(target=push_site, args=(self.site[1],), daemon=True)
        self.pushing.start()
        return True

    def wait(self) -> None:
        """Let the last push finish before the site folder is written again."""
        if self.pushing:
            self.pushing.join(150)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def live_seed() -> Optional[bytes]:
    """The tracker's signing key (secret LIVE_SIGN_KEY: 64 hex digits), None when it is not set."""
    text = (os.environ.get("LIVE_SIGN_KEY") or "").strip()
    if not text:
        return None
    try:
        seed = bytes.fromhex(text)
    except ValueError:
        seed = b""
    if len(seed) != 32:
        print("live: LIVE_SIGN_KEY phải là 64 chữ số hex — bỏ qua số trực tiếp", flush=True)
        return None
    return seed


def live_config(seed: Optional[bytes]) -> Optional[Dict]:
    """For the website's config.js: the ntfy.sh topic the pages listen to and the key that checks the signatures."""
    if not seed:
        return None
    pub = ed25519.public_key(seed)
    return {"topic": "sontung-tracking-live-" + hashlib.sha256(pub).hexdigest()[:12], "key": _b64(pub)}


class LiveFeed:
    """``relay`` callback of Engine.watch_premiere: each new count of the premiere goes at once to the pages open
    on the website (ntfy.sh), signed, in the background. Unchanged counts are sent again only every 30 seconds;
    at most LIVE_FEED_MAX messages; if ntfy.sh refuses (its daily limit), the feed stops and the pages keep the
    website's own updates."""

    def __init__(self, seed: bytes, start: bool = True):
        self.seed, self.topic = seed, live_config(seed)["topic"]
        self.last, self.last_at, self.sent, self.off = None, 0.0, 0, False
        self.queue: "queue.Queue[bytes]" = queue.Queue(maxsize=8)
        if start:
            threading.Thread(target=self._send_all, daemon=True).start()

    def __call__(self, vid: str, rec: Dict) -> None:
        status = rec.get("status")
        n = rec.get("now") if status == "live" else rec.get("waiting") if status == "scheduled" else rec.get("peak")
        state = (vid, status, n, rec.get("peak"))
        if self.off or self.sent >= LIVE_FEED_MAX or (state == self.last and time.time() - self.last_at < LIVE_FEED_BEAT):
            return
        body = json.dumps({"v": vid, "s": status, "n": n, "p": rec.get("peak"), "pt": rec.get("peak_at"),
                           "t": rec.get("checked_at")}, separators=(",", ":"))
        msg = json.dumps({"m": body, "s": _b64(ed25519.sign(self.seed, body.encode()))}, separators=(",", ":"))
        try:
            self.queue.put_nowait(msg.encode())
        except queue.Full:  # ntfy.sh slow: drop this count, the next one follows in seconds
            return
        self.last, self.last_at, self.sent = state, time.time(), self.sent + 1

    def _send_all(self) -> None:
        while True:
            self._post(self.queue.get())

    def _post(self, msg: bytes) -> None:
        if self.off:
            return
        req = urllib.request.Request(NTFY + self.topic, data=msg, method="POST", headers={
            "User-Agent": "SonTung-tracking (github.com/lehanrilee/SonTung-tracking)", "X-Firebase": "no"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                r.read()
        except urllib.error.HTTPError as e:
            print("live: ntfy.sh lỗi HTTP %s" % e.code, flush=True)
            if e.code in (403, 429, 507):
                self.off = True  # limit reached: stop here, the website keeps updating every few minutes
        except (urllib.error.URLError, OSError) as e:
            print("live: ntfy.sh không phản hồi (%s)" % e, flush=True)

    def wait(self, timeout: float = 15) -> None:
        """Give the last messages a moment to leave before the run goes on."""
        end = time.time() + timeout
        while not self.queue.empty() and time.time() < end:
            time.sleep(0.2)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Cập nhật số liệu Spotify một lần và dựng website tĩnh (chỉ xem).")
    p.add_argument("--data", default="data", help="thư mục chứa tracker.db")
    p.add_argument("--out", default="site", help="thư mục xuất website")
    p.add_argument("--config", default="config/tracking.json", help="file cấu hình của chủ web")
    p.add_argument("--full", action="store_true", help="đếm lại toàn bộ bài hát")
    p.add_argument("--no-update", action="store_true", help="không gọi Spotify, chỉ xuất website")
    p.add_argument("--test-notify", action="store_true", help="gửi một thông báo thử tới các kênh riêng")
    args = p.parse_args(argv)
    started = time.time()

    app = App(args.data)
    app.notifier.sync = True
    try:
        cfg = tracking_config.load(args.config)
        for line in tracking_config.apply(app, cfg):
            print("config:", line, flush=True)
        if args.test_notify:
            for r in app.notifier.push("🔔 Thông báo thử", "SƠN TÙNG M-TP's DATA TRACKING đã gửi được thông báo."):
                print("notify %s: %s %s" % (r["channel"], "OK" if r["ok"] else "LỖI", r["info"]), flush=True)
        key = os.environ.get("PRIVATE_KEY") or None
        seed = live_seed()
        live_cfg = live_config(seed)
        if not args.no_update:
            premiere_end = premiere_until(app.settings().get("upcoming"), started)
            if premiere_end:
                # The release is close: follow the YouTube premiere first (people watching at the same time,
                # every 5 seconds) until it is over, so it is never cut between two runs. Meanwhile every count
                # goes at once to the pages open on the website (LIVE_SIGN_KEY) and, on GitHub Actions, the
                # website itself is published every few minutes.
                site = LiveSite(app, args.out, key, cfg.get("goatcounter"), live_cfg) \
                    if os.environ.get("LIVE_SITE") == "1" else None
                feed = LiveFeed(seed) if seed else None
                if feed:
                    print("live: số trực tiếp qua ntfy.sh/%s" % feed.topic, flush=True)
                try:
                    pr = app.engine.watch_premiere(until=premiere_end, publish=site, relay=feed)
                    print("premiere: %s%s" % (pr.get("status") or "chưa có",
                                             " — peak %s người xem" % pr["peak"] if pr.get("peak") else ""),
                          flush=True)
                except Exception:  # whatever happens, this run's numbers are still saved and published
                    traceback.print_exc()
                if feed:
                    feed.wait()
                    print("live: đã gửi %d số%s" % (feed.sent, " (ntfy.sh ngừng nhận)" if feed.off else ""), flush=True)
                if site:
                    site.wait()
            app.engine.run_cycle(force=args.full)
            st = app.engine.status
            print("update: %s — %s%s" % (st.get("state"), st.get("message"),
                                         " (lỗi: %s)" % st["last_error"] if st.get("last_error") else ""), flush=True)
            so = app.db.get_setting("social_state", {}) or {}
            print("social: " + " · ".join(
                "%s %s%s%s" % (k, "{:,}".format(v["followers"]) if v.get("followers") else v.get("followers_text") or "—",
                               " (%d bài)" % len(v.get("latest") or []),
                               " LỖI: %s" % (v.get("error") or v.get("posts_error") or v.get("login_error"))
                               if v.get("error") or v.get("posts_error") or v.get("login_error") else "")
                for k, v in so.items() if k != "apple") + " · apple %d bài%s" % (
                len((so.get("apple") or {}).get("songs") or []),
                " LỖI: %s" % so["apple"]["error"] if (so.get("apple") or {}).get("error") else ""), flush=True)
            up = app.settings().get("upcoming")
            # The release's first 24 hours: kworb's trending ranks and 24-hour chart every 5 minutes; when they
            # change, the website is published at once (GitHub Actions), not only at the end of the run.
            ranks = LiveSite(app, args.out, key, cfg.get("goatcounter"), live_cfg) \
                if os.environ.get("LIVE_SITE") == "1" and first_day(up) else None
            if watching(up):
                # Release window: count the new MV's views every minute until ~12 minutes into this run,
                # and have the workflow book the next run right away so the counting barely pauses.
                try:
                    taken = app.engine.watch_release(until=started + WATCH_RUN_SECONDS,
                                                     publish=ranks.changed if ranks else None)
                    print("watch: đếm view MV mới %d lần (mỗi phút)" % taken, flush=True)
                except Exception:
                    traceback.print_exc()
                if os.environ.get("GITHUB_ENV"):
                    with open(os.environ["GITHUB_ENV"], "a") as f:
                        f.write("WATCH_RELEASE=1\n")
            elif first_day(up):
                try:
                    checks = app.engine.watch_kworb(until=started + KWORB_RUN_SECONDS,
                                                    publish=ranks.changed if ranks else None)
                    print("kworb: kiểm tra thịnh hành & BXH 24 giờ %d lần (mỗi 5 phút)" % checks, flush=True)
                except Exception:
                    traceback.print_exc()
            if ranks:
                ranks.wait()
                if ranks.count:
                    print("kworb: thứ hạng đổi — đã đăng website giữa lượt %d lần" % ranks.count, flush=True)
            # A premiere coming up and this run did not follow it: the workflow books the run that does for
            # 25 minutes before (right away if that has passed).
            run_at = None if premiere_end else premiere_run_at(app.settings().get("upcoming"),
                                                               app.db.get_setting("premiere", {}), time.time())
            if run_at and os.environ.get("GITHUB_ENV"):
                with open(os.environ["GITHUB_ENV"], "a") as f:
                    f.write("PREMIERE_RUN_AT=%d\n" % run_at)
        repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN")
        if key and repo and token and not args.no_update:
            try:
                tags.read(app.db, key, int(time.time()), repo, token)
            except Exception as e:  # the issue stays open: the next update reads it
                print("tags: chưa đọc được (%s)" % type(e).__name__, flush=True)
        print("site: %d file dữ liệu → %s%s" % (export_site(app, args.out, key, cfg.get("goatcounter"), live_cfg),
                                               args.out, " (kèm bản riêng đã mã hoá)" if key else ""), flush=True)
    finally:
        app.db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
