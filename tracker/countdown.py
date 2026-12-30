"""New Year's Eve shows side by side, for the owner's private page only: how much TikTok talks about each one.

Every show is measured the same way: one hashtag (its official name with the year), read from TikTok's official embed
(tiktok.fetch_embed), which prints how many public videos carry it and their views. What counts is the growth since the
first reading, which is the same moment for every show: totals also hold weeks of earlier posts and ads.

Config "countdown": {"until", "night", "shows": [{"name", "tag", …}], "baseline": [{"at", "<tag>": [videos, views]}]}.
Setting "countdown": {"readings": {tag: [[when, videos, views], …]}, "rest": {"until", "n"}}. Runs only on GitHub Actions.
"""
from __future__ import annotations

import time
from datetime import datetime
from typing import Dict, List, Optional
from urllib.parse import quote

from . import social, tiktok

HOUR = 3600
EVERY = 600  # never twice within 10 minutes (the update runs about every 15)


def moment(text: str) -> int:
    return int(datetime.fromisoformat(text).timestamp())


def settle(cfg: Dict) -> Dict:
    """The config with its times in seconds; raises ValueError/KeyError when something is missing."""
    shows = [dict(s, tag=s["tag"].lstrip("#").lower()) for s in cfg["shows"]]
    base = {s["tag"]: [[moment(b["at"]), *map(int, b[s["tag"]])] for b in cfg.get("baseline") or [] if s["tag"] in b]
            for s in shows}
    return {"until": moment(cfg["until"]), "night": moment(cfg["night"]), "shows": shows, "baseline": base}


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
        for n, show in enumerate(cfg["shows"]):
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
    shows = []
    for s in cfg["shows"]:
        rows = [r for r in every[s["tag"]] if r[0] >= start]
        at, videos, views = rows[-1]
        shows.append(dict(s, at=at, videos=videos, views=views, all=since(rows, start), night=since(rows, cfg["night"]),
                          hour=since(rows, at - HOUR), points=[[r[0], r[1] - rows[0][1]] for r in rows]))
    # Decided before any result was known: new videos first, their views only between equals.
    shows.sort(key=lambda s: (-(s["all"] or {}).get("videos", 0), -(s["all"] or {}).get("views", 0)))
    return {"from": start, "night": cfg["night"], "until": cfg["until"], "shows": shows}
