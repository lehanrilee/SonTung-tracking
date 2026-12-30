"""TikTok clips about the artists of the Countdown tab: the ones posted in the last 48 hours, with their views, likes,
comments and shares (owner's private page only).

TikTok's search is closed to signed-out visitors, so these are the clips that can be found, never all of them. They are
looked for by one rule for every artist, so nobody starts with a longer list:
- hashtags: the artist's "seeds" (config, the same number each), then the TAGS hashtags used most in the clips found;
- accounts: whoever posted about the artist lately, ACCOUNTS each, besides the same entertainment news pages for all
  (config "news"). The artists' own channels ("own") are left out;
- the counts of an artist's DETAILS most viewed clips are read again every hour.
A clip that names two artists counts for both. ``name`` and ``unless`` (config) are looked for in the caption without
accents, spaces and signs ("#moa#": as a word of its own). For a name that someone else has too (SOOBIN and Soobin of
TXT), the rest of the caption decides: ``unless`` or Korean writing points to the other one, ``needs`` (his songs, shows,
the artists around him) to ours. Vietnamese alone proves nothing, TXT has fans here too. Neither: the clip is left out
and only counted ("unclear").

Setting "countdown_clips": {"tags", "accounts", "clips", "rests", "at", "rule"}. Each update asks at most ASK requests, the most
overdue first. A part of TikTok (hashtags "embed", creators' lists "feed", single pages "page") that refuses is left alone
for half an hour, then twice as long each time; the other parts go on.
"""
from __future__ import annotations

import re
import time
from collections import Counter
from typing import Dict, List
from urllib.parse import quote

from . import social, tiktok

HOUR, DAY = 3600, 86400
WINDOW = 48 * HOUR
RECENT = 45 * DAY            # an account that posted about the artist that recently is worth reading
TAGS, ACCOUNTS, DETAILS = 4, 8, 8
EVERY = {"tag": 3 * HOUR, "account": 2 * HOUR, "clip": HOUR}
ASK, SECONDS = 36, 110       # requests and time at most per update
PAGES = 4                    # an account's posts back to its last reading, ~15 a page
SHOWN = 5


def judge(artist: Dict, text: str) -> str:
    """"yes", "no" or "unclear": the caption is about this artist."""
    low = tiktok.fold(text)
    low += " " + "".join("#%s#" % tiktok.fold(w) for w in re.findall(r"\w+", text))
    if not re.search(artist["name_match"], low) or artist.get("unless") and re.search(artist["unless"], low):
        return "no"
    if not artist.get("needs"):
        return "yes"
    if re.search(r"[\u1100-\u11ff\u3130-\u318f\uac00-\ud7a3]", text):
        return "no"
    return "yes" if re.search(artist["needs"], low) else "unclear"


def about(artist: Dict, text: str) -> bool:
    return judge(artist, text) == "yes"


def judge_again(cfg: Dict, state: Dict) -> None:
    """The rule for a name changed: what was kept under the old one is judged by the new one."""
    rule = [[a.get(k) for k in ("tag", "name_match", "unless", "needs")] for a in cfg["artists"]]
    if state.get("rule") == rule:
        return
    state["rule"] = rule
    clips, unclear = state.get("clips") or {}, state.setdefault("unclear", {})
    for vid, c in list(clips.items()):
        for a in cfg["artists"]:
            if judge(a, c.get("text") or "") == "unclear":
                unclear.setdefault(a["tag"], {})[vid] = c["at"]
        c["about"] = [a["tag"] for a in cfg["artists"] if about(a, c.get("text") or "")]
        if not c["about"]:
            del clips[vid]
    for a in (state.get("accounts") or {}).values():  # met again under the hashtags or in the clips kept
        a["about"] = {}
    for c in clips.values():
        if c["handle"] in state["accounts"]:
            for tag in c["about"]:
                seen = state["accounts"][c["handle"]]["about"]
                seen[tag] = max(c["at"], seen.get(tag, 0))
    for t in (state.get("tags") or {}).values():
        t["tried"] = 0


class Stop(Exception):
    """Time or requests used up for this update."""


class Resting(Exception):
    """That part of TikTok refused lately: not asked now."""


