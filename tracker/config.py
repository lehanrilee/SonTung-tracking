"""Owner settings for the public website, kept in ``config/tracking.json``.

The public site is read-only: songs, rivals, thresholds and record peaks are
changed by editing this file in the repository. Every cloud update applies it
before talking to Spotify, and applying it twice changes nothing.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from typing import Callable, Dict, List, Optional

from . import posts
from .util import is_bare_id, now, parse_spotify_ref
from .youtube import video_id

SETTING_KEYS = ("milestone_step", "song_milestone_step", "new_song_step", "target", "danger_gap",
                "potential_gap", "auto_rival_top", "compare_basis", "rival_milestones",
                "viberate_refresh_hours", "pool_refresh_hours", "yt_milestone_step", "yt_new_step",
                "yt_subs_step", "yt_total_step")


def load(path: Optional[str]) -> Dict:
    if not path or not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("%s phải là một object JSON" % path)
    return data


def spotify_id(entry: str, kind: str) -> Optional[str]:
    k, sid = parse_spotify_ref(entry or "")
    if k == kind:
        return sid
    return entry.strip() if k is None and is_bare_id(entry) else None


def _peaks(raw: Dict) -> Dict:
    out = {}
    for ref, p in (raw or {}).items():
        aid = spotify_id(ref, "artist")
        value = int(str(p.get("value", "")).replace(".", "").replace(",", "") or 0) if isinstance(p, dict) else 0
        if not aid or value <= 0:
            raise ValueError("ml_peaks: “%s” cần link/ID nghệ sĩ và value > 0" % ref)
        date = str(p.get("date") or "").strip() or None
        if date:
            datetime.fromisoformat(date)
        out[aid] = {"value": value, "date": date, "source": str(p.get("source") or "").strip() or "nhập tay",
                    "url": str(p.get("url") or "").strip() or None,
                    "when": str(p.get("when") or "").strip() or None}  # approximate time, e.g. "cuối 06/2026"
    return out


def _youtube(raw: Dict) -> Dict:
    """{"channel": "UC…" or a /channel/ link, "add": [video links/IDs], "hide": [video links/IDs]}."""
    m = re.search(r"(UC[A-Za-z0-9_-]{22})", str(raw.get("channel") or ""))
    if not m:
        raise ValueError("youtube.channel: cần ID kênh dạng UC… (hoặc link youtube.com/channel/UC…)")
    out = {"channel": m.group(1)}
    for key in ("add", "hide"):
        ids = []
        for entry in raw.get(key) or []:
            vid = video_id(entry)
            if not vid:
                raise ValueError("youtube.%s: “%s” không phải link/ID video YouTube" % (key, entry))
            ids.append(vid)
        out[key] = ids
    return out


SOCIAL_LINKS = {
    "facebook": r"facebook\.com/(?:pg/)?([A-Za-z0-9.\-]+)",
    "instagram": r"instagram\.com/([A-Za-z0-9._]+)",
    "tiktok": r"tiktok\.com/@([A-Za-z0-9._]+)",
    "x": r"(?:x|twitter)\.com/([A-Za-z0-9_]+)",
    "threads": r"threads\.(?:com|net)/@?([A-Za-z0-9._]+)",
}


def _social(raw: Dict) -> Dict:
    """{"facebook": page link or name, "instagram": …, "tiktok": …, "x": …, "threads": …}; empty = not tracked."""
    out = {}
    for key, pattern in SOCIAL_LINKS.items():
        entry = str((raw or {}).get(key) or "").strip()
        if not entry:
            out[key] = ""
            continue
        m = re.search(pattern, entry)
        handle = m.group(1) if m else entry.lstrip("@").strip("/")
        if not re.fullmatch(r"[A-Za-z0-9._\-]+", handle):
            raise ValueError("social.%s: “%s” không phải link/tên tài khoản" % (key, entry))
        out[key] = handle
    return out


def apply(app, cfg: Dict) -> List[str]:
    """Bring the database in line with the config; returns what changed (for the logs)."""
    db = app.db
    log: List[str] = []

    wanted = {k: v for k, v in (cfg.get("settings") or {}).items() if k in SETTING_KEYS}
    if cfg.get("upcoming") is not None:
        wanted["upcoming"] = cfg["upcoming"]
    if wanted:
        before = app.settings()
        app.save_settings({}, wanted)
        after = app.settings()
        log += ["cài đặt %s = %s" % (k, json.dumps(after.get(k), ensure_ascii=False))
                for k in wanted if before.get(k) != after.get(k)]
    if "ml_peaks" in cfg:
        peaks = _peaks(cfg["ml_peaks"])
        if peaks != (app.settings().get("ml_peaks") or {}):
            db.set_setting("ml_peaks", peaks)
            log.append("kỷ lục monthly listeners: %d nghệ sĩ" % len(peaks))
    if "youtube" in cfg:
        yt = _youtube(cfg["youtube"] or {})
        if yt != app.settings().get("youtube"):
            db.set_setting("youtube", yt)
            log.append("YouTube: kênh %s, thêm %d video, ẩn %d video" % (yt["channel"], len(yt["add"]), len(yt["hide"])))
    if "social" in cfg:
        so = _social(cfg["social"] or {})
        if so != app.settings().get("social"):
            db.set_setting("social", so)
            log.append("mạng xã hội: %s" % ", ".join("%s @%s" % (k, v) for k, v in so.items() if v))

    links = [x for x in cfg.get("facebook_links") or [] if len(x) == 2 and str(x[1]).startswith("https://www.facebook.com/")]
    if links:
        found = posts.link(db, links)
        if found:
            log.append("Facebook: thêm link cho %d bài" % found)

    if "tiktok" in cfg:
        words = lambda key, mark: [str(t).strip().lstrip(mark).lower() for t in (cfg["tiktok"] or {}).get(key) or []
                                   if str(t).strip()]
        tt = {"listen": words("listen", "#"), "accounts": words("accounts", "@")}
        from . import tiktok
        tt["by_hand"], wrong = tiktok.by_hand((cfg["tiktok"] or {}).get("by_hand") or {})
        log.extend("TikTok: số nhập tay của video %s chưa đúng dạng, bỏ qua" % v for v in wrong)
        if tt != app.settings().get("tiktok"):
            db.set_setting("tiktok", tt)
            log.append("TikTok: hashtag cần nghe %s" % (" ".join("#" + t for t in tt["listen"]) or "tự động"))
            log.append("TikTok: kênh luôn theo dõi %s" % (" ".join("@" + t for t in tt["accounts"]) or "tự động"))

    from . import countdown
    try:
        shows = countdown.settle(cfg["countdown"]) if cfg.get("countdown") else None
        if shows != db.get_setting("countdown_config", None):
            db.set_setting("countdown_config", shows)
            log.append("countdown: %s" % (", ".join(s["name"] for s in shows["shows"]) if shows else "tắt"))
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        log.append("lỗi countdown: %r" % e)

    # Additions run once per entry (they cost Spotify requests); failures are retried next run.
    applied = dict(db.get_setting("config_applied", {}) or {})

    def once(section: str, entry: str, action: Callable[[str], Dict]) -> None:
        key = "%s:%s" % (section, entry.strip())
        if not entry.strip() or key in applied:
            return
        try:
            result = action(entry.strip())
        except Exception as e:  # ApiError / SpotifyError: keep going, retry next run
            log.append("lỗi %s “%s”: %s" % (section, entry, getattr(e, "message", None) or e))
            return
        if result.get("errors") and not result.get("added"):
            log.append("lỗi %s “%s”: %s" % (section, entry, "; ".join(x["error"] for x in result["errors"])))
            return
        applied[key] = now()
        log.append("%s: %s" % (section, ", ".join(x["name"] for x in result.get("added", [])) or entry))

    for entry in cfg.get("songs") or []:
        once("thêm bài", entry, lambda e: app.add_songs({}, {"input": e}))
    for entry in cfg.get("rivals") or []:
        once("thêm đối thủ", entry, lambda e: app.add_artists({}, {"inputs": [e], "role": "rival"}))
    for entry in cfg.get("pool") or []:
        once("thêm vào Top Vpop", entry, lambda e: app.add_artists({}, {"inputs": [e], "role": "pool"}))
    db.set_setting("config_applied", applied)

    for entry in cfg.get("unpin_songs") or []:
        tid = spotify_id(entry, "track")
        t = db.track(tid) if tid else None
        if t and t["pinned"]:
            db.upsert_track(tid, pinned=0)
            log.append("bỏ ghim %s" % t["name"])
    for entry in cfg.get("hide_rivals") or []:
        aid = spotify_id(entry, "artist")
        a = db.artist(aid) if aid else None
        if a and a["role"] != "main" and not (a["role"] == "pool" and a.get("dismissed")):
            app.remove_artist({}, {}, artist_id=aid)
            log.append("ẩn đối thủ %s" % a["name"])
    return log
