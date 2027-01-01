"""Sơn Tùng M-TP's events (tab "Sự kiện", the owner's private page only), config "events": [{"id", "name", "date",
"place", "note", "photo", "recap", "battle"}]. An event can just be listed. "recap": one line on what happened, on the
card of the private page only. With a "battle", its show is measured beside the other
shows of the same night (and the artists beside each other): how much TikTok talks about each one.

Every show is measured the same way: one hashtag (its official name with the year), read from TikTok's official embed
(tiktok.fetch_embed), which prints how many public videos carry it and their views. What counts is the growth since the
first reading, which is the same moment for every show: totals also hold weeks of earlier posts and ads.

"artists" are compared with each other the same way, from a first reading of their own: a hashtag of the artist's full
name is about much more than a show, so it is never added to one.

Many people write a show's name without its hashtag. TikTok's search answers signed-out visitors with a captcha, so that
is counted on YouTube, whose official API can search: new videos whose title or description says the name ("match", on
the text without accents, spaces and signs). Each video counts once per show; "not" is cut out of the text first. It is
a sample (YouTube does not promise to list everything), shown apart and never part of the ranking.

"battle": {"until", "night", "shows": [{"name", "tag", "search", "match", …}], "artists": [the same],
"baseline": [{"at", "<tag>": [videos, views]}]}.
Setting "countdown" (the first event, countdown-2027) or "event:<id>": {"readings": {tag: [[when, videos, views], …]}, "rest": {"until", "n"},
"youtube": {"at", "tried", "found": {tag: {video: when it came out}}, "unclear": {the same}}}. Runs only on GitHub Actions.
"""
from __future__ import annotations

import re
import time
from datetime import datetime
from typing import Dict, List, Optional
from urllib.parse import quote

from . import clips, social, tiktok
from .util import now
from .youtube import YouTubeError

HOUR = 3600
SEARCHES = 90  # a day at most, spread evenly: YouTube allows 100
EVERY = 600  # never twice within 10 minutes (the update runs about every 15)


def moment(text: str) -> int:
    return int(datetime.fromisoformat(text).timestamp())


def events(rows: List[Dict]) -> List[Dict]:
    """The config's events with their times in seconds, newest first; raises when something is missing."""
    out = []
    for e in rows:
        if not re.fullmatch(r"[a-z0-9-]+", e["id"]) or e["id"] in [x["id"] for x in out]:
            raise ValueError("id %r" % e["id"])
        datetime.fromisoformat(e["date"])
        first = e["id"] == "countdown-2027"  # its readings began before there were events
        out.append(dict({k: e[k] for k in ("id", "name", "date", "place", "note", "photo", "recap") if e.get(k)}, name=e["name"],
                        battle=dict(settle(e["battle"]), key="countdown" if first else "event:" + e["id"],
                                    clips_key="countdown_clips" if first else "event_clips:" + e["id"]) if e.get("battle") else None))
    return sorted(out, key=lambda e: e["date"], reverse=True)


def battles(db, ts: int) -> List[Dict]:
    """The events measured now."""
    return [e["battle"] for e in db.get_setting("events_config", []) or [] if e["battle"] and ts <= e["battle"]["until"]]


def settle(cfg: Dict) -> Dict:
    """The config with its times in seconds; raises ValueError/KeyError when something is missing."""
    shows = [dict(s, tag=s["tag"].lstrip("#").lower()) for s in cfg["shows"]]
    artists = [dict(s, tag=s["tag"].lstrip("#").lower()) for s in cfg.get("artists") or []]
    for s in shows + artists:
        for k in ("match", "brand", "elsewhere", "here", "not", "name_match", "unless", "needs"):
            re.compile(s.get(k, ""))
    base = {t: [[moment(b["at"]), *map(int, b[t])] for b in cfg.get("baseline") or [] if t in b]
            for t in [s["tag"] for s in shows + artists]}
    return {"until": moment(cfg["until"]), "night": moment(cfg["night"]), "night_end": moment(cfg["night_end"]) if cfg.get("night_end") else None, "shows": shows, "artists": artists, "news": cfg.get("news") or [],
            "notes": cfg.get("notes") or [], "baseline": base}


def tracked(cfg: Dict) -> List[Dict]:
    return cfg["shows"] + (cfg.get("artists") or [])


def names(show: Dict, text: str) -> bool:
    """The text says the show's name, and not its night in another city."""
    if clips.away([show], text):
        return False
    low = tiktok.fold(text)
    if show.get("not"):
        low = re.sub(show["not"], "|", low)
    return bool(re.search(show["match"], low))