class Round:
    def __init__(self, cfg: Dict, state: Dict, ts: int, others: Dict):
        self.rests, self.others, self.refused = state.setdefault("rests", {}), others, Counter()
        self.artists, self.news, self.ts = cfg["artists"], cfg.get("news") or [], ts
        self.tags, self.accounts, self.clips = (state.setdefault(k, {}) for k in ("tags", "accounts", "clips"))
        self.unclear = state.setdefault("unclear", {})
        self.own = {a["own"].lower() for a in self.artists if a.get("own")}
        self.answered = 0
        self.asked, self.end = 0, time.monotonic() + SECONDS

    def resting(self, part: str) -> bool:
        """Refused here, or to the TikTok tab's own reading (tiktok.py)."""
        return self.ts < max(r.get(part, {}).get("until", 0) for r in (self.rests, self.others))

    def ask(self, part: str, fetch, *args):
        if self.resting(part):
            raise Resting()
        if self.asked >= ASK or time.monotonic() > self.end:
            raise Stop()
        if self.asked:
            time.sleep(tiktok.PAUSE)
        self.asked += 1
        try:
            answer = fetch(*args)
        except social.SocialError as e:
            self.refused[part] += 1
            if isinstance(e, social.Blocked) or self.refused[part] >= 3:
                n = self.rests.get(part, {}).get("n", 0)
                self.rests[part] = {"n": n + 1, "until": self.ts + min(HOUR // 2 * 2 ** n, 6 * HOUR), "why": str(e)[:100]}
            raise
        self.refused[part] = 0
        self.answered += 1
        self.rests.pop(part, None)
        return answer

    def who(self, text: str, vid: str, at: int) -> List[str]:
        said = {a["tag"]: judge(a, text) for a in self.artists}
        for tag, is_ in said.items():
            if is_ == "unclear" and 0 <= self.ts - at <= WINDOW:
                self.unclear.setdefault(tag, {})[vid] = at
        return [tag for tag, is_ in said.items() if is_ == "yes"]

    def met(self, handle: str, artists: List[str], at: int) -> None:
        if handle and handle.lower() not in self.own and self.ts - at <= RECENT:
            seen = self.accounts.setdefault(handle, {}).setdefault("about", {})
            for a in artists:
                seen[a] = max(at, seen.get(a, 0))

    def keep(self, it: Dict, handle: str) -> None:
        row = social.tiktok_post(it)
        artists = self.who(it.get("desc") or "", row["id"], row["at"]) if row else []
        if artists and handle.lower() not in self.own and 0 <= self.ts - row["at"] <= WINDOW:
            self.met(handle, artists, row["at"])
            self.clips[row["id"]] = dict({k: row[k] for k in ("id", "at", "views", "likes", "comments", "shares")},
                                         text=row["text"][:300], handle=handle, about=artists, tried=self.ts)

    # what to read, for each kind: [(when last tried, artist's turn, name)]
    def wanted(self) -> List:
        jobs: Dict = {}
        for a in self.artists:
            mine = [c for c in self.clips.values() if a["tag"] in c["about"]]
            often = Counter(t for c in mine for t in tiktok.hashtags(c.get("text") or "")
                            if len(t) > 3 and not tiktok.GENERIC.match(tiktok.fold(t)) and t not in a["seeds"])
            lately = sorted((h for h, x in self.accounts.items() if self.ts - x.get("about", {}).get(a["tag"], 0) <= RECENT
                             and h not in self.news), key=lambda h: -self.accounts[h]["about"][a["tag"]])
            groups = (("tag", a["seeds"] + [t for t, _ in often.most_common(TAGS)], self.tags),
                      ("account", lately[:ACCOUNTS], self.accounts),
                      ("clip", [c["id"] for c in sorted(mine, key=lambda c: -(c.get("views") or 0))[:DETAILS]], self.clips))
            for kind, names, rows in groups:
                for n, name in enumerate(names):
                    jobs.setdefault((kind, name), (rows.get(name, {}).get("tried", 0), n))
        for n, name in enumerate(self.news):
            jobs.setdefault(("account", name), (self.accounts.get(name, {}).get("tried", 0), n))
        # The artists take turns: their first hashtag, first account…, then their second ones.
        return [k for k, v in sorted(jobs.items(), key=lambda j: j[1]) if self.ts - v[0] >= EVERY[k[0]] - 120]

    def tag(self, name: str) -> None:
        videos = self.ask("embed", tiktok.fetch_embed, "/embed/tag/" + quote(name))["videos"]
        self.tags.setdefault(name, {})["tried"] = self.ts
        for v in videos:
            vid, handle, text = str(v.get("id")), v.get("authorUniqueId") or "", v.get("desc") or ""
            at = social.tt_video_time(vid) or 0
            artists = self.who(text, vid, at)
            if not artists or not at:
                continue
            self.met(handle, artists, at)
            if handle and handle.lower() not in self.own and self.ts - at <= WINDOW and vid not in self.clips:
                self.clips[vid] = {"id": vid, "at": at, "text": text[:300], "handle": handle, "about": artists}

    def account(self, name: str) -> None:
        a = self.accounts.setdefault(name, {})
        if not a.get("sec"):
            a["sec"] = self.ask("page", tiktok.fetch_sec_uid, name)
        since, cursor = max(a.get("read", 0), self.ts - WINDOW), self.ts
        for _ in range(PAGES if a["sec"] else 0):
            items, more = self.ask("feed", social.tiktok_feed, a["sec"], cursor * 1000)
            for it in items:
                self.keep(it, name)
            cursor = min([int(it["createTime"]) for it in items if it.get("createTime")] or [0])
            if not more or cursor <= since:
                break
        a["read"] = a["tried"] = self.ts

    def clip(self, vid: str) -> None:
        c = self.clips[vid]
        it = self.ask("page", tiktok.fetch_video, c["handle"], vid)
        c["tried"] = self.ts
        if it:
            self.keep(it, c["handle"])
        elif c.get("views") is None:
            del self.clips[vid]  # deleted, private or closed to this country

    def run(self) -> str:
        done = set()
        try:
            while True:
                job = next((j for j in self.wanted() if j not in done), None)
                if not job:
                    break
                done.add(job)
                if job[0] == "clip" and job[1] not in self.clips:
                    continue
                try:
                    getattr(self, job[0])(job[1])
                except Resting:
                    pass
                except social.SocialError:  # again in an hour, after the others
                    rows = {"tag": self.tags, "account": self.accounts, "clip": self.clips}[job[0]]
                    rows.setdefault(job[1], {})["tried"] = self.ts - EVERY[job[0]] + HOUR
        except Stop:
            pass
        finally:
            for vid in [v for v, c in self.clips.items() if self.ts - c["at"] > WINDOW]:
                del self.clips[vid]
            for tag, seen in self.unclear.items():
                self.unclear[tag] = {v: at for v, at in seen.items() if self.ts - at <= WINDOW}
            for h in [h for h, a in self.accounts.items() if h not in self.news
                      and self.ts - max(a.get("about", {}).values(), default=0) > RECENT]:
                del self.accounts[h]
        return " · ".join("%s nghỉ: %s" % (k, r.get("why")) for k, r in self.rests.items() if self.ts < r["until"])


def refresh(db, ts: int) -> None:
    cfg = db.get_setting("countdown_config", None)
    if not cfg or not cfg.get("artists") or ts > cfg["until"]:
        return
    state = db.get_setting("countdown_clips", {}) or {}
    judge_again(cfg, state)
    r = Round(cfg, state, ts, (db.get_setting("tt_listen", {}) or {}).get("rests") or {})
    why = r.run()
    if r.answered:
        state["at"] = ts
    db.set_setting("countdown_clips", state)
    print("countdown clips: %d lượt đọc · %s%s" % (r.asked, " · ".join("%s %d" % (
        a["tag"], sum(a["tag"] in c["about"] for c in r.clips.values())) for a in r.artists), " (%s)" % why if why else ""), flush=True)


def view(db, tag: str, ts: int) -> Dict:
    state = db.get_setting("countdown_clips", {}) or {}
    rows = sorted((c for c in (state.get("clips") or {}).values() if tag in c["about"] and c.get("views") is not None
                   and ts - c["at"] <= WINDOW), key=lambda c: -c["views"])
    return {"at": state.get("at"), "count": len(rows),
            "unclear": sum(ts - at <= WINDOW for at in (state.get("unclear") or {}).get(tag, {}).values()),
            **{k: sum(c.get(k) or 0 for c in rows) for k in ("views", "likes", "comments", "shares")},
            "top": [{k: c.get(k) for k in ("id", "handle", "at", "text", "views", "likes", "comments", "shares")} for c in rows[:SHOWN]]}
