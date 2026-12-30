"""New Year's Eve shows side by side, for the owner's private page only: how much TikTok talks about each one.

Every show is measured the same way: one hashtag (its official name with the year), read from TikTok's official embed
(tiktok.fetch_embed), which prints how many public videos carry it and their views. What counts is the growth since the
first reading, which is the same moment for every show: totals also hold weeks of earlier posts and ads.

"artist" is Sơn Tùng M-TP's own hashtag, beside the shows and never added to one: it is about much more than a show.

Many people write a show's name without its hashtag. TikTok's search answers signed-out visitors with a captcha, so that
is counted on YouTube, whose official API can search: new videos whose title or description says the name ("match", on
the text without accents, spaces and signs). Each video counts once per show; "not" is cut out of the text first. It is
a sample (YouTube does not promise to list everything), shown apart and never part of the ranking.

Config "countdown": {"until", "night", "shows": [{"name", "tag", "search", "match", …}], "artist": {the same},
"baseline": [{"at", "<tag>": [videos, views]}]}.
Setting "countdown": {"readings": {tag: [[when, videos, views], …]}, "rest": {"until", "n"},
"youtube": {"at", "tried", "found": {tag: {video: when it came out}}}}. Runs only on GitHub Actions.
"""
from __future__ import annotations

import re
import time
from datetime import datetime
from typing import Dict, List, Optional
from urllib.parse import quote

from . import social, tiktok
from .youtube import YouTubeError

HOUR = 3600
SEARCH_EVERY = 3900  # YouTube allows 100 searches a day: 4 of them every 65 minutes is 88
EVERY = 600  # never twice within 10 minutes (the update runs about every 15)


def moment(text: str) -> int:
    return int(datetime.fromisoformat(text).timestamp())


def settle(cfg: Dict) -> Dict:
    """The config with its times in seconds; raises ValueError/KeyError when something is missing."""
    shows = [dict(s, tag=s["tag"].lstrip("#").lower()) for s in cfg["shows"]]
    artist = dict(cfg["artist"], tag=cfg["artist"]["tag"].lstrip("#").lower()) if cfg.get("artist") else None
    for s in shows + [artist or {}]:
        re.compile(s.get("match", "")), re.compile(s.get("not", ""))
    base = {s["tag"]: [[moment(b["at"]), *map(int, b[s["tag"]])] for b in cfg.get("baseline") or [] if s["tag"] in b]
            for s in shows + ([artist] if artist else [])}
    return {"until": moment(cfg["until"]), "night": moment(cfg["night"]), "shows": shows, "artist": artist, "baseline": base}


def tracked(cfg: Dict) -> List[Dict]:
    return cfg["shows"] + ([cfg["artist"]] if cfg.get("artist") else [])


def names(show: Dict, text: str) -> bool:
    """The text says the show's name."""
    low = tiktok.fold(text)
    if show.get("not"):
        low = re.sub(show["not"], "|", low)
    return bool(re.search(show["match"], low))


def rows_of(cfg: Dict, state: Dict, tag: str) -> List[List[int]]:
    rows = {r[0]: r for r in cfg["baseline"].get(tag, []) + (state.get("readings") or {}).get(tag, [])}
    return [rows[t] for t in sorted(rows)]