def says(s: Dict, text: str) -> str:
    """"yes", "no" or "unclear": the video is about this show or artist."""
    return clips.judge(s, text) if s.get("name_match") else "yes" if names(s, text) else "no"


def rows_of(cfg: Dict, state: Dict, tag: str) -> List[List[int]]:
    rows = {r[0]: r for r in cfg["baseline"].get(tag, []) + (state.get("readings") or {}).get(tag, [])}
    return [rows[t] for t in sorted(rows)]


def refresh(db, cfg: Dict, ts: int) -> List[Dict]:
    """One reading of every show's hashtag, or none, then the same for the artists: a group that TikTok cuts short is
    dropped, so those compared always have readings of the same moments. Returns the clips TikTok lists on those pages."""
    state = db.get_setting(cfg["key"], {}) or {}
    embed = ((db.get_setting("tt_listen", {}) or {}).get("rests") or {}).get("embed") or {}
    if ts - state.get("last", 0) < EVERY or ts < max((state.get("rest") or {}).get("until", 0), embed.get("until", 0)):
        return []
    found: Dict[str, List[int]] = {}
    listed: List[Dict] = []
    try:
        for group in (cfg["shows"], cfg.get("artists") or []):
            rows = {}
            for tag in [s["tag"] for s in group]:
                if found or rows:
                    time.sleep(tiktok.PAUSE)
                for again in (False, True):  # now and then an answer comes without its numbers
                    if again:
                        time.sleep(tiktok.PAUSE)
                    page = tiktok.fetch_embed("/embed/tag/" + quote(tag))
                    info = page["info"]
                    videos, views = social._int(info.get("videoCount")), social._int(info.get("viewCount"))
                    if videos is not None and views is not None:
                        break
                if videos is None or views is None:
                    raise tiktok.Refused("#%s không có số" % tag)
                rows[tag] = [ts, videos, views]
                listed += page.get("videos") or []
            found.update(rows)
    except social.SocialError as e:
        n = (state.get("rest") or {}).get("n", 0)
        # The first failure is only a missed reading; told "too many requests" or refused again, it rests.
        wait = 0 if n == 0 and not isinstance(e, social.Blocked) else min(HOUR // 2 * 2 ** n, 4 * HOUR)
        state["rest"] = {"n": n + 1, "until": ts + wait}
        print("countdown: chưa đọc được (%s)" % e, flush=True)
    else:
        state.pop("rest", None)
    if found:
        readings = state.setdefault("readings", {})
        for tag, row in found.items():
            readings.setdefault(tag, []).append(row)
        state.update(last=ts)
        print("countdown: " + " · ".join("#%s %d video" % (t, r[1]) for t, r in found.items()), flush=True)
    db.set_setting(cfg["key"], state)
    return listed


def search(db, yt, cfg: Dict, ts: int) -> None:
    """New YouTube videos that say each show's name, since the shows' first reading."""
    if not yt.api_key:
        return
    state = db.get_setting(cfg["key"], {}) or {}
    got = state.setdefault("youtube", {})
    every = 86400 * sum(1 for b in battles(db, ts) for s in tracked(b) if s.get("search")) // SEARCHES
    if ts - got.get("tried", 0) < every:
        return
    got["tried"] = ts
    start = max((rows_of(cfg, state, s["tag"]) or [[ts]])[0][0] for s in cfg["shows"])
    try:
        asked = {s["tag"]: [dict(v, said="no" if clips.away(cfg["shows"], v["text"]) else says(s, v["text"])) for v in yt.search(s["search"], start) if v["at"] >= start]
                 for s in tracked(cfg) if s.get("search")}
    except YouTubeError as e:
        print("countdown: YouTube chưa tìm được (%s)" % e, flush=True)
    else:
        found = got.setdefault("found", {})
        for tag, videos in asked.items():
            found.setdefault(tag, {}).update({v["id"]: v["at"] for v in videos if v["said"] == "yes"})
            got.setdefault("unclear", {}).setdefault(tag, {}).update({v["id"]: v["at"] for v in videos if v["said"] == "unclear"})
        got["at"] = ts
        print("countdown YouTube: " + " · ".join("%s %d" % (t, len(found[t])) for t in asked), flush=True)
    db.set_setting(cfg["key"], state)


def since(rows: List[List[int]], start: int, end: Optional[int] = None) -> Optional[Dict]:
    """Growth from the last reading at or before ``start`` to the newest one (or the last one at or before ``end``)."""
    rows = [r for r in rows if not end or r[0] <= end]
    first = next((r for r in reversed(rows) if r[0] <= start), None)
    if not first or rows[-1][0] <= start:
        return None
    return {"from": first[0], "videos": rows[-1][1] - first[1], "views": rows[-1][2] - first[2]}


def view(db) -> Dict:
    """For the private page: every event, the newest first."""
    return {"events": [dict(e, battle=result(db, e["battle"]) if e["battle"] else None)
                       for e in db.get_setting("events_config", []) or []]}


def number(n: int) -> str:
    return "{:,}".format(n).replace(",", ".")


def lead(label: str, rows: List, unit: str, enough: bool = True, sign: str = "") -> Dict:
    """Who leads one measure: {"label", "text", "first": name, "" for a tie, None when there is too little to tell}.
    ``rows``: [(name, value or None)]. Level: a gap of 2 at most, or under a tenth of the leader's figure."""
    if len(rows) < 2 or any(v is None for _, v in rows):
        return {"label": label, "text": "chưa có số", "first": None, "unit": unit, "sign": sign, "values": []}
    rows = sorted(rows, key=lambda r: -r[1])
    out = {"label": label, "unit": unit, "sign": sign, "values": [list(r) for r in rows]}  # for the page's bars
    (name, top), (second, next_) = rows[:2]
    if not enough or top < 5:
        return dict(out, text="chưa đủ số để so", first=None)
    level = [r for r in rows if top - r[1] <= 2 or top - r[1] < top / 10]
    if len(level) > 1:
        return dict(out, text="%s ngang nhau (%s %s)" % (" và ".join(r[0] for r in level), " và ".join(sign + number(r[1]) for r in level), unit), first="")
    return dict(out, text="%s dẫn với %s%s %s, nhiều hơn %s so với %s" % (name, sign, number(top), unit, number(top - next_), second), first=name)


def verdict(d: Dict, over: bool = False) -> List[Dict]:
    """Who is ahead, in a sentence, then measure by measure: the shows, then the artists. One rule for everyone, set
    without looking at who it favours: ahead is whoever leads more of the measures that have enough figures."""
    out = []
    for kind, rows in (("Show", d["shows"]), ("Nghệ sĩ", d["artists"])):
        if len(rows) < 2:
            continue
        said = lead("YouTube nhắc tên", [(s["name"], s.get("said")) for s in rows], "video")
        alike = [s for s in rows if not s.get("mixed")]
        tags = lead("Hashtag TikTok", [(s["name"], (s.get("all") or {}).get("videos")) for s in alike], "video mới", sign="+")
        lines, counted = [tags, said], [tags, said]
        if kind == "Nghệ sĩ":
            found = [s.get("clips") or {} for s in rows]
            lines.insert(0, lead("Clip viral TikTok", [(s["name"], c.get("views") if c.get("at") else None) for s, c in zip(rows, found)], "lượt xem",
                                 enough=sum(c.get("count") or 0 for c in found) >= 5))
            counted = [m for m in lines if m is not tags or len(alike) == len(rows)]
            stage = [c.get("stage") or {} for c in found]  # part of the clips above: shown, not counted a second time
            lines.insert(1, lead("Clip nhắc cả tên lẫn show của mình", [(s["name"], g.get("views")) for s, g in zip(rows, stage)], "lượt xem",
                                 enough=sum(g.get("count") or 0 for g in stage) >= 5))
            if len(alike) < len(rows):
                tags["text"] += ". Không tính vào kết luận, vì #%s lẫn người khác" % ", #".join(s["tag"] for s in rows if s.get("mixed"))
            # Found among many more accounts: more clips may only mean that more was read.
            read = {s["name"]: c.get("channels") or 0 for s, c in zip(rows, found)}
            others = max([n for name, n in read.items() if name != lines[0]["first"]], default=0)
            if lines[0]["first"] and read[lines[0]["first"]] > 1.5 * others:
                counted = [m for m in counted if m is not lines[0]]
                lines[0]["text"] += ". Không tính vào kết luận, vì đang đọc được %d kênh về %s, nhiều hơn hẳn hai người kia" % (read[lines[0]["first"]], lines[0]["first"])
        elif any(s.get("night") for s in rows):
            lines.append(lead("Riêng trong giờ diễn", [(s["name"], (s.get("night") or {}).get("videos")) for s in rows], "video mới", sign="+"))
        told = [m for m in counted if m["first"] is not None]
        wins = sorted(((sum(m["first"] == s["name"] for m in told), s["name"]) for s in rows), key=lambda w: -w[0])
        if not told:
            text = "Chưa đủ số để nói ai nhỉnh hơn"
        elif wins[0][0] == wins[1][0]:
            text = "Đang ngang nhau" if not over else "Ngang nhau"
        else:
            text = "%s %s hơn" % (wins[0][1], "nhỉnh" if over else "đang nhỉnh")
        if told:
            text += " (%s)" % ("mới có 1 mục đủ số" if len(told) == 1 else "dẫn %d trên %d mục đủ số" % (wins[0][0], len(told)) if wins[0][0] > wins[1][0]
                               else "xét %d mục đủ số" % len(told))
        out.append({"kind": kind, "text": text, "lines": [dict(m, counted=any(m is c for c in told)) for m in lines]})
    return out


PUBLIC = ("tag", "name", "photo", "face", "color", "place", "time", "who", "also", "show", "at", "videos", "views", "all", "night", "hour", "points", "said")


def public_view(db) -> Dict:
    """For the public page: every event with Sơn Tùng's own show and his own numbers only (``main`` in the config).
    The others compared with are left out of the data altogether: no names, numbers, ranks nor clips that name them."""
    out = []
    for e in db.get_setting("events_config", []) or []:
        cfg, own = e["battle"], None
        full = result(db, cfg) if cfg else None
        if full:
            his = [s["tag"] for s in tracked(cfg) if s.get("main")]
            others = [s for s in tracked(cfg) if s["tag"] not in his]

            def names_others(c):
                low = tiktok.fold("%s %s" % (c.get("handle"), c.get("text")))
                return any(s["tag"] in low or re.search(s.get("name_match") or s.get("match") or "$^", low) for s in others)
            mine = lambda rows: [{k: s[k] for k in PUBLIC if s.get(k) is not None} for s in rows if s["tag"] in his]
            own = {k: full[k] for k in ("from", "night", "night_end", "until", "artists_from", "searched")}
            own.update(shows=mine(full["shows"]), artists=mine(full["artists"]))
            for a in own["artists"]:
                a["clips"] = clips.view(db, cfg, a["tag"], now(), names_others)
        out.append(dict({k: v for k, v in e.items() if k not in ("battle", "recap")}, own=own if own and own["shows"] else None))
    return {"events": out}


def result(db, cfg: Dict) -> Optional[Dict]:
    state = db.get_setting(cfg["key"], {}) or {}
    every = {s["tag"]: rows_of(cfg, state, s["tag"]) for s in cfg["shows"]}
    if not all(every.values()):
        return None
    start = max(rows[0][0] for rows in every.values())
    yt = state.get("youtube") or {}

    def row(s, rows):
        at, videos, views = rows[-1]
        said = (yt.get("found") or {}).get(s["tag"])
        return dict({k: v for k, v in s.items() if k not in ("main", "fans", "stage", "brand", "search", "elsewhere", "here", "match", "not", "name_match", "unless", "needs", "own", "seeds")}, at=at, videos=videos, views=views,
                    all=since(rows, rows[0][0]), night=since(rows, cfg["night"], cfg.get("night_end")), hour=since(rows, at - HOUR),
                    points=[[r[0], r[1] - rows[0][1]] for r in rows], said=None if said is None else len(said),
                    said_unclear=len((yt.get("unclear") or {}).get(s["tag"], {})))
    shows = [row(s, [r for r in every[s["tag"]] if r[0] >= start]) for s in cfg["shows"]]
    artists, own = [], cfg.get("artists") or []
    series = {t: rows_of(cfg, state, t) for t in [s["tag"] for s in own]}
    # "mixed": a hashtag shared with someone else. It is shown from its own first reading and never compared.
    alike = [s["tag"] for s in own if not s.get("mixed")]
    first = max(series[t][0][0] for t in alike) if alike and all(series.values()) else None
    if first:
        series = {t: [r for r in rows if r[0] >= first or t not in alike] for t, rows in series.items()}
        for s in own:
            artists.append(dict(row(s, series[s["tag"]]), clips=clips.view(db, cfg, s["tag"], now()) if s.get("name_match") else None))
        # By the views of their clips, found and judged the same way for all; the hashtags only when none is mixed.
        artists.sort(key=lambda s: (-((s["clips"] or {}).get("views") or 0), 0 if len(alike) < len(own) else -(s["all"] or {}).get("videos", 0)))
    # Decided before any result was known: new videos first, their views only between equals.
    shows.sort(key=lambda s: (-(s["all"] or {}).get("videos", 0), -(s["all"] or {}).get("views", 0)))
    return {"verdict": verdict({"shows": shows, "artists": artists}, now() > cfg["until"]),
            "from": start, "night": cfg["night"], "night_end": cfg.get("night_end"), "until": cfg["until"], "shows": shows,
            "artists": artists, "artists_from": first, "searched": yt.get("at"), "notes": cfg.get("notes") or []}
