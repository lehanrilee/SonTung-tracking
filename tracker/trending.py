"""Is Sơn Tùng trending on TikTok in Vietnam? The hashtag list TikTok publishes on its Creative Center.

Without an account TikTok gives the first three hashtags of a country, over 7 and over 30 days, about two days late.
More rows need a login, and the trending searches inside the app are chosen for each user: neither is read.
Two small requests every six hours, from the update machine on GitHub only (engine.py), and nothing is tried again
before the next six hours when TikTok refuses.
"""
from __future__ import annotations

import json
import time
from typing import Dict, Iterable, Optional

from . import social
from .tiktok import GENERIC, fold, related

PAGE = "https://ads.tiktok.com/creative/creativeCenter/trends"
API = "https://ads.tiktok.com/CreativeOne/KnowledgeAPI/GetHashtagList"
SPANS = (7, 30)              # days
EVERY = 6 * 3600
SONG_LETTERS = 9             # shorter titles are everyday words (#supercar)


def _int(value) -> Optional[int]:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def about(tag: str, songs: Iterable[str], events: Iterable[str]) -> Optional[str]:
    """Why a hashtag has to do with him: "artist", "event", or the title of his song; None when it does not."""
    name = fold(tag)
    if related(tag):
        return "artist"
    if name in {fold(e) for e in events} and not GENERIC.match(name):
        return "event"
    return next((s for s in songs if len(fold(s)) >= SONG_LETTERS and fold(s) == name), None)


def fetch(days: int) -> Dict:
    """{"rows": [{rank, name, videos, views}], "to": the last day counted}."""
    body = json.dumps({"timeRange": days, "countryCode": "VN", "page": 1, "limit": 20}).encode()
    status, text = social.http_get(API, {"Content-Type": "application/json", "agw-js-conv": "str", "Referer": PAGE},
                                   timeout=20, data=body)
    try:
        items = json.loads(text)["items"] if status == 200 else []
    except (ValueError, KeyError, TypeError):
        items = []
    rows = [{"rank": _int(h.get("rankIndex")), "name": h["hashtagName"], "videos": _int(h.get("publishCnt")),
             "views": _int(h.get("vv"))} for h in items if isinstance(h, dict) and h.get("hashtagName")]
    if not rows:
        raise social.SocialError("không đọc được danh sách hashtag thịnh hành (HTTP %s)" % status)
    points = [_int(p.get("timestamp")) or 0 for h in items for p in h.get("popularityCurve") or []]
    return {"rows": sorted(rows, key=lambda r: r["rank"] or 99), "to": max(points, default=0) or None}


def refresh(db, songs: Iterable[str], events: Iterable[str], ts: int, force: bool = False) -> None:
    d = db.get_setting("tt_trending", {}) or {}
    if ts < d.get("tried", 0) + (600 if force else EVERY - 120):
        return
    d["tried"] = ts
    songs, events = list(songs), list(events)
    lists, seen = d.setdefault("lists", {}), d.setdefault("seen", [])
    for i, days in enumerate(SPANS):
        if i:
            time.sleep(2)
        try:
            new = fetch(days)
        except social.SocialError as e:
            print("trending: %s" % e, flush=True)
            break  # the last list stays, with its time
        d.setdefault("since", ts)
        before = lists.get(str(days)) or {}
        for r in new["rows"]:
            r["about"] = about(r["name"], songs, events)
            if not r["about"]:
                continue
            # One line per stay: still in since the last reading, or in again.
            stay = next((s for s in seen if s["days"] == days and s["name"] == r["name"] and s["to"] == before.get("at")), None)
            if not stay:
                stay = {"days": days, "name": r["name"], "about": r["about"], "from": ts, "best": r["rank"]}
                seen.append(stay)
            stay["to"] = ts
            stay["best"] = min(stay["best"] or 99, r["rank"] or 99)
        lists[str(days)] = dict(new, at=ts)
    d["seen"] = seen[-50:]
    db.set_setting("tt_trending", d)


def snapshot(db) -> Dict:
    d = db.get_setting("tt_trending", {}) or {}
    return {"since": d.get("since"), "seen": d.get("seen") or [],
            "lists": [dict(d["lists"][str(n)], days=n) for n in SPANS if str(n) in (d.get("lists") or {})]}