def refresh(db, ts: int) -> None:
    """One reading of every show's hashtag, or none: a round that TikTok cuts short is dropped, so the shows always
    have readings of the same moments."""
    cfg = db.get_setting("countdown_config", None)
    if not cfg or ts > cfg["until"]:
        return
    state = db.get_setting("countdown", {}) or {}
    embed = ((db.get_setting("tt_listen", {}) or {}).get("rests") or {}).get("embed") or {}
    if ts - state.get("last", 0) < EVERY or ts < max((state.get("rest") or {}).get("until", 0), embed.get("until", 0)):
        return
    found = {}
    try:
        for n, show in enumerate(tracked(cfg)):
            if n:
                time.sleep(tiktok.PAUSE)
            info = tiktok.fetch_embed("/embed/tag/" + quote(show["tag"]))["info"]
            videos, views = social._int(info.get("videoCount")), social._int(info.get("viewCount"))
            if videos is None or views is None:
                raise tiktok.Refused("#%s không có số" % show["tag"])
            found[show["tag"]] = [ts, videos, views]
    except social.SocialError as e:
        n = (state.get("rest") or {}).get("n", 0)
        state["rest"] = {"n": n + 1, "until": ts + min(HOUR // 2 * 2 ** n, 4 * HOUR)}
        print("countdown: chưa đọc được (%s)" % e, flush=True)
    else:
        readings = state.setdefault("readings", {})
        for tag, row in found.items():
            readings.setdefault(tag, []).append(row)
        state.update(last=ts)
        state.pop("rest", None)
        print("countdown: " + " · ".join("#%s %d video" % (t, r[1]) for t, r in found.items()), flush=True)
    db.set_setting("countdown", state)


def search(db, yt, ts: int) -> None:
    """New YouTube videos that say each show's name, since the shows' first reading."""
    cfg = db.get_setting("countdown_config", None)
    if not cfg or not yt.api_key or ts > cfg["until"]:
        return
    state = db.get_setting("countdown", {}) or {}
    got = state.setdefault("youtube", {})
    if ts - got.get("tried", 0) < SEARCH_EVERY:
        return
    got["tried"] = ts
    start = max((rows_of(cfg, state, s["tag"]) or [[ts]])[0][0] for s in cfg["shows"])
    try:
        asked = {s["tag"]: [v for v in yt.search(s["search"], start) if v["at"] >= start and names(s, v["text"])]
                 for s in tracked(cfg) if s.get("search") and s.get("match")}
    except YouTubeError as e:
        print("countdown: YouTube chưa tìm được (%s)" % e, flush=True)
    else:
        found = got.setdefault("found", {})
        for tag, videos in asked.items():
            found.setdefault(tag, {}).update({v["id"]: v["at"] for v in videos})
        got["at"] = ts
        print("countdown YouTube: " + " · ".join("%s %d" % (t, len(found[t])) for t in asked), flush=True)
    db.set_setting("countdown", state)


def since(rows: List[List[int]], start: int) -> Optional[Dict]:
    """Growth from the last reading at or before ``start`` to the newest one."""
    first = next((r for r in reversed(rows) if r[0] <= start), None)
    if not first or rows[-1][0] <= start:
        return None
    return {"from": first[0], "videos": rows[-1][1] - first[1], "views": rows[-1][2] - first[2]}


def view(db) -> Dict:
    cfg = db.get_setting("countdown_config", None)
    if not cfg:
        return {"shows": []}
    state = db.get_setting("countdown", {}) or {}
    every = {s["tag"]: rows_of(cfg, state, s["tag"]) for s in cfg["shows"]}
    if not all(every.values()):
        return {"shows": []}
    start = max(rows[0][0] for rows in every.values())
    yt = state.get("youtube") or {}

    def row(s, rows):
        at, videos, views = rows[-1]
        said = (yt.get("found") or {}).get(s["tag"])
        return dict({k: v for k, v in s.items() if k not in ("search", "match", "not")}, at=at, videos=videos, views=views,
                    all=since(rows, rows[0][0]), night=since(rows, cfg["night"]), hour=since(rows, at - HOUR),
                    points=[[r[0], r[1] - rows[0][1]] for r in rows], said=None if said is None else len(said))
    shows = [row(s, [r for r in every[s["tag"]] if r[0] >= start]) for s in cfg["shows"]]
    mine = rows_of(cfg, state, cfg["artist"]["tag"]) if cfg.get("artist") else []
    # Decided before any result was known: new videos first, their views only between equals.
    shows.sort(key=lambda s: (-(s["all"] or {}).get("videos", 0), -(s["all"] or {}).get("views", 0)))
    return {"from": start, "night": cfg["night"], "until": cfg["until"], "shows": shows,
            "artist": dict(row(cfg["artist"], mine), since=mine[0][0]) if mine else None, "searched": yt.get("at")}
